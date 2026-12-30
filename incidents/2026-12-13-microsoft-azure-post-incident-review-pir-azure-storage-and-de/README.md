# Microsoft Azure — Post Incident Review (PIR) – Azure Storage 及依赖服务：多区域故障与不可用（Tracking ID YG6T-SK8）

> **分级：A 级** · **厂商已发布正式 Post Incident Review**。
>
> **归档合并说明**：同一起事故（Tracking ID **YG6T-SK8**）在 2026-12-15 曾以 **C 级**状态页记录归档（`incidents/2026-12-13-microsoft-azure-storage-multi-region-failure/`，660 分钟、根因未披露）。2026-12-31 本 PIR 条目与之合并为**一条 A 级记录**，C 级目录删除、原文移入 `archive/c-level-record.md`；本条目中的根因、时间线、影响面均以 PIR 原文为准，**旧条目的 660 分钟时长与「未披露根因」结论已被本 PIR 修正**。

## 一句话结论

2026-12-13 17:20 UTC 至 12-14 11:55 UTC（**1115 分钟**），Azure Storage 在 **57 个公有云区域**的部分存储集群出现故障：每个区域受影响存储节点不超过 10%，但服务器被 Host Agent 判为不健康后停止服务，客户看到存储操作失败、延迟升高或间歇不可用，并沿依赖链波及 VM、SQL Database、Key Vault、Cosmos DB、AKS、Backup、Databricks、Event Hubs 等二十余项服务。**根因（厂商口径）**：每台服务器上负责健康管理的 **Host Agent** 存在自该服务最初创建起就潜伏的软件缺陷，被微软内部一次**授权的安全扫描**触发后崩溃；平台按保护客户数据的安全设计把无法验证健康的服务器下线，直到 Host Agent 被重置才恢复。厂商明确：**客户数据持久性未受威胁**，未发现恶意活动或未授权访问的证据。整改项中两项永久修复分别预计于 **2027 年 1 月**与 **2027 年 4 月**完成。

## 时间线（UTC）

以下为 PIR「How did we respond?」列出的官方节点；标注「约」的一条取自「What went wrong and why?」段落。

| UTC | 事件 |
|---|---|
| **12-13 17:20** | 客户影响开始：多区域存储节点故障、数据不可用（"Customer impact began"） |
| 12-13 17:25 | 自动化监控发出第一条存储告警 |
| 12-13 17:31 | 监控呼叫值班存储工程师，2 分钟内响应并开始调查 |
| 12-13 17:53 | 更多存储工程团队加入（多个 storage scale unit 同时告警） |
| 12-13 ~18:25 | **触发故障的内部安全扫描结束**（官方注明：此后时段的影响是恢复已受损服务器所需时间，而非扫描继续作用） |
| 12-13 18:43 | 开始暂停部署活动，先从所有区域的存储部署开始 |
| 12-13 19:15 | 定位到疑似失效机制：服务器 Host Agent |
| 12-13 19:20 | 标准部署系统全面暂停部署（另据根因段，事故期间全球范围部署活动一并预防性暂停） |
| 12-13 20:11 | 在多台受影响服务器上验证恢复流程：清除 agent 内部状态、重启 agent、重置服务器健康标记（无需整机重启），恢复后机器在后续监控中持续健康 |
| 12-13 22:13 | 开始**人工**对受影响存储集群施加已验证的恢复流程（恢复工具与权限问题拖累了自动化） |
| 12-13 23:46 | 约 1/3 受影响存储节点已恢复（多数靠自动修复系统）；开始**自动化规模化**并行恢复，大部分剩余 scale unit 在这一轮被缓解 |
| 12-14 02:28 | 约 **97.8%** 受影响存储节点已通过自动化恢复；继续解决恢复流程中的一处限制 |
| **12-14 04:30** | 超过 **99.9%** 曾不可用的存储数据恢复可访问，约 99% 受影响存储节点恢复，VM 可用性回到接近正常 |
| 12-14 04:49 | 开始在受影响存储基础设施上部署额外缓解（防止此类故障再发） |
| 12-14 05:47 | 上述部署大体完成，新增故障已回到正常水平 |
| **12-14 11:55** | 100% 受影响存储可用，**全部客户影响已缓解**（"all customer impact was mitigated"） |

