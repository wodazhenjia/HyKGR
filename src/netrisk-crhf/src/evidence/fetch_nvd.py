"""从 NVD（美国国家漏洞库）拉取真实 CVE / CVSS 数据并本地缓存。

数据来源与合规
--------------
NVD 官方 REST API 2.0：``https://services.nvd.nist.gov/rest/json/cves/2.0``
无 API Key 时限流为 **每 30 秒 5 次请求**，因此本脚本按 6.5 秒间隔串行请求，
并在超时 / 429 时做指数退避重试。所有结果落盘到 ``data/cache/nvd_cves.json``，
后续实验一律读取缓存，保证**离线可复现**。

只抓取与本作业 Campus-Net 场景相关的产品关键词（Web / SSH / 数据库 / 域控 / VPN / 中间件 等），
每个关键词取 100 条，足以构成参数标定与 BPA 构造的样本量。
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "cache"
CACHE.mkdir(parents=True, exist_ok=True)
OUT = CACHE / "nvd_cves.json"

API = "https://services.nvd.nist.gov/rest/json/cves/2.0"

# 与 Campus-Net 拓扑中真实存在的服务组件对应
KEYWORDS = [
    "nginx",              # DMZ web-01/02
    "openssh",            # 全网 SSH
    "mysql",              # db-01/02
    "apache http server", # DMZ web
    "windows server",     # 办公区 / 域控
    "exchange server",    # mail-01
    "fortinet",           # VPN 网关
    "log4j",              # 应用中间件
    "openssl",            # 传输层
    "tomcat",             # 中间件
    "jenkins",            # 运维区 ci-01
    "postgresql",         # file-01
]

RESULT_PER_PAGE = 100
SLEEP_S = 6.5
MAX_RETRY = 4


def fetch(keyword: str) -> List[Dict[str, Any]]:
    """按关键词查询，返回 NVD 原始 vulnerabilities 列表。"""
    params = {
        "keywordSearch": keyword,
        "resultsPerPage": str(RESULT_PER_PAGE),
        "startIndex": "0",
    }
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "crhf-netrisk-coursework/1.0"})

    for attempt in range(MAX_RETRY):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            return payload.get("vulnerabilities", [])
        except urllib.error.HTTPError as e:
            wait = SLEEP_S * (2**attempt)
            print(f"  [retry {attempt + 1}] HTTP {e.code} for {keyword!r}, sleep {wait:.0f}s", flush=True)
            time.sleep(wait)
        except Exception as e:  # 网络抖动
            wait = SLEEP_S * (2**attempt)
            print(f"  [retry {attempt + 1}] {type(e).__name__} for {keyword!r}, sleep {wait:.0f}s", flush=True)
            time.sleep(wait)
    return []


def simplify(vuln: Dict[str, Any]) -> Dict[str, Any]:
    """把 NVD 的冗余结构压缩为建模所需的字段。

    保留字段说明：
      * ``id``             CVE 编号
      * ``published``      发布年份（用于时间维度）
      * ``cvss_v31``       CVSS v3.1 向量与分值（若存在）
      * ``cvss_v2``        CVSS v2（老漏洞可能只有 v2）
      * ``cwe``            弱点类型
      * ``description``    英文描述（用于关键词→攻击阶段映射）
    """
    cve = vuln.get("cve", {})
    metrics = cve.get("metrics", {})

    out: Dict[str, Any] = {
        "id": cve.get("id"),
        "published": cve.get("published"),
        "description": "",
        "cwe": [],
        "cvss_v31": None,
        "cvss_v2": None,
    }
    for desc in cve.get("descriptions", []):
        if desc.get("lang") == "en":
            out["description"] = desc.get("value", "")
            break

    for w in cve.get("weaknesses", []):
        for d in w.get("description", []):
            if d.get("lang") == "en" and d.get("value", "").startswith("CWE-"):
                out["cwe"].append(d["value"])

    for key, dst in (("cvssMetricV31", "cvss_v31"), ("cvssMetricV2", "cvss_v2")):
        arr = metrics.get(key) or []
        if not arr:
            continue
        m = arr[0]
        data = m.get("cvssData", {})
        out[dst] = {
            "vector": data.get("vectorString"),
            "base": data.get("baseScore"),
            "exploitability": data.get("exploitabilityScore"),
            "impact": data.get("impactScore"),
            "severity": (m.get("baseSeverity") or data.get("baseSeverity") or "").upper(),
            "attackVector": data.get("attackVector") or data.get("accessVector"),
            "attackComplexity": data.get("attackComplexity") or data.get("accessComplexity"),
            "privilegesRequired": data.get("privilegesRequired") or data.get("authentication"),
            "userInteraction": data.get("userInteraction"),
            "confidentialityImpact": data.get("confidentialityImpact"),
            "integrityImpact": data.get("integrityImpact"),
            "availabilityImpact": data.get("availabilityImpact"),
        }
    return out


def main() -> int:
    if OUT.exists():
        try:
            existing = json.loads(OUT.read_text(encoding="utf-8"))
            if existing.get("cves") and len(existing["cves"]) > 300:
                print(f"缓存已存在：{len(existing['cves'])} 条 CVE，跳过抓取。")
                return 0
        except json.JSONDecodeError:
            print("缓存损坏，重新抓取。")

    all_rows: Dict[str, Dict[str, Any]] = {}
    meta: Dict[str, Any] = {}

    for i, kw in enumerate(KEYWORDS):
        print(f"[{i + 1}/{len(KEYWORDS)}] 查询 {kw!r} ...", flush=True)
        vulns = fetch(kw)
        meta[kw] = len(vulns)
        for v in vulns:
            row = simplify(v)
            if row["id"]:
                row["keyword"] = kw
                all_rows.setdefault(row["id"], row)
        print(f"    累计 {len(all_rows)} 条唯一 CVE", flush=True)
        if i < len(KEYWORDS) - 1:
            time.sleep(SLEEP_S)

    payload = {
        "source": API,
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "keywords": KEYWORDS,
        "per_keyword_counts": meta,
        "count": len(all_rows),
        "cves": list(all_rows.values()),
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已写入 {OUT}（{len(all_rows)} 条）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
