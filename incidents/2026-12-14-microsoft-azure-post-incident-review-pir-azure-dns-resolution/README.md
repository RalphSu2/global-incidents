# Microsoft Azure — Post Incident Review (PIR) – Azure DNS：西欧多服务解析失败与超时（Tracking ID JR7S-M18）

> **分级：A 级** · **厂商已发布正式 Post Incident Review**。本 PIR 与 2026-12-15 存档的 C 级状态页条目（`2026-12-14-microsoft-azure-mitigated-azure-dns-experiencing-issues-prima`）为**同一起事故、同一 Tracking ID（JR7S-M18）**，此处为厂商事后补发的 PIR 内容。

## 一句话结论

2026-12-14 10:55–16:00 UTC（**305 分钟**），Azure 在西欧（West Europe）的内部 DNS 递归解析器服务出现间歇性失败：其双栈 active-active 架构中，一栈的近期软件版本存在缓存管理回归，导致大量本应命中缓存的查询被反复发往上游；该栈实例间歇无响应后，负载均衡器健康探针把流量切向健康栈，DNS 客户端的重试又叠加出一波入站高峰，健康栈在**其他区域都能承受、唯独西欧资源不足**而同样降级，查询返回 `SERVFAIL` 或超时，进而波及 Azure App Service、AKS、Azure Front Door、Microsoft Entra ID、Microsoft Graph 等众多依赖服务，以及开启 "fallback to internet" 功能的 Azure Private DNS 客户。Azure DNS 公共区域与未开启该 fallback 的私有区域不受影响。

## 时间线（UTC）

以下为厂商 PIR「How did we respond?」列出的节点，日期均为 2026-12-14（另有注明者除外）。

| UTC | 事件 |
|---|---|
| **10:55** | 客户影响开始（"Customer impact began"） |
| 11:05 | 自动化监控发现 Azure Private DNS 响应成功率下降，通知工程人员介入调查 |
| 11:52 | Microsoft Graph 等部分服务开始把流量从 West Europe 故障切换到邻近区域，并持续到缓解阶段 |
| 12:49 | 更多团队加入排查与响应协同 |
| 13:32 | 排查负载均衡器健康探针，确认其为促成因素（contributing factor） |
| 14:00 | 开始缓解：通过分阶段故障切换，把流量重定向到其他区域的健康解析器；服务开始恢复 |
| **16:00** | 完成针对后端 Azure DNS 递归解析器服务影响的额外缓解动作；继续降低受影响解析器基础设施负载，并由依赖服务确认恢复 |
| 16:30 | 解析器健康信号恢复正常，确认缓解完成 |
| 12-15 | 在测试节点验证了阻止过量外发查询的配置变更，并完成推送以防复发 |

> 客户影响窗口按 10:55→16:00 计为 **305 分钟**。官方注明所列影响时间为整起事故持续时间，不代表单个客户的实际受影响时长；实际影响因客户与资源而异。

## 根因（厂商口径）

厂商在 PIR 中给出了完整根因链，原文摘录如下：

> "The internal recursive resolver service runs two different DNS software stacks, on separate fleets in active-active mode for resiliency, behind a load balancer that continuously checks the health of each resolver backend. A regression in a recent software release of one stack caused incorrect cache management - the resolver repeatedly queried upstream DNS servers for information that it should have served from its cache. This resulted in a very high volume of upstream queries, and made the resolver more sensitive to upstream delays. As a result, the instances on the affected stack intermittently became unresponsive for short intervals."
>
> 译：内部递归解析器服务运行两套不同的 DNS 软件栈，部署在独立机群上、以 active-active 模式提供冗余，前置负载均衡器持续对各解析器后端做健康检查。其中一个软件栈的近期版本存在回归，导致缓存管理错误——解析器反复向上游 DNS 服务器查询本应由本地缓存应答的信息。这造成极高的上游查询量，并使解析器对上游延迟更敏感；受影响栈的实例因此间歇性地在短时间内无响应。

