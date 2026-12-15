# Microsoft Azure — Azure DNS 西欧区域间歇性解析失败（Tracking ID JR7S-M18）

> **分级：C 级** · **厂商尚未发布技术报告**。Azure 状态历史页仅给出 "What happened / What do we know so far / How did we respond" 三段说明，并承诺在约 14 天内发布 Post Incident Review（PIR）。本条为状态页事故记录，**目前无 PIR**。

## 一句话结论

2026-12-14 10:55–16:00 UTC（**305 分钟**），服务西欧（West Europe）的 DNS 解析基础设施中部分后端节点进入不健康状态、间歇不可用，导致部分客户（含 Azure Private DNS zones）出现间歇性解析失败与超时，并连带影响 Azure Databricks、Azure Front Door、Microsoft Entra ID、Microsoft Graph 等依赖 DNS 的服务。厂商已通过摘除不健康节点、将解析流量改道至邻近区域健康基础设施完成缓解，但**完整根因尚未披露**（官方称仍在调查其他促成因素）。

## 时间线（UTC，2026-12-14）

| UTC | 事件 |
|---|---|
| **10:55** | 客户影响开始（"Customer impact began"） |
| 11:05 | 自动化服务监控发现 DNS 成功响应率下降，通知工程团队 |
| 11:52 | 部分依赖服务的流量从 West Europe 故障切换（fail over）至 North Europe，以降低该服务受影响程度 |
| 13:30 | 进一步排查服务 West Europe 的解析器基础设施内 DNS 报文被丢弃（"DNS packets to be dropped"）的底层原因 |
| 14:00 | 将一个不健康的 DNS 基础设施从轮转（rotation）中隔离；同时将额外 DNS 解析流量改道至邻近区域的健康解析器基础设施，每一步都验证服务健康与安全；客户开始逐步恢复 |
| **16:00** | 客户影响缓解（mitigated）；采取额外流量管理措施降低受影响解析器基础设施的负载，并由依赖服务确认恢复 |

> 时长 305 分钟按 10:55→16:00 计算。官方注明上述影响时间为整个事故持续时间，不代表单个客户的实际受影响时长。

## 根因（厂商口径）

**厂商未披露完整根因。** 官方目前只给出阶段性描述：

> "We identified that some backend nodes had become unhealthy and intermittently unavailable for DNS resolver infrastructure serving West Europe after reaching operational thresholds."
>
> 译：我们确认，服务 West Europe 的 DNS 解析器基础设施中，部分后端节点在达到运行阈值（operational thresholds）后变得不健康、间歇性不可用。

> "We are continuing to investigate other contributing factors that led to impact."
>
> 译：我们仍在调查导致影响的其他促成因素。

**未见披露**的内容包括：所谓 "operational thresholds" 具体指什么阈值、为何达到阈值后节点会不健康、节点数量与失联比例、为何健康节点未能自动接管、DNS 报文被丢弃的具体机制。官方写明将在内部复盘后（通常 14 天内）向受影响客户发布 PIR。

## 技术要点

**1. 故障传导链：解析器节点 → DNS 超时 → 所有依赖 DNS 的服务**
官方原文指出，部分 DNS 查询超时，重试的查询可能成功（"Some DNS queries timed out, while retried queries may have succeeded"）；由于多个 Azure 服务依赖 DNS 名称解析，客户同时可能遇到连接失败或访问依赖服务时延升高。官方列出受影响服务"包括但不限于"：Azure DNS、Azure Databricks、Azure Front Door、Managed identities for Azure resources、Microsoft Entra ID、Microsoft Graph。

**2. 缓解手段是「隔离 + 改道」，而非「修复」**
14:00 的动作是两步：把不健康的 DNS 基础设施从轮转中摘除，并把额外流量导向邻近区域的健康解析器（官方原文 "We isolated an unhealthy DNS infrastructure from rotation"）。13:30 官方仍在定位"解析器基础设施内 DNS 报文被丢弃"的底层原因，与 14:00 的摘除动作在时间上前后衔接。

**3. 影响主要落在 West Europe，但处置动用了跨区域资源**
标题与正文都强调 "primarily in the West Europe"，同时 11:52 有服务的流量切到 North Europe、14:00 改道至"邻近区域（nearby regions）"的解析器。跨区域接管能缓解，但无法完全消除解析超时，官方在 16:00 才宣布缓解。

**4. 计数口径**
官方称 "a subset of customers"（部分客户），未给客户数、查询失败比例或区域清单；这些均**未见披露**。

> 解读：从厂商已披露的信息看，我倾向认为是解析器后端节点的运行阈值类问题，叠加不健康节点自动摘除动作偏慢（10:55 开始受影响、14:00 才隔离），而非单点硬件瞬时故障——但这是基于 "reaching operational thresholds" 与 "isolated an unhealthy DNS infrastructure from rotation" 两句的推断，**厂商尚未确认**。11:05 监控已报警、14:00 才隔离，中间近 3 小时客户持续间歇超时；官方 13:30 还在定位报文丢弃原因，提示排障与摘除有两个独立的时间消耗点。

> 解读：这起事故的教益在于 **DNS 是控制面里的公共底座**。官方已写明将发布 PIR（"generally within 14 days"），本条应在 PIR 出现后复查。

## 与我们相关的启示

> 解读：以下为分析，非厂商表述。

**① DNS 解析超时要按「可重试、非致命」来设计客户端** —— 官方明确说重试查询可能成功；对解析失败的调用方应设置合理超时与重试/缓存，而不是一次超时即判定依赖不可用。

**② 多区域依赖服务不等于多区域 DNS 可用** —— 即使业务部署在多个区域，若解析器依赖落在 West Europe，仍会被单区域解析器故障波及。核查自己的 Private DNS zones / 解析器配置是否绑定了单一区域，并考虑本地缓存或备用解析路径。

**③ 关联影响面比标题大** —— 事件标题只提 "Azure DNS"，实际影响名单包含 Entra ID、Microsoft Graph、Managed identities、Front Door、Databricks。身份面（Entra ID / Managed identity）与入口面（Front Door）同时受影响，会放大业务侧的中断感知。

**④ 后续跟进** —— 官方承诺约 14 天内发布 PIR（"generally within 14 days"）。建议在 PIR 发布后复查本条，核对根因、阈值定义与整改项。

## 原始报告

- **官方来源**：Azure 状态历史页 https://azure.status.microsoft/en-us/status/history/ （Tracking ID: **JR7S-M18**，日期条目 12/14/2026）
- **本地归档**：`raw/official-report.html`（采集时点 2026-12-15T02:00:28Z 的状态历史页快照，SHA256 `08c8564a290fae69…`，完整值见 `sources.md`）
- **报告类型**：状态页事故记录（What happened / What do we know so far / How did we respond），**未发布 PIR**
- **一手性**：本文件引用的官方文本均取自上述已归档的一手页面快照，非第三方转引
- **结论**：❌ **无厂商技术报告（PIR 待发布）**
