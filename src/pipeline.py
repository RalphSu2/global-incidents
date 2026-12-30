#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全球互联网可靠性事故 · 原始报告采集管道

用法:
  pipeline.py discover   # 扫描各厂商源，把新的重大事故原始报告落到 staging/
  pipeline.py publish    # 把 staging/ 里的 item 提交为分支并发起 PR
  pipeline.py status     # 查看 staging / state 概况

设计原则:
  - 只处理「厂商自己发布了正式报告」或「时长/影响面达到重大阈值」的事故
  - 原始报告文件（PDF/HTML/JSON）必须原样落盘, 不改写
  - 幂等: state.json 记录已见 incident key, 重复运行不重复出 item
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from html import unescape as html_unescape
from pathlib import Path
from zoneinfo import ZoneInfo

# ---------------------------------------------------------------- 配置

WORKSPACE = Path(os.environ.get("GI_WORKSPACE", "/root/global_incidents"))
REPO_DIR = WORKSPACE / "repo"
STAGING = WORKSPACE / "staging"
STATE_PATH = WORKSPACE / "state.json"

REPO_SLUG = os.environ.get("GI_REPO", "ralphsu2/global-incidents")
BASE_BRANCH = os.environ.get("GI_BASE_BRANCH", "main")

UA = "Mozilla/5.0 (X11; Linux x86_64) incident-harvester/1.0"
TIMEOUT = 40

# 重大事故判定阈值
MAJOR_MIN_DURATION_MIN = int(os.environ.get("GI_MAJOR_MIN_MINUTES", "60"))
MAJOR_MIN_PRODUCTS = int(os.environ.get("GI_MAJOR_MIN_PRODUCTS", "5"))

# 只看最近 N 天内开始的事故，避免首跑灌入多年历史。
LOOKBACK_DAYS = int(os.environ.get("GI_LOOKBACK_DAYS", "45"))

# 单轮最多发布几条（防止 PR 过肥）；A 级优先，其余顺延
MAX_ITEMS_PER_RUN = int(os.environ.get("GI_MAX_ITEMS", "5"))

# A 级 = 厂商发布了正式技术报告（PIR / PES / Post-Mortem / 官方 incident report）
TIER_A_SOURCES = {"aws_pes", "azure_pir", "google_cloud", "cloudflare_blog"}

# C 级 = 厂商确认了故障但从不发布技术报告。条目照样保留：
# 把「谁不给报告」变成可统计的事实，避免事故从公共记录里消失。
TIER_C_SOURCES = {"apple_status"}

# 报告页 URL 独属于单起事件、可安全做内容比对的源（用于定期复查）
RECHECKABLE_SOURCES = {"google_cloud", "aws_pes", "cloudflare_blog"}

NOW = datetime.now(timezone.utc)


# ---------------------------------------------------------------- 工具

def log(msg: str) -> None:
    print(f"[{datetime.now(timezone.utc):%H:%M:%S}] {msg}", flush=True)


def http_get(url: str, *, retries: int = 3) -> bytes:
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            if attempt < retries - 1:
                continue
    raise RuntimeError(f"GET failed {url}: {last}")


def http_get_text(url: str) -> str:
    return http_get(url).decode("utf-8", "ignore")


def slugify(text: str, maxlen: int = 60) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", text).strip("-")
    return text[:maxlen] or "incident"


def parse_dt(value: str) -> datetime | None:
    if not value:
        return None
    v = value.strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f%z",
                "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d",
                "%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%m/%d/%Y"):
        try:
            src = v.replace("Z", "+0000") if fmt.endswith("%z") else v
            dt = datetime.strptime(src, fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    # RFC822 (RSS)
    try:
        from email.utils import parsedate_to_datetime
        dt = parsedate_to_datetime(value)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:  # noqa: BLE001
        return None


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text("utf-8"))
        except json.JSONDecodeError:
            pass
    return {"seen": {}, "last_run": None}


def save_state(state: dict) -> None:
    state["last_run"] = NOW.isoformat()
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), "utf-8")


def existing_repo_slugs() -> set[str]:
    """已进入仓库的 item 目录名，用于跨机器幂等去重。"""
    inc = REPO_DIR / "incidents"
    if not inc.is_dir():
        return set()
    return {p.name for p in inc.iterdir() if p.is_dir()}


# ---------------------------------------------------------------- 源: Google Cloud

def fetch_google() -> list[dict]:
    """status.cloud.google.com/incidents.json — 结构化，质量最高。"""
    data = json.loads(http_get_text("https://status.cloud.google.com/incidents.json"))
    out = []
    for inc in data:
        begin = parse_dt(inc.get("begin", ""))
        end = parse_dt(inc.get("end", "")) if inc.get("end") else None
        dur = int((end - begin).total_seconds() // 60) if begin and end else None
        products = inc.get("affected_products") or []
        severity = (inc.get("severity") or "").lower()
        is_major = bool(
            (dur is not None and dur >= MAJOR_MIN_DURATION_MIN and len(products) >= MAJOR_MIN_PRODUCTS)
            or severity in ("high", "critical")
        )
        out.append({
            "source": "google_cloud",
            "vendor": "Google Cloud",
            "key": f"gcp:{inc.get('id')}",
            "title": inc.get("external_desc", "")[:300],
            "start": begin,
            "end": end,
            "duration_minutes": dur,
            "severity": severity or "unknown",
            "products": [p.get("title") or p.get("id") for p in products if isinstance(p, dict)][:40],
            "official_report_url": _absolute("https://status.cloud.google.com/", inc.get("uri", "")),
            "report_kind": "Google Cloud Incident Report (厂商官方)",
            "is_major": is_major,
            "raw_url": _absolute("https://status.cloud.google.com/", inc.get("uri", "")),
            "raw_ext": "html",
        })
    return out


def _absolute(base: str, path: str) -> str:
    if not path:
        return ""
    if path.startswith(("http://", "https://")):
        return path
    return base.rstrip("/") + "/" + path.lstrip("/")


# ---------------------------------------------------------------- 源: Cloudflare

def fetch_cloudflare_status() -> list[dict]:
    """Cloudflare 状态页 RSS — 多为局部降级，需自筛。"""
    xml = http_get_text("https://www.cloudflarestatus.com/api/v3/incidents.rss")
    out = []
    for raw in re.findall(r"<item>(.*?)</item>", xml, re.S):
        title = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", raw, re.S)
        link = re.search(r"<link>(.*?)</link>", raw, re.S)
        pub = re.search(r"<pubDate>(.*?)</pubDate>", raw, re.S)
        desc = re.search(r"<description>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</description>", raw, re.S)
        t = (title.group(1) if title else "").strip()
        if not t:
            continue
        start = parse_dt(pub.group(1)) if pub else None
        body = (desc.group(1) if desc else "") or ""
        is_major = bool(re.search(r"major outage|full outage|critical", body, re.I))
        out.append({
            "source": "cloudflare_status",
            "vendor": "Cloudflare",
            "key": "cf-status:" + hashlib.sha1(f"{t}|{start}".encode()).hexdigest()[:16],
            "title": t,
            "start": start,
            "end": None,
            "duration_minutes": None,
            "severity": "major" if is_major else "minor",
            "products": [],
            "official_report_url": (link.group(1).strip() if link else ""),
            "report_kind": "Cloudflare Status 事件页",
            "is_major": is_major,
            "raw_url": (link.group(1).strip() if link else ""),
            "raw_ext": "html",
        })
    return out


def fetch_cloudflare_blog() -> list[dict]:
    """Cloudflare 博客 post-mortem 标签 — 业界最详细的厂商复盘。"""
    xml = http_get_text("https://blog.cloudflare.com/tag/post-mortem/rss/")
    out = []
    for raw in re.findall(r"<item>(.*?)</item>", xml, re.S):
        title = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", raw, re.S)
        link = re.search(r"<link>(.*?)</link>", raw, re.S)
        pub = re.search(r"<pubDate>(.*?)</pubDate>", raw, re.S)
        t = (title.group(1) if title else "").strip()
        if not t:
            continue
        start = parse_dt(pub.group(1)) if pub else None
        out.append({
            "source": "cloudflare_blog",
            "vendor": "Cloudflare",
            "key": "cf-blog:" + hashlib.sha1(t.encode()).hexdigest()[:16],
            "title": t,
            "start": start,
            "end": None,
            "duration_minutes": None,
            "severity": "major",
            "products": [],
            "official_report_url": (link.group(1).strip() if link else ""),
            "report_kind": "Cloudflare 官方 Post-Mortem 博客",
            "is_major": True,  # 厂商愿意出复盘 = 重大
            "raw_url": (link.group(1).strip() if link else ""),
            "raw_ext": "html",
        })
    return out


# ---------------------------------------------------------------- 源: AWS

def fetch_aws_pes() -> list[dict]:
    """
    AWS Post-Event Summaries 列表。
    AWS 只在影响面极大时才发 PES，因此**出现新条目即视为重大**。
    注意：整个页面是 JSON 转义过的 HTML 字符串，须先反转义。
    """
    html = http_get_text("https://aws.amazon.com/premiumsupport/technology/pes/")
    html = html.replace('\\"', '"').replace("\\n", "\n").replace("\\/", "/")
    out, seen = [], set()
    anchor = re.compile(r'<a href="(?P<href>[^"]*?/message/[^"]+)"[^>]*>(?P<title>[^<]{5,200})</a>', re.S)
    date_re = re.compile(r"(January|February|March|April|May|June|July|August|September|October|November|December)"
                         r"\s+\d{1,2},\s+\d{4}")
    for m in anchor.finditer(html):
        href = m.group("href")
        if href.startswith("/"):
            href = "https://aws.amazon.com" + href
        title = re.sub(r"\s+", " ", m.group("title")).strip()
        # 日期在 </a> 之后的同一 <li> 内，取后 200 字符找
        tail = html[m.end():m.end() + 200]
        dm = date_re.search(tail)
        date_txt = dm.group(0) if dm else ""
        key = "aws-pes:" + hashlib.sha1(href.encode()).hexdigest()[:16]
        if key in seen:
            continue
        seen.add(key)
        start = parse_dt(date_txt) if date_txt else None
        out.append({
            "source": "aws_pes",
            "vendor": "AWS",
            "key": key,
            "title": title,
            "start": start,
            "end": None,
            "duration_minutes": None,
            "severity": "major",
            "products": [],
            "official_report_url": href,
            "report_kind": "AWS Post-Event Summary (PES)",
            "is_major": True,
            "raw_url": href,
            "raw_ext": "html",
        })
    return out


# ---------------------------------------------------------------- 源: Azure

def fetch_azure_pir() -> list[dict]:
    """
    Azure 状态历史页。只对 Scenario 1（多服务/多区域）事件公开 PIR，
    因此**出现 PIR 即视为重大**。
    结构: <span class="hide-text">09/30/2026</span> ...
          <div class="col-md-8 incident-history-title">Post Incident Review (PIR) – …</div>
          <div class="col-md-3 incident-history-tracking-id">Tracking ID: 7Q30-010</div>
    """
    html = http_get_text("https://azure.status.microsoft/en-us/status/history/")
    out, seen = [], set()
    pattern = re.compile(
        r'<span class="hide-text">(?P<date>[^<]+)</span>\s*'
        r'<div class="col-md-8 incident-history-title">\s*'
        r'(?P<title>Post Incident Review \(PIR\).*?)\s*</div>'
        r'(?:\s*<div class="col-md-3 incident-history-tracking-id">\s*'
        r'Tracking ID:\s*(?P<tid>[^<]+)</div>)?',
        re.S,
    )
    for m in pattern.finditer(html):
        date_txt = m.group("date").strip()
        title = re.sub(r"\s+", " ", m.group("title")).strip()
        tid = (m.group("tid") or "").strip()
        key = "azure-pir:" + hashlib.sha1(title.encode()).hexdigest()[:16]
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "source": "azure_pir",
            "vendor": "Microsoft Azure",
            "key": key,
            "title": title[:300],
            "start": parse_dt(date_txt),
            "end": None,
            "duration_minutes": None,
            "severity": "major",
            "products": [],
            "incident_ids": [tid] if tid else [],
            "official_report_url": "https://azure.status.microsoft/en-us/status/history/",
            "report_kind": f"Azure Post Incident Review (PIR){' · ' + tid if tid else ''}",
            "is_major": True,
            "raw_url": "https://azure.status.microsoft/en-us/status/history/",
            "raw_ext": "html",
        })
    return out


