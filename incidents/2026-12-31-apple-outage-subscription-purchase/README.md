# Apple — Subscription Purchase 故障（Outage，75 分钟）

> **分级：C 级** · **厂商未发布技术报告**。Apple 从不发布 PIR / PES / Post-Mortem 类报告，此条在状态页只留下一句过去时描述，没有原因、没有时间线分段、没有整改项。本条没有独立技术说明，保留价值在于把「谁不给报告」记成可统计的事实。

## 一句话结论

2026-12-31 16:00 UTC，Apple 的 **Subscription Purchase**（订阅购买）项进入 Outage，17:15 UTC 恢复，**持续 75 分钟**，影响范围 "Some users were affected"（部分用户受影响）。全站 78 个服务项中只有这一项中招，未扩散。**厂商未披露根因**，且这条记录是事故结束后 246 分钟才补录的。

---

## 时间线（UTC，2026-12-31）

| UTC | 内容 | 来源字段 |
|---|---|---|
| 16:00 | Subscription Purchase 开始异常（`startDate` = 12/31/2026 08:00 PST） | `epochStartDate` 1798732800000 |
| 17:15 | 恢复（`endDate` = 12/31/2026 09:15 PST） | `epochEndDate` 1798737300000 |
| **21:21** | Apple 才补录这条记录（`datePosted` = 12/31/2026 13:21 PST） | `datePosted` |
| 2027-01-01 02:00 | 本次采集（`captured_at`），记录已是 `resolved` 终态 | meta.json |

**时长：75 分钟**（16:00 → 17:15）。`datePosted`（21:21 UTC）比实际恢复（17:15 UTC）晚 **246 分钟**，比事故发生（16:00 UTC）晚 321 分钟 —— 这不是事故期间的实时滚动更新，而是事后补录/汇总的一条记录，我们**没有**拿到进行中的「调查中」快照。

> 采集时刻说明：本条是 2027-01-01 02:00 UTC 抓到的**已恢复终态**记录。Apple 会事后回溯改写状态页字段（结束时间、措辞、历史残留 epoch），本条 `epochStartDate`/`epochEndDate` 与 `startDate`/`endDate` 两两一致，未见明显残留；若 Apple 后续再改，以 `recheck` 的字段级差异为准。

## 受影响服务

- **Subscription Purchase**（订阅购买）—— 本次唯一受影响服务，`messageId` = `1000006063`。
- 78 个服务项中**只有这一项**带此 `messageId`。Apple 端点把同一起事故挂在多个服务上时会共用同一 `messageId`；本次**未出现**跨服务归并，影响面被记为单一服务的单一事件。

## 根因（厂商口径）

**厂商未披露根因。**

Apple 状态页对本次事故的全部文字（原文 + 中文翻译）：

> "This service may have been slow or unavailable."
> 本服务可能曾出现缓慢或不可用。

> "Some users were affected"
> 部分用户受影响。

`statusType` = `Outage`（Apple 自己定为「中断」，非 Performance/Issue）。除此之外**没有**根因、组件、机制、时间线分段、影响用户量、整改项。措辞已是过去时（`may have been`），与「事后补录」一致。

## 技术要点

> 解读：以下为我的分析，**厂商未确认**，仅基于 Apple 状态端点可见字段（服务名、状态类型、时间戳、messageId）。

**1. 75 分钟的中断落在「钱」的链路上**

受影响的是 **Subscription Purchase**（订阅购买）—— App Store / Apple Music / iCloud 等订阅的购买与续期入口，不是内容分发。Apple 的描述是 "may have been slow or unavailable"，时长 75 分钟。依赖该链路的下单/续订请求在这个窗口内可能失败或超时。**Apple 未说明受影响区域与支付渠道。**

**2. 只挂一项，且未扩散到相邻服务**

同一次采集里，Apple Music Subscriptions、App Store、iCloud Storage Upgrades、Apple Pay 等服务**均无**事件，身份层（iCloud Account & Sign In）也正常。一起 75 分钟的 Outage 被严格限定在单一服务名下，指向「订阅购买」这条独立的结算路径，未波及认证与支付工具本身。**此为推断，Apple 未披露。**

**3. 事后补录，不能用来测检测时延**

`datePosted` 比 `startDate` 晚 321 分钟、比 `endDate` 晚 246 分钟。本次采集**没有**实时快照，因此本条不能用于判断 Apple 的发现/公告延迟，也不能拿它拆解 MTTR 的检测段 —— 只能确认「它承认发生过、持续 75 分钟」。

**4. 单一 messageId，无跨服务归并**

`messageId 1000006063` 只挂 Subscription Purchase 一项，不像 2026-12-09 那次（5 项消费服务共用 `2000005842`）跨服务合并。按 `messageId` 去重后本次是干净的单事件。

**5. 未见任何第三方归因线索**

Apple 记录未提及 CDN、云厂商或网络供应商；本次采集也未做第三方报道交叉检索。**不归因给任何第三方。**

## 与我们相关的启示

> 解读：以下为我的分析。

**① 订阅购买是收入链路上的关键单点**

Subscription Purchase 挂了 75 分钟，续费、订阅升级、家庭共享等请求都可能失败。**依赖订阅收入的业务应在客户端做「先放行/后补校验」的降级（optimistic），并让购买路径与内容分发解耦。** 本次 Apple 只挂这一项、未牵连其他服务，可作为「隔离做得住」的一例 —— 但故障本身仍然存在。

**② 事后补录记录不能用于算通报速度**

若用「状态页首次公告时间 − 故障开始时间」衡量厂商通报速度，会把 Apple 的系统性补录习惯误判为「通报极慢」。**只有实时抓到的进行中快照才适合做 MTTD/MTTA；事后补录记录只能用来确认「发生过、持续多久」。** 本条已注明采集时刻。

**③ C 级条目要单独记账**

Apple 是典型的「确认故障但从不发技术报告」的厂商。把这类事件记为 C 级，才能量化「谁从不为事故提供技术复盘」—— 这是供应商可靠性评估里可核查的硬指标。

**④ 状态页字段要做交叉校验**

Apple 的 `epochEndDate` 历史上出现过早于 `startDate` 的残留值（见本仓库 2026-12-09 条目）。**每次采集都要把 epoch 与 `startDate`/`endDate` 两两比对**，不一致就按「字段待人工确认」处理，不能直接把 duration 写进统计。

## 原始报告

- **官方状态页**：https://www.apple.com/support/systemstatus/
- **机器可读端点**：https://www.apple.com/support/systemstatus/data/system_status_en_US.js
- **本地归档**：`raw/official-report.json`（采集时间 2027-01-01T02:00:37Z，SHA256 `309127d2c9a16c3b…`）
- **关键字段**：`messageId 1000006063`、`statusType Outage`、`eventStatus resolved`、`usersAffected "Some users were affected"`、`datePosted 12/31/2026 13:21 PST`
- **结论**：❌ **无厂商技术报告，根因未披露**（仅有状态页记录）

见 [`sources.md`](sources.md)。
