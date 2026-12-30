> 本文件为合并前的 C 级条目原文（`incidents/2026-12-13-microsoft-azure-storage-multi-region-failure/README.md`），2026-12-31 合并为 A 级时移入此处存档；其中「未披露根因」「660 分钟」等结论已被 PIR 修正，以本条目 `../README.md` 为准。

# Microsoft Azure — Azure Storage 多区域故障（Host Agent 反复崩溃）

> **分级：C 级** · **厂商未发布技术报告**。这是一起多区域、多服务的事件（Azure 自己的 Scenario 1），按其政策**本应发布 Post Incident Review (PIR)**，但截至归档时状态历史页上只有一条状态记录（Tracking ID `YG6T-SK8`），**没有 PIR**。加上 Azure 在事故结束后把实时更新从状态页撤下、清空了 RSS feed，公开可查的技术说明只剩下状态页上的两段话。

## 一句话结论

2026-12-13 17:30 UTC 起，Azure Storage 在**多个区域**出现故障：管理底层存储服务器的 **Host Agent（内部名 RDAgent）异常退出或起不来**，服务器被判为 unhealthy 后停止响应存储请求，连带打掉虚拟机、Key Vault、SQL DB、Cosmos DB、Web App 等一长串依赖服务。事故持续到 **2026-12-14 04:30 UTC，共 660 分钟**，Azure 的最终措辞是「**broadly mitigated**（大幅缓解）」而非「resolved」。**具体是哪一次软件/配置变更导致的，微软至今未确认。**

---

## 时间线（UTC）

| UTC | 阶段 | 内容 |
|---|---|---|
| **12-13 17:30** | 开始 | 多区域 Azure Storage 子集不可用，依赖服务同步受影响 |
| 12-13 ~18:57 | 首次通告 | 「已注意到客户反馈无法访问 Azure Storage，正在积极调查」（无原因） |
| 12-13 ~22:37 | 定性 | 官方指名 **Host Agent**：异常终止/无法启动；发现**内存损坏迹象**；**无网络安全事件证据**；暂停部署后新增故障率稳定下来，怀疑与近期软件或配置变更有关 |
| 12-14 01:31 | 恢复中 | 约 80% 受影响 VM 已恢复（该数字不等于全部资源恢复） |
| 12-13 23:40 | 部分区域恢复 | North Central US、West Central US 恢复（据 The Register） |
| **12-14 04:30** | 结束 | 官方历史页记为故障区间终点，状态「broadly mitigated」 |
| 12-14 04:33 | 撤稿 | Azure 清空状态 RSS feed（`lastBuildDate` 时间点），事故从实时页面撤下 |

> 时段标注「约」的几个时刻来自第三方存档与报道（官方实时更新已下线），起止两个时间点来自 Azure 官方状态历史页。

## 影响面

**服务**：官方状态页对这起事故标注了 13 项服务 —— Storage Accounts、Virtual Machines、Virtual Machine Scale Sets、Web Apps、Azure Cosmos DB、Azure Data Explorer、Azure Databricks、Azure Backup、Container Registry、Event Hubs、Key Vault、Logic Apps、Service Bus；Azure SQL Database 作为依赖服务同样受影响。

**区域**：官方只写「multiple regions」，**没有给区域数量**。第三方统计互相矛盾（35 / 37 / 58 不等，口径与抓取时点不同），本条目不引用具体数字。据 The Register，除中国外的 Azure 区域均受影响；其中 North Central US、West Central US 较早恢复。

## 根因（厂商口径）

**厂商未披露根因，未发布 PIR。** 以下是官方状态页更新里的原文（该段已在事故结束后从线上撤下，逐字引文见 `raw/azure-official-updates-archive.md`）：

> "Our investigation has identified failures involving a software component responsible for managing the underlying servers that support Azure Storage. This component, known as the **Host Agent**, is unexpectedly terminating or failing to start, causing affected servers to enter an unhealthy state and become unavailable to serve storage requests. Our initial analysis has found **no evidence of a cybersecurity event**, though we have identified **indications of memory corruption** within the agent. Based on the timing of the issue and a drop in new failures after we paused deployments, the failures appear linked to a **recent software or configuration change**. We have not yet confirmed the specific change or underlying root cause."

中文：调查发现故障涉及负责管理 Azure Storage 底层服务器的软件组件，即 **Host Agent**。它异常终止或无法启动，导致受影响服务器进入不健康状态、无法响应存储请求。初步分析**未发现网络安全事件证据**，但在该 agent 内发现**内存损坏迹象**。根据故障发生的时间点以及暂停部署后新增故障的下降，故障**疑似与近期的软件或配置变更有关**；**具体变更和根本原因均未确认**。

