# src —— 采集管道与维护手册

这个目录放**工具**，让整个仓库可以自给自足：不仅能读，还能 clone 下来自己跑。

```
src/
├── README.md                ← 你正在读的文件
├── pipeline.py              ← 每日采集管道（Python 3.9+，零三方依赖）
├── cron-prompt.md           ← 驱动管道的 agent 侧提示词（每天 10:00 CST 执行的指令）
└── skills/
    └── global-incidents-pipeline/
        ├── SKILL.md                          ← 维护手册：加厂商源 / 补录事故 / 验证
        └── references/
            ├── vendor-source-recipes.md      ← 各厂商源的具体写法与坑
            └── manual-archive-recipe.md      ← 单起事故补录的完整步骤
```

---

## 一、只想读

看 [`../INDEX.md`](../INDEX.md) —— 所有事故的索引表（日期 / 分级 / 厂商 / 时长 / 报告类型）。
点进去是 `incidents/<slug>/`，每条包含：

| 文件 | 内容 |
|---|---|
| `README.md` | 中文技术解读：一句话结论 / 时间线(UTC) / 根因(厂商口径) / 技术要点 / 启示 |
| `facts.md` | 机读提取的核心事实表（**未经人工核对**） |
| `sources.md` | 一手来源链接与归档文件的 SHA256 |
| `meta.json` | 结构化元数据（分级、时长、受影响产品、revision） |
| `raw/` | 厂商原始报告原样归档（HTML / JSON / PDF，不覆盖历史版本） |
| `CHANGELOG.md` | 厂商事后修订报告时的字段级差异（仅复查发现变更时生成） |

**分级**：`A` = 厂商发布了正式技术报告（PIR / PES / Post-Mortem）；`B` = 仅状态页事故记录；`C` = 厂商确认故障但**没有发布任何技术报告**。C 级条目的意义就是把「谁不给报告」变成可统计的事实。

## 二、想自己跑

> **注意：`src/pipeline.py` 是一份快照，不是符号链接。** 日常开发以工作区的 `/root/global_incidents/pipeline.py` 为准，改完需要 `cp /root/global_incidents/pipeline.py src/pipeline.py` 再提交，否则这里的副本会过期。（不放 symlink 是因为发布流程会把工作区仓库 checkout 到其他分支，symlink 目标会被覆盖。）

```bash
git clone <this-repo> gi && cd gi
export GITHUB_TOKEN=<你的 token>        # 需要目标仓库的写权限 + PR 权限
export GI_WORKSPACE=$PWD/workspace      # 工作区（staging / state.json 会落在这里）
export GI_REPO=<你的账号>/<你的仓库>     # 默认指向原作者仓库，建议改成自己的 fork

python3 src/pipeline.py discover        # 扫描 15 个源，重大事故落到 staging/
# → 此时读 staging/<slug>/raw/ 里的厂商原文，手写 staging/<slug>/README.md
python3 src/pipeline.py publish         # 建分支 + 提交 + 推送 + 开 PR + 清 staging
python3 src/pipeline.py recheck         # 复查已归档报告有没有更新，变了开 update: PR
python3 src/pipeline.py status          # 看 staging / state 概况
```

`python3 src/pipeline.py recheck --dry` 只比对、不落盘、不建 PR。

### 环境变量

| 变量 | 默认 | 作用 |
|---|---|---|
| `GITHUB_TOKEN` / `GH_TOKEN` | — | 写库 + 开 PR 必需 |
| `GI_TOKEN_FILE` | `/root/.hermes/.env` | 环境变量缺失时，从这个文件读 token（`GITHUB_TOKEN=...` 一行） |
| `GI_WORKSPACE` | `/root/global_incidents` | 工作区根目录（staging / state.json / 仓库克隆都在这里） |
| `GI_REPO` | `RalphSu2/global-incidents` | 目标仓库 `owner/name` |
| `GI_BASE_BRANCH` | `main` | 目标分支 |
| `GI_LOOKBACK_DAYS` | `45` | 只收录最近 N 天内开始的事故 |
| `GI_MAX_ITEMS` | `5` | 单轮最多发布几条 |
| `GI_TIER_B_MIN_SIG` | `3.5` | B 级（仅状态页）入库的影响评分门槛 |
| `GI_MAJOR_MIN_MINUTES` | `60` | 重大事故最短时长（分钟） |
| `GI_RECHECK_DAYS` | `180` | 只复查最近 N 天内的条目 |

### 依赖

**只有 Python 3.9+ 标准库**（`zoneinfo` 是唯一的版本门槛）。不需要 pip install。

## 三、安全

- `pipeline.py` 里**没有任何密钥**。token 只从 `GITHUB_TOKEN` / `GH_TOKEN` 环境变量读，或从 `GI_TOKEN_FILE` 指定的文件读。
- 所有命令回显都过 `_mask()`，日志里不会出现 `x-access-token:<值>@` 这种形态。
- 推送后脚本会立刻把 git remote 换回不含凭据的干净 URL。
- **不要把 `.env`、`state.json`、`staging/` 提交进仓库** —— 它们含运行痕迹；`.gitignore` 已覆盖。

## 四、免责

- `raw/` 里的厂商报告版权属原厂商，此处仅作技术归档与引用，附原文链接与校验值。
- `facts.md` 由脚本自动提取，**可能有误**；`README.md` 是解读，含主观分析（凡分析必以 `> 解读：` 标注）。**引用时请以厂商官方原文为准。**
- 时长一律以**分钟**计。
