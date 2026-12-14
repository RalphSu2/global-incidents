# Azure 官方状态页更新的存档引文（非原始抓取）

**为什么需要这个文件**：这次事故结束后，Azure 把实时更新从状态页撤下，RSS feed 也随之清空
（`rssfeed.azure.status.microsoft/en-us/status/feed/` 的 `lastBuildDate` 为
`Mon, 14 Dec 2026 04:33:00 Z`，items 为空）。Azure 状态历史页只保留了「What happened /
Current Status」两段（见 `raw/official-report.html`），事故期间的逐条更新（含根因表述）
已经不在一手页面上。

**本文件的性质**：事故期间官方更新的**逐字引文**，取自第三方状态存档。引文本身是 Microsoft
原文，但归档动作发生在第三方侧，因此只作旁证，**不作为一手来源**。一手来源依旧是
`https://azure.status.microsoft/en-us/status/history/`（Tracking ID: YG6T-SK8）。

存档来源（按抓取顺序）：
- OutageDeck — 自述「Every update on the official status source, oldest to newest, exactly as it appeared there」
  https://outagedeck.com/incidents/azure-azure-storage-experiencing-issues-across-multiple-regions-2026-12-13
- NiceCloud — 节选官方更新
  https://nicecloud.com/en/status/incidents/azure-feed-azure-storage-experiencing-issues-across-multiple-regions/

---

## 引文 1 · 首次通告（Investigating）

> We're aware of reports of customers experiencing issues accessing the Azure Storage that we're actively investigating. More information will be provided as it is known.

中文：我们已注意到客户反馈无法访问 Azure Storage，正在积极调查，有新信息会及时提供。

## 引文 2 · 根因与恢复（What happened / What we currently understand / Mitigation / Next steps）

> **What happened** Starting at approximately 17:30 UTC on 13 December 2026, we identified an issue affecting a subset of Azure Storage infrastructure across multiple regions, resulting in storage resources becoming unavailable and causing failures for customers accessing affected resources. Other Azure services that depend on the impacted storage infrastructure may also experience disruption.
>
> **What we currently understand** Our investigation has identified failures involving a software component responsible for managing the underlying servers that support Azure Storage. This component, known as the **Host Agent**, is unexpectedly terminating or failing to start, causing affected servers to enter an unhealthy state and become unavailable to serve storage requests. Our initial analysis has found **no evidence of a cybersecurity event**, though we have identified **indications of memory corruption** within the agent. Based on the timing of the issue and a drop in new failures after we paused deployments, the failures appear linked to a **recent software or configuration change**. We have not yet confirmed the specific change or underlying root cause, and our investigation is ongoing.
>
> **Mitigation and recovery** Since our previous update, we have confirmed that the rate of new server failures has **stabilized following the pause of deployment activity** across our standard deployment systems. We have also made progress validating our recovery procedure. This involves **clearing the affected Host Agent's internal state, restarting the agent, and resetting the health status of the underlying server**. The procedure has successfully restored several affected servers, which have remained healthy following recovery. We are now working to automate and apply this procedure across the affected infrastructure in parallel. This is an important step toward restoring service at scale, although **recovery of individual servers does not necessarily mean the storage resources they support are immediately available**. We are beginning to observe infrastructure recovery, but some storage resources remain unavailable and customers may continue to experience failures.
>
> **Next steps** Our immediate priority is scaling the validated recovery procedure while continuing to investigate the underlying cause of the Host Agent failures. Although we have made progress, we do not yet have a reliable estimate for full service restoration.

## 引文 3 · 最后一次恢复进展更新

> **Current Status** Over 99.99% of impacted VMs reported as recovered.
> Azure Database for PostgreSQL and MySQL have recovered, while Cosmos DB has recovered from the underlying storage impact. SQL DB is also nearing recovery from storage-related errors, although some database availability issues remain under investigation.

中文要点：受影响 VM 超过 99.99% 已恢复；PostgreSQL / MySQL 已恢复；Cosmos DB 已从底层存储影响中恢复；SQL DB 正在接近恢复，但仍有数据库可用性问题在调查中。

---

## 备注

- 上述引文中的时间口径均为 UTC；`17:30 UTC on 13 December 2026` 与官方历史页的
  「Between approximately 17:30 UTC on 13 December 2026 and 04:30 UTC on 14 December 2026」一致。
- 第三方对受影响区域数量的统计互相矛盾（35 / 37 / 58 不等），本条目**不引用**具体数字，
  只记录官方表述「multiple regions」。