> "Load balancer health probes then shifted traffic to the healthy stack, while DNS clients retrying earlier failures drove a surge in incoming requests. The healthy stack absorbed this surge in every region except West Europe, where it lacked sufficient resources to handle the surge and it too became degraded. Unanswered queries returned 'SERVFAIL' or timed out, surfacing as failures in dependent Microsoft services, and in Azure Private DNS zones for which the fallback to public feature was enabled"
>
> 译：随后负载均衡器健康探针把流量切向健康栈，而 DNS 客户端对先前失败的重试又推高了入站请求量。健康栈在其他所有区域都承受住了这波高峰，唯独在西欧因资源不足而同样降级。未获应答的查询返回 "SERVFAIL" 或超时，表现为依赖的 Microsoft 服务失败，以及开启了 fallback to public 功能的 Azure Private DNS 区域失败。

> "The nature of the regression in the recursive resolver stack occurred only when a specific internal flag was present and the resolver was under load. This condition was not part of our regression testing and resulted in the regression not being caught earlier."
>
> 译：该递归解析器栈的回归仅在存在某个特定内部标志、且解析器处于负载状态下才会触发。这一条件不在我们的回归测试覆盖范围内，因此未能更早发现该回归。

**未见披露**：该「特定内部标志」的具体含义与开启范围、健康栈在西欧资源不足的量化缺口、两套软件栈的版本号、受影响的查询量级。

## 技术要点

**1. 影响范围被厂商明确限定，不是「Azure DNS 全面故障」**
PIR 原文划界清晰："This was not an outage for Azure DNS public zones, or for Azure Private DNS zones without fallback to internet enabled. DNS resolution paths that did not rely on the affected internal resolver in West Europe continued to operate normally."
该解析器主要供 Microsoft 内部依赖服务使用，仅在启用 "fallback to internet" 时才进入 Azure Private DNS 的解析路径（该功能配合 Azure Private Link 私有 DNS 区域使用：私有记录缺失时可回退连接公网端点，Azure Private DNS 权威服务器做公网记录查询时会用这个内部解析器）。因此受影响的是**内部解析器**及其下游。

**2. 故障传导链：缓存回归 → 上游查询风暴 → 单区域产能不足 → 雪崩**
放大有三层：① 受影响栈缓存管理错误，上游查询量激增；② 负载均衡器探针把流量集中到健康栈；③ 客户端重试再叠加请求。厂商明说健康栈在**其他区域都吃下了这波高峰，只有西欧不行**——西欧的产能冗余是短板，并非全平台普遍不足。

**3. 回归逃过测试的原因：配置相关的隐藏分支**
回归只在「存在特定内部标志 + 有负载」的复合条件下触发，常规回归测试未覆盖该组合，属典型的 "flag × load" 组合盲区。

**4. 时间线上的两个消耗点**
11:05 监控已报警，直到 13:32 才把负载均衡器健康探针锁定为促成因素、14:00 才开始跨区域改道，16:00 宣布缓解、16:30 健康信号恢复正常。另外 11:52 就有依赖服务（Microsoft Graph）自行尝试跨区切换，说明下游自救早于平台侧缓解。

**5. 受影响服务清单（厂商列举，非穷尽）**
Azure App Service、Azure Active Directory B2C、Azure Backup、Azure Container Registry、Azure Databricks、Azure Data Factory、Azure DevOps、Azure Device Registry、Azure Front Door、Azure Health Data Services、Azure Kubernetes Service (AKS)、Azure Maps、Azure Resource Manager、Azure Storage、Azure Virtual Machines、Managed identities for Azure resources、Microsoft Entra ID、Microsoft Graph；另有启用 fallback to internet 的 Azure Private DNS 客户出现部分私有 DNS 区域的查询失败或超时。

**6. 整改项（含状态与预计完成时间）**
- 已重新启用内部解析器服务告警，并改进 Azure Private DNS、公网名称解析与解析器后端健康之间的关联监控，使不稳定可在影响客户前被发现。（**已完成**）
- 回滚受影响软件栈至此前已知良好版本，并应用阻止过量外发查询的配置变更；经金丝雀与试点环境验证、带健康门控，分阶段推送至所有区域。（预计 2026 年 12 月完成）
- 扩充验证测试套件，增加功能场景与故障测试。（预计 2027 年 1 月完成）
- 长期：在解析器服务的两套软件栈上同时增配备用产能，使任一栈都能独立吸收流量尖峰并容忍另一栈失效。（预计 2027 年 4 月完成）

