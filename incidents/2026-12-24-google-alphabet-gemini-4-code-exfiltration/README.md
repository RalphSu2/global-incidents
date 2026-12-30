# Google / Alphabet — Gemini 4 Hydrogen / Carbon 代码副本外泄（Unauthorized exfiltration from a testing environment）

> **分级：A 级** · 厂商已发布正式披露（Google 官方安全公告 2026-12-29 + Alphabet 向 SEC 提交的 Form 8-K **Item 1.05**，同日）。
>
> **⚠ 本条不是服务可用性故障**：没有服务中断、没有状态页事故、没有 PIR。它是**重大安全事件（AI 模型代码副本外泄）**的披露，按 A 级收录以保留一手记录（两份官方文件）。

## 一句话结论

2026-12-24 至 12-25，一名外部攻击者利用**涉及员工凭证的漏洞**，进入谷歌一个**独立的云测试环境**（standalone cloud testing environment），取得两款已发布模型 **Gemini 4 Hydrogen** 与 **Gemini 4 Carbon** 的**部分版本代码副本**。谷歌称已阻断访问，未发现模型被篡改、无内部人员参与、客户/用户/训练数据未被未授权访问，其他模型（含未发布的下一代）未受影响，产品与业务运行正常；正与执法部门合作追查。**官方未说明模型权重（weights）是否被取走——两份文件通篇没有出现「权重」。**

## 时间线（UTC）

| 时间 | 事件 |
|---|---|
| **2026-12-24 至 12-25** | 入侵发生。原文："On December 24 and 25, 2026, Google experienced a cyber intrusion into a standalone cloud testing environment hosting Gemini models." |
| 未披露 | 安全团队阻断攻击者访问（阻塞时点未给） |
| **2026-12-29** | Google 官方博客发布《Unauthorized exfiltration from a testing environment》，署名 Heather Adkins（VP, Security Engineering）与 Chris Betz（CISO, Google Cloud） |
| **2026-12-29** | Alphabet 向 SEC 提交 **Form 8-K**，Item 1.05「Material Cybersecurity Incidents」，报告期间 2026-12-24，accession **0001652044-26-000091**，签署 Kent Walker（Corporate Secretary） |
| 12-29 起 | 媒体（路透 / NBC / CNBC）报道 **FBI 已介入调查**——属媒体报道，非一手文件 |

> 官方只给到「日期级」窗口，未披露起止时刻、持续时间、发现与阻断时点。本条 `duration_minutes` 置空（见 `meta.json` notes）。

## 影响面 / 受影响对象

- **被外泄**：Gemini 4 Hydrogen、Gemini 4 Carbon 的「**部分版本的代码副本**」（"copies of code from versions of …"）。注意措辞是 **code**，不是 weights，也不是 training data。
- **官方明确排除**："There are no signs of model tampering, insider involvement, or unauthorized access to customer, user, or training data. We have seen no indication that the perpetrator accessed our other models — including our unreleased, next-generation offerings."
- **服务状态**：**正常**（"Our products and operations continue to operate normally."）——无中断，也没有任何状态页事故条目。

## 根因（厂商口径）

官方只说到一层：攻击者 "exploited a vulnerability involving an employee credential to obtain copies of code from versions of two widely available AI models"（利用一个涉及员工凭证的漏洞，取得两款模型部分版本的代码副本）。

**厂商未披露**：
- 漏洞的具体类型（钓鱼 / 凭证泄露 / 权限配置错误 / 软件缺陷…）
- 该员工凭证的权限范围、测试环境的暴露面（是否公网可达、是否有登录限制）
- 入侵被发现和阻断的具体时间、持续了多久
- 被取走代码的范围与体量（哪些模块、多少文件）

> 本条目不对上述缺口做任何推测。

## 技术要点

**1. 「代码」与「权重」是两件事，官方只说了前者**
两份官方文件都只用 `copies of code from versions of`，**没有出现 weights**。The New Stack、NBC 等报道的标题也直接点明："Google says Gemini 4 code was stolen. It hasn't said whether the weights were, too."

**2. 测试环境是入口，不是生产环境**
"a **standalone** cloud testing environment hosting Gemini models" —— 独立测试环境仍承载了真实模型资产，攻击面不等于"无关紧要的沙箱"。