> 主影响窗口按 17:20 → 11:55 计为 **1115 分钟**。另需注意：PIR 的服务分项列表里，Azure Monitor / Log Analytics（及 Application Insights）的**数据处理延迟**区间写的是 12-13 18:16 → **12-14 19:44 UTC**，晚于 11:55 的总缓解时间；官方称已重放受影响数据、确认该范围内无数据丢失。若按该项计，最长影响跨度为 **1584 分钟**。

## 影响面（PIR 原文口径）

- **规模**：57 个公有 Azure 区域出现某种影响；**任一区域内受影响存储节点不超过 10%**。PIR 强调影响高度个体化（"Impact was highly individualized"）。
- **数据安全**："Customer data durability was not at risk"（客户数据持久性未受威胁）；恢复后重试的请求成功。
- **未受影响**：**Premium Disk V2 与 Ultra Disks 未受影响**。
- **存储层**：Azure Storage（12-13 17:20 → 12-14 11:55）。
- **受影响的依赖服务（PIR 列表）**：Azure AI Search、App Service、Application Insights / Log Analytics、Backup、Container Registry、Cosmos DB、Data Explorer、Database for PostgreSQL Flexible Server、Databricks、Event Hubs / Service Bus、Health Data Services (FHIR)、IoT Hub、Key Vault、Kubernetes Service、Logic Apps、Monitor / Log Analytics、SQL Database / SQL Managed Instance、Synapse Analytics、Virtual Machines / VMSS。
- **个别值得注意的分项**：
  - Azure SQL Database / SQL Managed Instance：随 Storage 恢复而恢复，**无额外缓解动作**（"recovered as Storage recovered without additional mitigation"）。
  - Azure Kubernetes Service：仅 **New Zealand North** 区域、使用托管 OS 磁盘的 worker node 不可用，控制面未受影响。
  - Azure Health Data Services：部分 FHIR 服务**完全不可用达数小时**；其数据存于依赖受影响存储的 Azure SQL。
  - Azure IoT Hub：West US 区域部分 hub，约 **1–5%** 操作失败，随 Storage 与其 Event Hubs 依赖恢复。
  - Azure Logic Apps：West US 的作业延迟最长约 **67 秒**。
  - Azure Cosmos DB：仅 Central US 区域数据面受影响（读延迟升高/超时，写区域继续服务）；官方把资源移离受影响存储，Analytical Storage 账号则等 Storage 恢复才恢复。

## 根因（厂商口径）

PIR「What went wrong and why?」原文（保留英文 + 中文翻译）：

> "The failures originated in the host management service (Host Agent), a component that runs on each server and manages its health. We identified a latent software defect that has been in the service since it was first created, this caused it to stop unexpectedly on a subset of servers."
>
> 故障源自**主机管理服务（Host Agent）**——一个运行在每台服务器上、负责管理其健康状态的组件。我们定位到一个**自该服务最初创建时就存在的潜伏软件缺陷**，它导致该服务在一部分服务器上意外停止。

> "As a safety measure to protect customer data, the platform is designed to take the server offline when this service stops unexpectedly, until the server can be verified as healthy. As a result, the affected servers stopped serving storage requests until the host management service was reset."
>
> 作为保护客户数据的安全措施，平台被设计为：当该服务意外停止时，**把服务器下线**，直到该服务器被验证为健康。因此受影响服务器在 Host Agent 被重置之前一直停止响应存储请求。

> "Our analysis determined that the defect was triggered by one of our internal, authorized security scans. Comprehensive security scanning is part of our proactive work to protect customers by finding and addressing potential vulnerabilities in our platform."
>
> 我们的分析确认：该缺陷是被**内部一次授权的安全扫描**触发的。全面安全扫描是我们主动发现并修复平台潜在漏洞工作的一部分。

**为什么扫描会打到生产上（厂商自述的流程缺口）**：

> "At the time of the incident, this authorized security scan was treated as an operational security assessment, not a software deployment. As these scans do not modify the underlying infrastructure, they were not subject to the same 'safe deployment practices' that we apply to software deployments. We have since extended these progressive rollout safeguards to all security scans, including future executions of this scan."
>
> 事故发生时，该授权安全扫描被视为**运维安全评估**而非软件部署。由于这类扫描不修改底层基础设施，它们**不受我们适用于软件部署的「安全部署实践（safe deployment practices）」约束**。此后我们已把渐进式发布保护措施扩展到所有安全扫描，包括该扫描未来的执行。