# ------------------------------------------------- 源: Azure 状态历史（非 PIR）

AZURE_HISTORY_URL = "https://azure.status.microsoft/en-us/status/history/"

AZURE_MONTHS = {name: i for i, name in enumerate(
    ("January", "February", "March", "April", "May", "June",
     "July", "August", "September", "October", "November", "December"), 1)}

AZURE_UTC_RE = re.compile(r"(\d{1,2}):(\d{2})\s*UTC\s+on\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})")

AZURE_HIST_ITEM_RE = re.compile(
    r'<span class="hide-text">(?P<date>[^<]+)</span>\s*'
    r'<div class="col-md-8 incident-history-title">\s*(?P<title>.*?)\s*</div>'
    r'(?:\s*<div class="col-md-3 incident-history-tracking-id">\s*'
    r'Tracking ID:\s*(?P<tid>[^<]+)</div>)?', re.S)

# Scenario 1（多区域/多服务）按 Azure 自己的政策必须发 PIR；没发就是「欠一份报告」
AZURE_SCENARIO1_RE = re.compile(
    r"multiple regions|multiple Azure regions|across multiple regions|multiple services",
    re.I)


def _strip_tags(html_text: str) -> str:
    t = re.sub(r"<(script|style).*?</\1>", " ", html_text, flags=re.S | re.I)
    t = re.sub(r"<br\s*/?>", "\n", t, flags=re.I)
    t = re.sub(r"</(p|div|li|h\d)>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html_unescape(t)
    return re.sub(r"[ \t]+", " ", t)


def _azure_stamps(text: str) -> list[datetime]:
    """从官方叙述里抽 "17:30 UTC on 13 December 2026" 这类时刻，升序去重。"""
    out = set()
    for hh, mm, day, mon, year in AZURE_UTC_RE.findall(text):
        mo = AZURE_MONTHS.get(mon.capitalize())
        if not mo:
            continue
        try:
            out.add(datetime(int(year), mo, int(day), int(hh), int(mm), tzinfo=timezone.utc))
        except ValueError:
            continue
    return sorted(out)


def fetch_azure_status() -> list[dict]:
    """
    Azure 状态历史页里的**非 PIR** 条目。

    为什么必须有这个源：PIR 是事后数天才发的，多区域事件也可能一直不发。
    只盯 PIR 时，事故发生的当天 Azure 对整个管道完全隐形 —— 实测 2026-12-13 的
    Azure Storage 多区域故障（YG6T-SK8，660 分钟、13 项服务、几十个区域）
    就因此在每日扫描里被漏掉了，直到若干天后 PIR 出现才可能被看到。

    时长从官方叙述里的 UTC 时刻估算（取最早、最晚两个）：
    "Between approximately 17:30 UTC on 13 December 2026 and 04:30 UTC on 14 December 2026"。
    估不出时长时靠「多区域/多服务」+ 严重性关键词兜底，避免又漏。

    局限：同一 tracking ID 若后续补发 PIR，会由 fetch_azure_pir 作为**新条目**（A 级）
    出现，需要人工比对合并 —— 宁可多一条，也不能静默丢掉 PIR。
    """
    html = http_get_text(AZURE_HISTORY_URL)

    # 每个条目的正文：按钮的 data-target 和正文 div 的 id 带同一个名字，
    # 必须用 div 的 id 定位，否则从按钮切会只切到 div 的开头（差一个锚点）。
    div_starts = {m.group(1): m.start() for m in
                  re.finditer(r'id="incident-history-collapse-([A-Za-z0-9\-]+)"', html)}
    positions = sorted(div_starts.values())
    bodies: dict[str, str] = {}
    for name, pos in div_starts.items():
        end = next((p for p in positions if p > pos), len(html))
        bodies[name] = html[pos:end]

    out, seen = [], set()
    for m in AZURE_HIST_ITEM_RE.finditer(html):
        title = re.sub(r"\s+", " ", _strip_tags(m.group("title"))).strip()
        if not title or title.startswith("Post Incident Review (PIR)"):
            continue                      # PIR 归 fetch_azure_pir（A 级）
        tid = (m.group("tid") or "").strip()
        body = _strip_tags(bodies.get(tid, ""))

        stamps = _azure_stamps(body)
        start = stamps[0] if stamps else parse_dt(m.group("date"))
        if not start:
            continue
        end = stamps[-1] if len(stamps) > 1 and stamps[-1] > start else None
        dur = int((end - start).total_seconds() // 60) if end else None

        text = f"{title} {body}"
        severe = bool(re.search(r"unavailable|not accessible|failures?|outage|unable to|degrad",
                                text, re.I))
        scenario1 = bool(AZURE_SCENARIO1_RE.search(text))
        is_major = bool((dur is not None and dur >= MAJOR_MIN_DURATION_MIN and severe)
                        or (scenario1 and severe))

        key = ("azure-hist:" + tid) if tid else \
              "azure-hist:" + hashlib.sha1(title.encode()).hexdigest()[:16]
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "source": "azure_status",
            "vendor": "Microsoft Azure",
            "key": key,
            "title": title[:300],
            "start": start,
            "end": end,
            "duration_minutes": dur,
            "severity": "major" if is_major else "minor",
            "products": [],
            "incident_ids": [tid] if tid else [],
            "official_report_url": AZURE_HISTORY_URL,
            "report_kind": f"Azure 状态历史页事故记录（未发布 PIR）{' · ' + tid if tid else ''}",
            "is_major": is_major,
            "raw_url": AZURE_HISTORY_URL,
            "raw_ext": "html",
            # 多区域/多服务 = Azure 的 Scenario 1，按政策必须发 PIR；没发就是欠报告 → C 级
            "tier_hint": "C" if scenario1 else None,
        })
    return out



