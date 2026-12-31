#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_dashboard.py — 把本地的排期表、状态表、复盘底表汇总成 /dashboard/ 用的 JSON。

读（每种都取版本号最大的那一份）：
  全平台已发内容总表_v*.md      12-16 至 12-23 发出的 45 篇 × 6 个平台（第三节逐篇明细）
  排期状态表_v*.md              第 1、2 批和合集钩子的逐篇状态（表头「日期 | 平台 | 篇目 | 编号 | 钩子／普通 | 合集 | 状态」）
  全平台排期队列_v*.md          小红书、rednote、头条文章、头条微头条、头条合集的整条队列（12-24 起）
  知乎排队表_v*.md              知乎已发布/已定时 + 待排
  rednote英文_全系列定时排期_v*.md  rednote 的定时队列、草稿、新建、钩子
  复盘/复盘数据底表_v*.csv      各平台账号级和单篇的数据快照（粉丝、阅读、收藏……）
  内容日历_*_v*.md              周计划（系列、周次、每天发什么）
  *运行记录.md                  最近动态
  pipeline/metrics_manual.csv   手工补录的账号快照（可选）

写（../data/）：
  meta.json platforms.json series.json posts.json snapshots.json plan.json activity.json collections.json

用法：python build_dashboard.py [--src "D:\\下载\\印尼法规出海系列"] [--out ../data] [--now 2026-12-31T17:00]
时间一律按雅加达时间（WIB）。只用标准库。
"""
import argparse
import csv
import datetime as dt
import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SRC = r"D:\下载\印尼法规出海系列"
WIB = dt.timezone(dt.timedelta(hours=7))

# ----------------------------------------------------------------------------- 平台
PLATFORMS = [
    # id, 名称, 简称, 账号, 颜色, 备注, 限制
    dict(id="wechat_article", name="公众号文章", short="公众号", account="千岛快讯", color="#1aad19",
         group="wechat", limits="定时最多提前 6 天，每次要她扫码；每天最多 1 次群发", schedule="yes", window="≤6 天", needs_qr=True),
    dict(id="wechat_image", name="公众号贴图", short="贴图", account="千岛快讯", color="#7bc96f",
         group="wechat", limits="定时最多提前 6 天，要她扫码；没有原创选项，不能群发", schedule="yes", window="≤6 天", needs_qr=True),
    dict(id="toutiao_article", name="头条文章", short="头条", account="俊俏香瓜X8p7znz（平台默认名）", color="#ef4d2d",
         group="toutiao", limits="只能定「2 小时后到 7 天内」，按本机钟点算；定时的文章进不了合集", schedule="yes", window="2 小时–7 天", needs_qr=False),
    dict(id="toutiao_micro", name="头条微头条", short="微头条", account="俊俏香瓜X8p7znz（平台默认名）", color="#f59e0b",
         group="toutiao", limits="没有定时，只能当天从草稿箱发；发前重勾「个人观点」", schedule="no", window="当天手发", needs_qr=False),
    dict(id="xhs", name="小红书", short="小红书", account="DADADADADA", color="#ff2442",
         group="xhs", limits="最多提前 14 天（按本机 WIB 钟点算）；选择器是北京时间", schedule="yes", window="≤14 天", needs_qr=False),
    dict(id="rednote", name="rednote 英文", short="rednote", account="小红薯657980AC（英文号）", color="#8b5cf6",
         group="rednote", limits="最多提前 14 天；正文连话题 ≤1000 字符；每天最多 4 条，只在白天", schedule="yes", window="≤14 天", needs_qr=False),
    dict(id="zhihu", name="知乎", short="知乎", account="印尼千岛", color="#0084ff",
         group="zhihu", limits="滚动 24 小时最多 4 篇；最多提前 48 小时建定时", schedule="yes", window="≤48 小时，4 篇/24h", needs_qr=False),
    dict(id="netease", name="网易号", short="网易号", account="苏喜出海笔记", color="#0ea5e9",
         group="netease", limits="已上线，等她本人实名后才能发；每天可发 6 篇", schedule="blocked", window="等她实名", needs_qr=False),
    dict(id="baijiahao", name="百家号", short="百家号", account="（未注册）", color="#2932e1",
         group="baijiahao", limits="没注册", schedule="blocked", window="未注册", needs_qr=False),
    dict(id="toutiao_coll", name="头条合集（任务）", short="头条合集", account="俊俏香瓜X8p7znz（平台默认名）", color="#fb923c",
         group="toutiao", limits="5 篇都发出后才能建；不算发布量", task=True, schedule="task", window="5 篇发完后建", needs_qr=False),
]
PLATFORM_IDS = {p["id"] for p in PLATFORMS}

PLATFORM_ALIASES = {
    "公众号文章": "wechat_article", "公众号": "wechat_article", "公众号（文章）": "wechat_article",
    "公众号贴图": "wechat_image", "贴图": "wechat_image",
    "头条文章": "toutiao_article", "头条": "toutiao_article", "头条号": "toutiao_article",
    "头条微头条": "toutiao_micro", "微头条": "toutiao_micro",
    "头条合集": "toutiao_coll",
    "小红书": "xhs", "rednote": "rednote", "rednote 英文": "rednote", "rednote英文": "rednote",
    "知乎": "zhihu", "网易号": "netease", "百家号": "baijiahao",
}


def platform_id(name, form=None):
    name = (name or "").strip()
    if name in ("公众号",) and form:
        return "wechat_image" if "贴图" in form else "wechat_article"
    if name in ("头条号", "头条") and form:
        return "toutiao_micro" if "微头条" in form else "toutiao_article"
    return PLATFORM_ALIASES.get(name)


# ----------------------------------------------------------------------------- 系列
# 2026 年发出的 8 个系列；2027 年的 S1…S25 从排期队列和内容日历里学
BASE_SERIES = [
    dict(id="court", name="庭审 MK363（电子烟禁令案）", short="庭审", aliases=["庭审", "庭审MK363", "庭审（MK363）", "电子烟", "MK363", "Vape"], total=9),
    dict(id="labor", name="劳动用工", short="劳动", aliases=["劳动", "劳动用工", "用工", "Hire"], total=5),
    dict(id="company", name="公司与投资", short="公司", aliases=["公司", "公司与投资", "Invest"], total=6),
    dict(id="tax", name="税务", short="税务", aliases=["税务", "Tax in"], total=5),
    dict(id="customs", name="海关进出口", short="海关", aliases=["海关", "海关进出口", "进出口", "Import to"], total=5),
    dict(id="product", name="产品准入", short="产品", aliases=["产品", "产品准入", "Sell in"], total=5),
    dict(id="digital", name="数据与电商", short="数据电商", aliases=["数据电商", "数据与电商", "数据", "Digital"], total=5),
    dict(id="pitfalls", name="避坑清单", short="避坑", aliases=["避坑", "避坑清单", "Pitfalls"], total=5),
]
SPECIAL_SERIES = [
    dict(id="cards", name="法规速查卡", short="速查卡", aliases=["速查卡"], folder="速查卡", kind="cards"),
    dict(id="hooks", name="合集钩子 · 译文解读", short="钩子", aliases=["译文解读", "钩子"], folder="译文解读", kind="hooks"),
]
BASE_ALIAS = {}
for s in BASE_SERIES + SPECIAL_SERIES:
    for a in s["aliases"]:
        BASE_ALIAS[a] = s["id"]

CODE_RE = re.compile(r"^(S\d+-(?:\d+|chart|coll|extra)|T\d{2}|No\.\d+|[AB]\d+)$")


def norm_title(t):
    t = (t or "").lower()
    t = re.sub(r"[（(]\s*\d+\s*/\s*\d+\s*[)）]", "", t)
    t = re.sub(r"[\s\u3000·•・｜|,，。:：;；!！?？“”\"'‘’()（）\[\]【】《》<>—–\-…]+", "", t)
    return t


# ----------------------------------------------------------------------------- 工具
def newest(pattern):
    """按 _vN 取版本号最大的文件；同版本取最新修改的。"""
    best = None
    for f in glob.glob(pattern):
        m = re.search(r"_v(\d+)", os.path.basename(f))
        v = int(m.group(1)) if m else 0
        k = (v, os.path.getmtime(f))
        if best is None or k > best[0]:
            best = (k, f)
    return best[1] if best else None


def read_text(path):
    with open(path, encoding="utf-8-sig") as fh:
        return fh.read()


def md_tables(text):
    """把 markdown 里所有表格找出来：[(header_cells, rows, line_no, section_heading)]"""
    out = []
    lines = text.splitlines()
    heading = ""
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("#"):
            heading = ln.strip("# ").strip()
        if ln.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|\s*:?-{2,}", lines[i + 1]):
            header = [c.strip() for c in ln.strip().strip("|").split("|")]
            rows = []
            j = i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                cells = [c.strip() for c in lines[j].strip().strip("|").split("|")]
                if len(cells) == len(header):
                    rows.append(cells)
                elif len(cells) > len(header):  # 单元格里有竖线：把多出来的并回最后一格
                    rows.append(cells[: len(header) - 1] + [" | ".join(cells[len(header) - 1:])])
                j += 1
            out.append((header, rows, i + 1, heading))
            i = j
            continue
        i += 1
    return out


def find_tables(text, *must_have):
    return [(h, r, ln, sec) for (h, r, ln, sec) in md_tables(text) if all(any(m in c for c in h) for m in must_have)]


DATE_REF = [None]  # 正在解析的文件的修改日期（date）；只写「月-日」的年份按它推


def set_date_ref(path_or_date):
    """每解析一份文件前调用：M-D 的年份以这份文件自己的日期为锚——文件名里的 YYYY-MM-DD
    （内容日历取区间起点），文件名没写日期才用修改时间（复制、同步会改掉修改时间，所以不优先）。"""
    if isinstance(path_or_date, str):
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", os.path.basename(path_or_date))
        if m:
            DATE_REF[0] = dt.date(*(int(x) for x in m.groups()))
        else:
            DATE_REF[0] = dt.datetime.fromtimestamp(os.path.getmtime(path_or_date), WIB).date()
    else:
        DATE_REF[0] = path_or_date


def parse_md_date(s, ref_year_split=9):
    """'12-24' / '01-01' / '1-4' / '2027-01-03' → 'YYYY-MM-DD'。
    只写月-日的：以当前文件的修改日期为锚，9–12 月算锚所在的「排期年」，1–8 月算下一年
    （2026-12 写的表：12-24 → 2026，1-4 → 2027，7-4 → 2027）。"""
    if not s:
        return None
    s = s.strip()
    m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        return "%04d-%02d-%02d" % tuple(int(x) for x in m.groups())
    m = re.match(r"^(\d{1,2})[-/.](\d{1,2})", s)
    if m:
        mo, d = int(m.group(1)), int(m.group(2))
        if not (1 <= mo <= 12 and 1 <= d <= 31):
            return None
        ref = DATE_REF[0] or dt.datetime.now(WIB).date()
        base = ref.year if ref.month >= ref_year_split else ref.year - 1
        y = base if mo >= ref_year_split else base + 1
        return "%04d-%02d-%02d" % (y, mo, d)
    return None


def parse_time(s):
    m = re.search(r"(\d{1,2}):(\d{2})", s or "")
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if h > 23 or mi > 59:
        return None
    return "%02d:%02d" % (h, mi)


def shift_hour(t, delta):
    if not t:
        return None
    h, m = [int(x) for x in t.split(":")]
    return "%02d:%02d" % ((h + delta) % 24, m)


DEFAULT_TIME = {"wechat_article": "19:00", "wechat_image": "19:00", "xhs": "19:00", "toutiao_article": "19:00",
                "toutiao_micro": "19:00", "zhihu": "16:00", "rednote": "11:30"}


def time_from_status(status, platform):
    """从状态文字的第一句里抠出 WIB 时间；只认「已定时／已发／定时」开头的句子。北京时间要减 1 小时。"""
    s = re.split(r"[；;]", (status or "").strip())[0]
    if not re.match(r"^(已定时|已发|定时|已过审)", s):
        return None
    s = re.sub(r"\d{1,2}:\d{2}\s*[–—-]\s*\d{1,2}:\d{2}", "", s)  # 去掉「12:35–12:41」这类改稿时间段
    m = re.search(r"(\d{1,2}:\d{2})\s*WIB", s)
    if m:
        return parse_time(m.group(1))
    m = (re.search(r"北京时间\s*(\d{1,2}:\d{2})", s) or re.search(r"(\d{1,2}:\d{2})\s*北京时间", s)
         or re.search(r"(\d{1,2}:\d{2})\s*发布」?[，,]?\s*北京时间", s))
    if m:
        return shift_hour(parse_time(m.group(1)), -1)
    m = re.search(r"(\d{1,2}:\d{2})", s)
    if m:
        t = parse_time(m.group(1))
        # 小红书和头条的选择器显示北京时间；没写 WIB 的按北京时间减 1 小时
        if platform in ("xhs", "toutiao_article") and "WIB" not in s:
            return shift_hour(t, -1)
        return t
    return None


STATUS_RULES = [
    (r"^(已发|已发布|已发表|已公开|在内容分析列表里)", "published"),  # 小红书后台的内容分析列表只列已发笔记
    (r"^(已过审[，,]\s*定时中|定时中|已定时|定时\s|定时$)", "scheduled"),
    (r"^(排队|待排|待定时|待当天发|待建合集|待发|在排队表|在知乎排队表|还没建|待新建)", "queued"),
    (r"^(草稿|编辑草稿|头条草稿箱|文件：)", "draft"),
    (r"^错过", "missed"),
    (r"^停", "paused"),
    (r"(未通过|不实)", "rejected"),
    (r"^(没发|未发|不发)", "skipped"),
]


def classify_status(raw):
    s = (raw or "").strip()
    for pat, st in STATUS_RULES:
        if re.search(pat, s):
            return st
    if re.match(r"^\d{1,2}-\d{1,2}\s*起", s):  # rednote 表的「2-22 起」= 到那天才能建定时，还在排队
        return "queued"
    # 总表格子里只写时间的，parse_master 已加「已发 」前缀；别的表里光秃秃的日期不猜，算「其他」
    return "other"


def split_top_level(s):
    """按不在括号里的「；」分段：「已发（主会话 12-30 18:47；8 张图，后台审核中）」是一整段。"""
    s = re.sub(r"\s+", " ", (s or "").strip())
    out, depth, start = [], 0, 0
    for i, ch in enumerate(s):
        if ch in "（(":
            depth += 1
        elif ch in "）)":
            depth = max(0, depth - 1)
        elif ch in "；;" and depth == 0:
            out.append(s[start:i])
            start = i + 1
    out.append(s[start:])
    return [x.strip() for x in out if x.strip()]


def first_sentence(s, n=90):
    """第一个不在括号里的「；」之前的那段。"""
    segs = split_top_level(s)
    return (segs[0] if segs else "")[:n]


# ----------------------------------------------------------------------------- 数据模型
class Post(dict):
    """一条 = 一篇在一个平台上。字段见 build()。"""


def make_post(platform, title, date=None, time=None, status_raw="", code=None, series=None,
              collection=None, hook=None, source="", prio=0, url=None, note=None, n=None):
    st = classify_status(status_raw)
    if hook is None and code and re.match(r"^T\d{2}$", str(code)):
        hook = True  # 钩子编号 T01… 一律算钩子（知乎排队表没有「钩子／普通」列）
    review = True if re.search(r"审核中", first_sentence(status_raw, 160)) else None  # 第一句写着后台还在审核（「以前：…审核中」不算）
    return Post(platform=platform, title=(title or "").strip(), date=date, time=time, status=st,
                status_raw=first_sentence(status_raw, 160), code=code, series=series, collection=collection,
                hook=hook, source=source, prio=prio, url=url, note=note, n=n, review=review)


def post_key(p):
    if p.get("code"):
        return (p["platform"], p["code"])
    if p.get("date") and p.get("time"):
        return (p["platform"], p["date"], p["time"])
    return (p["platform"], p.get("date"), norm_title(p.get("title")))


# ----------------------------------------------------------------------------- 各来源
class Sources:
    def __init__(self, src):
        self.src = src
        self.used = []
        self.warnings = []

    def pick(self, label, pattern):
        f = newest(os.path.join(self.src, pattern))
        if f:
            m = re.search(r"_v(\d+)", os.path.basename(f))
            self.used.append(dict(label=label, file=os.path.basename(f), version=int(m.group(1)) if m else None,
                                  mtime=dt.datetime.fromtimestamp(os.path.getmtime(f), WIB).strftime("%Y-%m-%d %H:%M")))
        else:
            self.warnings.append(f"没找到 {label}：{pattern}")
        return f

    def warn(self, msg):
        self.warnings.append(msg)


def load_seed(name):
    with open(os.path.join(HERE, "seed", name), encoding="utf-8") as fh:
        return json.load(fh)


def parse_master(path, seed, prio):
    """全平台已发内容总表：第三节逐篇明细。"""
    posts = []
    text = read_text(path)
    cols = {"公众号文章": "wechat_article", "贴图": "wechat_image", "头条": "toutiao_article", "小红书": "xhs", "知乎": "zhihu", "rednote": "rednote"}
    titles = {(p["series"], p["n"]): p for p in seed["posts"]}
    for header, rows, ln, sec in find_tables(text, "篇", "公众号文章", "小红书"):
        sid = None
        for a, s in BASE_ALIAS.items():
            if sec.startswith(a) or sec.replace("（", "").startswith(a):
                sid = s
                break
        if not sid:
            continue
        for r in rows:
            n = 0 if r[0] == "总览" else int(re.match(r"(\d+)", r[0]).group(1)) if re.match(r"\d+", r[0]) else None
            if n is None:
                continue
            seedp = titles.get((sid, n), {})
            for ci, col in enumerate(header[1:], start=1):
                pid = cols.get(col)
                if not pid:
                    continue
                cell = r[ci].strip()
                if not cell or cell == "—":
                    continue
                cell_clean = re.sub(r"（见备注）", "", cell)
                m = re.search(r"(\d{1,2}-\d{1,2})(?:\s+(\d{1,2}:\d{2}))?", cell_clean)
                date = parse_md_date(m.group(1)) if m else None
                time = parse_time(m.group(2)) if (m and m.group(2)) else None
                status_raw = cell_clean
                if re.match(r"^\d", cell_clean):
                    status_raw = "已发 " + cell_clean
                title = seedp.get("en") if pid == "rednote" else (seedp.get("xhs") or seedp.get("zh")) if pid == "xhs" else seedp.get("zh")
                posts.append(make_post(pid, title or f"{sid} {r[0]}", date, time, status_raw, code=f"{sid}-{n}", series=sid,
                                       source="总表", prio=prio, n=n))
    return posts


def parse_status_table(path, prio, sources=None):
    """排期状态表：所有「日期 | 平台 | 篇目 | 编号 | 钩子／普通 | 合集 | 状态」表 + 9.1 钩子排期表。"""
    posts = []
    text = read_text(path)
    for header, rows, ln, sec in find_tables(text, "日期", "平台", "篇目", "编号", "状态"):
        for r in rows:
            d, plat, title, code, hook, coll, status = (r + [""] * 7)[:7]
            pid = platform_id(plat)
            if not pid:
                continue
            date = parse_md_date(d)
            code = code.strip() if CODE_RE.match(code.strip()) else None
            series = code.split("-")[0] if code and code.startswith("S") else ("hooks" if code and code.startswith("T") else ("cards" if code and re.match(r"^[AB]\d|^No\.", code) else None))
            coll = re.sub(r"（.*?）|\(.*?\)", "", coll).strip()  # 「—（发出后才能进合集）」= 没有合集
            coll = None if coll in ("—", "-", "") else coll
            # 「在排队表里…」「还没建，见排队表 v62」这类格子只是指向别的表，不能压过那张表自己写的状态
            row_prio = 1 if re.match(r"^(在排队表|在知乎排队表|见排队表|见知乎排队表|还没建)", first_sentence(status)) else prio
            posts.append(make_post(pid, title, date, time_from_status(status, pid), status, code=code, series=series,
                                   collection=coll, hook="钩子" in hook, source="状态表", prio=row_prio))
    # 9.1 钩子 T01–T07 排在哪天（没有状态，只当最低优先级的「已定时」占位）
    for header, rows, ln, sec in find_tables(text, "编号", "哪个合集", "小红书", "知乎", "rednote"):
        colmap = {}
        for ci, h in enumerate(header):
            if "公众号文章" in h:
                colmap[ci] = ["wechat_article", "wechat_image"]
            elif "头条文章" in h:
                colmap[ci] = ["toutiao_article"]
            elif "微头条" in h:
                colmap[ci] = ["toutiao_micro"]
            elif h.startswith("小红书"):
                colmap[ci] = ["xhs"]
            elif h.startswith("知乎"):
                colmap[ci] = ["zhihu"]
            elif h.startswith("rednote"):
                colmap[ci] = ["rednote"]
        for r in rows:
            code = r[0].strip()
            if not re.match(r"^T\d{2}$", code):
                continue
            for ci, pids in colmap.items():
                cell = r[ci]
                m = re.search(r"(\d{1,2}-\d{1,2})\s*(\d{1,2}:\d{2})?", cell)
                if not m:
                    continue
                date = parse_md_date(m.group(1))
                t = parse_time(m.group(2)) if m.group(2) else None
                for pid in pids:
                    # 9.1 表写的都是 WIB（小红书 20:00 WIB = 后台北京时间 21:00）；状态以别的表为准，所以优先级最低
                    posts.append(make_post(pid, f"钩子 {code} 译文解读·{r[1]}", date, t, "已定时（按 9.1 排期表；后台状态以其他表为准）", code=code,
                                           series="hooks", hook=True, source="状态表9.1", prio=1))
    # 8.2 公众号扫码：T11、T12 的公众号文章和贴图只记在这张表里（篇目 | 草稿 | 发布时间 | 状态）；S1-1 这类行主表已有，跳过
    for header, rows, ln, sec in find_tables(text, "篇目", "草稿", "发布时间", "状态"):
        if "公众号扫码" not in (sec or ""):
            continue
        hi = {h: i for i, h in enumerate(header)}
        names = {}
        for r in rows:
            mc = re.search(r"(?<![A-Za-z0-9])T\d{2}(?!\d)", r[hi["篇目"]])
            mn = re.search(r"[（(]([^）)]*)[）)]", r[hi["篇目"]])
            if not (mc and mn):
                continue
            txt = mn.group(1).strip()
            remark = not txt.endswith("译文解读") and (re.match(r"^第\d+条", txt) or re.search(r"已改|已换|不要用|等她|见表", txt))
            if not remark:  # 「（第310条已改）」是备注，不是题目
                names[mc.group(0)] = re.sub(r"\s*译文解读\s*$", "", txt).strip()
        prev_dt = (None, None)
        for r in rows:
            item, draft, when, status = r[hi["篇目"]], r[hi["草稿"]], r[hi["发布时间"]], r[hi["状态"]]
            w = when.strip()
            if w in ("同上", "同前", "〃"):
                date, t = prev_dt  # 紧挨着的上一行（S 行也算）
            else:
                mw = re.match(r"(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}-\d{1,2})\s*(\d{1,2}:\d{2})?", w)
                date = parse_md_date(mw.group(1)) if mw else None
                t = parse_time(mw.group(2)) if mw and mw.group(2) else None
            if date:
                prev_dt = (date, t)
            mc = re.search(r"(?<![A-Za-z0-9])T\d{2}(?!\d)", item)
            if not mc:
                continue
            code = mc.group(0)
            pids = [pid for word, pid in (("文章", "wechat_article"), ("贴图", "wechat_image")) if word in item]
            if not pids or not date:
                if sources is not None:
                    sources.warn(f"排期状态表 8.2 第 {ln} 行附近的 {code}（{item[:20]}）没解析出平台或发布时间「{w}」，看板里没有它")
                continue
            segs = split_top_level(status)
            cur_seg = next((x for x in segs if re.match(r"^(已定时|已发)", x)), None)  # 格子按时间顺序写，「已定时…」那段才是现状
            ids = re.findall(r"\d{6,}", draft)  # 「文章＋贴图」一行写两个草稿号的，按顺序配给文章、贴图
            if ids and len(ids) not in (1, len(pids)) and sources is not None:
                sources.warn(f"排期状态表 8.2 的 {code} 写了 {len(ids)} 个草稿号、{len(pids)} 个平台，按顺序配的，请核对")
            name = names.get(code, "")
            for k, pid in enumerate(pids):
                did = ids[min(k, len(ids) - 1)] if ids else None
                if cur_seg:
                    st_raw = cur_seg
                elif did:
                    st_raw = f"草稿 {did}，等扫码（{segs[-1] if segs else ''}）"
                else:
                    st_raw = f"待新建，等扫码（{segs[-1] if segs else ''}）"
                p = make_post(pid, f"钩子 {code} 译文解读·{name}" if name else f"钩子 {code} 译文解读", date, t, st_raw,
                              code=code, series="hooks", hook=True, source="状态表8.2", prio=prio)
                p["review"] = True if (cur_seg and "审核中" in cur_seg) else None  # 备注里的「审核中」不算，还没建的稿不可能在审
                posts.append(p)
    return posts


def parse_queue(path, prio):
    """全平台排期队列：第一节。返回 posts、S# → 文件夹前缀、速查卡序号 → 编号。"""
    posts, folders = [], {}
    text = read_text(path)
    # 速查卡_01_A3 … 速查卡_05_B6，06 起就是 No.06…
    cards_raw = {int(n): c for n, c in re.findall(r"速查卡_?(\d{2})_([AB]\d)(?![0-9A-Za-z])", text)}
    codes_seen = set()
    for header, rows, ln, sec in find_tables(text, "发布日期", "平台", "编号", "篇目", "状态"):
        for r in rows:
            d, t, plat, code, title, where, how, earliest, status = (r + [""] * 9)[:9]
            pid = platform_id(plat)
            if not pid:
                continue
            code = code.strip() if CODE_RE.match(code.strip()) else None
            if code:
                codes_seen.add(code)
            series = None
            if code:
                if code.startswith("S"):
                    series = code.split("-")[0]
                elif code.startswith("T"):
                    series = "hooks"
                else:
                    series = "cards"
            # 学系列的文件夹名：`新规日历2027_01_12个日期_v3`、`拿地建厂_05_环评_v2`（rednote 的英文 build 文件夹不算）
            for fold in re.findall(r"`([^`\\/]+?)_(\d{2})_[^`]*`", where):
                if series and series.startswith("S") and not fold[0].startswith("rednote"):
                    folders.setdefault(series, Counter())[fold[0]] += 1
            # 时间列是计划的 WIB 时段；第一句写了「已发 12-24 20:20」这种实际发出时间的，用实际的
            date = parse_md_date(d)
            time = parse_time(t) if t and t != "—" else None
            first = first_sentence(status)
            if first.startswith("已发"):
                actual = time_from_status(status, pid)
                if actual:
                    time = actual
                    md_ = re.search(r"(\d{1,2}-\d{1,2})\s+\d{1,2}:\d{2}", re.sub(r"\d{1,2}:\d{2}\s*[–—-]\s*\d{1,2}:\d{2}", "", first))
                    if md_ and parse_md_date(md_.group(1)):
                        date = parse_md_date(md_.group(1))
            if pid == "toutiao_coll":
                time = None
            note = None
            if "停" in status[:2]:
                note = "标「停」"
            # 「怎么做」里写了 合集「…」 的，就是这条要进的合集
            mc = re.search(r"合集「([^」]+)」", how)
            coll = re.sub(r"（.*", "", mc.group(1)).strip() if mc else None
            posts.append(make_post(pid, title, date, time, status, code=code, series=series, collection=coll or None,
                                   hook=bool(code and code.startswith("T")), source="排期队列", prio=prio,
                                   note=f"最早能做 {earliest}" if earliest and earliest != "—" else None))
    fmap = {s: c.most_common(1)[0][0] for s, c in folders.items()}
    cards_by_n = {n: c for n, c in cards_raw.items() if c in codes_seen}
    return posts, fmap, cards_by_n