**扫描结束与影响的因果关系**：

> "This scan ended at approximately 18:25 UTC on 13 December, but left the host management service in an unstable state, which led a subset of servers to an eventual crash. Impact after that time reflects the time needed to recover servers that had already been affected, not further activity from the scan. We found no evidence of malicious activity or unauthorized access."
>
> 该扫描约于 12-13 18:25 UTC 结束，但已使 Host Agent 处于**不稳定状态**，导致一部分服务器最终崩溃。此后时段的客户影响反映的是**恢复已受损服务器所需的时间**，而非扫描仍在继续作用。我们未发现恶意活动或未授权访问的证据。

**缓解手法（PIR 原文要点）**：每台受影响服务器上的服务必须先被重置，服务器才能安全恢复服役；先在少量服务器上验证流程（清状态 → 重启 agent → 重置健康标记，无需整机重启），确认持续稳定后再分批恢复，以避免「恢复期间把客户数据的更多副本同时下线」。厂商承认：

> "Scaling recovery took longer than we would like. The procedure was new, so we adapted our automation to run it safely."
>
> 恢复的规模化比我们希望的要慢。该流程是新的，我们不得不先改造自动化才能安全执行它。

## 整改项（PIR 原文清单）

| 措施 | 状态 |
|---|---|
| 触发本次缺陷的安全扫描已停止，导致事故的条件不再存在 | 已完成 |
| 新安全扫描（含该扫描未来执行）按安全部署实践**渐进式滚动**，从有限范围开始 | 已完成 |
| 增强工具自动化能力，以便在更广泛的云影响场景下安全、更快恢复 | 已完成 |
| 在永久修复推出前，滚动推行配置变更以提升系统韧性 | 预计 **2027 年 1 月**完成 |
| 长期：按安全部署实践部署 Host Agent 的**永久修复** | 预计 **2027 年 4 月**完成 |

另据 PIR：安全扫描与合规扫描目前继续正常运行，本次事故未削弱平台安全防护。

## 技术要点

> 解读：以下为分析，非厂商原文。

**1. 故障链是「扫描 → 冷门组件状态损坏 → 保护性设计主动下线服务器」**

PIR 把三件事串得很清楚：内部授权安全扫描 → Host Agent 内部状态被破坏 → 服务器按设计被摘除。让故障面扩大的不是组件崩溃本身，而是**保护性设计**：平台宁可让服务器离线，也不让未验证健康的服务器继续服务。这个取舍在数据安全上是对的，但代价是**单次触发会变成一大片节点同时主动下线**，且下线状态不会随触发源消失而自动解除。

**2. 「不修改基础设施」的运维动作，绕过了渐进式发布保护**

本次最值得记录的流程性根因。微软的安全部署实践（分批放量、跨可用区/跨区域推进）只覆盖「软件部署」；安全扫描被归类为「运维安全评估」，因为它不改底层设施，于是**没有走分批放量**，一次执行即同时命中 57 个区域。**「不改代码/不改配置」不等于「没有爆炸半径」**——只要动作会触碰生产组件的运行状态（探针、内存操作、测试注入），就应纳入变更管理与放量控制。

**3. 恢复的关键是「重置内部状态」，不是重启进程；瓶颈在自动化而非流程本身**

恢复流程必须先清掉 Host Agent 的内部状态再重启、并重置服务器健康标记，说明损坏的是内存/内部状态，单纯重启进程不足以恢复健康判定。20:11 已验证、22:13 才开始手工铺开、23:46 才自动化并行，**中间约两三个小时主要耗在把手工流程改造成可安全批量执行的自动化**。对超大规模基础设施，恢复速度的上限往往不是「知不知道怎么修」，而是「**能不能安全地一次修上万台**」。

**4. 单区域 ≤10% 节点受影响，为何仍是大事故**

