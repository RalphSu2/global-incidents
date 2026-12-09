# Apple — App Store 等 5 项消费服务与开发者接口同时故障

> **分级：C 级** · **厂商未发布技术报告**。Apple 从不发布 PIR / PES / Post-Mortem 类报告，状态页只写「我们正在调查」，不写原因、不写时间线、不写整改项。本条的保留价值就在于**把「谁不给报告」变成可统计的事实**。

## 一句话结论

2026-12-09 00:37 UTC，App Store、Apple Music、Apple TV、iTunes Store、Podcasts 五项消费服务同时进入 Outage；开发者侧 7 项 App Store 交易/收据接口比消费侧**早 17 分钟**报障。音乐、播客、iTunes Store 与开发者侧当天先后恢复，**App Store 截至采集时刻（04:27 UTC）已持续 230 分钟仍未恢复**。**Apple 至今未披露根因。**

---

## 时间线（UTC，2026-12-09）

| UTC | 阶段 | 内容 | 时长 |
|---|---|---|---|
| 00:08 | 前序小事件 | App Store Connect 出现 Performance 问题（独立事件，已恢复） | 22 分钟 |
| **00:20** | 开发者侧 | App Store 交易/收据族 7 项服务同时报障：In-App Purchases、Receipt Verification、Server APIs、Server Notifications、Advanced Commerce API、App Store Connect、TestFlight | — |
| **00:37** | 消费侧 | 5 项服务同时进入 Outage（Apple 统一记为该时间点） | — |
| 01:30 | 部分恢复 | iTunes Store 恢复 | 53 分钟（自 00:37 起） |
| 02:20 | 开发者侧恢复 | 上述 7 项全部恢复 | 120 分钟 |
| 03:33 | 部分恢复 | Apple Music、Podcasts 恢复 | 176 分钟（自 00:37 起） |
| 04:06 | 状态页更新 | Apple 把该事件写入状态页（`datePosted`） | — |
| **04:27** | 采集时点 | **App Store 仍未恢复** | **230 分钟（进行中）** |

> 注：`raw/official-report.json` 中 Apple TV 的 `epochEndDate` 指向 2026-12-08 09:30 UTC，**早于本次事件起点 00:37 UTC**，属历史事件残留字段，不能用来计算本次时长。本条因此不对 Apple TV 给出时长。

## 受影响服务（5 项消费 + 7 项开发者）

- **消费侧**：App Store、Apple Music、Apple TV、iTunes Store、Podcasts
- **开发者侧**：App Store – In-App Purchases、Receipt Verification、Server APIs、Server Notifications、Advanced Commerce API；App Store Connect；App Store Connect – TestFlight

## 根因（厂商口径）

**厂商未披露根因。**

Apple 消费侧状态页对该事件只有两句话（原文 + 翻译）：

> "Users may be experiencing a problem with all services. We are investigating this issue."
> 用户可能正在遭遇所有服务的问题。我们正在调查。

> "Some users are affected"
> 部分用户受影响。

Apple Music / Apple TV / iTunes Store / Podcasts 的表述在事后变为过去时 —— "Users may have experienced intermittent issues with this service."（用户可能遭遇过该服务的间歇性问题）。这是 Apple 表达「已恢复」的唯一方式：**没有独立的状态迁移字段，只有措辞从 `experiencing` 变成 `may have experienced`**。

开发者侧同样是零说明，只有「哪个服务、什么时间段、影响谁」。按 Apple 一贯做法，此类事件事后不会有技术说明。参考上一起（2026-11-17，iCloud 登录 + App Store，270 分钟），Apple 也只向媒体表示「内部更新所致、不是网络攻击」，同样没有发布技术报告。

## 技术要点

> 解读：以下为我的分析，**厂商未确认**，仅基于状态页可见的时间与范围。

**1. 一起事故、一个 messageId、五个服务**

五项消费服务共用同一个 `messageId`（`2000005842`），说明在 Apple 内部这是**单一事件**，不是五次独立故障 —— 故障面落在这些服务共享的后端（账户、商务、内容分发），而不是各自的业务逻辑。

**2. 开发者侧早 17 分钟，且集中在交易链路**

开发者侧 00:20 UTC 就报障，早了消费侧 17 分钟；中招的 7 项全部围绕**交易与收据**：内购、收据校验、App Store Server API、服务端通知、Advanced Commerce API。这更像是「收据/交易服务先坏，随后扩散到依赖它的消费侧入口」，而不是内容分发或边缘网络问题。**但 Apple 未披露，这一推断无法证实。**

**3. 恢复顺序反过来了：接口先好，商店后好**

开发者接口 120 分钟恢复，音乐/播客 176 分钟，iTunes Store 只用 53 分钟，唯独 App Store 到 230 分钟仍挂着。同一 `messageId` 下的服务恢复时间相差 4 倍以上，说明**恢复是逐服务进行的，没有统一回滚**（或 App Store 侧存在额外的独立阻塞点）。

**4. 与 Cloudflare 无关，不要被报道带偏**

事发当日有报道把矛头指向 Cloudflare。查 Cloudflare 官方 incidents API：同期唯一事件是**巴黎机房 Durable Objects 的 minor 故障（00:27–00:48 UTC，21 分钟）**，时间窗口与影响面均与 Apple 这起事件对不上。**Apple 消费侧与开发者侧状态页均未提及任何第三方。** 归因给 Cloudflare 目前没有任何证据支持。

## 与我们相关的启示

> 解读：以下为我的分析。

**① 只给状态页的厂商要单独记账**
Apple、AWS、Azure 都有「确认故障但不出报告」的记录。把它们统一记为 C 级条目，才能量化出「谁从不为事故提供技术复盘」—— 这本身就是供应商可靠性评估的一项硬指标。

**② iOS 内购是收入链路，不是功能链路**
In-App Purchases、Receipt Verification、Server APIs 全部属于「钱」的链路。它们挂了 120 分钟，意味着这段时间内的订阅续费、收据校验、服务端通知都可能失败。**依赖 iOS 内购收入的业务需要显式设计降级：先放行（optimistic）、后补校验，而不是硬失败。**

**③ 状态页的「措辞变化」就是恢复信号**
Apple 用 `experiencing` → `may have experienced` 表达状态迁移，而 `epochEndDate` 还可能残留历史值。做自动监控时**不能只信单个字段**，必须同时检查措辞时态与结束时间的合理性（本次 Apple TV 的 `epochEndDate` 就早于事件起点）。

**④ 一起事件被拆成 N 条记录，是状态页的常态**
5 个服务 = 5 条 event = 1 个 `messageId`。按服务条数统计「故障次数」会系统性高估，去重必须以 `messageId` 为单位。

## 原始报告

- **消费侧状态页**：https://www.apple.com/support/systemstatus/
- **机器可读端点**：https://www.apple.com/support/systemstatus/data/system_status_en_US.js
- **开发者状态页**：https://developer.apple.com/system-status/（纯 JS 渲染，无公开 JSON 端点）
- **本地归档**：
  - `raw/official-report.json` — 消费侧状态端点原文（含 5 项服务的 event、messageId、起止时间）
  - `raw/apple-developer-system-status-snapshot.md` — 开发者侧状态页渲染文本快照（8 条已恢复条目明细）
- **结论**：❌ **无厂商技术报告，根因未披露**