def parse_zhihu(path, prio, s_by_folder):
    posts = []
    text = read_text(path)
    # 已发布 / 已定时
    for header, rows, ln, sec in find_tables(text, "时间", "篇目", "状态"):
        if any("文件夹" in h for h in header):
            continue
        for r in rows:
            t, items, status = r[0], r[1], r[2]
            m = re.search(r"(\d{1,2}-\d{1,2})\s*(\d{1,2}:\d{2})?", t)
            if not m:
                continue
            date, time = parse_md_date(m.group(1)), parse_time(m.group(2)) if m.group(2) else None
            url = (re.search(r"https?://\S+", status) or [None])[0] if re.search(r"https?://\S+", status) else None
            for title, code, series in split_zhihu_items(items, s_by_folder):
                posts.append(make_post("zhihu", title, date, time, status, code=code, series=series, source="知乎排队表", prio=prio, url=url))
    # 待排
    for header, rows, ln, sec in find_tables(text, "建议时间", "篇目", "文件夹", "状态"):
        for r in rows:
            t, item, folder, topics, status = (r + [""] * 5)[:5]
            m = re.search(r"(\d{1,2}-\d{1,2})\s*(\d{1,2}:\d{2})?", t)
            if not m:
                continue
            date, time = parse_md_date(m.group(1)), parse_time(m.group(2)) if m.group(2) else None
            code, series = code_from_folder(folder, item, s_by_folder)
            url = re.search(r"https?://\S+", status)
            posts.append(make_post("zhihu", item, date, time, status, code=code, series=series, source="知乎排队表", prio=prio,
                                   url=url.group(0) if url else None))
    return posts


