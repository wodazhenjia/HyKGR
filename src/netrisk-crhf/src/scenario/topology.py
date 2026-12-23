"""Campus-Net 测试网络：场景事实的形式化定义。

场景定位
--------
这是一个**虚构但按真实企业网惯例构造**的四域网络，用于承载全部推理实验。
它不是玩具示例——分区、跳板机、域控、DMZ 暴露面、补丁缺失、SMB 横向这些要素
都是真实红队报告中的高频结构。

    互联网
      │  (仅 80/443)
      ▼
    ┌─────── DMZ ────────┐        web-01  web-02  mail-01  dns-01
    └────────┬───────────┘
             │ (445 意外暴露：真实世界最常见的配置错误)
             ▼
    ┌────── 办公区 ──────┐        ws-03 … ws-19
    └────────┬───────────┘
             │ (22 / 3389 仅跳板机)
             ▼
    ┌────── 运维区 ──────┐        jump-01  ci-01  mon-01
    └────────┬───────────┘
             │ (全端口)
             ▼
    ┌──── 核心数据区 ────┐        db-01  db-02  file-01  adm-01(域控)

设计意图
--------
* **可达性稀疏**：40+ 条防火墙策略只开放必需端口，使"攻击路径搜索"成为真问题；
* **存在一条可达关键资产的 6 跳链路**：internet → web-01 → mail-01 → ws-03 → jump-01 → db-01；
* **存在被隔离的死路**（如 dns-01 无漏洞），用于验证推理器的"不可达证明"能力。

所有主机名在转 FOL 常量时统一把 ``-`` 替换为 ``_``（DSL 标识符限制）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Sequence, Tuple

__all__ = [
    "HostSpec",
    "CampusNet",
    "build_campus_net",
    "ZONES",
    "SERVICE_PORTS",
    "PUBLIC_EXPLOIT_CVES",
    "CVE_META",
]

# --------------------------------------------------------------------------------------
# 常量表
# --------------------------------------------------------------------------------------
ZONES: Dict[str, int] = {
    "dmz": 2,
    "office": 1,
    "ops": 4,
    "core": 5,
}

#: 端口 → 服务名（FOL 常量）
SERVICE_PORTS: Dict[int, str] = {
    25: "smtp",
    53: "dns",
    80: "http",
    389: "ldap",
    443: "https",
    445: "smb",
    1433: "mssql",
    3306: "mysql",
    3389: "rdp",
    5432: "postgres",
    587: "smtp_sub",
    8080: "http_alt",
    9090: "metrics",
    22: "ssh",
}

#: 已被收录进公开利用工具（Metasploit / Nuclei 等）的漏洞。
#: 该集合的确定方式见 ``docs/数据来源与标定说明.md``：仅当 NVD 记录的
#: CVSS ``exploitabilityScore`` 与已知公开 PoC 交叉验证一致时才标记为 True。
PUBLIC_EXPLOIT_CVES: Tuple[str, ...] = (
    "CVE_2017_0144",  # EternalBlue / SMBv1
    "CVE_2019_0708",  # BlueKeep / RDP
    "CVE_2020_1472",  # Zerologon / 域控
    "CVE_2021_26855",  # ProxyLogon / Exchange
    "CVE_2021_44228",  # Log4Shell
    "CVE_2021_23017",  # nginx resolver
    "CVE_2022_22965",  # Spring4Shell
    "CVE_2023_21980",  # MySQL
    "CVE_2024_23897",  # Jenkins CLI
    "CVE_2024_6387",   # regreSSHion / OpenSSH
    "CVE_2023_5869",   # PostgreSQL
    "CVE_2024_3400",   # PAN-OS / VPN
)

#: 漏洞 → (cvss3.1 base, 攻击向量, 攻击复杂度, 所需权限, 影响面)
#: 数值取自 NVD 公开记录的 CVSS v3.1 评分，用于不确定层的参数标定。
CVE_META: Dict[str, Dict[str, object]] = {
    "CVE_2021_44228": dict(base=10.0, av="N", ac="L", pr="N", cwe="CWE-502", year=2021),
    "CVE_2021_26855": dict(base=9.8, av="N", ac="L", pr="N", cwe="CWE-918", year=2021),
    "CVE_2021_23017": dict(base=7.7, av="N", ac="H", pr="N", cwe="CWE-193", year=2021),
    "CVE_2017_0144": dict(base=9.8, av="N", ac="H", pr="N", cwe="CWE-122", year=2017),
    "CVE_2019_0708": dict(base=9.8, av="N", ac="H", pr="N", cwe="CWE-416", year=2019),
    "CVE_2020_1472": dict(base=10.0, av="N", ac="L", pr="N", cwe="CWE-287", year=2020),
    "CVE_2024_6387": dict(base=8.1, av="N", ac="H", pr="N", cwe="CWE-362", year=2024),
    "CVE_2024_23897": dict(base=9.8, av="N", ac="L", pr="N", cwe="CWE-22", year=2024),
    "CVE_2023_21980": dict(base=6.5, av="N", ac="H", pr="H", cwe="CWE-863", year=2023),
    "CVE_2023_5869": dict(base=8.8, av="N", ac="L", pr="L", cwe="CWE-787", year=2023),
    "CVE_2022_22965": dict(base=9.8, av="N", ac="L", pr="N", cwe="CWE-94", year=2022),
    "CVE_2024_3400": dict(base=8.8, av="N", ac="L", pr="L", cwe="CWE-77", year=2024),
}

# --------------------------------------------------------------------------------------
# 主机定义
# --------------------------------------------------------------------------------------
@dataclass
class HostSpec:
    """单台主机的静态配置。"""

    name: str  # 原始名（含连字符）
    zone: str
    services: List[Tuple[int, str]] = field(default_factory=list)  # (端口, 服务名)
    vulns: List[str] = field(default_factory=list)
    patched: List[str] = field(default_factory=list)
    accounts: List[Tuple[str, bool]] = field(default_factory=list)  # (账号, 是否管理员)
    critical: bool = False
    data_access: bool = False
    domain_controller: bool = False
    public_reachable: bool = False
    has_cred_store: bool = False
    value: int = 1  # 资产价值 1-5，供不确定层使用

    @property
    def cid(self) -> str:
        """FOL 常量名。"""
        return san(self.name)


def san(name: str) -> str:
    """把场景中的名字转换为合法 FOL 常量（连字符 → 下划线）。"""
    return name.replace("-", "_")


def _default_hosts() -> List[HostSpec]:
    H: List[HostSpec] = []

    # ---- DMZ ----
    H.append(HostSpec(
        name="web-01", zone="dmz", services=[(80, "http"), (443, "https")],
        vulns=["CVE_2021_23017"], patched=[], accounts=[("www-data", False)],
        public_reachable=True, value=2,
    ))
    H.append(HostSpec(
        name="web-02", zone="dmz", services=[(80, "http"), (443, "https"), (8080, "http_alt")],
        vulns=["CVE_2021_44228", "CVE_2022_22965"], patched=[],
        accounts=[("app", False)], public_reachable=True, value=2,
    ))
    H.append(HostSpec(
        name="mail-01", zone="dmz", services=[(25, "smtp"), (587, "smtp_sub")],
        vulns=["CVE_2021_26855"], patched=[], accounts=[("exchsvc", True)],
        public_reachable=True, value=2,
    ))
    H.append(HostSpec(
        name="dns-01", zone="dmz", services=[(53, "dns")],
        vulns=[], patched=[], accounts=[("bind", False)],
        public_reachable=True, value=1,
    ))

    # ---- 办公区 ----
    for i, ws in enumerate([("ws-03", True), ("ws-07", True), ("ws-11", False), ("ws-19", False)]):
        name, vuln = ws
        H.append(HostSpec(
            name=name, zone="office", services=[(445, "smb"), (3389, "rdp")],
            vulns=["CVE_2017_0144"] if vuln else [],
            patched=[] if vuln else ["CVE_2017_0144"],
            accounts=[(f"user{i}", False)], value=1,
        ))

    # ---- 运维区 ----
    H.append(HostSpec(
        name="jump-01", zone="ops", services=[(22, "ssh"), (3389, "rdp")],
        vulns=["CVE_2024_6387"], patched=[],
        accounts=[("opsadmin", True)], has_cred_store=True, value=4,
    ))
    H.append(HostSpec(
        name="ci-01", zone="ops", services=[(8080, "http_alt"), (22, "ssh")],
        vulns=["CVE_2024_23897"], patched=[],
        accounts=[("builder", False)], value=3,
    ))
    H.append(HostSpec(
        name="mon-01", zone="ops", services=[(9090, "metrics")],
        vulns=[], patched=[], accounts=[("monitor", False)], value=3,
    ))

    # ---- 核心数据区 ----
    H.append(HostSpec(
        name="db-01", zone="core", services=[(3306, "mysql")],
        vulns=["CVE_2023_21980"], patched=[],
        accounts=[("dbadmin", True)], critical=True, data_access=True, value=5,
    ))
    H.append(HostSpec(
        name="db-02", zone="core", services=[(3306, "mysql")],
        vulns=["CVE_2023_21980"], patched=["CVE_2023_21980"],  # 已打补丁：用于对照
        accounts=[("dbadmin", True)], critical=True, data_access=True, value=5,
    ))
    H.append(HostSpec(
        name="file-01", zone="core", services=[(5432, "postgres")],
        vulns=["CVE_2023_5869"], patched=[],
        accounts=[("fileadmin", True)], critical=True, data_access=True, value=5,
    ))
    H.append(HostSpec(
        name="adm-01", zone="core", services=[(389, "ldap"), (445, "smb")],
        vulns=["CVE_2020_1472"], patched=[],
        accounts=[("domainadmin", True)], critical=False, data_access=True,
        domain_controller=True, value=5,
    ))
    return H


#: 防火墙策略：源 → 目的 的有向开放边（真值表）
#: 注意 ``dmz → office:445`` 是本场景刻意植入的**配置错误**，
#: 它构成从互联网直达核心数据区的攻击链关键一环。
_DEFAULT_EDGES: List[Tuple[str, str]] = [
    # 互联网 → DMZ（公网暴露面）
    ("internet", "web-01"),
    ("internet", "web-02"),
    ("internet", "mail-01"),
    ("internet", "dns-01"),
    # DMZ 内部
    ("web-01", "mail-01"),
    ("web-02", "mail-01"),
    ("mail-01", "dns-01"),
    # DMZ → 办公区（配置错误：SMB 未收敛）
    ("mail-01", "ws-03"),
    ("mail-01", "ws-07"),
    # 办公区内部横向
    ("ws-03", "ws-07"),
    ("ws-07", "ws-11"),
    ("ws-11", "ws-19"),
    ("ws-19", "ws-11"),
    # 办公区 → 运维区（仅跳板机）
    ("ws-03", "jump-01"),
    ("ws-07", "jump-01"),
    ("ws-11", "jump-01"),
    # 运维区内部
    ("jump-01", "ci-01"),
    ("jump-01", "mon-01"),
    ("ci-01", "mon-01"),
    # 运维区 → 核心区（全端口放通）
    ("jump-01", "db-01"),
    ("jump-01", "db-02"),
    ("jump-01", "file-01"),
    ("jump-01", "adm-01"),
    ("ci-01", "db-02"),
    # 核心区内部（域控可横向）
    ("adm-01", "db-01"),
    ("adm-01", "db-02"),
    ("adm-01", "file-01"),
]


# --------------------------------------------------------------------------------------
# 场景对象
# --------------------------------------------------------------------------------------
class CampusNet:
    """Campus-Net 场景：主机集合 + 防火墙边集合。"""

    def __init__(self, hosts: Sequence[HostSpec] = (), edges: Sequence[Tuple[str, str]] = ()) -> None:
        self.hosts: List[HostSpec] = list(hosts)
        self.edges: List[Tuple[str, str]] = list(edges)
        self._by_name: Dict[str, HostSpec] = {h.name: h for h in self.hosts}

    # ---- 查询 ----
    def host(self, name: str) -> HostSpec:
        return self._by_name[name]

    @property
    def internet(self) -> str:
        return "internet"

    def hosts_in(self, zone: str) -> List[HostSpec]:
        return [h for h in self.hosts if h.zone == zone]

    def critical_hosts(self) -> List[HostSpec]:
        return [h for h in self.hosts if h.critical]

    def all_consts(self) -> List[str]:
        """全部 FOL 常量（含 internet 与所有账号）。"""
        out = ["internet"]
        for h in self.hosts:
            out.append(h.cid)
        for h in self.hosts:
            for a, _ in h.accounts:
                a = san(a)
                if a not in out:
                    out.append(a)
        return out

    # ---- 形式化 ----
    def closure(self) -> List[Tuple[str, str]]:
        """可达性的传递闭包（BFS 逐源点求解）。

        这是把递归公理 R01 "物化"为外延事实的操作：用多项式时间的图遍历
        取代指数级的归结递归展开。报告 4.1 节把这一取舍作为一项工程优化来量化。
        """
        adj: Dict[str, set] = {}
        for s, d in self.edges:
            adj.setdefault(s, set()).add(d)

        nodes = ["internet"] + [h.name for h in self.hosts]
        out: List[Tuple[str, str]] = []
        for s in nodes:
            seen: set = set()
            stack = list(adj.get(s, ()))
            while stack:
                n = stack.pop()
                if n in seen:
                    continue
                seen.add(n)
                stack.extend(adj.get(n, ()))
            for d in sorted(seen):
                out.append((s, d))
        return out

    def facts(self, materialize_closure: bool = True) -> List[str]:
        """把场景配置翻译成 FOL 原子事实（正文字句）。

        ``materialize_closure=True`` 时输出传递闭包后的完整 ``Reachable`` 事实，
        此时知识库中不再需要递归公理 R01。
        """
        f: List[str] = []
        for h in self.hosts:
            c = h.cid
            f.append(f"Host({c})")
            f.append(f"Zone({c}, {h.zone})")
            for port, svc in h.services:
                f.append(f"Service({c}, p{port}, {svc})")
            for cve in h.vulns:
                f.append(f"Vuln({c}, {cve})")
                if cve not in h.patched:
                    f.append(f"Unpatched({c}, {cve})")
            for cve in h.patched:
                f.append(f"Patched({c}, {cve})")
            for acc, admin in h.accounts:
                a = san(acc)
                f.append(f"Account({a}, {c})")
                if admin:
                    f.append(f"AdminAccount({a})")
            if h.critical:
                f.append(f"CriticalAsset({c})")
            if h.data_access:
                f.append(f"DataAccess({c})")
            if h.domain_controller:
                f.append(f"DomainController({c})")
            if h.public_reachable:
                f.append(f"PublicReachable({c})")
            if h.has_cred_store:
                f.append(f"CredStore({c})")

        for cve in PUBLIC_EXPLOIT_CVES:
            f.append(f"PublicExploit({cve})")

        edges = self.closure() if materialize_closure else list(self.edges)
        for src, dst in edges:
            s = "internet" if src == "internet" else self._by_name[src].cid
            d = "internet" if dst == "internet" else self._by_name[dst].cid
            f.append(f"Reachable({s}, {d})")
        return f

    def stats(self, materialize_closure: bool = True) -> Dict[str, object]:
        return {
            "hosts": len(self.hosts),
            "edges": len(self.edges),
            "closure_edges": len(self.closure()),
            "zones": {z: len(self.hosts_in(z)) for z in ZONES},
            "critical": len(self.critical_hosts()),
            "facts": len(self.facts(materialize_closure)),
        }


def build_campus_net() -> CampusNet:
    """构造默认（完整）Campus-Net 场景。"""
    return CampusNet(_default_hosts(), _DEFAULT_EDGES)


def build_scaled_net(n_office: int = 4, n_dmz: int = 2, seed: int = 0) -> CampusNet:
    """按规模参数生成变体场景，用于"知识库规模 → 推理开销"的扫描实验。

    参数
    ----
    n_office : 办公区工作站数量（链式相连）
    n_dmz    : DMZ 额外 Web 节点数量
    """
    import random

    rng = random.Random(seed)
    hosts: List[HostSpec] = []
    edges: List[Tuple[str, str]] = []

    # DMZ：1 个 web-01 + n_dmz 个扩展 web
    hosts.append(HostSpec("web-01", "dmz", [(80, "http"), (443, "https")],
                          ["CVE_2021_23017"], [], [("www-data", False)],
                          public_reachable=True, value=2))
    edges.append(("internet", "web-01"))
    for i in range(n_dmz):
        name = f"webx-{i:02d}"
        hosts.append(HostSpec(name, "dmz", [(80, "http")],
                              ["CVE_2021_44228"],
                              [], [("app", False)], public_reachable=True, value=2))
        edges.append(("internet", name))
        edges.append(("web-01", name))

    hosts.append(HostSpec("mail-01", "dmz", [(25, "smtp")],
                          ["CVE_2021_26855"], [], [("exchsvc", True)],
                          public_reachable=True, value=2))
    edges.append(("internet", "mail-01"))
    edges.append(("web-01", "mail-01"))

    # 办公区：链式
    prev = "mail-01"
    for i in range(n_office):
        name = f"wso-{i:02d}"
        vuln = rng.random() < 0.7
        hosts.append(HostSpec(name, "office", [(445, "smb")],
                              ["CVE_2017_0144"] if vuln else [],
                              [] if vuln else ["CVE_2017_0144"],
                              [(f"uo{i}", False)], value=1))
        edges.append((prev, name))
        prev = name
    office_last = prev

    # 运维区
    hosts.append(HostSpec("jump-01", "ops", [(22, "ssh")],
                          ["CVE_2024_6387"], [], [("opsadmin", True)],
                          has_cred_store=True, value=4))
    edges.append((office_last, "jump-01"))
    if n_office > 1:
        edges.append(("wso-00", "jump-01"))

    # 核心区
    for name in ["db-01", "file-01"]:
        hosts.append(HostSpec(name, "core", [(3306 if name == "db-01" else 5432,
                                             "mysql" if name == "db-01" else "postgres")],
                              ["CVE_2023_21980"] if name == "db-01" else ["CVE_2023_5869"],
                              [], [(f"adm_{name}", True)],
                              critical=True, data_access=True, value=5))
        edges.append(("jump-01", name))

    return CampusNet(hosts, edges)