因为副本分布放大了「位置」的运气：57 个区域各有至少一个集群中招、单区域不超过 10%，但对个别客户而言，承载其关键资源的节点恰好落在这 10% 内（PIR 明确影响高度个体化）。**厂商的「平均影响很小」与单个租户的「完全不可用」可以同时成立**，这也是官方指标（04:30 已 99.9% 数据可访问）与客户体感差距很大的原因。

**5. 依赖面之广，说明存储是几乎所有 Azure PaaS 的隐含单点**

SQL Database「随 Storage 恢复而恢复、无额外缓解」、AKS 托管 OS 磁盘、FHIR 依赖的 Azure SQL、Event Hubs 降级、VM 磁盘不可用，逐一印证：**多数 PaaS 在存储层故障时没有独立降级路径**。明确做了主动动作的是 Cosmos DB（把资源移离受影响存储，仅 Central US 受影响）与 Container Registry（自动 failover 迁移数据面流量），两者的恢复时间也显著更短（01:25 / 00:55 结束）。

**6. 总缓解时间与服务分项时间存在不一致**

正文与时间线都写 11:55「all customer impact was mitigated」，但 Monitor / Log Analytics 分项写到 12-14 19:44 UTC 的数据处理延迟。应保留这条差异记录：**「全部客户影响已缓解」的表述以存储层为准，下游数据管道追平的时间未包含在内**。

## 与我们相关的启示

> 解读：以下为分析。

**① 把「不改基础设施的运维/安全动作」纳入变更管理**

平台上的渗透扫描、混沌演练、压测、agent 批量操作，其爆炸半径评估标准不应是「是否改代码」，而是「**是否会改变生产组件的运行状态**」。要求这类动作同样走分批放量、明确灰度与止损线，是本次事故最直接也最便宜的迁移经验。

**② 保护性下线机制必须配套恢复批次速率控制，否则保护会变成放大器**

「检测到异常就摘节点」是正确设计，但需要同时规定：**摘除后如何批量恢复、同一时刻允许下线的副本上限**。微软事后靠「先验证流程、再分批、避免同时下线更多数据副本」补上了这层约束；把它提前写进设计，可避免恢复阶段变成第二波事故。

**③ 别把跨区域冗余当存储可用性的兜底**

57 个区域里每个区域都有集群中招，副本区并不安全。这与 Azure 近年多起事故的形态一致：**区域级冗余抵御的是区域性灾难，不抵御平台级软件缺陷**。对强依赖存储的系统，应用层要有只读降级、缓存兜底、幂等重试——PIR 明确「恢复后重试的请求成功」，说明重试确为有效止损手段。

**④ 云厂商的百分比指标不能替代你的 SLO**

「>99.9% 受影响数据可访问」在 04:30 达成，但某一个资源可能正是那 0.1%，并可能以不可用形态持续到 11:55（1115 分钟）。评估云依赖风险要按**单资源最坏情况下的不可用时长**来算。

**⑤ 这条 A 级记录的另一个价值：旧 C 级判断被厂商修正（已合并）**

旧条目按「Scenario 1 应发 PIR 但未发」记为 C 级，并质疑其时序与根因不明；本次 PIR 补齐了根因（Host Agent 潜伏缺陷 + 安全扫描触发）、精确起止（17:20 → 11:55，而非状态页的 17:30 → 04:30）与 2027 年 1 月/4 月两处尚未完成的永久修复。两条已于 2026-12-31 合并为一条 A 级记录（C 级目录删除、原文存 `archive/c-level-record.md`），索引中不再有 C 与 A 两条相互矛盾的记录。

## 原始报告

- **官方 PIR 页面（一手）**：https://azure.status.microsoft/en-us/status/history/
  - Tracking ID：**YG6T-SK8**，标题 `Post Incident Review (PIR) – Azure Storage and dependent services – Failures and unavailability in multiple regions`，日期 12/13/2026
- **PIR 反馈问卷**：https://aka.ms/AzPIR/YG6T-SK8
- **本地归档**：`raw/official-report.html`（137606 B，Azure 状态历史页原件，含本条目完整 PIR 正文：What happened / What went wrong and why / How did we respond / 整改项）
- **采集时间**：2026-12-25T02:00:24Z（`azure_pir` 模块）
- **结论**：✅ 厂商已发布正式 PIR；根因、时间线、整改项均为一手原文