def code_from_folder(folder, item, s_by_folder):
    folder = folder.strip().strip("`")
    m = re.match(r"^([^_]+)_(\d{2})_", folder)
    if m:
        pref, n = m.group(1), int(m.group(2))
        if pref == "译文解读":
            return f"T{n:02d}", "hooks"
        if pref in s_by_folder:
            return f"{s_by_folder[pref]}-{n}", s_by_folder[pref]
        if pref == "速查卡":
            return card_code(n, item), "cards"
    mm = re.search(r"钩子\s*(T\d{2})", item)
    if mm:
        return mm.group(1), "hooks"
    return split_zhihu_items(item, s_by_folder)[0][1:] if item else (None, None)


CARDS_BY_N = {}


def card_code(n, text=""):
    """速查卡第 n 张的编号：前 5 张是 A3/A1/A2/B7/B6（从队列学来），第 6 张起是 No.06…"""
    mm = re.search(r"No\.?\s*(\d+)|\b([AB]\d)\b", text or "")
    if mm:
        return f"No.{int(mm.group(1)):02d}" if mm.group(1) else mm.group(2)
    if n is None:
        return None
    return CARDS_BY_N.get(n) or f"No.{n:02d}"


def split_zhihu_items(items, s_by_folder):
    """'公司 5/6、6/6' → [(title, code, series)…]；'2027新规日历 3/5' → S1-3；'钩子 T01 …' → T01。"""
    out = []
    items = items.strip()
    m = re.search(r"钩子\s*(T\d{2})", items)
    if m:
        return [(items, m.group(1), "hooks")]
    parts = re.split(r"[、,，]", items)
    head = parts[0].strip()
    mm = re.match(r"^(.*?)\s*(\d+)/(\d+)$", head)
    if not mm:
        return [(items, None, guess_series(items, s_by_folder))]
    name = mm.group(1).strip()
    nums = [int(mm.group(2))] + [int(re.match(r"(\d+)", p.strip()).group(1)) for p in parts[1:] if re.match(r"\d+", p.strip())]
    sid = guess_series(name, s_by_folder)
    for n in nums:
        code = None
        if sid in BASE_ALIAS.values() and sid not in ("cards", "hooks"):
            code = f"{sid}-{n}"
        elif sid and sid.startswith("S"):
            code = f"{sid}-{n}"
        out.append((f"{name} {n}/{mm.group(3)}", code, sid))
    return out


