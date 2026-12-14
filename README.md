# Global Internet Incidents

一个关于**互联网可靠性与重大事故**的仓库，由两部分组成：

| 部分 | 内容 | 入口 |
|---|---|---|
| **① 事故档案库**（自动采集，持续更新） | 每起重大事故一个目录：厂商**原始报告归档** + 中文技术解读 + 元数据 + 校验值 | [`INDEX.md`](INDEX.md) |
| **② 采集管道与手册** | 每天自动扫描 15 个厂商源的脚本、agent 提示词、维护手册 —— clone 下来可以自己跑 | [`src/README.md`](src/README.md) |

下面还有 ③ 一份人工维护的历史事故目录（2008–2024 的经典案例），保留原样。

---

## ① 事故档案库

每天 10:00（Asia/Shanghai）自动扫描，**只在发现新的重大事故或厂商报告内容变更时才提交 PR**。

索引在 [`INDEX.md`](INDEX.md)（日期 / 分级 / 厂商 / 时长 / 报告类型）。每条目录结构：

```
incidents/<YYYY-MM-DD>-<vendor>-<slug>/
├── README.md     中文技术解读：结论 / 时间线(UTC) / 根因(厂商口径) / 技术要点 / 启示
├── facts.md      机读提取的核心事实表（未经人工核对）
├── sources.md    一手来源与归档文件的 SHA256
├── meta.json     结构化元数据（分级 / 时长 / 受影响产品 / revision）
├── CHANGELOG.md  厂商事后修订报告时的字段级差异（仅复查发现变更时生成）
└── raw/          厂商原始报告原样归档（HTML / JSON / PDF，历史版本不覆盖）
```

**分级**

| 分级 | 含义 |
|---|---|
| **A** | 厂商发布了正式技术报告（PIR / PES / Post-Mortem / Incident Report），含 RCA |
| **B** | 仅厂商状态页事故记录，无 RCA，且影响达到门槛 |
| **C** | 厂商确认故障但**没有发布任何技术报告**（含「按政策应发却没发」的情形） |

C 级条目的存在意义：**把「谁不给报告」变成可统计的事实**，避免事故从公共记录里消失。

**监控的源**：Google Cloud、AWS（PES + Health）、Azure（PIR + 状态历史）、Cloudflare（Post-mortem + Status）、Oracle Cloud、Apple 系统状态页，以及 GitHub / Atlassian / OpenAI / Anthropic / Zoom / Datadog 的 Statuspage 历史。

**免责**：`raw/` 中厂商报告版权属原厂商，此处仅作技术归档与引用（附原文链接与校验值）。`facts.md` 机读生成、可能有误；`README.md` 含主观分析（凡分析必以 `> 解读：` 标注）。**引用时以厂商官方原文为准。** 时长一律以分钟计。

---

## ② 自己跑

```bash
git clone <this-repo> gi && cd gi
export GITHUB_TOKEN=<token>          # 自己 fork 的话改成你的仓库
export GI_WORKSPACE=$PWD/workspace
export GI_REPO=<you>/<your-repo>

python3 src/pipeline.py discover     # 扫描 15 个源，重大事故落到 staging/
python3 src/pipeline.py publish      # 建分支 + 提交 + 推送 + 开 PR
python3 src/pipeline.py recheck      # 复查已归档报告是否被厂商更新
```

零三方依赖（Python 3.9+ 标准库）。环境变量、目录结构、安全说明见 [`src/README.md`](src/README.md)；加厂商源与补录单起事故的完整流程见 [`src/skills/global-incidents-pipeline/SKILL.md`](src/skills/global-incidents-pipeline/SKILL.md)。

---

## ③ 历史事故目录（人工维护）

A selected, non-exhaustive catalog of major incidents affecting Internet
connectivity and widely used online services around the world. It includes
physical infrastructure failures, routing incidents, service outages, and
large-scale disruptions to Internet-dependent systems.

Dates below are UTC. Incidents are listed chronologically; impact descriptions
are concise summaries of the cited reports.

