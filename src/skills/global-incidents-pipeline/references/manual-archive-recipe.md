# 补录单起事故（完整步骤）

场景：用户说「某天某厂商出了起事故，查一下并归档」。

## 1. 先查清事实，别急着写

按可信度排序取证：

1. 厂商一手源（状态页 / 历史页 / 状态端点 / PIR）
2. 厂商第二次发布（博客、post-mortem RSS）
3. 第三方存档（OutageDeck / NiceCloud 之类会逐字镜像官方更新）——**只能当旁证**
4. 媒体报道——只用来定位线索，不作为事实来源

厂商常在事故结束后**撤下实时更新**（Apple 会改写、Azure 会清空 RSS、页面只剩两段话）。这种情况下必须：

- 一手可查的部分（状态历史页条目、tracking ID、起止时间）照录
- 撤稿部分用第三方存档的**逐字引文**，单独存一个 raw 文件，文件头写明「非一手抓取 + 存档链接」

时长一律换算成分钟（`17:30Z → 04:30Z` = 660 分钟）。

## 2. 用脚本落到 staging

不要手写 meta.json。写个临时脚本：

```python
import json, shutil, hashlib, sys
sys.path.insert(0, "/root/global_incidents")
import pipeline as P

state = P.load_state()
cands = P.fetch_xxx()                      # 用对应厂商的 fetcher
c = [x for x in cands if "<厂商ID>" in x.get("incident_ids", [])][0]
c["tier"] = "C"                           # 按分级制度人工定
c["significance"] = P.significance(c)
c["slug_hint"] = "storage-multi-region-failure"   # 官方标题会被截断时给个干净的
item = P.stage_item(c, state) or (P.STAGING / P.build_slug(c))

# 追加额外证据文件 → 同步写进 meta.raw_files
# meta["revision"] = 1; meta["notes"] = "..."; meta["incident_ids"] = ["<ID>"]
state.setdefault("seen", {})[c["key"]] = P.NOW.isoformat()
P.save_state(state)
```

## 3. 写 README（六段式）

```
# <厂商> — <事故名>
## 一句话结论
## 时间线（UTC）
## 影响面 / 受影响服务
## 根因（厂商口径）
## 技术要点        → 以 "> 解读：" 开头，标明厂商未确认
## 与我们相关的启示  → 以 "> 解读：" 开头
## 原始报告
```

规则：
- 厂商没说根因就写「厂商未披露根因」，禁止推测填补
- 引用保留英文原文 + 中文翻译
- 基于「进行中」数据的推断必须标注采集时刻（后续修订可能推翻它）
- 第三方统计口径矛盾时（如区域数 35/37/58）宁可不写数字，只写官方表述
- 分级依据写清：C = 按政策应发报告却没发

## 4. 重生成 facts / sources

`stage_item` 之后改过 meta 的，必须重跑 `build_facts_md` / `build_sources_md`：

```python
cand = {"vendor": meta["vendor"], "title": meta["title"],
        "start": datetime.fromisoformat(meta["start_utc"]),
        "end": datetime.fromisoformat(meta["end_utc"]) if meta.get("end_utc") else None,
        "duration_minutes": meta["duration_minutes"],
        "products": meta["affected_products"], "report_kind": meta["official_report_kind"],
        "official_report_url": meta["official_report_url"], "source": meta["detected_by"]}
(item/"facts.md").write_text(P.build_facts_md(cand, meta["raw_files"]), "utf-8")
(item/"sources.md").write_text(P.build_sources_md(cand, meta["raw_files"]), "utf-8")
```

## 5. 发布 + 合并 + 复位

```bash
cd /root/global_incidents && python3 pipeline.py publish     # 建分支 + 开 PR
```

合并（用户明确说「直接合并」时才做）：

```bash
curl -sS -X PUT -H "Authorization: Bearer $TOK" \
  "https://api.github.com/repos/<owner>/<repo>/pulls/<N>/merge" \
  -d '{"merge_method":"squash","commit_title":"..."}'
```

合并后必须**读回 main 核对**（contents API 看 meta / INDEX / raw_files），不要只看 merge 返回码。

最后把本地仓库切回 main：`git fetch` → `checkout -B main origin/main` → `pull --ff-only`，remote 换回干净 URL。

## 6. 收尾核对

- `state.json` 里有这条 key → 明天不会重复收录
- `staging/` 已清空
- `recheck --dry` 报「变更 0 个」→ 没有假 PR
- 项目的 `README.md` 若因新增能力而变化，已同步