def guess_series(name, s_by_folder):
    name = (name or "").strip()
    for a, s in sorted(BASE_ALIAS.items(), key=lambda kv: -len(kv[0])):
        if name.startswith(a):
            return s
    for pref, s in sorted(s_by_folder.items(), key=lambda kv: -len(kv[0])):
        if name.startswith(pref) or pref.startswith(name[:4]) and len(name) >= 4:
            return s
    # 新规日历2027 ↔ 2027新规日历 这类换序
    for pref, s in s_by_folder.items():
        a = re.sub(r"\d+", "", pref)
        b = re.sub(r"\d+", "", name)
        if a and b and (a in b or b in a):
            return s
    return None


def code_from_file(f):
    """rednote 表「文件」列 → 编号：速查卡_15_D15_v2\\… → No.15；译文解读_11_… → T11；
    rednote英文_…\\build\\en-2027-s3-01-… → S3-1；…\\en-2027-s3-chart → S3-chart；…\\en-2027-card-06-… → No.06。"""
    f = (f or "").strip().strip("`")
    if not f:
        return None, None
    m = re.match(r"^速查卡_?(\d{2})_", f)
    if m:
        return card_code(int(m.group(1))), "cards"
    m = re.match(r"^译文解读_(\d{2})_", f)
    if m:
        return f"T{int(m.group(1)):02d}", "hooks"
    m = re.search(r"en-2027-s(\d+)-(\d+|chart)(?![0-9])", f)
    if m:
        n = m.group(2)
        return f"S{int(m.group(1))}-{n if n == 'chart' else int(n)}", f"S{int(m.group(1))}"
    m = re.search(r"en-2027-card-(\d+)", f)
    if m:
        return card_code(int(m.group(1))), "cards"
    return None, None


