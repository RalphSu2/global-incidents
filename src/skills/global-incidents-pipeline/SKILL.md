---
name: global-incidents-pipeline
description: Use when maintaining the global-incidents archive repo.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [incidents, reliability, pipeline, github, postmortem]
    related_skills: [github-pr-workflow, grounded-citations]
---

# global-incidents 管道维护手册

## When to Use

- 用户要求「查某厂商某天的事故」并要归档进 `global-incidents`
- 要给监控管道**新增/修改厂商源**，或某个事故**被漏采**需要补录
- 要改 `pipeline.py` 的筛选、分级、复查逻辑
- 定时任务 `40d37e3e8a7c`（每日 10:00 CST）报错或漏报

## 布局

| 路径 | 作用 |
|---|---|
| `/root/global_incidents/pipeline.py` | 采集管道（仅标准库，无三方依赖） |
| `/root/global_incidents/staging/<slug>/` | 待发布条目 |
| `/root/global_incidents/repo/` | GitHub 仓库克隆（`ralphsu2/global-incidents`）：`incidents/` + `INDEX.md` + `src/`（管道与手册的公开副本） |
| `/root/global_incidents/state.json` | 已见 key，幂等靠它 |
| `/root/global_incidents/recheck_state.json` | 复查指纹 |
| `/root/global_incidents/README.md` | 管道文档，**改源必同步改它** |

命令：`python3 pipeline.py discover|publish|recheck [--dry]|status`

## 每日流程（cron 做的事）

1. `discover` — 扫描所有源，重大事故落到 `staging/`
2. 对每个 staging 条目**读 `raw/` 原文**、重写 `README.md`（中文六段式结构）
3. `publish` — 建分支、提交、推送、开 PR、成功后清 staging
4. `recheck` — 比对已归档报告是否更新，变了开 `update:` PR

**硬性约束**：严禁手工 push 到 main；严禁绕过脚本 git push；时长一律用分钟；C 级条目必须明写「厂商未披露根因」；分析段以 `> 解读：` 开头，引用保留英文原文 + 中文翻译。

## 加一个新厂商源

返回的 candidate dict 契约（缺字段会让 `stage_item` 报错）：

```python
{"source": "<内部名>", "vendor": "<厂商显示名>", "key": "<幂等键>",
 "title": str, "start": datetime|None, "end": datetime|None,
 "duration_minutes": int|None, "severity": "major"|"minor", "products": [str],
 "official_report_url": str, "report_kind": str, "is_major": bool,
 "raw_url": str, "raw_ext": "html"|"json"|"pdf",
 # 可选："slug_hint": str（ASCII 目录名）, "tier_hint": "C", "apple_fingerprint": str
}
```

分级由 `cmd_discover` 决定：`TIER_A_SOURCES` → A；`TIER_C_SOURCES` → C；否则 B（且需 `significance() >= GI_TIER_B_MIN_SIG`）。
**要用别的分级就给 `tier_hint`**（`c.get("tier_hint") or ...`，已是现成通道）。

要点：

- `is_major` 是唯一入口闸门；不写等于永不收录
- 时长**刻意不进评分**（状态页时长噪声大），靠关键词 + 受影响面
- 目录名走 ASCII：默认取 title 的 45 字符，中文标题会被 `slugify` 保留汉字且易截断 → 给 `slug_hint`
- `recheck: true` 只给「报告页 URL 独属于单起事件」的源；共享页（Statuspage、Azure 历史页、Apple 端点）一律不走整页 hash

各厂商源的具体写法与坑见 `references/vendor-source-recipes.md`。

## 补录单起事故

不要手搓 JSON：写个临时脚本 import `pipeline` 调 `fetch_*()` + `stage_item()`，产出才和既有条目同构。完整步骤见 `references/manual-archive-recipe.md`。

关键点：
- staging 后**必读** `meta.json`，按需补 `notes` / `incident_ids` / `revision`，再 `build_facts_md` / `build_sources_md` 重生成（facts 不会自动更新）
- `state.json` 手动记 `seen[key]`，否则明天会重复收录
- 一手来源之外的引文（厂商撤稿后的存档）必须单独文件 + 文件头声明「非一手抓取」

## 验证（不能只看返回码）

```bash
# 1. 隔离工作区跑全量 discover，确认新源真被扫到（不污染真实 state）
mkdir -p /tmp/gi && GI_WORKSPACE=/tmp/gi python3 pipeline.py discover
# 2. 单源自测：打印 tier/sig/duration/slug
python3 -c "import pipeline as P; c=P.fetch_xxx()[0]; print(P.significance(c), P.build_slug(c))"
# 3. 复查幂等：真跑完再跑一次，必须是「变更 0 个」
python3 pipeline.py recheck --dry
# 4. 合并后读回 main（API）核对 meta/INDEX/raw_files，而不是信任 merge 返回码
```

## 敏感信息

- **仓库里的 `src/pipeline.py` 是快照，不是符号链接**：以 `/root/global_incidents/pipeline.py` 为准，改完必须 `cp` 到 `repo/src/pipeline.py` 并提交，否则公开副本会默默过期。库里不能放 symlink——`git checkout -B main origin/main` 会把它覆盖掉
- pipeline 从 `GITHUB_TOKEN`/`GH_TOKEN` 环境变量或 `GI_TOKEN_FILE` 指定的文件（默认 `/root/.hermes/.env`）读 token，**文件里没有任何密钥**；日志经 `_mask()` 脱敏
- 提交代码到 `src/` 前跑一遍扫描：`github_pat_` / `ghp_` / `x-access-token:<值>@` / `sk-` / 长 base64
- 绝不把 `.env`、`state.json`（含运行痕迹）、`staging/`、`repo/.git` 提交进 `src/`
- PR body、汇报、代码注释里都不出现 token；URL 用 `https://x-access-token:{token}@...` 占位形式

## 坑（都踩过）

1. **`docker-compose` 无关，但 `git` 有关**：`cmd_publish` 结束会把 remote 换回干净 URL；自己手动 commit/push 时也要走 `pipeline.run()` + auth URL，最后换回
2. **`build_facts_md` 曾经把分钟换算成小时** —— 用户明确要求只用分钟，已改，别再改回去
3. **状态页正文 div 定位**：`data-target="#x"` 与 `id="x"` 同名，从按钮切只能切到 div 开头，必须用 `id=` 定位
4. **同一事故挂多条 event**：Apple 用 `messageId`、Azure 用 tracking ID 归并，否则一起事故记成 N 条
5. **`epochEndDate` 可能是历史残留**（早于 startDate），不能直接算时长
6. **Apple 只保留当天事件**：跨日未恢复的条目第二天复查会「已不在端点中」，属正常跳过，不是错误
7. **清理已合并分支不能用 sha 祖先关系判断**：本仓库一律 squash 合并，分支提交不会出现在 main 的祖先链上（`merge-base --is-ancestor` 会误判为「未合并」）。正确做法：`GET /pulls?state=all&head=<owner>:<branch>` 看关联 PR 的 `merged_at` 非空，再 `DELETE /git/refs/heads/<branch>`。分支删除后本地 `git remote prune origin` 清掉残留的 remote-tracking ref
