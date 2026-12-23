"""generate_narration_local.py

用 Windows 本地离线语音（SAPI 5.x）为每页 note 生成配音 WAV。

为什么用 Python 而不是 PowerShell：
    本机 Windows PowerShell 5.1 对 UTF-8 的读取存在编码陷阱（无 BOM 时按 GBK 解码，
    显式指定编码时 .NET 重载又可能被错误解析），会把中文段落截断成 1 个字符。
    Python 的 UTF-8 处理稳定可靠，因此这里用 Python 通过 COM 调用 SAPI。

设计：
    · 段落级合成 + 段间静音：SAPI 对长文本停顿处理较弱，逐段合成后插入静音更自然。
    · 输出 16 kHz / 16 bit / 单声道 WAV —— PowerPoint 原生支持，ffprobe 可读时长。
    · 文件 stem 必须与 svg_output/*.svg 一致，供 svg_to_pptx.py --recorded-narration 匹配。

用法：
    python generate_narration_local.py <项目路径> [--voice NAME] [--rate 0] [--gap-ms 380] [--list-voices]
"""

import argparse
import pathlib
import re
import sys
import tempfile
import wave

SKILL_HINT = "本脚本为项目级本地配音工具，不修改 ppt-master skill 包。"


def list_voices():
    import win32com.client
    v = win32com.client.Dispatch("SAPI.SpVoice")
    out = []
    for i in range(v.GetVoices().Count):
        tok = v.GetVoices().Item(i)
        out.append(tok.GetDescription())
    return out


def synth_segment(text, path, voice, rate, volume):
    """用 SAPI 把一个段落合成到 path（覆盖写，绝不追加）。"""
    import win32com.client
    from win32com.client import constants

    p = str(path)
    if pathlib.Path(p).exists():
        pathlib.Path(p).unlink()
    if pathlib.Path(p + ".wav").exists():
        pathlib.Path(p + ".wav").unlink()

    voice_obj = win32com.client.Dispatch("SAPI.SpVoice")
    # 选择音色
    voices = voice_obj.GetVoices()
    picked = None
    for i in range(voices.Count):
        tok = voices.Item(i)
        if voice.lower() in tok.GetDescription().lower():
            picked = tok
            break
    if picked is None:
        raise SystemExit(f"未找到音色: {voice}\n可用: " + "; ".join(list_voices()))
    voice_obj.Voice = picked
    voice_obj.Rate = rate
    voice_obj.Volume = volume

    stream = win32com.client.Dispatch("SAPI.SpFileStream")
    stream.Format.Type = 22  # SAFT22kHz16BitMono
    stream.Open(p, 3)  # SSFMCreateForWrite
    voice_obj.AudioOutputStream = stream
    voice_obj.Speak(text)
    stream.Close()
    # SAPI 会补上 .wav 后缀
    produced = pathlib.Path(p) if pathlib.Path(p).exists() else pathlib.Path(p + ".wav")
    if not produced.exists():
        raise SystemExit(f"SAPI 未产出音频: {p}")
    return produced


def read_pcm(wav_path):
    """读 16-bit PCM WAV，返回 (framerate, nchannels, sampwidth, data)。"""
    with wave.open(str(wav_path), "rb") as w:
        return w.getframerate(), w.getnchannels(), w.getsampwidth(), w.readframes(w.getnframes())


def main():
    ap = argparse.ArgumentParser(description="用本机离线语音为每页 note 生成配音")
    ap.add_argument("project", nargs="?", help="项目路径")
    ap.add_argument("--voice", default="Microsoft Huihui Desktop")
    ap.add_argument("--rate", type=int, default=0, help="-10..10，0 为原速")
    ap.add_argument("--volume", type=int, default=100)
    ap.add_argument("--gap-ms", type=int, default=380, help="段落之间的静音毫秒数")
    ap.add_argument("--list-voices", action="store_true")
    args = ap.parse_args()

    if args.list_voices:
        for name in list_voices():
            print(" ", name)
        return 0
    if not args.project:
        ap.error("需要项目路径（或使用 --list-voices）")

    proj = pathlib.Path(args.project).resolve()
    notes_dir = proj / "notes"
    svg_dir = proj / "svg_output"
    audio_dir = proj / "audio"
    if not notes_dir.is_dir():
        raise SystemExit(f"notes 目录不存在: {notes_dir}")
    if not svg_dir.is_dir():
        raise SystemExit(f"svg_output 目录不存在: {svg_dir}")
    audio_dir.mkdir(exist_ok=True)

    stems = [p.stem for p in sorted(svg_dir.glob("*.svg"))]
    print(f"音色: {args.voice} | 语速: {args.rate} | 音量: {args.volume} | 段间停顿: {args.gap_ms}ms")
    print(f"页面数: {len(stems)}")

    total_s = 0.0
    rows = []
    fmt_info = None

    with tempfile.TemporaryDirectory(prefix="narration_seg_") as tmp:
        tmp = pathlib.Path(tmp)
        for stem in stems:
            note = notes_dir / f"{stem}.md"
            if not note.exists():
                raise SystemExit(f"缺少 note: {note}")
            text = note.read_bytes().decode("utf-8-sig")  # 兼容有/无 BOM
            paras = [
                ln.strip()
                for ln in text.splitlines()
                if ln.strip() and not ln.strip().startswith("#")
            ]
            if not paras:
                raise SystemExit(f"note 无可朗读内容: {note}")

            chunks = []
            for i, para in enumerate(paras):
                seg = tmp / f"{stem}_{i:03d}.wav"
                produced = synth_segment(para, seg, args.voice, args.rate, args.volume)
                fr, nch, sw, data = read_pcm(produced)
                if fmt_info is None:
                    fmt_info = (fr, nch, sw)
                elif fmt_info != (fr, nch, sw):
                    raise SystemExit(f"段格式不一致: {fmt_info} vs {(fr, nch, sw)}")
                chunks.append(data)
                if i < len(paras) - 1:
                    frames = int(fr * args.gap_ms / 1000.0)
                    chunks.append(b"\x00" * frames * nch * sw)

            payload = b"".join(chunks)
            out = audio_dir / f"{stem}.wav"
            if out.exists():
                out.unlink()
            with wave.open(str(out), "wb") as w:
                w.setnchannels(fmt_info[1])
                w.setsampwidth(fmt_info[2])
                w.setframerate(fmt_info[0])
                w.writeframes(payload)

            sec = len(payload) / (fmt_info[0] * fmt_info[1] * fmt_info[2])
            total_s += sec
            rows.append((stem, len(paras), sec, len(re.sub(r"\s", "", "".join(paras)))))
            print(f"  [OK] {stem}.wav  {len(paras)} 段  {sec:6.1f}s  {rows[-1][3]} 字")

    print()
    print(f"{'页面':<30}{'段数':>5}{'时长':>10}{'字数':>7}")
    for stem, nseg, sec, nch in rows:
        print(f"{stem:<30}{nseg:>5}{sec:>9.1f}s{nch:>7}")
    print(f"\n合计 {total_s:.1f} 秒（约 {total_s/60:.2f} 分钟）")
    print(f"输出目录: {audio_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