def parse_rednote(path, prio, queue_en_titles, seed):
    posts = []
    text = read_text(path)
    en_seed = {}
    for p in seed["posts"]:
        if p.get("en"):
            en_seed[norm_title(p["en"])] = (f"{p['series']}-{p['n']}", p["series"])

    def resolve(title, file_col=None):
        # 1) 文件列写了 build 文件夹的，编号从文件夹来（速查卡_15 → No.15，en-2027-s3-01 → S3-1，译文解读_11 → T11）
        code, series = code_from_file(file_col)
        if code:
            return code, series
        k = norm_title(title)
        has_frac = bool(re.search(r"[（(]\s*\d+\s*/\s*\d+\s*[)）]\s*$", (title or "").strip()))
        # 2) 带 (3/6) 这种序号的才是 2026 基础系列的英文标题
        if has_frac and k in en_seed:
            return en_seed[k]
        # 3) 不带序号的先对排期队列里的 rednote 标题（速查卡 No.15 和公司 3/6 同名，不带序号的是 No.15）
        if k in queue_en_titles:
            return queue_en_titles[k]
        if k in en_seed:
            return en_seed[k]
        # 去掉 (n/5) 以后再试
        for kk, v in queue_en_titles.items():
            if kk and (kk in k or k in kk) and min(len(kk), len(k)) > 12:
                return v
        return None, None

    for header, rows, ln, sec in md_tables(text):
        h = header
        if h[:4] == ["日期", "时间", "标题", "合集"]:
            for r in rows:
                date, time = parse_md_date(r[0]), parse_time(r[1])
                code, series = resolve(r[2])
                posts.append(make_post("rednote", r[2], date, time, "已定时（12-24 后台读到的整条队列）", code=code, series=series,
                                       collection=r[3], source="rednote排期", prio=2))
        elif "标题" in h and "合集" in h and any("什么时候能定时" in c for c in h) and "日期" in h:
            fi = h.index("文件") if "文件" in h else None
            for r in rows:
                date, time = parse_md_date(r[0]), parse_time(r[1])
                code, series = resolve(r[2], r[fi] if fi is not None and fi < len(r) else None)
                status = r[-1]
                posts.append(make_post("rednote", r[2], date, time, status, code=code, series=series, collection=r[3],
                                       source="rednote排期", prio=prio))
        elif h[0].startswith("计划时间") and "标题" in h:
            for r in rows:
                m = re.search(r"(\d{1,2}-\d{1,2})\s*(\d{1,2}:\d{2})?", r[0])
                date = parse_md_date(m.group(1)) if m else None
                time = parse_time(m.group(2)) if (m and m.group(2)) else None
                code, series = resolve(r[1])
                posts.append(make_post("rednote", r[1], date, time, r[-1], code=code, series=series, collection=r[2],
                                       source="rednote排期", prio=prio))
        elif "编号" in h and "合集" in h and "状态" in h and "日期" in h:
            for r in rows:
                code = r[2].strip()
                posts.append(make_post("rednote", f"钩子 {code}（{r[3]}）", parse_md_date(r[0]), parse_time(r[1]), r[-1], code=code,
                                       series="hooks", collection=r[3], hook=True, source="rednote排期", prio=prio))
    return posts


# ----------------------------------------------------------------------------- 复盘底表
def acct_status(s):
    """账号级「状态」格子：原话里有后台怎么登、要谁点允许这类内部记录，网站只给一个短词。"""
    s = re.sub(r"\s+", " ", (s or "").strip())
    if not s:
        return None
    if s.startswith("未取"):
        return "未取数"
    if s.startswith("未注册"):
        return "未注册"
    if "待实名" in s:
        return "待实名"
    if s.startswith("正常") or "状态正常" in re.split(r"[;；]", s)[0]:
        return "正常"
    m = re.search(r"(?<![无未没不非])(限流|封禁|封号|异常|违规)(?!已解除|解除|已恢复)", s)
    if m:
        return m.group(1)
    return re.split(r"[:：;；,，(（]", s)[0]


def num(s):
    s = (s or "").strip().replace(",", "").replace("，", "")
    if s in ("", "—", "-", "无", "待更新"):
        return None
    m = re.match(r"^-?\d+(\.\d+)?", s)
    if not m:
        return None
    v = float(m.group(0))
    if "万" in s:
        v *= 10000
    return int(v) if v == int(v) else v


def pct(s):
    m = re.match(r"^\s*(-?\d+(\.\d+)?)\s*%", s or "")
    return float(m.group(1)) if m else None


def parse_csv_metrics(path, posts_by_code, sources):
    account, per_post, extra, unmatched = [], [], [], Counter()
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        snap = r.get("快照时间(WIB)", "").strip()
        pid = platform_id(r.get("平台"), r.get("形式"))
        if not pid:
            unmatched[("平台", r.get("平台"))] += 1
            continue
        window = re.split(r"[;；]", (r.get("统计区间") or "").strip())[0].strip()  # 「;本期净增=…」是算法备注
        if window.startswith("未取") or window in ("—", "-"):
            window = None  # 没取到数的，原话是「要人点允许」这类内部记录；状态列已写「未取数」
        rec = dict(
            asof=snap, platform=pid, window=window, kind=r.get("复盘类型"),
            exposure=num(r.get("曝光或展现")), views=num(r.get("阅读或观看")), ctr=pct(r.get("点击率")),
            approx=True if re.search(r"约数|约\s*数|估", r.get("备注") or "") or re.search(r"万|\+|≈|约", r.get("曝光或展现") or "") else None,  # 备注写了「约数」或格子本身是「2.4万」「1万+」
            likes=num(r.get("点赞或赞同")), wow=num(r.get("在看或喜欢")), favorites=num(r.get("收藏")),
            comments=num(r.get("评论或留言")), shares=num(r.get("分享或转发")), fans_from_post=num(r.get("笔记涨粉")),
        )
        if r.get("层级") == "账号":
            # 备注是内部记录（后台怎么点、哪次没登上），网站是公开的，不输出原话
            rec.update(followers=num(r.get("粉丝总数")), following=num(r.get("关注数")), new=num(r.get("本期新增")),
                       lost=num(r.get("本期流失")), net=num(r.get("本期净增")), dm=num(r.get("私信数")),
                       status=acct_status(r.get("状态")), source="复盘底表")
            if pid == "wechat_article":
                rec["platform"] = "wechat"  # 账号级：公众号文章和贴图是同一个号
            if pid == "toutiao_article":
                rec["platform"] = "toutiao"
            account.append(rec)
        else:
            sid = guess_series(r.get("系列", ""), {})
            n = r.get("篇序", "").strip()
            code = None
            if sid and sid not in ("cards", "hooks"):
                mm = re.match(r"(\d+)", n)
                if n in ("总览", "总报告"):
                    code = f"{sid}-0"
                elif mm:
                    code = f"{sid}-{int(mm.group(1))}"
            elif sid == "hooks":
                mm = re.search(r"T\d{2}", n) or re.search(r"T\d{2}", r.get("标题", ""))
                code = mm.group(0) if mm else None
            elif sid == "cards":
                mm = re.match(r"(\d+)$", n)
                code = card_code(int(mm.group(1)) if mm else None, n + " " + r.get("标题", ""))
            rec.update(code=code, series=sid, title=r.get("标题"), published=(r.get("发布时间") or "").strip(), status=r.get("状态"),
                       basis=(r.get("时间口径") or "").strip())
            per_post.append(rec)
    # 篇序空着的行（12-28 快照里头条自动生成的微头条）：同平台、同发布时间的早期快照行有编号就沿用；同一分钟有两篇的按曝光数对
    coded = [m for m in per_post if m.get("code") and m.get("published")]
    for m in per_post:
        if m.get("code") or not m.get("published"):
            continue
        cands = [c for c in coded if c["platform"] == m["platform"] and c["published"] == m["published"] and c["asof"] != m["asof"]]
        same_exp = [c for c in cands if c.get("exposure") == m.get("exposure")]
        pick = None
        if len(same_exp) == 1:
            pick = same_exp[0]
        elif len(cands) == 1:
            pick = cands[0]
        elif same_exp:
            taken = {x.get("code") for x in per_post if x.get("asof") == m["asof"] and x.get("code")}
            pick = next((c for c in same_exp if c["code"] not in taken), None)
        if pick is not None:
            m["code"], m["series"] = pick["code"], pick.get("series")
            m["code_from"] = f"按发布时间对上 {pick['asof'][:10]} 快照的 {pick['code']}"
    seen_extra = set()
    for m in per_post:
        code, pid = m.get("code"), m["platform"]
        if code and (pid, code) in posts_by_code:
            continue
        # 底表里有、排期表里没有的（头条由文章自动生成的微头条等）：按底表补一条已发记录
        md = re.match(r"(\d{4}-\d{2}-\d{2})(?:\s+(\d{1,2}:\d{2}))?", m.get("published") or "")
        if md and (code or m.get("title")):
            key = (pid, code) if code else (pid, m["published"], norm_title(m.get("title")))
            if key in seen_extra:
                continue  # 同一篇在两个快照里都有，只补一条
            seen_extra.add(key)
            p = make_post(pid, m.get("title"), md.group(1), parse_time(md.group(2)) if md.group(2) else None,
                          m.get("status") or "已发（复盘底表）", code=code, series=m.get("series"), source="复盘底表", prio=0)
            p["sources"] = ["复盘底表"]
            extra.append(p)
        else:
            unmatched[("单篇", pid, m.get("series"), (m.get("title") or "")[:20])] += 1
    for k, v in unmatched.most_common(40):
        sources.warn(f"复盘底表没对上 {k} ×{v}")
    return account, per_post, extra


