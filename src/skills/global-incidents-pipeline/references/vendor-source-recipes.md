# 各厂商源的写法与坑

所有 fetcher 都是 `def fetch_xxx() -> list[dict]`，注册进 `SOURCES = [(显示名, fetcher), ...]`。
HTTP 一律走 `http_get` / `http_get_text`（内置重试、UA、40s 超时）。

## 通用：Statuspage.io 类

`make_statuspage_fetcher(vendor, url)` 已封装（GitHub/Atlassian/OpenAI/Anthropic/Zoom/Datadog 都在用）：

- 解析 `history.rss` 的 `<item>`，剥 `&lt;small&gt;` 里的 `Mon DD, HH:MM UTC`（无年份，用 pubDate 补 + 跨年修正）
- 计划性维护靠 `MAINTENANCE_RE` 剔除
- `is_major` = 有可算时长 且 ≥60 分钟 且（命中 outage 类词 或 ≥180 分钟）

新增同构源只需往 `STATUSPAGE_TARGETS` 加一行。

## Apple（消费侧状态端点）

端点：`https://www.apple.com/support/systemstatus/data/system_status_en_US.js`（是 JSON，不是 JS）。

三个必须处理的行为：

1. **同一 `messageId` 挂在多个服务上** → 必须按 key 归并，否则一起事故记成 5 条
2. **`epochEndDate` 缺失 = 未恢复；早于 startDate = 历史残留** → 都不能用来算时长
3. **时间戳形如 `12/08/2026 16:37 PST`** → 标签不可信（夏令时也写 PST），一律按 `America/Los_Angeles` 解释，交给 zoneinfo 处理 DST

已在库里的实现：`_apple_event_key` / `apple_endpoint_pairs` / `apple_group` / `apple_fingerprint` / `apple_summary` / `fetch_apple`。

**复查**：不能整页 hash（会和别的 Apple 事故互相污染），走 `_recheck_apple()`，按 dedupe_key 分组比指纹，指纹字段故意排除 `datePosted`。Apple 会**事后回溯改写**（2026-12-09 实测：恢复后统一改写结束时间、措辞改过去时、修正错误字段），所以内容变了要同步修 meta 的 `end_utc` / `duration_minutes`。

**已知限制**：端点只保留当天事件，跨日未恢复的事故第二天查不到结束时间。

## Azure

两个源，缺一不可：

- `fetch_azure_pir()` — 只匹配标题 `Post Incident Review (PIR) – ...`，A 级
- `fetch_azure_status()` — 历史页里**所有非 PIR 条目**，B 级；正文命中 `multiple regions` / `multiple services`（Scenario 1）时给 `tier_hint="C"`（政策要求发 PIR 却没发 = 欠报告）

**为什么必须两个**：PIR 事后数天才发、多区域事件也可能一直不发。只盯 PIR 时事故当天 Azure 对管道完全隐形（2026-12-13 `YG6T-SK8`，660 分钟、13 项服务，就这么漏了）。

实现细节：

- 条目结构：`<span class="hide-text">12/13/2026</span>` + `incident-history-title` + `incident-history-tracking-id`
- 正文要用 `id="incident-history-collapse-<TID>"` 定位到下一个 `id=` 之间，**不能用按钮的 `data-target`**
- 时长从正文的 `17:30 UTC on 13 December 2026` 这类时刻抽（`_azure_stamps`，取最早/最晚）；抽不到就用「多区域 + 严重性词」兜底
- RSS feed（`rssfeed.azure.status.microsoft/en-us/status/feed/`）事故结束后会清空，不能当唯一来源

**遗留**：同一 tracking ID 后来补发 PIR 时会作为新条目（A 级）出现，需要人工合并——宁可多一条也不静默丢 PIR。

## Google Cloud

`status.cloud.google.com/incidents.json` 质量最高，A 级，`recheck: true`。

## AWS

- `fetch_aws_pes()` — PES 索引页，A 级。该页常年不更新（最新条目仍停在 2025-10-19），**出现新条目本身就是强信号**
- `fetch_aws_status()` — Health 全量 RSS，B 级，覆盖进行中的事件

## Cloudflare

- `fetch_cloudflare_blog()` — post-mortem RSS，A 级，`recheck: true`
- `fetch_cloudflare_status()` — Statuspage RSS，B 级

## Oracle

`ocistatus.oraclecloud.com/api/v1/incidents`，端点不稳定，失败即跳过（不抛错）。

## 加源检查清单

- [ ] `is_major` 有明确判据，不会 0 收录也不会刷屏
- [ ] 幂等 key 稳定（优先用厂商自己的 ID：messageId / tracking ID / incident id）
- [ ] 目录名 ASCII（必要时 `slug_hint`）
- [ ] `raw_url` 能下到**厂商原文**（不是聚合站）
- [ ] 共享页源一律 `recheck: false`
- [ ] `/root/global_incidents/README.md` 的源表 + 已知限制同步更新
- [ ] 隔离工作区跑过全量 `discover`