**官方缓解手法**（同段原文）：暂停标准部署系统中的部署活动 → 清除受影响 Host Agent 的内部状态 → 重启 agent → 重置底层服务器的健康标记；先在几台机器上验证有效，再自动化、并行铺开。官方同时强调：

> "recovery of individual servers does not necessarily mean the storage resources they support are immediately available"
> 单台服务器恢复，不等于它承载的存储资源立即可用。

## 技术要点

> 解读：以下为我的分析，**厂商未确认**。

**1. 这是「健康判定链路自己坏了」的经典形态**

Host Agent 的职责是管理存储服务器，其中一项是上报健康状态。它一崩，服务器就被判定为 unhealthy 并从服务池里摘掉 —— **不是服务器真的坏了，而是判断健康的那一环坏了**。这类故障最难恢复：重启动作依赖的正是那个不稳定的组件，所以微软的缓解步骤是「清状态 → 重启 → **重置健康标记**」，第三步说明系统无法自愈，必须外部把标记改回来。

**2. 存储是底座，故障会整层传导**

13 项服务里绝大多数只是「受害者」：VM 起不来、Key Vault 读不到密钥、SQL DB / Cosmos DB 读写失败、Container Registry 拉不到镜像。**存储层的问题不需要自己有独立性，就能让整个区域的应用栈瘫痪。**

**3. 「暂停部署」是有效的止血手段，也是根因线索**

新增故障率在暂停部署后稳定下来 —— 这基本坐实了触发源是某次 rollout。但微软只说「可能相关」，没有承认具体变更。**对使用方来说，这意味着：云厂商的变更管理失败，会直接变成你的可用性事件，且你拿不到变更明细。**

**4. 配对区域同时中招，failover 不是免死金牌**

多个配对区域（如 East US / West US 系列）同时出现在受影响列表里。这解释了微软为何不建议盲目做异地故障转移：**异步复制的存储做未计划 failover 有数据丢失风险**，而副本区可能也在故障中。

**5. 660 分钟 + "broadly mitigated" 的组合值得记住**

超过 11 小时，官方最终措辞仍是「大幅缓解」而不是「已解决」，并保留了「少量资源可能仍有残留影响」的余地。**这是本年度（已知公开记录里）持续时间最长的 Azure 全层故障之一**，且没有 PIR。

## 与我们相关的启示

> 解读：以下为我的分析。

**① 健康检查依赖的组件，是隐形的单点**
如果存活/健康上报由与应用同宿的代理完成，那么「代理挂掉」会被误判为「机器挂掉」，反而放大故障。设计上要么让健康判定**不被单点代理垄断**（多源校验：心跳、旁路探测、控制面独立检查），要么明确接受「代理挂了立刻摘流量」的取舍。

**② 恢复动作本身要有幂等的「重置」路径**
微软的步骤里包含「重置健康状态」，说明纯自动重启不够。任何自愈系统都该有一条**强制把状态机拉回健康**的运维路径，否则组件反复崩溃会让系统卡在 unhealthy 里自我循环。

**③ 拿 Azure 做单点存储的账要这么算**
本次是**存储层**故障、跨区域、11 小时、无 PIR。把「跨区域复制」当兜底的前提是副本区本身健康；对写入强一致的场景，要么接受降级，要么做应用层多写/降级（比如缓存兜底、只读模式切换）。

**④ C 级条目本身是结论**
Azure 的 PIR 政策是「Scenario 1（多区域/多服务）公开 PIR」。这是一起标准的多区域事件，却只有状态页两段话，且事后撤下细节。**把它记为 C 级，就是在统计「政策承诺了报告、实际没给」的次数** —— 这比「厂商没有报告义务」更值得记录。

## 原始报告

- **官方状态历史页（一手）**：https://azure.status.microsoft/en-us/status/history/
  - Tracking ID：**YG6T-SK8**，标题 `Azure Storage experiencing issues across multiple regions`，日期 12/13/2026
- **官方实时状态页**：https://azure.status.microsoft/en-us/status（事故已撤下，RSS feed 已清空）
- **本地归档**：
  - `raw/official-report.html` — 状态历史页原件（105610 B，含该条目的 What happened / Current Status 两段官方原文）
  - `raw/azure-official-updates-archive.md` — 事故期间官方更新的**逐字引文**（含根因表述），因官方已撤下，取自第三方状态存档，仅作旁证，非一手抓取
- **结论**：❌ **无 PIR、无技术报告；根因未确认（官方措辞：recent software or configuration change 疑似相关）**
