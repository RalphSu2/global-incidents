# Apple — App Store 等 5 项消费服务与开发者接口同时故障

> **分级：C 级** · **厂商未发布技术报告**。Apple 从不发布 PIR / PES / Post-Mortem 类报告，状态页只写「我们正在调查」，不写原因、不写时间线、不写整改项。本条的保留价值就在于**把「谁不给报告」变成可统计的事实**。
>
> **本条为 r2**：Apple 在事故恢复后**回溯改写了状态页记录**（统一结束时间、措辞改过去时、修正 Apple TV 的残留字段）。r1 是当时（进行中）的快照，两次快照都保留在 `raw/`，差异见 [`CHANGELOG.md`](CHANGELOG.md)。

## 一句话结论

2026-12-09 00:37 UTC，App Store、Apple Music、Apple TV、iTunes Store、Podcasts 五项消费服务同时进入 Outage；开发者侧 7 项 App Store 交易/收据接口比消费侧**早 17 分钟**报障。开发者侧 120 分钟恢复，消费侧 05:55 UTC 全部恢复，**五项消费服务总时长 318 分钟**（Apple 最终口径）。**Apple 未披露根因，也未解释为何事后改写结束时间。**

---

## 时间线（UTC，2026-12-09）

| UTC | 阶段 | 内容 | 时长 |
|---|---|---|---|
| 00:08 | 前序小事件 | App Store Connect 出现 Performance 问题（独立事件，已恢复） | 22 分钟 |
| **00:20** | 开发者侧 | App Store 交易/收据族 7 项服务同时报障：In-App Purchases、Receipt Verification、Server APIs、Server Notifications、Advanced Commerce API、App Store Connect、TestFlight | — |
| **00:37** | 消费侧 | 5 项服务同时进入 Outage（Apple 统一记为该时间点） | — |
| 02:20 | 开发者侧恢复 | 上述 7 项全部恢复 | 120 分钟 |
| **05:55** | 消费侧恢复 | 5 项服务全部恢复（Apple 最终口径） | **318 分钟** |
| 11:19 | 记录改写 | Apple 更新记录（`posted 03:19 PST`）：措辞改为过去时，五个服务的结束时间统一为 05:55 | — |
| 11:41 | r2 采集 | 归档 `official-report-r2.json`，本条目升为 r2 | — |

> **r1 与 r2 的差异**（均在 `raw/` 里可核对）：r1（08:27 采集，事故进行中）显示 App Store 未恢复、iTunes Store 结束于 01:30、Apple Music/Podcasts 结束于 03:33、Apple TV 的 `epochEndDate` 为 2026-12-08 09:30（早于事件起点，属历史残留）。r2（11:41 采集）显示五个服务**结束时间被统一改成 05:55**，Apple TV 的残留值也被修正。

## 受影响服务（5 项消费 + 7 项开发者）

- **消费侧**：App Store、Apple Music、Apple TV、iTunes Store、Podcasts
- **开发者侧**：App Store – In-App Purchases、Receipt Verification、Server APIs、Server Notifications、Advanced Commerce API；App Store Connect；App Store Connect – TestFlight

## 根因（厂商口径）

**厂商未披露根因。**

Apple 消费侧状态页对该事件只有两句话（原文 + 翻译）：

> "Users experienced a problem with all services."
> 用户遭遇了所有服务的问题。（r1 时为 "Users may be experiencing a problem with all services. We are investigating this issue." — 用户可能正在遭遇问题，我们正在调查。）

> "Some users are affected"
> 部分用户受影响。

Apple Music / Apple TV / iTunes Store / Podcasts 的表述是 "Users may have experienced intermittent issues with this service."（用户可能遭遇过该服务的间歇性问题）。这是 Apple 表达「已恢复」的唯一方式：**没有独立的状态迁移字段，只有措辞从 `experiencing` 变成 `experienced`**。

开发者侧同样是零说明，只有「哪个服务、什么时间段、影响谁」。按 Apple 一贯做法，此类事件事后不会有技术说明。参考上一起（2026-11-17，iCloud 登录 + App Store，270 分钟），Apple 也只向媒体表示「内部更新所致、不是网络攻击」，同样没有发布技术报告。

## 技术要点

> 解读：以下为我的分析，**厂商未确认**，仅基于状态页可见的时间与范围。