def fetch_aws_status() -> list[dict]:
    """AWS Health Dashboard 全量 RSS — 覆盖持续中的事件（PES 只有事后报告）。"""
    xml = http_get_text("https://status.aws.amazon.com/rss/all.rss")
    out = []
    for raw in re.findall(r"<item>(.*?)</item>", xml, re.S):
        title = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", raw, re.S)
        link = re.search(r"<link>(.*?)</link>", raw, re.S)
        pub = re.search(r"<pubDate>(.*?)</pubDate>", raw, re.S)
        desc = re.search(r"<description>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</description>", raw, re.S)
        t = re.sub(r"\s+", " ", (title.group(1) if title else "")).strip()
        if not t:
            continue
        start = parse_dt(pub.group(1)) if pub else None
        body = (desc.group(1) if desc else "") or ""
        is_major = bool(re.search(r"increased error|elevated error|degrad|impaired|disruption", body + t, re.I))
        out.append({
            "source": "aws_status",
            "vendor": "AWS",
            "key": "aws-status:" + hashlib.sha1(f"{t}|{start}".encode()).hexdigest()[:16],
            "title": t[:300],
            "start": start,
            "end": None,
            "duration_minutes": None,
            "severity": "major" if is_major else "minor",
            "products": [],
            "official_report_url": (link.group(1).strip() if link else "https://health.aws.amazon.com/health/status"),
            "report_kind": "AWS Health Dashboard 事件",
            "is_major": is_major,
            "raw_url": (link.group(1).strip() if link else "https://status.aws.amazon.com/rss/all.rss"),
            "raw_ext": "html",
        })
    return out


# ---------------------------------------------------------------- 源: Statuspage 系

STATUSPAGE_TARGETS = [
    ("GitHub", "https://www.githubstatus.com/history.rss"),
    ("Atlassian", "https://status.atlassian.com/history.rss"),
    ("OpenAI", "https://status.openai.com/history.rss"),
    ("Anthropic (Claude)", "https://status.claude.com/history.rss"),
    ("Zoom", "https://status.zoom.us/history.rss"),
    ("Datadog", "https://status.datadoghq.com/history.rss"),
]


MAINTENANCE_RE = re.compile(
    r"scheduled maintenance|maintenance window|maintenance has been completed|"
    r"planned maintenance|will be performing maintenance", re.I)


def _sp_timestamps(body: str, anchor_year: int) -> list[datetime]:
    """
    Statuspage 的 description 形如（已 HTML 转义）:
      &lt;small&gt;Nov &lt;var data-var=&apos;date&apos;&gt;13&lt;/var&gt;,
      &lt;var data-var=&apos;time&apos;&gt;18:29&lt;/var&gt; UTC&lt;/small&gt;
    剥壳后为 "Nov 13, 18:29 UTC"，无年份 —— 用 pubDate 的年份补，并处理跨年。
    """
    raw = html_unescape(body)
    stamps: list[datetime] = []
    for inner in re.findall(r"<small>(.*?)</small>", raw, re.S):
        txt = re.sub(r"<[^>]+>", "", inner)          # 去掉 <var> 等标签
        txt = re.sub(r"\s+", " ", txt).strip()
        m = re.match(r"([A-Za-z]{3})[a-z]* (\d{1,2}), (\d{1,2}):(\d{2})(?::(\d{2}))?\s*UTC", txt)
        if not m:
            continue
        mon, day, hh, mm, ss = m.group(1)[:3], *m.group(2, 3, 4, 5)
        try:
            dt = datetime.strptime(f"{mon} {day} {anchor_year} {hh}:{mm}", "%b %d %Y %H:%M")
        except ValueError:
            continue
        dt = dt.replace(tzinfo=timezone.utc, second=int(ss or 0))
        stamps.append(dt)
    return stamps


def make_statuspage_fetcher(vendor: str, url: str):
    """Statuspage.io history.rss 通用适配器。"""
    vslug = slugify(vendor, 20)

    def _fetch() -> list[dict]:
        xml = http_get_text(url)
        out = []
        for raw in re.findall(r"<item>(.*?)</item>", xml, re.S):
            title = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", raw, re.S)
            link = re.search(r"<link>(.*?)</link>", raw, re.S)
            desc = re.search(r"<description>(.*?)</description>", raw, re.S)
            pub = re.search(r"<pubDate>(.*?)</pubDate>", raw, re.S)
            mid = re.search(r"<maintenanceEndDate>(.*?)</maintenanceEndDate>", raw, re.S)

            t = re.sub(r"\s+", " ", html_unescape(title.group(1) if title else "")).strip()
            if not t:
                continue
            # 计划性维护不算事故
            body = desc.group(1) if desc else ""
            if MAINTENANCE_RE.search(t) or MAINTENANCE_RE.search(html_unescape(body)):
                continue

            pub_dt = parse_dt(pub.group(1)) if pub else None
            year = pub_dt.year if pub_dt else NOW.year
            stamps = _sp_timestamps(body, year)
            # 跨年修正：时间戳晚于 pubDate 一天以上，说明属于上一年
            fixed = []
            for s in stamps:
                if pub_dt and s > pub_dt + timedelta(days=1):
                    s = s.replace(year=s.year - 1)
                fixed.append(s)
            stamps = sorted(fixed)

            start = stamps[0] if stamps else pub_dt
            end = pub_dt or (stamps[-1] if len(stamps) > 1 else None)
            dur = int((end - start).total_seconds() // 60) if start and end and end > start else None

            text = html_unescape(t) + " " + html_unescape(body)
            severe = bool(re.search(
                r"\boutage\b|hard down|fully down|unavailable|not accessible|is down", text, re.I))
            # 重大：有可算时长，且(出现 outage 类词 或 持续 ≥3h)
            is_major = bool(dur is not None and dur >= MAJOR_MIN_DURATION_MIN
                            and (severe or dur >= 180))

            out.append({
                "source": f"statuspage:{vslug}",
                "vendor": vendor,
                "key": f"sp-{vslug}:" + hashlib.sha1(f"{t}|{start}".encode()).hexdigest()[:16],
                "title": t[:300],
                "start": start,
                "end": end if not mid else (parse_dt(mid.group(1)) or end),
                "duration_minutes": dur,
                "severity": "major" if is_major else "minor",
                "products": [],
                "official_report_url": (link.group(1).strip() if link else url),
                "report_kind": f"{vendor} 状态页事故记录",
                "is_major": is_major,
                "raw_url": (link.group(1).strip() if link else url),
                "raw_ext": "html",
            })
        return out

    _fetch.__name__ = f"fetch_sp_{vslug.replace('-', '_')}"
    return _fetch


# ---------------------------------------------------------------- 源: Oracle

def fetch_oracle() -> list[dict]:
    """Oracle Cloud 状态事件 — 端点不稳定，失败即跳过。"""
    out = []
    for url in ("https://ocistatus.oraclecloud.com/api/v1/incidents",
                "https://ocistatus.oraclecloud.com/"):
        try:
            txt = http_get_text(url)
        except Exception:  # noqa: BLE001
            continue
        if not txt.strip().startswith(("[", "{")):
            continue
        try:
            data = json.loads(txt)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else data.get("data", [])
        for inc in items[:40]:
            if not isinstance(inc, dict):
                continue
            title = inc.get("incidentName") or inc.get("title") or ""
            if not title:
                continue
            out.append({
                "source": "oracle",
                "vendor": "Oracle Cloud",
                "key": "oci:" + hashlib.sha1(title.encode()).hexdigest()[:16],
                "title": title[:300],
                "start": parse_dt(inc.get("timeStarted", "")),
                "end": parse_dt(inc.get("timeEnded", "")),
                "duration_minutes": None,
                "severity": (inc.get("impact") or "unknown").lower(),
                "products": [],
                "official_report_url": url,
                "report_kind": "Oracle Cloud 事件记录",
                "is_major": "major" in (inc.get("impact") or "").lower(),
                "raw_url": url,
                "raw_ext": "json",
            })
        break
    return out


# ---------------------------------------------------------------- 源: Apple

APPLE_STATUS_JSON = "https://www.apple.com/support/systemstatus/data/system_status_en_US.js"

# 只有确实「挂了」的 statusType 才算事故；Maintenance / Available / Performance 不算
APPLE_OUTAGE_TYPES = {"outage", "issue"}


def _apple_ts(txt: str) -> datetime | None:
    """
    解析 Apple 状态页时间戳，形如 "12/08/2026 16:37 PST"。

    标签不可信：Apple 冬令时写 PST，夏令时有时也照样写 PST。所以不按标签做
    固定偏移，一律解释为「太平洋本地时间」，交给 zoneinfo 处理夏令时，
    避免夏令时期间整体偏 1 小时。出现美东标签时才切到纽约时区。
    """
    if not txt:
        return None
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})\s+(\d{2}):(\d{2})", txt.strip())
    if not m:
        return None
    mon, day, year, hh, mm = (int(x) for x in m.groups())
    tzname = "America/New_York" if re.search(r"\bE[SD]T\b", txt.upper()) else "America/Los_Angeles"
    return datetime(year, mon, day, hh, mm, tzinfo=ZoneInfo(tzname)).astimezone(timezone.utc)