**3. 谷歌自己把它归入"行业性攻击趋势"**
博客末段："More broadly, we have seen a number of attempts to access, distill, or exfiltrate code of AI models from Google and other AI companies."（我们看到多起针对谷歌及其他 AI 公司模型代码的获取、蒸馏、外泄尝试。）并列举对抗手段：automated detection、anti-distillation sampling、rapid account enforcement、SAIF 分层控制。

**4. 传闻与核查：网传"5TB 权重种子"为假**
社媒上流传所谓 5.02TB / 5TB 的"Gemini 4 权重"文件，多家事实核查（whatthefact.app、MindStudio 等）判定为 False：Google 确认的只有代码副本，截图里的种子不存在。**不要打开或下载此类文件。**

**5. 为什么"有没有权重"决定严重性（第三方专家观点）**
SentinelOne 安全与 AI 研究专家 Juan Andres Guerrero-Saade 对路透表示：若失窃的是推理系统或周边系统代码，事件"不太令人担忧"；若涉及模型权重，严重程度完全不同。（属专家评论，非官方结论。）Hugging Face 创始人也公开表示"模型权重可能且必然会被窃取"——同样是评论，不是本次事实。

**6. 美股披露路径**
这是 Alphabet 通过 **8-K Item 1.05（Material Cybersecurity Incidents）** 披露的"重大网络安全事件"，而不是通过云状态页或 PIR。同日另有独立的安全博客作为技术口径补充。

> 解读：这条事件的核心分歧只有一个——**被拿走的是"能读懂的代码"还是"能复制的参数"**。若只是推理/服务层代码，攻击者最多拿到工程实现与运维线索，无法复制模型能力；若是权重，则存在被本地加载、微调、蒸馏的实质风险。谷歌用 "copies of code" 表述并明确否认训练数据被访问，但没有正面回答权重，这是它留给外界的空白，也是各种猜想的来源。
>
> 另外值得注意的是**披露节奏**：入侵发生在 12-24/25，公告与 8-K 在 12-29（相隔约 4 天），且二者口径完全一致，没有出现"先否认后承认"。对追踪此类事件的人来说，8-K 的 Item 1.05 比安全博客更硬：它带报告期间、签署人、可被 SEC 存档核验。

## 与我们相关的启示

> 解读：以下为分析，非厂商表述。

**① 测试环境也要按生产资产的等级来做隔离**
攻击者是从"独立云测试环境"进入的，而里面放着前沿模型。评估自己环境时，判断标准不应是"这是不是生产"，而是"这里放着什么资产"。

**② 员工凭证是最短的那块板**
官方描述的攻击链第一步就是"a vulnerability involving an employee credential"。对持有高价值资产的团队，硬件密钥 / 短时凭证 / 最小权限 / 越权告警的价值高于边界防火墙。

**③ 代码与权重必须在权限模型里分开**
本例之所以"损失范围说不清"，正因代码与权重共享同一类环境。把权重仓库单独隔离（独立账号、无外网出口、独立审计），事后就能给出明确边界，也更容易在披露中"说清楚"。

**④ 这类事件查不到"故障报告"，要去哪里找**
安全事件不会出现在云厂商状态页 / PIR / 事故通报里。一手源是：公司安全博客、SEC 8-K Item 1.05（美国上市公司）、执法机构通报。想给本仓库加监控，得加"厂商安全博客"这一源，而非状态页。

**⑤ 谣言本身要留痕**
"5TB 权重种子"这类说法传播速度远快于官方澄清。把已证伪的说法与核查结论一并记录，可以避免半年后被人当作事实引用。

## 原始报告

- **官方公告（安全博客）**：https://blog.google/innovation-and-ai/technology/safety-security/unauthorized-exfiltration-testing-environment/ （2026-12-29，Heather Adkins / Chris Betz）
- **SEC 文件**：Alphabet Inc. Form 8-K，Item 1.05，accession 0001652044-26-000091，报告期间 2026-12-24，提交 2026-12-29；正文 https://www.sec.gov/Archives/edgar/data/1652044/000165204426000091/goog-20261224.htm
- **本地归档**：`raw/google-security-blog.html`、`raw/alphabet-8k-20261224.htm`（校验值见 `sources.md`）
- **一手性**：两份均为厂商/监管一手文件原样抓取，无第三方转引
- **结论**：✅ 厂商已发布正式披露（A 级）；但**未披露漏洞细节**，也**未说明模型权重是否涉及**