def parse_manual(path):
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if not (r.get("日期") or "").strip() or (r.get("日期") or "").startswith("#"):
                continue
            pid = platform_id(r.get("平台")) or r.get("平台")
            if pid in ("wechat_article", "wechat_image"):
                pid = "wechat"
            if pid in ("toutiao_article", "toutiao_micro"):
                pid = "toutiao"
            out.append(dict(asof=r["日期"].strip(), platform=pid, window=r.get("统计区间") or "手工录入", kind="manual",
                            followers=num(r.get("粉丝总数")), net=num(r.get("本期净增")), views=num(r.get("阅读或观看")),
                            exposure=num(r.get("曝光或展现")), likes=num(r.get("点赞")), favorites=num(r.get("收藏")),
                            comments=num(r.get("评论")), shares=num(r.get("分享")), dm=num(r.get("私信")),
                            note=(r.get("备注") or "")[:400], source="手工录入"))
    return out


# ----------------------------------------------------------------------------- 内容日历
def parse_calendar(paths, fmap):
    weeks = []
    prev_ref = DATE_REF[0]
    for path in paths:
        set_date_ref(path)  # 「内容日历_2026-12-24至2027-03-31_v6_…」：以区间起点为锚
        text = read_text(path)
        lines = text.splitlines()
        cur = None
        for i, ln in enumerate(lines):
            if ln.startswith("### "):
                h = ln[4:].strip()
                m = re.match(r"^(W\d+)\s+(S\d+)\s+(.+?)（(\d{1,2}-\d{1,2})\s*[一二三四五六日]?\s*[—–-]+\s*(\d{1,2}-\d{1,2})", h)
                m2 = re.match(r"^(W\d+)\s+(.+?)（(\d{1,2}-\d{1,2})\s*[一二三四五六日]?\s*[—–-]+\s*(\d{1,2}-\d{1,2})", h)
                m3 = re.match(r"^(\d{1,2}-\d{1,2})\s*[一二三四五六日]?\s*[—–-]+\s*(\d{1,2}-\d{1,2})\s*[一二三四五六日]?\s*·\s*(S\d+)?\s*(.+)$", h)
                if m:
                    cur = dict(week=m.group(1), series=m.group(2), name=m.group(3).strip(), start=parse_md_date(m.group(4)), end=parse_md_date(m.group(5)), items=[], file=os.path.basename(path))
                elif m2:
                    cur = dict(week=m2.group(1), series=None, name=m2.group(2).strip(), start=parse_md_date(m2.group(3)), end=parse_md_date(m2.group(4)), items=[], file=os.path.basename(path))
                elif m3:
                    cur = dict(week=None, series=m3.group(3), name=m3.group(4).strip(), start=parse_md_date(m3.group(1)), end=parse_md_date(m3.group(2)), items=[], file=os.path.basename(path))
                else:
                    cur = None
                if cur:
                    if cur["start"] and cur["end"] and cur["end"] < cur["start"]:
                        cur["end"] = str(int(cur["end"][:4]) + 1) + cur["end"][4:]  # 「6-28 — 7-4」跨到下半年
                    weeks.append(cur)
                continue
            if cur is not None and ln.startswith("|") and not re.match(r"^\|\s*-", ln):
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                if cells[0] in ("日期",) or len(cells) < 5:
                    continue
                m = re.match(r"^(\d{1,2}-\d{1,2})", cells[0])
                if not m:
                    continue
                idate = parse_md_date(m.group(1))
                if idate and cur.get("start") and idate < cur["start"][:4]:  # 周在 2027，日期却推成了 2026
                    idate = str(int(idate[:4]) + 1) + idate[4:]
                item = dict(date=idate, platforms=cells[1], title=cells[2], kind=cells[3], series=cells[4],
                            status=cells[-2] if len(cells) >= 8 else cells[-1])
                cur["items"].append(item)
    DATE_REF[0] = prev_ref
    # 系列名：S# → 日历里的名字
    names = {}
    for w in weeks:
        if w["series"] and w["series"] not in names:
            names[w["series"]] = w["name"]
    return weeks, names


# ----------------------------------------------------------------------------- 运行记录
def parse_activity(paths):
    out = []
    for path in paths:
        label = os.path.basename(path).replace("_运行记录.md", "").replace("运行记录.md", "").strip("_ ")
        text = read_text(path)
        lines = text.splitlines()
        for i, ln in enumerate(lines):
            if not ln.startswith("## "):
                continue
            h = ln[3:].strip()
            m = re.match(r"^(\d{4}-\d{2}-\d{2})\s*(\d{1,2}:\d{2})?", h)
            if not m:
                continue
            body = ""
            for j in range(i + 1, min(i + 6, len(lines))):
                s = lines[j].strip().lstrip("-*0123456789. ").strip()
                if s and not s.startswith("#") and not s.startswith("|"):
                    body = s
                    break
            out.append(dict(ts=m.group(1) + (" " + parse_time(m.group(2)) if m.group(2) else ""), log=label, title=h, summary=body[:160]))
    out.sort(key=lambda a: a["ts"], reverse=True)
    return out