def _apple_event_key(service: str, ev: dict) -> str:
    """同一起事故挂在多个服务上，共用同一个 key（以 messageId 为准）。"""
    start = _apple_ts(ev.get("startDate") or "")
    if not start:
        return ""
    mid = str(ev.get("messageId") or "").strip()
    if mid:
        return f"apple:{mid}:{start:%Y%m%dT%H%M}"
    return "apple:" + hashlib.sha1(f"{service}|{start.isoformat()}".encode()).hexdigest()[:16]


def apple_endpoint_pairs(data: dict) -> list[tuple[str, dict]]:
    """把状态端点展开成 (服务名, event) 列表，只保留真正「挂了」的类型。"""
    pairs = []
    for svc in data.get("services") or []:
        name = (svc.get("serviceName") or "").strip()
        for ev in svc.get("events") or []:
            if (ev.get("statusType") or "").strip().lower() in APPLE_OUTAGE_TYPES:
                pairs.append((name, ev))
    return pairs


def apple_group(pairs: list[tuple[str, dict]], key: str) -> list[tuple[str, dict]]:
    """取出属于某一 key 的全部 (服务, event)。"""
    if not key:
        return []
    return [(n, e) for n, e in pairs if _apple_event_key(n, e) == key]


# 参与指纹比对的字段：只取会改变结论的（服务名另算）
APPLE_FP_FIELDS = ("statusType", "startDate", "epochEndDate", "message")


def apple_fingerprint(pairs: list[tuple[str, dict]]) -> str:
    """
    单起 Apple 事故的内容指纹。

    刻意不含 `datePosted` —— 那只是 Apple 重申同一条记录的时间戳，含进来会造成假阳性。
    """
    canon = sorted(
        [name] + [str(ev.get(f) or "") for f in APPLE_FP_FIELDS]
        for name, ev in pairs
    )
    return hashlib.sha256(json.dumps(canon, ensure_ascii=False).encode()).hexdigest()


