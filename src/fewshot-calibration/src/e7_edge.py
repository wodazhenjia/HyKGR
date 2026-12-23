"""E7: ONNX export, INT8 quantisation, latency / size / accuracy on simulated edge settings."""
from __future__ import annotations

import json
import os
import time

import numpy as np
import onnx
import onnxruntime as ort
import torch
from onnxruntime.quantization import CalibrationDataReader, QuantFormat, QuantType, quantize_dynamic, quantize_static

import calib
from common import CACHE, DATA, EPISODES, LOGS, TABLES, jdump
from data import load_images, load_meta, test_transform
from models import ResNet12S, count_params

TAG = "resnet12s"


class Reader(CalibrationDataReader):
    def __init__(self, images, ids, name, n=128):
        self.data = []
        for i in ids[:n]:
            x = torch.from_numpy(np.ascontiguousarray(images[i : i + 1]))
            x = test_transform(x).numpy()
            self.data.append({name: x})
        self.i = 0

    def get_next(self):
        if self.i >= len(self.data):
            return None
        d = self.data[self.i]
        self.i += 1
        return d


def run_ort(sess, x, threads=None):
    name = sess.get_inputs()[0].name
    return sess.run(None, {name: x})[0]


def bench(sess, n=500, threads=1):
    x = np.random.randn(1, 3, 84, 84).astype(np.float32)
    for _ in range(20):
        run_ort(sess, x)
    ts = []
    for _ in range(n):
        t = time.perf_counter()
        run_ort(sess, x)
        ts.append((time.perf_counter() - t) * 1000)
    ts = np.array(ts)
    return float(np.percentile(ts, 50)), float(np.percentile(ts, 95))


def features_from_session(sess, images, ids, batch=100):
    out = None
    for i in range(0, len(ids), batch):
        chunk = ids[i : i + batch]
        x = torch.from_numpy(np.ascontiguousarray(images[chunk]))
        x = test_transform(x).numpy()
        f = run_ort(sess, x)
        if out is None:
            out = np.empty((len(ids), f.shape[1]), dtype=np.float32)
        out[i : i + f.shape[0]] = f
    return out