| Date | Incident | Affected scope | Type | Impact | Source |
|---|---|---|---|---|---|
| 2008-01-30 | Mediterranean submarine cable cuts | Middle East and South Asia | Physical infrastructure failure | Damage to multiple cables near Egypt and later in the Persian Gulf reduced international connectivity and disrupted Internet and phone traffic across the region. | [RIPE NCC analysis](https://www.ripe.net/analyse/archived-projects/mediterranean-fibre-cable-cut/) |
| 2008-02-24 | Pakistan Telecom YouTube route hijack | YouTube users worldwide | BGP route hijack | An unauthorized route announcement was propagated globally, redirecting some YouTube traffic to Pakistan and making the service unreachable for affected users. | [RIPE NCC case study](https://www.ripe.net/about-us/news/youtube-hijacking-a-ripe-ncc-ris-case-study/) |
| 2011-01-27 | Egyptian Internet disconnection | Egypt | Government-ordered network disruption | Many Egyptian networks disappeared from the global Internet during the country-wide disruption, although some networks and services remained reachable. | [RIPE Labs analysis](https://labs.ripe.net/author/csquarce/three-case-studies-on-the-egyptian-disconnection/) |
| 2016-10-21 | Dyn managed DNS DDoS attack | DNS-dependent websites and services worldwide | DDoS attack | Two attack waves against Dyn’s managed DNS infrastructure caused availability problems for customers and their users. | [Dyn incident analysis (archived)](https://postmortem.io/incidents/dyn--2016-10-21--managed-dns-ddos-mirai-attack/) |
| 2017-02-28 | Amazon S3 outage in US-EAST-1 | AWS customers and dependent websites and services | Cloud service outage | An incorrectly entered operational command removed more servers than intended, disrupting S3 and other AWS services in the Northern Virginia region. | [AWS summary](https://aws.amazon.com/message/41926/) |
| 2019-06-24 | Verizon BGP route leak | Cloudflare and other networks, from parts of the Internet | Routing incident | Incorrectly propagated routes made many websites and services unreachable from parts of the Internet for about two hours. | [Cloudflare analysis](https://blog.cloudflare.com/how-verizon-and-a-bgp-optimizer-knocked-large-parts-of-the-internet-offline-today/) |
| 2021-06-08 | Fastly CDN outage | Websites and services worldwide using Fastly | CDN software bug | A latent software bug triggered by a valid customer configuration change caused errors across 85% of Fastly’s network. | [Fastly incident summary](https://www.fastly.com/blog/summary-of-june-8-outage) |
| 2021-10-04 | Meta global outage | Facebook, Instagram, WhatsApp, and related services worldwide | Backbone configuration failure | A faulty configuration change disconnected Meta’s data centers and caused its services to become unreachable. | [Meta engineering postmortem](https://engineering.fb.com/2021/10/05/networking-traffic/outage-details/) |
| 2021-12-07 | AWS US-EAST-1 service event | AWS services and customers in Northern Virginia, with downstream effects | Cloud network congestion | A surge in internal connection activity overwhelmed network devices and caused elevated errors and latency across affected services. | [AWS event summary](https://aws.amazon.com/message/12721/) |
| 2022-07-08 | Rogers network outage | Rogers wireless and wireline customers across Canada | IP core routing failure | A configuration change led to a flood of routing information that overwhelmed core routers, interrupting Internet, phone, and other services. | [CRTC assessment](https://crtc.gc.ca/eng/publications/reports/xona2024.htm?t) |
| 2024-07-19 | CrowdStrike Channel File 291 incident | Windows systems and dependent organizations worldwide | Faulty software update | A faulty security-content update crashed Windows systems, disrupting services including air travel and healthcare. | [U.S. GAO summary](https://www.gao.gov/products/gao-24-107733) |

## Contributing

Add incidents that had significant, documented effects on Internet
connectivity or widely used online services. Keep entries chronological, use
UTC dates, describe the affected scope and impact factually, and link to a
primary source or a reliable technical analysis.

New auto-collected incidents are proposed as PRs by the pipeline; each entry
must state 「厂商未披露根因」 explicitly when the vendor published no technical
report, and must never fill the gap with speculation.