def apple_summary(pairs: list[tuple[str, dict]]) -> dict:
    """从 group 提炼结论性字段：起止、时长、服务清单、官方措辞、是否仍未恢复。"""
    products = sorted({n for n, _ in pairs if n})
    starts = [s for s in (_apple_ts(e.get("startDate") or "") for _, e in pairs) if s]
    start = min(starts) if starts else None
    ends: list[datetime] = []
    ongoing = False
    for _, ev in pairs:
        ep = ev.get("epochEndDate")
        end = datetime.fromtimestamp(int(ep) / 1000, timezone.utc) if ep else None
        if end and start and end > start:
            ends.append(end)
        else:
            # 缺失 = 未恢复；早于 startDate = 历史残留，同样不能当作已恢复
            ongoing = True
    end = None if (ongoing or not ends) else max(ends)
    dur = int(((end or NOW) - start).total_seconds() // 60) if start else None
    msgs = {n: (ev.get("message") or "").strip() for n, ev in pairs}
    return {"products": products, "start": start, "end": end,
            "duration_minutes": dur, "messages": msgs, "ongoing": ongoing}


def fetch_apple() -> list[dict]:
    """
    Apple 系统状态页（消费侧）—— 唯一的机器可读端点。

    两个必须处理的坑：
    1. **同一 messageId 会挂在多个服务上**：一次事故影响 5 个服务就是 5 条
       event，必须按 messageId 归并，否则一起事故会被记成 5 条。
    2. `epochEndDate` 不可全信：缺失 = 仍未恢复；出现早于 `startDate` 的值 =
       历史残留（Apple TV 实测有过），一律视为「未恢复」，不能用来算时长。

    局限：该端点只保留当天事件，跨日仍未恢复的事故第二天就查不到了，
    结束时间无法自动补记。
    """
    data = json.loads(http_get_text(APPLE_STATUS_JSON))
    pairs_all = apple_endpoint_pairs(data)

    out = []
    for key in sorted({_apple_event_key(n, e) for n, e in pairs_all}):
        if not key:
            continue
        pairs = apple_group(pairs_all, key)
        s = apple_summary(pairs)
        products, start, end, dur = s["products"], s["start"], s["end"], s["duration_minutes"]
        if not start or dur is None:
            continue
        # 多服务同时中招就算重大；单服务但要够久
        is_major = bool(len(products) >= 2 or dur >= MAJOR_MIN_DURATION_MIN)
        out.append({
            "source": "apple_status",
            "vendor": "Apple",
            "key": key,
            "title": f"Apple 多服务故障（Outage）：{'、'.join(products)}"[:300],
            "start": start,
            "end": end,
            "duration_minutes": dur,
            "severity": "major" if is_major else "minor",
            "products": products,
            "official_report_url": "https://www.apple.com/support/systemstatus/",
            "report_kind": "Apple 系统状态页（仅状态记录，无技术说明）",
            "is_major": is_major,
            "raw_url": APPLE_STATUS_JSON,
            "raw_ext": "json",
            # 单起事故的内容指纹（按 messageId 分组算），供复查比对用
            "apple_fingerprint": apple_fingerprint(pairs),
            # 目录名与仓库既有条目保持一致：纯 ASCII，取前 3 个服务，避免被 45 字符截断
            "slug_hint": "outage-" + "-".join(
                re.sub(r"[^a-z0-9]+", "-", p.lower()).strip("-") for p in products[:3]),
        })
    return out


SOURCES = [
    ("Google Cloud", fetch_google),
    ("AWS PES", fetch_aws_pes),
    ("AWS status", fetch_aws_status),
    ("Azure PIR", fetch_azure_pir),
    ("Azure status history", fetch_azure_status),
    ("Cloudflare blog", fetch_cloudflare_blog),
    ("Cloudflare status", fetch_cloudflare_status),
    ("Oracle Cloud", fetch_oracle),
    ("Apple Status", fetch_apple),
] + [(f"Statuspage/{v}", make_statuspage_fetcher(v, u)) for v, u in STATUSPAGE_TARGETS]


# ---------------------------------------------------------------- staging

def stage_item(cand: dict, state: dict) -> Path | None:
    slug = build_slug(cand)
    item_dir = STAGING / slug
    if item_dir.exists():
        return None
    item_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = item_dir / "raw"
    raw_dir.mkdir(exist_ok=True)

    raw_files: list[dict] = []
    url = cand.get("raw_url") or ""
    if url:
        try:
            blob = http_get(url)
            # 若是 PDF 链接或返回 PDF 魔数
            if blob[:4] == b"%PDF":
                ext = "pdf"
            elif cand.get("raw_ext") == "json" or blob[:1] in (b"{", b"["):
                ext = "json"
            else:
                ext = "html"
            name = f"official-report.{ext}"
            (raw_dir / name).write_bytes(blob)
            raw_files.append({
                "file": f"raw/{name}",
                "bytes": len(blob),
                "sha256": hashlib.sha256(blob).hexdigest(),
                "source_url": url,
            })
            log(f"    raw 已保存 {name} ({len(blob)} B)")
        except Exception as e:  # noqa: BLE001
            log(f"    ⚠ raw 下载失败: {e}")
            (raw_dir / "DOWNLOAD_FAILED.txt").write_text(
                f"抓取失败: {e}\n原始链接: {url}\n时间: {NOW.isoformat()}\n", "utf-8")

    text_fp = ""
    if raw_files:
        try:
            p = item_dir / raw_files[-1]["file"]
            text_fp = content_fingerprint(p.read_bytes())
        except Exception:  # noqa: BLE001
            text_fp = ""

    meta = {
        "slug": slug,
        "vendor": cand["vendor"],
        "title": cand["title"],
        "tier": cand.get("tier", "B"),
        "tier_meaning": ("A = 厂商发布了正式技术报告" if cand.get("tier") == "A"
                         else "C = 厂商未发布技术报告，仅有官方声明 / 状态页 / 通报"
                         if cand.get("tier") == "C"
                         else "B = 仅厂商状态页事故记录"),
        "vendor_report_available": cand.get("tier") == "A",
        "incident_ids": cand.get("incident_ids", []),
        "severity_ours": cand["severity"],
        "start_utc": cand["start"].isoformat() if cand.get("start") else None,
        "end_utc": cand["end"].isoformat() if cand.get("end") else None,
        "duration_minutes": cand.get("duration_minutes"),
        "affected_products": cand.get("products", []),
        "official_report_url": cand.get("official_report_url", ""),
        "official_report_kind": cand.get("report_kind", ""),
        # 是否参与每日内容复查：仅"报告页 URL 独属于该事件"的源可安全比对
        # （Azure 的 PIR 挂在共享历史页上，每天都会变，比对无意义）
        "recheck": cand["source"] in RECHECKABLE_SOURCES,
        "text_sha256": text_fp,
        "raw_files": raw_files,
        "captured_at": NOW.isoformat(),
        "detected_by": cand["source"],
        "dedupe_key": cand["key"],
    }
    # Apple 这类「单端点承载多起事故」的源，需要按事件级指纹复查（端点级 hash 会互相污染）
    if cand.get("apple_fingerprint"):
        meta["apple_fingerprint"] = cand["apple_fingerprint"]
    (item_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf-8")

    (item_dir / "sources.md").write_text(build_sources_md(cand, raw_files), "utf-8")
    (item_dir / "facts.md").write_text(build_facts_md(cand, raw_files), "utf-8")
    (item_dir / "README.md").write_text(build_readme_stub(cand, raw_files), "utf-8")
    return item_dir


def build_slug(cand: dict) -> str:
    start = cand.get("start")
    datepart = start.strftime("%Y-%m-%d") if start else NOW.strftime("%Y-%m-%d")
    vendor = slugify(cand["vendor"].replace(" ", "-"), 20)
    title = cand.get("slug_hint") or cand["title"]
    return f"{datepart}-{vendor}-{slugify(title, 45)}"


def build_sources_md(cand: dict, raw_files: list[dict]) -> str:
    lines = ["# 来源", "", "## 一手来源（厂商官方）", ""]
    lines.append(f"- **报告类型**：{cand.get('report_kind', '')}")
    lines.append(f"- **官方链接**：{cand.get('official_report_url') or '—'}")
    lines.append(f"- **采集时间**：{NOW.isoformat()}")
    lines.append(f"- **发现模块**：`{cand['source']}`")
    lines.append("")
    if raw_files:
        lines += ["## 已归档原始文件", "",
                  "| 文件 | 大小 | SHA256 |", "|---|---|---|"]
        for f in raw_files:
            lines.append(f"| `{f['file']}` | {f['bytes']} B | `{f['sha256'][:16]}…` |")
        lines.append("")
    return "\n".join(lines)


def build_facts_md(cand: dict, raw_files: list[dict]) -> str:
    dur = cand.get("duration_minutes")
    dur_txt = f"{dur} 分钟" if dur else "厂商未披露"
    rows = [
        ("厂商 / 机构", cand["vendor"]),
        ("事故名称", cand["title"]),
        ("开始 (UTC)", cand["start"].isoformat() if cand.get("start") else "未披露"),
        ("结束 (UTC)", cand["end"].isoformat() if cand.get("end") else "未披露 / 未恢复"),
        ("持续时间", dur_txt),
        ("影响产品数", str(len(cand.get("products") or [])) if cand.get("products") else "未披露"),
        ("官方报告类型", cand.get("report_kind", "")),
        ("官方报告链接", cand.get("official_report_url") or "—"),
    ]
    if cand.get("products"):
        rows.append(("受影响产品", "、".join(cand["products"][:20])))
    lines = ["# 事故核心事实（机读提取，未加解读）", "",
             "| 项目 | 内容 |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in rows]
    lines.append("")
    lines.append("> ⚠️ 本表由脚本从厂商官方源自动提取，**未做人工核对**。")
    lines.append("")
    return "\n".join(lines)


def build_readme_stub(cand: dict, raw_files: list[dict]) -> str:
    """占位解读稿；由 agent 在此基础上补技术分析。"""
    return "\n".join([
        f"# {cand['vendor']} — {cand['title']}",
        "",
        "> 🚧 **解读稿待补全**（本文件由采集脚本生成的骨架）",
        "",
        "## 一句话结论",
        "",
        "_待补充_",
        "",
        "## 核心事实",
        "",
        "见 [`facts.md`](facts.md)。",
        "",
        "## 根因（厂商口径）",
        "",
        "_待补充_",
        "",
        "## 技术要点",
        "",
        "_待补充_",
        "",
        "## 与我们相关的启示",
        "",
        "_待补充_",
        "",
        "## 原始报告",
        "",
        f"- 官方链接：{cand.get('official_report_url') or '—'}",
    ] + ([f"- 本地归档：`{f['file']}`（SHA256 `{f['sha256'][:16]}…`）" for f in raw_files] or
         ["- 本地归档：_无_"])
      + ["", "见 [`sources.md`](sources.md)。", ""])


# ---------------------------------------------------------------- 命令

SIG_KEYWORDS = [
    (r"major outage|full outage|widespread|global outage|global(y)? (impact|disruption)", 9.0),
    (r"\boutage\b", 6.0),
    (r"\bis down\b|\bdown\b|hard down|unreachable", 5.0),
    (r"unavailable|not accessible|inaccessible|cannot access", 3.5),
    (r"elevated errors?|increased errors?|high error rates?|error rate", 2.5),
    (r"multiple (services|regions|products)|across (all|multiple)", 3.0),
    (r"degrad|latency|delayed|slow|timeout", 1.0),
    (r"unable to (sign ?up|log ?in|login|access|connect)", 1.5),
    # 局部/受限类 —— 通常不是"大事故"，减分
    (r"\blimited\b|partially|partial |for (some|a subset)|subset of", -2.0),
    (r"connector|integration|single (region|service)|one region", -1.0),
]

# Tier B（仅状态页记录）的入库门槛；Tier A 厂商正式报告不受限
TIER_B_MIN_SIGNIFICANCE = float(os.environ.get("GI_TIER_B_MIN_SIG", "3.5"))


def significance(cand: dict) -> float:
    """
    影响显著性：纯关键词 + 受影响产品面 + 是否厂商正式报告。
    刻意不把时长计入 —— 状态页时长受"监控中"状态影响，噪声极大
    （实测有 6 天虚高值），无法作为严重性代理。
    """
    score = 0.0
    text = f"{cand.get('title', '')} {cand.get('report_kind', '')}"
    for pat, pts in SIG_KEYWORDS:
        if re.search(pat, text, re.I):
            score += pts
    score += min(len(cand.get("products") or []), 10) * 0.4
    if cand.get("tier") == "A":
        score += 4.0
    if cand.get("severity") == "major":
        score += 1.0
    return round(score, 2)


def cmd_discover(no_window: bool = False) -> int:
    state = load_state()
    seen = state.setdefault("seen", {})
    known_slugs = existing_repo_slugs()
    STAGING.mkdir(parents=True, exist_ok=True)
    cutoff = NOW - timedelta(days=LOOKBACK_DAYS)

    candidates: list[dict] = []
    for name, fn in SOURCES:
        log(f"扫描 {name} …")
        try:
            cands = fn()
        except Exception as e:  # noqa: BLE001
            log(f"  ✗ {name} 失败: {e}")
            continue
        majors = [c for c in cands if c.get("is_major")]
        # 时间窗口过滤：有明确日期且早于 cutoff 的跳过；无日期的保留（多为近期发布）
        if not no_window:
            in_window = [c for c in majors
                         if c.get("start") is None or c["start"] >= cutoff]
        else:
            in_window = majors
        stale = len(majors) - len(in_window)
        fresh = [c for c in in_window if c["key"] not in seen]
        log(f"  条目 {len(cands)} / 重大 {len(majors)} / 窗口外 {stale} / 新增 {len(fresh)}")
        for c in fresh:
            c["tier"] = c.get("tier_hint") or (
                "A" if c["source"] in TIER_A_SOURCES
                else "C" if c["source"] in TIER_C_SOURCES else "B")
            c["significance"] = significance(c)
            # Tier B（仅状态页）设门槛，避免"某连接器报错"这类噪音进库
            if c["tier"] == "B" and c["significance"] < TIER_B_MIN_SIGNIFICANCE:
                log(f"    · 降级忽略 [{c['significance']:.1f}] {c['title'][:46]}")
                continue
            candidates.append(c)

    # A 级（厂商正式报告）优先；同级按影响显著性排序，再按时间
    candidates.sort(key=lambda c: (0 if c["tier"] == "A" else 1,
                                   -c["significance"],
                                   -(c.get("start").timestamp() if c.get("start") else 0)))
    dropped = max(0, len(candidates) - MAX_ITEMS_PER_RUN)
    if dropped:
        log(f"候选 {len(candidates)} 个，超出单轮上限 {MAX_ITEMS_PER_RUN}，"
            f"本轮发布前 {MAX_ITEMS_PER_RUN} 个，其余顺延到下一轮")
    candidates = candidates[:MAX_ITEMS_PER_RUN]

    all_new: list[dict] = []
    for c in candidates:
        item_dir = stage_item(c, state)
        if item_dir and item_dir.name in known_slugs:
            shutil.rmtree(item_dir, ignore_errors=True)
            log(f"    跳过（仓库已有）{c['title'][:50]}")
            continue
        if item_dir:
            all_new.append({"key": c["key"], "dir": str(item_dir), "tier": c["tier"],
                            "vendor": c["vendor"], "title": c["title"]})
            seen[c["key"]] = NOW.isoformat()

    save_state(state)

    report = WORKSPACE / "last_discover.json"
    report.write_text(json.dumps(
        {"run_at": NOW.isoformat(), "new_items": all_new}, ensure_ascii=False, indent=2), "utf-8")

    log("=" * 60)
    if all_new:
        log(f"发现 {len(all_new)} 个新 item：")
        for it in all_new:
            log(f"  · [{it['vendor']}] {it['title'][:70]}")
            log(f"    → {it['dir']}")
    else:
        log("本轮无新增重大事故（或均已采集过）。")
    return 0


HERMES_ENV = Path(os.environ.get("GI_TOKEN_FILE", "/root/.hermes/.env"))


def load_token() -> str | None:
    """
    读取 GitHub token。先看环境变量，再回落到 /root/.hermes/.env ——
    定时任务跑在全新会话里，不会继承 shell 环境，必须自己读 .env。
    """
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        return tok.strip()
    if HERMES_ENV.exists():
        for line in HERMES_ENV.read_text("utf-8", "ignore").splitlines():
            m = re.match(r"\s*(?:export\s+)?(GITHUB_TOKEN|GH_TOKEN)\s*=\s*(.+)$", line)
            if m:
                val = m.group(2).strip().strip('"').strip("'")
                if val:
                    os.environ["GITHUB_TOKEN"] = val
                    return val
    return None


def cmd_publish() -> int:
    token = load_token()
    if not token:
        log("✗ 缺少 GITHUB_TOKEN / GH_TOKEN —— 无法推送与建 PR。")
        log("  请把 token 写入 /root/.hermes/.env：GITHUB_TOKEN=github_pat_xxx")
        return 2

    items = sorted([p for p in STAGING.iterdir() if p.is_dir()]) if STAGING.is_dir() else []
    if not items:
        log("staging 为空，无内容可发布。")
        return 0

    WORKSPACE.mkdir(parents=True, exist_ok=True)
    auth_url = f"https://x-access-token:{token}@github.com/{REPO_SLUG}.git"

    if not (REPO_DIR / ".git").is_dir():
        if REPO_DIR.exists():
            shutil.rmtree(REPO_DIR)
        log("克隆目标仓库 …")
        run(["git", "clone", "--depth", "1", auth_url, str(REPO_DIR)])

    run(["git", "config", "user.name", "incident-bot"], cwd=REPO_DIR)
    run(["git", "config", "user.email", "incident-bot@users.noreply.github.com"], cwd=REPO_DIR)
    run(["git", "remote", "set-url", "origin", auth_url], cwd=REPO_DIR)
    run(["git", "fetch", "origin", BASE_BRANCH], cwd=REPO_DIR)
    run(["git", "checkout", "-B", BASE_BRANCH, f"origin/{BASE_BRANCH}"], cwd=REPO_DIR)
    run(["git", "pull", "--ff-only", "origin", BASE_BRANCH], cwd=REPO_DIR)

    branch = "incidents/" + NOW.strftime("%Y%m%d-%H%M")
    run(["git", "checkout", "-b", branch], cwd=REPO_DIR)

    inc_root = REPO_DIR / "incidents"
    inc_root.mkdir(exist_ok=True)
    published = []
    for item in items:
        dst = inc_root / item.name
        if dst.exists():
            log(f"  仓库已存在 {item.name}，跳过")
            continue
        shutil.copytree(item, dst)
        published.append(item.name)
        log(f"  + incidents/{item.name}")

    if not published:
        log("没有可发布的新目录。")
        return 0

    write_index(inc_root)
    run(["git", "add", "-A"], cwd=REPO_DIR)
    run(["git", "commit", "-m",
         f"feat(incidents): add {len(published)} incident item(s) {NOW:%Y-%m-%d}"], cwd=REPO_DIR)
    log("推送分支 …")
    run(["git", "push", "-u", "origin", branch, "--force"], cwd=REPO_DIR)
    # 立刻把 remote 换回干净 URL，避免 token 残留在 .git/config
    run(["git", "remote", "set-url", "origin", f"https://github.com/{REPO_SLUG}.git"], cwd=REPO_DIR)

    pr_url = create_pr(token, branch, published, items)
    log(f"✓ PR 已创建: {pr_url}")

    for item in items:
        if item.name in published:
            shutil.rmtree(item, ignore_errors=True)
    return 0


def write_index(inc_root: Path) -> None:
    rows = []
    for d in sorted([p for p in inc_root.iterdir() if p.is_dir()], reverse=True):
        meta_path = d / "meta.json"
        if not meta_path.exists():
            continue
        try:
            m = json.loads(meta_path.read_text("utf-8"))
        except json.JSONDecodeError:
            continue
        dur = m.get("duration_minutes")
        tier = m.get("tier", "?")
        rows.append(
            f"| {m.get('start_utc','')[:10] or '—'} | {tier} | {m.get('vendor','—')} | "
            f"[{m.get('title','—')[:70]}](incidents/{d.name}/) | "
            f"{fmt_duration(dur)} | {m.get('official_report_kind','—')} |"
        )
    body = "\n".join([
        "# 全球互联网可靠性事故 · 原始报告库",
        "",
        "每一条 = 一起重大事故的**原始厂商报告归档 + 中文技术解读**。",
        "",
        "## 收录标准",
        "",
        "**A 级 · 厂商正式技术报告**（优先收录）",
        "",
        "- Microsoft Azure `Post Incident Review (PIR)`（仅 Scenario 1 公开）",
        "- AWS `Post-Event Summary (PES)`",
        "- Google Cloud `Incident Report`（状态页 Incident 页含完整 RCA）",
        "- Cloudflare 官方 Post-Mortem 博客",
        "- **重大安全事件披露（A 级，非服务故障）**：上市公司 `SEC Form 8-K Item 1.05` + 厂商安全博客"
        "（例如 AI 模型代码/权重外泄）。不属服务中断，但保留一手记录",
        "",
        "**B 级 · 厂商状态页事故记录**（需达影响门槛才收录）",
        "",
        f"- 影响评分 ≥ {TIER_B_MIN_SIGNIFICANCE}（outage / down / unavailable / "
        "elevated errors 等关键词 + 受影响面加权）",
        "- 连接器故障、单区域小幅降级、计划性维护不收录",
        "",
        "**C 级 · 厂商未发布技术报告**（仍保留条目）",
        "",
        "- 厂商确认事件存在，但**没有发布** PIR / PES / Post-Mortem 等技术报告",
        "- 条目内容限于：官方声明原文、状态页状态、公开表态、权威报道",
        "- **保留目的**：把「谁不给报告」变成可统计的事实，避免故障从公共记录中消失",
        "- 此类条目的 `README.md` 会明确写「厂商未披露根因」，不做任何推测填补",
        "",
        "## 目录结构",
        "",
        "```",
        "incidents/<日期>-<厂商>-<标题>/",
        "├── README.md     中文解读（根因 / 技术要点 / 启示）",
        "├── facts.md      机读提取的核心事实表（未经人工核对）",
        "├── meta.json     结构化元数据",
        "├── sources.md    一手来源与归档文件校验值",
        "└── raw/          厂商原始报告原样归档（PDF / HTML / JSON）",
        "```",
        "",
        f"## 事故索引（{len(rows)} 条）",
        "",
        "| 日期 | 分级 | 厂商 | 事故 | 时长 | 报告类型 |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
        f"_最后更新：{NOW:%Y-%m-%d %H:%M} UTC_",
        "",
    ])
    (inc_root.parent / "INDEX.md").write_text(body, "utf-8")


def fmt_duration(minutes) -> str:
    """时长统一用「分钟」表示，不做小时换算。"""
    if minutes is None:
        return "—"
    return f"{int(minutes)} min"


def build_pr_body(names: list[str], items: list[Path]) -> str:
    body_lines = [
        f"自动化采集：本次新增 **{len(names)}** 条事故条目。",
        "",
        "## 收录内容",
        "",
        "| 厂商 | 事故 | 时长 | 报告类型 |",
        "|---|---|---|---|",
    ]
    for item in items:
        if item.name not in names:
            continue
        try:
            m = json.loads((item / "meta.json").read_text("utf-8"))
        except Exception:  # noqa: BLE001
            continue
        body_lines.append(
            f"| {m.get('vendor','—')} | {m.get('title','—')[:80]} | "
            f"{fmt_duration(m.get('duration_minutes'))} | {m.get('official_report_kind','—')} |")
    body_lines += [
        "",
        "## 说明",
        "",
        "- 每个条目包含厂商**原始报告文件归档**（`raw/`）、机读事实表（`facts.md`）、结构化元数据（`meta.json`）和中文解读（`README.md`）。",
        "- 时长一律以**分钟**计，取自厂商状态页首末条更新时间的跨度；B 级条目跨度极长时通常是状态页长期挂着，不代表连续中断。",
        "- `facts.md` 由脚本自动提取，**未经人工核对**；`README.md` 解读为主观分析，请以官方原文为准。",
        "- 原始文件保留 SHA256，见各条目 `sources.md`。",
        "",
        "_由每日 10:00 定时任务自动生成。_",
    ]
    return "\n".join(body_lines)


def create_pr(token: str, branch: str, names: list[str], items: list[Path]) -> str:
    import urllib.request as ur

    payload = json.dumps({
        "title": f"incidents: {len(names)} 起新事故档案 {NOW:%Y-%m-%d}",
        "head": branch,
        "base": BASE_BRANCH,
        "body": build_pr_body(names, items),
    }).encode()

    req = ur.Request(
        f"https://api.github.com/repos/{REPO_SLUG}/pulls",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "incident-harvester",
        },
        method="POST",
    )
    try:
        with ur.urlopen(req, timeout=TIMEOUT) as r:
            data = json.loads(r.read().decode())
            return data.get("html_url", "(created)")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:600]
        raise RuntimeError(f"建 PR 失败 HTTP {e.code}: {detail}") from None


def _mask(text: str) -> str:
    """遮蔽日志中的 token，避免泄露。"""
    text = re.sub(r"x-access-token:[^@]+@", "x-access-token:[REDACTED]@", text)
    text = re.sub(r"(ghp_|gho_|ghu_|ghs_|github_pat_)[A-Za-z0-9_]{8,}", r"\1[REDACTED]", text)
    return text


def run(cmd: list[str], cwd: Path | None = None) -> str:
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None,
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(_mask(
            f"命令失败: {' '.join(cmd[:3])}…\n{p.stderr[-800:]}"))
    return p.stdout


# ---------------------------------------------------------------- 定期复查

RECHECK_MAX_AGE_DAYS = int(os.environ.get("GI_RECHECK_DAYS", "180"))
RECHECK_STATE = WORKSPACE / "recheck_state.json"


NOISE_RE = re.compile(r"^[0-9a-f]{16,}$|^[A-Za-z0-9+/=_-]{40,}$|^[\d\s:/\-\.,%~]+$")


def content_fingerprint(blob: bytes) -> str:
    """
    内容指纹：用于判断厂商报告是否真的变了。
    直接比 raw 字节会假阳性 —— 状态页 HTML 里带动态 nonce / CSRF token / 时间戳，
    每次抓取字节都不同。所以对 HTML 先抽文本、滤掉纯数字行与长 token 再哈希。
    PDF 是静态文件，直接用字节哈希。
    """
    if blob[:4] == b"%PDF":
        return hashlib.sha256(blob).hexdigest()
    txt = html_to_text(blob)
    keep = []
    for line in txt.splitlines():
        s = line.strip()
        if not s or NOISE_RE.match(s):
            continue
        if len(s) < 6 and not re.search(r"[\u4e00-\u9fff]", s):
            continue
        keep.append(s)
    return hashlib.sha256("\n".join(keep).encode("utf-8")).hexdigest()


def html_to_text(blob: bytes) -> str:
    """粗粒度 HTML → 纯文本，用于内容比对。"""
    try:
        h = blob.decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return ""
    h = html_unescape(h)
    h = re.sub(r"<script.*?</script>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<style.*?</style>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<[^>]+>", "\n", h)
    lines = [re.sub(r"[ \t\xa0]+", " ", l).strip() for l in h.split("\n")]
    return "\n".join(l for l in lines if l)


def diff_lines(old: str, new: str, limit: int = 40) -> list[str]:
    """返回变更行的可读摘要（新增 / 删除）。"""
    import difflib
    o = old.splitlines()
    n = new.splitlines()
    out = []
    for line in difflib.unified_diff(o, n, lineterm="", n=0):
        if line.startswith(("---", "+++", "@@")):
            continue
        if line.startswith(("+", "-")) and len(line) > 1:
            out.append(line)
        if len(out) >= limit:
            out.append("…（变更过多已截断）")
            break
    return out


def load_recheck_state() -> dict:
    if RECHECK_STATE.exists():
        try:
            return json.loads(RECHECK_STATE.read_text("utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def _apple_archived_pairs(item: Path, meta: dict, which: str = "latest") -> list[tuple[str, dict]]:
    """
    从已归档的状态端点快照里取出属于本条目的 event。
    which="first" 取最早的一份（stage 时的原始快照，用来补算基线指纹）；
    which="latest" 取最新的一份（上一次修订，用来做措辞对比）。
    """
    key = meta.get("dedupe_key") or ""
    raws = [r for r in (meta.get("raw_files") or []) if (r.get("file") or "").endswith(".json")]
    if not raws or not key:
        return []
    # "official-report.json" 比 "official-report-r2.json" 早，但字典序相反，所以显式分组
    raws.sort(key=lambda r: ("-r" in r["file"], r["file"]))
    pick = raws[0] if which == "first" else raws[-1]
    p = item / pick["file"]
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text("utf-8", "ignore"))
    except (json.JSONDecodeError, OSError):
        return []
    return apple_group(apple_endpoint_pairs(data), key)


def _recheck_apple(inc_root: Path, rstate: dict, dry: bool) -> tuple[list[dict], int, int]:
    """
    Apple 专用复查。

    不能复用 A 级那套逻辑的原因：Apple 只有一个状态端点，官方链接对所有事故都一样。
    直接对端点做 hash 比对，任何一起新事故都会污染所有 Apple 条目的指纹（必然假阳性）。
    所以按 dedupe_key（messageId + 起始时间）把 event 分出来，只比对属于本条的那几条。

    另一层价值：Apple 会**事后回溯改写**记录（本次实测：恢复后把五个服务的结束时间
    统一改成同一时刻、措辞改成过去时、并修正了之前那个历史残留的 epochEndDate）。
    A 级源靠「报告内容变了」触发更新，Apple 则要靠这个事件级指纹。
    """
    items: list[tuple[Path, dict]] = []
    for p in sorted(x for x in inc_root.iterdir() if x.is_dir()):
        mp = p / "meta.json"
        if not mp.exists():
            continue
        try:
            m = json.loads(mp.read_text("utf-8"))
        except json.JSONDecodeError:
            continue
        if m.get("detected_by") == "apple_status":
            items.append((p, m))
    if not items:
        return [], 0, 0

    try:
        data = json.loads(http_get_text(APPLE_STATUS_JSON))
    except Exception as e:  # noqa: BLE001
        log(f"  ⚠ Apple 状态端点抓取失败: {str(e)[:60]}")
        return [], 0, len(items)

    pairs_all = apple_endpoint_pairs(data)
    endpoint_blob = json.dumps(data, ensure_ascii=False).encode("utf-8")
    changed: list[dict] = []
    checked = skipped = 0

    for item, meta in items:
        start = parse_dt(meta.get("start_utc") or "")
        if start and (NOW - start).days > RECHECK_MAX_AGE_DAYS:
            skipped += 1
            continue
        key = meta.get("dedupe_key") or ""
        pairs = apple_group(pairs_all, key)
        if not pairs:
            # Apple 端点只保留当天事件，事件消失后无法复查（已知限制，不是错误）
            skipped += 1
            log(f"  · {item.name[:48]} 已不在端点中（Apple 只保留当天），跳过")
            continue

        checked += 1
        new_fp = apple_fingerprint(pairs)
        old_fp = meta.get("apple_fingerprint") or apple_fingerprint(
            _apple_archived_pairs(item, meta, "first"))
        rec = rstate.get(item.name, {})
        rec["last_checked"] = NOW.isoformat()
        if new_fp == old_fp:
            rec.setdefault("unchanged_since", NOW.isoformat())
            rstate[item.name] = rec
            log(f"  = {item.name[:52]} 无变化")
            continue

        s = apple_summary(pairs)
        new_end = s["end"].isoformat() if s["end"] else None
        notes: list[str] = []
        if meta.get("end_utc") != new_end:
            notes.append(f"- 结束时间：`{meta.get('end_utc') or '未恢复'}` → `{new_end or '未恢复'}`")
        if meta.get("duration_minutes") != s["duration_minutes"]:
            notes.append(f"- 持续时间：{meta.get('duration_minutes')} 分钟 → {s['duration_minutes']} 分钟")
        prev_products = sorted(meta.get("affected_products") or [])
        if prev_products != s["products"]:
            notes.append(f"- 服务清单：{'、'.join(prev_products) or '—'} → {'、'.join(s['products']) or '—'}")
        old_msg = {n: (ev.get("message") or "").strip()
                   for n, ev in _apple_archived_pairs(item, meta, "latest")}
        for name, msg in sorted(s["messages"].items()):
            if old_msg.get(name) and old_msg[name] != msg:
                notes.append(f"- `{name}` 措辞：\"{old_msg[name]}\" → \"{msg}\"")
        if not notes:
            notes.append("- 官方记录有变更（未识别到字段级差异，见本轮归档的新快照）")

        rev = int(meta.get("revision", 1)) + 1
        fname = f"official-report-r{rev}.json"
        if not dry:
            (item / "raw").mkdir(exist_ok=True)
            (item / "raw" / fname).write_bytes(endpoint_blob)
            raws = meta.get("raw_files") or []
            raws.append({"file": f"raw/{fname}", "bytes": len(endpoint_blob),
                         "sha256": hashlib.sha256(endpoint_blob).hexdigest(),
                         "source_url": APPLE_STATUS_JSON, "captured_at": NOW.isoformat()})
            meta["raw_files"] = raws
            meta["end_utc"] = new_end
            meta["duration_minutes"] = s["duration_minutes"]
            meta["affected_products"] = s["products"]
            meta["title"] = f"Apple 多服务故障（Outage）：{'、'.join(s['products'])}"[:300]
            meta["apple_fingerprint"] = new_fp
            meta["text_sha256"] = content_fingerprint(endpoint_blob)
            meta["revision"] = rev
            meta["last_changed_at"] = NOW.isoformat()
            (item / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf-8")
            clog = item / "CHANGELOG.md"
            prev = clog.read_text("utf-8") if clog.exists() else "# 原始报告变更记录\n"
            entry = [f"\n## r{rev} · {NOW:%Y-%m-%d %H:%M} UTC",
                     f"\nApple 状态页对本次事故的记录发生变更（新归档 `{fname}`，{len(endpoint_blob)} B）。\n",
                     *notes, ""]
            clog.write_text(prev + "\n".join(entry), "utf-8")

        rstate[item.name] = {"last_checked": NOW.isoformat(),
                             "apple_fingerprint": new_fp, "revision": rev}
        changed.append({"slug": item.name, "vendor": meta.get("vendor"),
                        "title": meta.get("title"), "rev": rev, "notes": notes,
                        "url": "https://www.apple.com/support/systemstatus/"})
        log(f"  ✱ {item.name[:52]} Apple 记录变更 → r{rev}（{len(notes)} 项）")

    return changed, checked, skipped


def cmd_recheck(dry: bool = False) -> int:
    """
    复查已归档 item 的厂商原始报告是否更新（如 Google 会更新整改项状态）。
    只在内容 hash 变化时开 update: PR，不做每日空提交。
    """
    token = load_token()
    if not token and not dry:
        log("✗ 缺少 GITHUB_TOKEN，无法开 update PR。")
        return 2

    inc_root = REPO_DIR / "incidents"
    if not inc_root.is_dir():
        log("仓库尚未克隆，先跑一次 publish。")
        return 2

    rstate = load_recheck_state()
    changed: list[dict] = []
    checked = skipped = 0

    # Apple 走单独的事件级复查（单端点承载多起事故，不能整页比对）
    a_changed, a_checked, a_skipped = _recheck_apple(inc_root, rstate, dry)
    changed += a_changed
    checked += a_checked
    skipped += a_skipped

    for item in sorted(p for p in inc_root.iterdir() if p.is_dir()):
        mpath = item / "meta.json"
        if not mpath.exists():
            continue
        meta = json.loads(mpath.read_text("utf-8"))
        if not meta.get("recheck"):
            # Apple 条目已在 _recheck_apple 里处理过，这里不重复计数
            if meta.get("detected_by") != "apple_status":
                skipped += 1
            continue
        # 超过复查期的跳过
        start = parse_dt(meta.get("start_utc") or "")
        if start and (NOW - start).days > RECHECK_MAX_AGE_DAYS:
            skipped += 1
            continue
        url = meta.get("official_report_url")
        if not url:
            skipped += 1
            continue

        try:
            blob = http_get(url)
        except Exception as e:  # noqa: BLE001
            log(f"  ⚠ {item.name[:48]} 抓取失败: {str(e)[:60]}")
            continue
        checked += 1
        new_fp = content_fingerprint(blob)
        raws = meta.get("raw_files") or []
        old_fp = meta.get("text_sha256") or ""
        if not old_fp and raws:
            # 老条目没有指纹：从已归档的原始文件算一次
            old_path = item / raws[-1]["file"]
            if old_path.exists():
                old_fp = content_fingerprint(old_path.read_bytes())
        rec = rstate.get(item.name, {})
        rec["last_checked"] = NOW.isoformat()

        if new_fp == old_fp:
            rec["text_sha256"] = new_fp
            rec["unchanged_since"] = rec.get("unchanged_since") or NOW.isoformat()
            rstate[item.name] = rec
            log(f"  = {item.name[:52]} 无变化")
            continue

        # 内容变了 —— 生成 diff
        old_text = ""
        if raws:
            old_path = item / raws[-1]["file"]
            if old_path.exists():
                old_text = html_to_text(old_path.read_bytes())
        new_text = html_to_text(blob)
        d = diff_lines(old_text, new_text)

        ext = "pdf" if blob[:4] == b"%PDF" else ("json" if blob[:1] in (b"{", b"[") else "html")
        rev = int(meta.get("revision", 1)) + 1
        fname = f"official-report-r{rev}.{ext}"
        if not dry:
            (item / "raw").mkdir(exist_ok=True)
            (item / "raw" / fname).write_bytes(blob)
            raws.append({"file": f"raw/{fname}", "bytes": len(blob),
                         "sha256": hashlib.sha256(blob).hexdigest(),
                         "source_url": url, "captured_at": NOW.isoformat()})
            meta["raw_files"] = raws
            meta["text_sha256"] = new_fp
            meta["revision"] = rev
            meta["last_changed_at"] = NOW.isoformat()
            mpath.write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf-8")
            # 追加变更记录
            clog = item / "CHANGELOG.md"
            prev = clog.read_text("utf-8") if clog.exists() else "# 原始报告变更记录\n"
            entry = [f"\n## r{rev} · {NOW:%Y-%m-%d %H:%M} UTC",
                     f"\n厂商原始报告内容发生变更（新归档 `{fname}`，{len(blob)} B）。\n",
                     "```diff", *d, "```", ""]
            clog.write_text(prev + "\n".join(entry), "utf-8")

        rstate[item.name] = {"last_checked": NOW.isoformat(), "text_sha256": new_fp,
                             "revision": rev}
        changed.append({"slug": item.name, "vendor": meta.get("vendor"),
                        "title": meta.get("title"), "rev": rev,
                        "diff": d, "url": url})
        log(f"  ✱ {item.name[:52]} 内容变更 → r{rev}（{len(d)} 行差异）")

    if not dry:
        RECHECK_STATE.write_text(json.dumps(rstate, ensure_ascii=False, indent=2), "utf-8")

    log(f"复查完成：检查 {checked} 个，跳过 {skipped} 个，变更 {len(changed)} 个")
    if not changed or dry:
        return 0

    # 开一个 update PR
    auth_url = f"https://x-access-token:{token}@github.com/{REPO_SLUG}.git"
    run(["git", "remote", "set-url", "origin", auth_url], cwd=REPO_DIR)
    run(["git", "fetch", "origin", BASE_BRANCH], cwd=REPO_DIR)
    run(["git", "checkout", "-B", BASE_BRANCH, f"origin/{BASE_BRANCH}"], cwd=REPO_DIR)
    run(["git", "pull", "--ff-only", "origin", BASE_BRANCH], cwd=REPO_DIR)
    branch = "update/" + NOW.strftime("%Y%m%d-%H%M")
    run(["git", "checkout", "-b", branch], cwd=REPO_DIR)
    write_index(inc_root)
    run(["git", "add", "-A"], cwd=REPO_DIR)
    names = "、".join(c["slug"][:28] for c in changed[:3])
    run(["git", "commit", "-m",
         f"update: refresh {len(changed)} vendor report(s) — {names}"], cwd=REPO_DIR)
    run(["git", "push", "-u", "origin", branch, "--force"], cwd=REPO_DIR)
    run(["git", "remote", "set-url", "origin", f"https://github.com/{REPO_SLUG}.git"], cwd=REPO_DIR)

    lines = [f"厂商原始报告内容有更新：本次 **{len(changed)}** 条。", "",
             "> 本 PR 由每日复查任务自动生成：比对已归档 item 的原始报告 hash，仅在内容变更时提交。", ""]
    for c in changed:
        lines += [f"## {c['vendor']} — {c['title'][:70]}", "",
                  f"- 条目：`incidents/{c['slug']}/`",
                  f"- 版本：→ **r{c['rev']}**", f"- 来源：{c['url']}", "", "**变更摘要**", ""]
        if c.get("notes"):
            lines += c["notes"] + [""]
        if c.get("diff"):
            lines += ["```diff", *c["diff"][:40], "```", ""]
    pr_url = _create_generic_pr(token, branch, f"update: 厂商报告更新（{len(changed)} 条）",
                                "\n".join(lines))
    log(f"✓ update PR: {pr_url}")
    return 0


def _create_generic_pr(token: str, branch: str, title: str, body: str) -> str:
    import urllib.request as ur
    payload = json.dumps({"title": title, "head": branch,
                          "base": BASE_BRANCH, "body": body}).encode()
    req = ur.Request(
        f"https://api.github.com/repos/{REPO_SLUG}/pulls", data=payload,
        headers={"Authorization": f"Bearer {token}",
                 "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json",
                 "User-Agent": "incident-harvester"},
        method="POST")
    try:
        with ur.urlopen(req, timeout=40) as r:
            return json.loads(r.read().decode()).get("html_url", "(created)")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"建 PR 失败 HTTP {e.code}: {e.read().decode()[:400]}") from None


def cmd_status() -> int:
    state = load_state()
    print(f"workspace : {WORKSPACE}")
    print(f"repo      : {REPO_SLUG} (base={BASE_BRANCH})")
    print(f"上次运行  : {state.get('last_run')}")
    print(f"已记录 key: {len(state.get('seen', {}))}")
    items = sorted([p.name for p in STAGING.iterdir() if p.is_dir()]) if STAGING.is_dir() else []
    print(f"staging   : {len(items)} 个待发布")
    for i in items:
        print(f"  · {i}")
    print(f"仓库已有  : {len(existing_repo_slugs())} 个")
    tok = "✓ 已配置" if load_token() else "❌ 无"
    print(f"GITHUB_TOKEN: {tok}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="全球事故原始报告采集管道")
    ap.add_argument("command", choices=["discover", "publish", "status", "recheck"])
    ap.add_argument("--no-window", action="store_true",
                    help=f"忽略 {LOOKBACK_DAYS} 天时间窗口，全量回填（首次建库用）")
    ap.add_argument("--dry", action="store_true",
                    help="recheck 用：只比对不落盘、不建 PR")
    a = ap.parse_args()
    if a.command == "discover":
        return cmd_discover(no_window=a.no_window)
    if a.command == "recheck":
        return cmd_recheck(dry=a.dry)
    return {"publish": cmd_publish, "status": cmd_status}[a.command]()


if __name__ == "__main__":
    sys.exit(main())