**1. 一起事故、一个 messageId、五个服务**

五项消费服务共用同一个 `messageId`（`2000005842`），说明在 Apple 内部这是**单一事件**，不是五次独立故障 —— 故障面落在这些服务共享的后端（账户、商务、内容分发），而不是各自的业务逻辑。

**2. 开发者侧早 17 分钟，且集中在交易链路**

开发者侧 00:20 UTC 就报障，早了消费侧 17 分钟；中招的 7 项全部围绕**交易与收据**：内购、收据校验、App Store Server API、服务端通知、Advanced Commerce API。这更像是「收据/交易服务先坏，随后扩散到依赖它的消费侧入口」，而不是内容分发或边缘网络问题。**但 Apple 未披露，这一推断无法证实。**

**3. 消费侧是「一起恢复」，不是逐个恢复**（r1 的判断已被推翻）

r1 时看到的结束时间是分散的（iTunes Store 01:30、Music/Podcasts 03:33、App Store 仍在进行），据此我曾判断「恢复逐服务进行、没有统一回滚」。**Apple 在 11:19 的改写中把五个服务的结束时间统一成 05:55，这个判断不成立。** 正确结论是：消费侧五项服务在同一时刻被整体标记恢复，时长一律 318 分钟；此前看到的分散结束时间是记录过程中的中间态，不是最终事实。

**4. 与 Cloudflare 无关，不要被报道带偏**

事发当日有报道把矛头指向 Cloudflare。查 Cloudflare 官方 incidents API：同期唯一事件是**巴黎机房 Durable Objects 的 minor 故障（00:27–00:48 UTC，21 分钟）**，时间窗口与影响面均与 Apple 这起事件对不上。**Apple 消费侧与开发者侧状态页均未提及任何第三方。** 归因给 Cloudflare 目前没有任何证据支持。

## 与我们相关的启示

> 解读：以下为我的分析。

**① 只给状态页的厂商要单独记账**
Apple、AWS、Azure 都有「确认故障但不出报告」的记录。把它们统一记为 C 级条目，才能量化出「谁从不为事故提供技术复盘」—— 这本身就是供应商可靠性评估的一项硬指标。

**② iOS 内购是收入链路，不是功能链路**
In-App Purchases、Receipt Verification、Server APIs 全部属于「钱」的链路。它们挂了 120 分钟，意味着这段时间内的订阅续费、收据校验、服务端通知都可能失败。**依赖 iOS 内购收入的业务需要显式设计降级：先放行（optimistic）、后补校验，而不是硬失败。**

**③ 状态页会回溯改写，必须版本化归档**
本次实测：Apple 在恢复后修改了结束时间、措辞，并修正了此前明显错误的 `epochEndDate`。**只存一份快照会永久留下错误结论**——所以每条 Apple 条目都按修订号归档多份快照（`official-report.json` → `-r2.json`），并保留 `CHANGELOG.md` 的字段级差异。

**④ 一起事件被拆成 N 条记录，是状态页的常态**
5 个服务 = 5 条 event = 1 个 `messageId`。按服务条数统计「故障次数」会系统性高估，去重必须以 `messageId` 为单位。

**⑤ 状态页「看起来恢复了」不等于结论成立**
结束时间是逐个出现还是一起出现，取决于 Apple 当时的录入方式，不代表真实的恢复顺序。**任何基于中间态读数得出的因果结论都要标注采集时刻**，否则会被后续修订打脸。

## 原始报告

- **消费侧状态页**：https://www.apple.com/support/systemstatus/
- **机器可读端点**：https://www.apple.com/support/systemstatus/data/system_status_en_US.js
- **开发者状态页**：https://developer.apple.com/system-status/（纯 JS 渲染，无公开 JSON 端点）
- **本地归档**：
  - `raw/official-report.json` — **r1**：08:27 UTC 采集，事故进行中的端点原文
  - `raw/official-report-r2.json` — **r2**：11:41 UTC 采集，Apple 改写后的端点原文（其中还含一起独立的 Podcasts Performance 事件，`messageId 1000006025`，不属于本条）
  - `raw/apple-developer-system-status-snapshot.md` — 开发者侧渲染文本快照（8 条已恢复条目明细）
  - `CHANGELOG.md` — r1 → r2 的字段级差异
- **结论**：❌ **无厂商技术报告，根因未披露**