def main():
    t0 = time.time()
    meta = load_meta()
    test = meta["splits"]["test"]
    ids = np.arange(test["offset"], test["offset"] + test["n"])

    model = ResNet12S(widths=(32, 80, 160, 320))
    model.load_state_dict(torch.load(os.path.join(LOGS, f"backbone_{TAG.replace('resnet12s', 'seed0')}.pt"), map_location="cpu"))
    model.eval()

    EDGE = os.path.join(os.environ.get("TEMP", "/tmp"), "dsh_onnx")
    os.makedirs(EDGE, exist_ok=True)
    onnx_fp32 = os.path.join(EDGE, "resnet12s_fp32.onnx")
    torch.onnx.export(
        model, torch.randn(1, 3, 84, 84), onnx_fp32,
        input_names=["input"], output_names=["feat"], opset_version=18, do_constant_folding=True,
        dynamic_axes={"input": {0: "batch"}, "feat": {0: "batch"}},
    )
    onnx.checker.check_model(onnx.load(onnx_fp32))
    print("exported", onnx_fp32, flush=True)

    # parity check
    images = load_images()
    sample = ids[:32]
    x = test_transform(torch.from_numpy(np.ascontiguousarray(images[sample]))).numpy()
    sess_fp32 = ort.InferenceSession(onnx_fp32, providers=["CPUExecutionProvider"])
    y_ort = run_ort(sess_fp32, x)
    with torch.no_grad():
        y_pt = model(torch.from_numpy(x)).numpy()
    diff = float(np.abs(y_ort - y_pt).max())
    print(f"parity max|diff| = {diff:.2e}", flush=True)

    # dynamic int8
    onnx_dyn = os.path.join(EDGE, "resnet12s_int8_dynamic.onnx")
    quantize_dynamic(onnx_fp32, onnx_dyn, weight_type=QuantType.QInt8)

    # static int8 (QDQ, per-channel) with 128 calibration images
    calib_ids = np.load(os.path.join(EPISODES, "test_5way_5shot.npz"))["support"][:64].reshape(-1)
    reader = Reader(images, calib_ids, "input", n=128)
    onnx_q = os.path.join(EDGE, "resnet12s_int8_static.onnx")
    quantize_static(
        onnx_fp32, onnx_q, reader,
        quant_format=QuantFormat.QDQ, per_channel=True,
        activation_type=QuantType.QUInt8, weight_type=QuantType.QInt8,
    )
    print("quantised static", flush=True)

    results = {"parity_max_abs_diff": diff, "params": count_params(model)}

    # sizes
    def model_size(path):
        s = os.path.getsize(path)
        if os.path.exists(path + ".data"):
            s += os.path.getsize(path + ".data")
        return round(s / 1e6, 2)

    for name, p in (("fp32", onnx_fp32), ("int8_dynamic", onnx_dyn), ("int8_static", onnx_q)):
        results.setdefault("size_mb", {})[name] = model_size(p)
    results["size_mb"]["pytorch_fp32_est"] = round(count_params(model) * 4 / 1e6, 2)

    # latency @1 thread
    for name, p in (("fp32", onnx_fp32), ("int8_dynamic", onnx_dyn), ("int8_static", onnx_q)):
        so = ort.SessionOptions()
        so.intra_op_num_threads = 1
        so.inter_op_num_threads = 1
        sess = ort.InferenceSession(p, sess_options=so, providers=["CPUExecutionProvider"])
        p50, p95 = bench(sess, n=300)
        results.setdefault("latency_ms_1thread", {})[name] = {"p50": round(p50, 2), "p95": round(p95, 2)}
        print(f"  {name}: p50={p50:.2f}ms p95={p95:.2f}ms", flush=True)

    # accuracy with int8 static vs fp32 features (identical post-hoc pipeline for both)
    with open(os.path.join(TABLES, "e5_calibration.json"), "r", encoding="utf-8") as f:
        tuned = json.load(f)["tuning"]
    T, tau, gate = tuned["pau"]["best"]["T"], tuned["pau"]["best"]["tau"], tuned["pau"]["best"]["gate"]
    man = np.load(os.path.join(EPISODES, "test_5way_5shot.npz"))
    manifest = (man["classes"], man["support"] - test["offset"], man["query"] - test["offset"])

    sess_q = ort.InferenceSession(onnx_q, providers=["CPUExecutionProvider"])
    f_q = features_from_session(sess_q, images, ids)
    f_fp32 = np.load(os.path.join(CACHE, f"feats_{TAG}.npy"))[test["offset"] : test["offset"] + test["n"]]
    for name, feats in (("fp32", f_fp32), ("int8_static", f_q)):
        r = calib.eval_manifest(feats, manifest, standardize_first=True, metric="cos",
                                pau_cfg={"T": T, "tau": tau, "gate": gate})
        results.setdefault("accuracy", {})[name] = {
            "acc": float(r["acc"] * 100),
            "per_episode": r["per_episode"].tolist(),
        }
        np.save(os.path.join(LOGS, f"ep_edge_{name}_5shot.npy"), r["per_episode"].astype(np.float32))
        print(f"  acc {name}: {r['acc'] * 100:.2f}%", flush=True)

    results["delta_acc_int8_vs_fp32"] = results["accuracy"]["fp32"]["acc"] - results["accuracy"]["int8_static"]["acc"]
    results["rss_peak_mb"] = round(_peak_rss(), 1)
    results["elapsed_s"] = time.time() - t0
    jdump(results, os.path.join(TABLES, "e7_edge.json"))
    print(json.dumps({k: v for k, v in results.items() if k != "accuracy"}, indent=2, ensure_ascii=False), flush=True)


def _peak_rss():
    try:
        import psutil

        return psutil.Process().memory_info().peak_wset / 1e6
    except Exception:  # noqa: BLE001
        return -1.0


if __name__ == "__main__":
    main()