**7. 客户侧能否规避**
厂商明确回答："There was nothing that impacted customers could have done to avoid or minimize impact from this specific service incident."（受影响客户无可规避或减轻影响的动作。）

> 解读：这条 PIR 的关键词是「缓存」与「产能」。回归本身并不复杂（本应命中缓存的查询打到了上游），真正把单栈劣化升级为多服务事故的是三件事叠加：健康探针把流量推给健康栈（正确的动作）、客户端重试放大（正常行为）、西欧健康栈产能不够（唯一真正的短板）。A/B 双栈冗余的设计本身没问题，败在「B 栈要独自承接 A 栈全部流量 + 重试放大」的最坏情况容量没算够——厂商的长期整改项正是补这一点（2027 年 4 月前两栈均具备独立兜底产能）。

> 解读：另一处值得记的是「flag × load」导致回归测试漏检。这也解释了整改节奏：测试套件扩充排在 2027 年 1 月，而补产能要等到 2027 年 4 月——中间的窗口里，同类「缓存类回归 + 单区域产能不足」的组合仍可能重演。

## 与我们相关的启示

> 解读：以下为分析，非厂商表述。

**① DNS 故障应按「可重试、非致命」设计客户端** —— PIR 明确说 "Retries during this period may have been successful"，但重试同时是放大面（本次健康栈就是被重试压垮的）。要点是重试要带**退避与上限**，并对解析结果做本地缓存，不必一次超时即判定依赖不可用。

**② 冗余容量要按「单栈全量 + 重试倍数」算** —— 双栈 active-active 不等于能扛住单栈全量；缺口就出在单个区域的健康栈产能。评估自有 DNS/网关/认证类组件的冗余时，标称的「双活」要验证是否具备 N-1 全量承接能力。

**③ 区域绑定的隐形成本** —— 事故主战场是 West Europe 的内部解析器：即使业务部署在多区域，只要解析路径依赖该区域内部解析器（例如触发了 Private Link 的 fallback to internet），仍会中招。需核查 Private DNS 区域与 fallback 配置的实际走向。

**④ 身份面与入口面同时受损** —— 受影响清单里 Entra ID、Managed identities、Front Door、AKS、Storage、Resource Manager 同列。这类「共用底座」的连锁名单说明：控制面组件（DNS、身份）一旦降级，业务侧看到的是多个不相关依赖同时报警，排障时应优先怀疑公共底座而非逐个排查下游。

**⑤ 存量条目需合并** —— 2026-12-15 已存档的 C 级条目（同 JR7S-M18）中「厂商未披露根因」「承诺约 14 天内发布 PIR」的表述，已由本 PIR 兑现。建议人工合并为一条 A 级记录，避免同一事故在索引中出现两次。

**⑥ 整改进度可复查** —— 4 项整改中 1 项已完成、3 项跨 2026-12 至 2027-04。后续复查 PIR 页面时应核对这几项状态是否有更新。

## 原始报告

- **官方来源**：Azure 状态历史页 https://azure.status.microsoft/en-us/status/history/ （条目日期 12/14/2026，Tracking ID: **JR7S-M18**）
- **报告类型**：Azure Post Incident Review (PIR)（含 What happened / What went wrong and why / How did we respond / 整改项）
- **本地归档**：`raw/official-report.html`（采集时点 2026-12-23T02:00:19Z 的页面快照，SHA256 `db9c526488aa2144…`，完整值见 `sources.md`）
- **一手性**：本文件所引官方文本均取自上述已归档的一手抓取快照，非第三方转引
- **结论**：✅ 厂商已发布正式技术报告（A 级）；同事故的 C 级条目见 `2026-12-14-microsoft-azure-mitigated-azure-dns-experiencing-issues-prima`