# ----------------------------------------------------------------------------- 手机日历订阅（.ics）
def ics_text(s):
    return (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def ics_fold(line):
    """RFC 5545：一行最多 75 个字节，续行以一个空格开头。"""
    out, cur, n = [], "", 0
    for ch in line:
        b = len(ch.encode("utf-8"))
        if n + b > 73:
            out.append(cur)
            cur, n = " " + ch, 1 + b
        else:
            cur += ch
            n += b
    out.append(cur)
    return "\r\n".join(out)


def qr_batches(posts, win=6):
    """公众号扫码批次：按发布时间排序，批次日 = 这批里最晚能定的那篇的「发布日 − 6 天」，最晚 = 这批里最早要发的那篇。"""
    items = sorted([p for p in posts if p["platform"] in ("wechat_article", "wechat_image") and p["status"] in ("draft", "queued")
                    and p.get("date") and not p.get("due_passed")], key=lambda p: p.get("dt") or "")
    out = []
    for p in items:
        earliest = (dt.date.fromisoformat(p["date"]) - dt.timedelta(days=win)).isoformat()
        b = out[-1] if out else None
        if b and earliest <= b["deadline_date"]:
            b["items"].append(p)
            if earliest > b["day"]:
                b["day"] = earliest
        else:
            out.append(dict(day=earliest, deadline_date=p["date"], deadline=p.get("dt"), items=[p]))
    return out


def build_ics(posts, pname, now):
    utc = dt.timezone.utc
    stamp = now.astimezone(utc).strftime("%Y%m%dT%H%M%SZ")
    today = now.strftime("%Y-%m-%d")
    lo = (now - dt.timedelta(days=1)).strftime("%Y-%m-%d")
    hi = (now + dt.timedelta(days=60)).strftime("%Y-%m-%d")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ketikyuk//content dashboard//ZH", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "X-WR-CALNAME:ketikyuk 内容排期", "X-WR-TIMEZONE:Asia/Jakarta", "X-WR-CALDESC:全平台内容看板的排期，时间是 WIB（雅加达）",
             "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    n_ev = 0

    def event(uid, summary, desc, start=None, end=None, day=None, alarm=None):
        nonlocal n_ev
        n_ev += 1
        ev = ["BEGIN:VEVENT", f"UID:{uid}@ketikyuk.com", f"DTSTAMP:{stamp}"]
        if day:
            nxt = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()
            ev += [f"DTSTART;VALUE=DATE:{day.replace('-', '')}", f"DTEND;VALUE=DATE:{nxt.replace('-', '')}"]
        else:
            ev += [f"DTSTART:{start.astimezone(utc).strftime('%Y%m%dT%H%M%SZ')}", f"DTEND:{end.astimezone(utc).strftime('%Y%m%dT%H%M%SZ')}"]
        ev += [f"SUMMARY:{ics_text(summary)}", f"DESCRIPTION:{ics_text(desc)}", "URL:https://ketikyuk.com/dashboard/#ops"]
        if alarm:
            ev += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{ics_text(summary)}", f"TRIGGER:{alarm}", "END:VALARM"]
        ev.append("END:VEVENT")
        lines.extend(ev)

    status_name = {"scheduled": "已定时", "queued": "排队", "draft": "草稿"}
    for p in posts:
        if p["status"] not in status_name or not p.get("date") or not (lo <= p["date"] <= hi):
            continue
        if p["status"] == "queued" and p["date"] > (now + dt.timedelta(days=14)).strftime("%Y-%m-%d"):
            continue  # 排队的只放两周内的，免得日历太满
        if p["platform"] == "toutiao_coll":
            continue  # 合集任务单独做成全天事件
        t = p.get("time") or "09:00"
        start = dt.datetime.fromisoformat(f"{p['date']}T{t}:00").replace(tzinfo=WIB)
        tag = status_name[p["status"]] + ("·时间是估的" if p.get("time_approx") else "")
        desc = f"状态：{tag}\n编号：{p.get('code') or '—'} · 系列：{p.get('series') or '—'}" + (f"\n合集：{p['collection']}" if p.get("collection") else "") \
            + (f"\n表里原话：{p['status_raw']}" if p.get("status_raw") else "")
        event(re.sub(r"[^A-Za-z0-9.-]", "-", p["id"]), f"[{pname.get(p['platform'], p['platform'])}] {p['title']}" + ("（钩子）" if p.get("hook") else ""),
              desc, start=start, end=start + dt.timedelta(minutes=30))

    # 人工动作：全天事件带提醒
    micro = defaultdict(list)
    for p in posts:
        if p["platform"] == "toutiao_micro" and p["status"] == "queued" and p.get("date") and today <= p["date"] <= hi:
            micro[p["date"]].append(p)
    for day, ps in sorted(micro.items()):
        event(f"micro-{day}", f"微头条今天手发 {len(ps)} 条", "微头条没有定时，只能当天从草稿箱发；发前重勾「个人观点」。\n" + "\n".join(f"· {p.get('code') or ''} {p['title']}" for p in ps),
              day=day, alarm="PT8H")
    for i, b in enumerate(qr_batches(posts)):
        day = b["day"] if b["day"] >= today else today
        if day > hi:
            continue
        event(f"qr-{day}-{i}", f"公众号扫码：一次定 {len(b['items'])} 篇", f"最晚 {(b['deadline'] or b['deadline_date']).replace('T', ' ')} 前要扫。\n"
              + "\n".join(f"· {pname.get(p['platform'], '')} {p.get('code') or ''} {p['title']}（{p['date']} 发）" for p in b["items"]), day=day, alarm="PT9H")
    for p in posts:
        if p["platform"] == "toutiao_coll" and p["status"] != "published" and p.get("date") and lo <= p["date"] <= hi:
            event(re.sub(r"[^A-Za-z0-9.-]", "-", p["id"]), f"头条建合集：{p['title']}", "5 篇都发出后才能建；不算发布量。", day=p["date"], alarm="PT9H")
    lines.append("END:VCALENDAR")
    return "\r\n".join(ics_fold(l) for l in lines) + "\r\n", n_ev


# ----------------------------------------------------------------------------- 主流程
def build(src, out_dir, now):
    S = Sources(src)
    seed = load_seed("base_posts.json")
    coll_seed = load_seed("collections.json")

    f_master = S.pick("全平台已发内容总表", "全平台已发内容总表_v*.md")
    f_status = S.pick("排期状态表", "排期状态表_v*.md")
    f_queue = S.pick("全平台排期队列", "全平台排期队列_v*.md")
    f_zhihu = S.pick("知乎排队表", "知乎排队表_v*.md")
    f_rednote = S.pick("rednote英文_全系列定时排期", "rednote英文_全系列定时排期_v*.md")
    f_csv = S.pick("复盘数据底表", os.path.join("复盘", "复盘数据底表_v*.csv"))
    cal_files = [f for f in [S.pick("内容日历 1–3 月", "内容日历_2026-12-24至2027-03-31_v*.md"),
                             S.pick("内容日历 4–6 月", "内容日历_2027-04-01至2027-06-30_v*.md")] if f]
    log_files = sorted(glob.glob(os.path.join(src, "*运行记录.md")))

    def prio_of(path):
        return int(os.path.getmtime(path)) if path else 0

    all_posts = []
    fmap = {}
    set_date_ref(now.date())
    if f_queue:
        set_date_ref(f_queue)
        qp, fmap, cards_by_n = parse_queue(f_queue, prio_of(f_queue))
        CARDS_BY_N.update(cards_by_n)
        all_posts += qp
    s_by_folder = {v: k for k, v in fmap.items()}
    if f_master:
        set_date_ref(f_master)
        all_posts += parse_master(f_master, seed, prio_of(f_master))
    if f_status:
        set_date_ref(f_status)
        all_posts += parse_status_table(f_status, prio_of(f_status), S)
    if f_zhihu:
        set_date_ref(f_zhihu)
        all_posts += parse_zhihu(f_zhihu, prio_of(f_zhihu), s_by_folder)
    if f_rednote:
        set_date_ref(f_rednote)
        queue_en = {norm_title(p["title"]): (p["code"], p["series"]) for p in all_posts if p["platform"] == "rednote" and p.get("code")}
        all_posts += parse_rednote(f_rednote, prio_of(f_rednote), queue_en, seed)
    set_date_ref(now.date())

    # 合并：同一篇同一平台只留一条，状态取最新的来源；其他字段互相补
    pname = {x["id"]: x["name"] for x in PLATFORMS}
    merged = {}
    split_warned = set()
    for p in all_posts:
        if not p.get("date") and not p.get("code"):
            continue
        k = post_key(p)
        if k in merged and p.get("code") and p.get("date"):
            cur0 = merged[k]
            k_date = (p["platform"], p["code"], p["date"])
            if k_date in merged:
                k = k_date  # 已经拆成两篇的那一篇（如 3-31 的 S1-extra）
            elif p["source"] in cur0["sources"] and cur0.get("date") and p["date"] != cur0["date"] \
                    and norm_title(p.get("title")) != norm_title(cur0.get("title")):
                # 同一张表里同一个编号写了两篇：日期不同、标题也不同（S1-extra 的 3-30 和 3-31）→ 当两篇算，并提醒
                k = k_date
                if (p["platform"], p["code"]) not in split_warned:
                    split_warned.add((p["platform"], p["code"]))
                    S.warn(f"{p['source']}里 {pname.get(p['platform'], p['platform'])} 的编号 {p['code']} 用在了两篇上："
                           f"{cur0['date']}「{(cur0.get('title') or '')[:24]}」和 {p['date']}「{(p.get('title') or '')[:24]}」，看板按两篇算；建议给后一篇单独编号")
        if k not in merged:
            merged[k] = dict(p)
            merged[k]["sources"] = [p["source"]]
            continue
        cur = merged[k]
        cur["sources"].append(p["source"])
        newer = p["prio"] > cur["prio"]
        if newer:
            for f in ("status", "status_raw", "source", "prio", "date"):
                cur[f] = p[f]
            cur["review"] = p.get("review")  # 审核中标记跟着被采用的那句状态走，None 也要盖掉
            if p.get("time"):
                cur["time"] = p["time"]
        for f in ("title", "time", "collection", "series", "url", "note", "n", "code"):
            if not cur.get(f) and p.get(f):
                cur[f] = p[f]
        if p.get("hook"):
            cur["hook"] = True
        if p.get("url") and not cur.get("url"):
            cur["url"] = p["url"]

    posts = list(merged.values())

    # 系列
    weeks, s_names = parse_calendar(cal_files, fmap) if cal_files else ([], {})
    series = []
    for s in BASE_SERIES:
        series.append(dict(id=s["id"], name=s["name"], short=s["short"], kind="base", year=2026, total=s["total"]))
    for s in SPECIAL_SERIES:
        series.append(dict(id=s["id"], name=s["name"], short=s["short"], kind=s["kind"], year=2027))
    s_ids = sorted({p["series"] for p in posts if p.get("series") and p["series"].startswith("S")} | set(fmap) | set(s_names),
                   key=lambda x: int(x[1:]))
    for sid in s_ids:
        wk = next((w for w in weeks if w["series"] == sid), None)
        series.append(dict(id=sid, name=s_names.get(sid) or fmap.get(sid) or sid, short=fmap.get(sid) or s_names.get(sid, sid)[:6], kind="2027",
                           year=2027, folder=fmap.get(sid), week=wk["week"] if wk else None, start=wk["start"] if wk else None, end=wk["end"] if wk else None))
    series_ids = {s["id"] for s in series}
    for p in posts:
        if p.get("series") and p["series"] not in series_ids:
            S.warn(f"没认出系列 {p['series']}：{p['title'][:30]}")

    # 单篇指标
    posts_by_code = {(p["platform"], p["code"]): p for p in posts if p.get("code")}
    account, per_post, extra = ([], [], [])
    if f_csv:
        account, per_post, extra = parse_csv_metrics(f_csv, posts_by_code, S)
    for p in extra:
        k = post_key(p)
        if k not in merged:
            merged[k] = p
            posts.append(p)
            if p.get("code"):
                posts_by_code[(p["platform"], p["code"])] = p
    manual = parse_manual(os.path.join(HERE, "metrics_manual.csv"))
    account += manual
    # 同一个编号被拆成两篇的（S1-extra 3-30 和 3-31）：底表按发布日对到那一篇；对不上就不猜
    dup_codes = {k for k, c in Counter((p["platform"], p["code"]) for p in posts if p.get("code")).items() if c > 1}
    posts_by_code_date = {(p["platform"], p["code"], p["date"]): p for p in posts if p.get("code") and p.get("date")}
    latest_metric = {}
    for m in per_post:
        if not m.get("code"):
            continue
        pub_day = (m.get("published") or "")[:10] if (m["platform"], m["code"]) in dup_codes else ""
        k = (m["platform"], m["code"], pub_day)
        if k not in latest_metric or m["asof"] > latest_metric[k]["asof"]:
            latest_metric[k] = m
    for (pid, code, pub_day), m in sorted(latest_metric.items(), key=lambda kv: kv[1]["asof"]):
        if pub_day:
            p = posts_by_code_date.get((pid, code, pub_day))
            if p is None:
                S.warn(f"复盘底表里 {pid} {code}（{pub_day} 发）对不上拆开的两篇，指标没挂上")
                continue
        else:
            p = posts_by_code.get((pid, code))
        if p is not None:
            p["metrics"] = {k: m.get(k) for k in ("asof", "exposure", "views", "ctr", "likes", "wow", "favorites", "comments", "shares", "fans_from_post")}
            # 底表里有发布时间和「已发」状态，就是发出去了；排期表没来得及改的按底表算已发
            md = re.match(r"(\d{4}-\d{2}-\d{2})(?:\s+(\d{1,2}:\d{2}))?", (m.get("published") or "").strip())
            if md and classify_status(m.get("status") or "已发") == "published":
                if p["status"] in ("scheduled", "queued", "draft", "other"):
                    p["status"] = "published"
                    p["status_raw"] = f"已发（复盘底表 {m['asof'][:10]} 核到）"
                if p["status"] == "published" and ("WIB" in m.get("basis", "") or not m.get("basis")):
                    # 后台读到的发布时间最准：排期表只写了计划时段（19:00）或只写了日期的，按底表；
                    # 时间口径写的是「北京时间」的行不拿来改（那几行的数值其实也是 WIB，但不冒险）
                    p["date"] = md.group(1)
                    if md.group(2):
                        p["time"] = parse_time(md.group(2))
                        p.pop("time_approx", None)
            if m.get("title") and not p.get("title"):
                p["title"] = m["title"]
            if pid in ("toutiao_article", "zhihu") and m.get("title"):
                p["title"] = m["title"]  # 这两个平台的标题只有底表里有

    # 月-日没写年份、被推到过去的：还在排队/已定时却早于 45 天前，多半是年份推错了，提醒写全年份
    far = (now - dt.timedelta(days=45)).strftime("%Y-%m-%d")
    stale_pending = [p for p in posts if p["status"] in ("scheduled", "queued", "draft") and p.get("date") and p["date"] < far]
    if stale_pending:
        S.warn(f"{len(stale_pending)} 条还写着已定时/排队的日期早于 {far}（如 {pname.get(stale_pending[0]['platform'], '')} {stale_pending[0].get('code') or ''} "
               f"{stale_pending[0]['date']}）：表里只写「月-日」时年份是推出来的，隔年的请写全 YYYY-MM-DD")

    # 整理输出
    for p in posts:
        p.pop("prio", None)
        p.pop("n", None)
        p["srcs"] = len(set(p.pop("sources", [])))
        if not p.get("time") and p["status"] in ("scheduled", "queued", "draft", "paused") and p["platform"] in DEFAULT_TIME:
            p["time"] = DEFAULT_TIME[p["platform"]]
            p["time_approx"] = True
        p["dt"] = (p["date"] + "T" + (p["time"] or "00:00")) if p.get("date") else None
        p["due_passed"] = bool(p.get("dt") and p["status"] in ("scheduled", "queued", "draft") and p["dt"] < now.strftime("%Y-%m-%dT%H:%M"))
        p["id"] = f"{p['platform']}|{p.get('code') or ''}|{p.get('date') or ''}|{p.get('time') or ''}"
        for k in [k for k, v in p.items() if v is None or v == "" or v is False]:
            del p[k]
    posts.sort(key=lambda p: (p.get("dt") or "9999", p["platform"]))

    # 合集：种子 + 按 posts 现算
    coll = {}
    for c in coll_seed["collections"]:
        coll[(c["platform"], c["name"])] = dict(c, counts=Counter())
    for p in posts:
        if p.get("collection"):
            k = (p["platform"], p["collection"])
            if k not in coll:
                coll[k] = dict(platform=p["platform"], name=p["collection"], series=p.get("series"), status="（按排期表）", note="", counts=Counter())
            coll[k]["counts"][p["status"]] += 1
    collections = []
    for c in coll.values():
        c["counts"] = dict(c["counts"])
        collections.append(c)

    ics, n_ics = build_ics(posts, pname, now)
    counts = Counter(p["status"] for p in posts if p["platform"] != "toutiao_coll")
    meta = dict(
        built_at=now.strftime("%Y-%m-%d %H:%M"), tz="WIB (UTC+7)", sources=S.used, warnings=S.warnings,
        counts=dict(posts=len(posts), **counts), snapshots=dict(account=len(account), posts=len(per_post)),
        series_count=len(series), weeks=len(weeks), ics_events=n_ics,
    )

    os.makedirs(out_dir, exist_ok=True)

    def dump(name, obj):
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))

    dump("meta.json", meta)
    dump("platforms.json", PLATFORMS)
    dump("series.json", series)
    dump("posts.json", posts)
    dump("snapshots.json", dict(account=sorted(account, key=lambda a: a["asof"]), posts=per_post))
    dump("plan.json", dict(weeks=weeks, series_names=s_names))
    dump("activity.json", parse_activity(log_files)[:60])
    dump("collections.json", collections)
    with open(os.path.join(out_dir, "schedule.ics"), "w", encoding="utf-8", newline="") as fh:
        fh.write(ics)
    return meta, posts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=None, help="稿件和排期表所在的文件夹（默认读 config.json，再默认 D:\\下载\\印尼法规出海系列）")
    ap.add_argument("--out", default=os.path.join(HERE, "..", "data"))
    ap.add_argument("--now", default=None, help="当作现在的时间（WIB），如 2026-12-31T17:00；默认取系统时钟")
    a = ap.parse_args()
    src = a.src
    cfg = os.path.join(HERE, "config.json")
    if not src and os.path.exists(cfg):
        with open(cfg, encoding="utf-8") as fh:
            src = json.load(fh).get("src")
    src = src or DEFAULT_SRC
    if not os.path.isdir(src):
        sys.exit(f"文件夹不存在：{src}")
    now = dt.datetime.fromisoformat(a.now).replace(tzinfo=WIB) if a.now else dt.datetime.now(WIB)
    meta, posts = build(src, os.path.abspath(a.out), now)
    print(json.dumps(dict(built_at=meta["built_at"], counts=meta["counts"], snapshots=meta["snapshots"],
                          series=meta["series_count"], weeks=meta["weeks"]), ensure_ascii=False, indent=1))
    for s in meta["sources"]:
        print(f"  {s['label']:<28} v{s['version']}  {s['mtime']}  {s['file']}")
    if meta["warnings"]:
        print(f"\n{len(meta['warnings'])} 条提醒：")
        for w in meta["warnings"][:60]:
            print("  -", w)


if __name__ == "__main__":
    main()
