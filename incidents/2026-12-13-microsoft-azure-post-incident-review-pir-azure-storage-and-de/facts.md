# 事故核心事实（已按 PIR 原文人工核对）

| 项目 | 内容 |
|---|---|
| 厂商 / 机构 | Microsoft Azure |
| 事故名称 | Post Incident Review (PIR) – Azure Storage and dependent services – Failures and unavailability in multiple regions |
| 开始 (UTC) | 2026-12-13T17:20:00+00:00 |
| 结束 (UTC) | 2026-12-14T11:55:00+00:00 |
| 持续时间 | 1115 分钟（Monitor/Log Analytics 数据处理延迟分项至 12-14 19:44 UTC，按 17:20 起算为 1584 分钟） |
| 影响范围 | 57 个公有 Azure 区域；任一区域受影响存储节点 ≤10%；Premium Disk V2 与 Ultra Disk 未受影响 |
| 影响产品数 | 20（Azure Storage + 19 项依赖服务，见 README 影响面） |
| 官方报告类型 | Azure Post Incident Review (PIR) · YG6T-SK8 |
| 官方报告链接 | https://azure.status.microsoft/en-us/status/history/ |

> 本表脚本自动提取的原始值为：开始 2026-12-13T00:00:00Z（仅日期）、结束/时长未披露。已由人工依据 PIR 原文「Between 17:20 UTC on 13 December and 11:55 UTC on 14 December 2026」与「17:20 UTC on 13 December 2026 – Customer impact began」「11:55 UTC on 14 December 2026 – 100% of impacted storage was available」修正。
>
> ⚠️ 同一起事故（YG6T-SK8）已有 C 级条目 `2026-12-13-microsoft-azure-storage-multi-region-failure`（660 分钟，根因未披露），需与本条合并。
