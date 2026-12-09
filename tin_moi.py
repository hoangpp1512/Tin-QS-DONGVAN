# -*- coding: utf-8 -*-
"""
Tong hop tin moi de dang Page "Quan su Phuong Dong Van" (Ninh Binh).

Chay:  python tin_moi.py
Ket qua: tin-moi.html (mo bang trinh duyet) + tin-moi.md
Nguon: Google News RSS (tieng Viet) + Trang TTDT phuong Dong Van.
"""
import html
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")
NOW = datetime.now(timezone.utc)

QUERIES = [
    ('"Ninh Bình"', "Ninh Bình"),
    ('"Ninh Bình" (quân sự OR quốc phòng OR "nghĩa vụ quân sự" OR "dân quân" OR "tuyển quân")', "Ninh Bình – quân sự"),
    ('"Đồng Văn" "Ninh Bình"', "Phường Đồng Văn"),
    ('"nghĩa vụ quân sự" (tuyển quân OR "Luật Nghĩa vụ quân sự" OR xử phạt)', "Nghĩa vụ quân sự"),
    ('"dân quân tự vệ" OR "quốc phòng toàn dân" OR "khu vực phòng thủ"', "Quốc phòng toàn dân"),
    ('"Hội Cựu chiến binh" (Ninh Bình OR "22/12" OR "37 năm")', "Cựu chiến binh"),
]

MIL_KW = ["quân sự", "quốc phòng", "nghĩa vụ quân sự", "dân quân", "tự vệ",
          "tuyển quân", "nhập ngũ", "cựu chiến binh", "biên phòng", "bộ đội",
          "quân đội", "phòng không", "diễn tập", "khu vực phòng thủ", "sẵn sàng chiến đấu",
          "22/12", "quốc phòng toàn dân", "an ninh", "trật tự"]
LOCAL_KW = ["ninh bình", "hoa lư", "tam điệp", "nho quan", "gia viễn",
            "yên mô", "yên khánh", "kim sơn", "vân long", "tràng an",
            "bái đính", "cúc phương", "phát diệm", "đồng giao", "hồng hà"]


def strip_accents(s):
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.replace("đ", "d").replace("Đ", "D").lower()


MIL_RE = [(k, re.compile(r"(?<![a-z0-9])" + re.escape(strip_accents(k)) + r"(?![a-z0-9])"))
          for k in MIL_KW]
LOCAL_RE = [(k, re.compile(r"(?<![a-z0-9])" + re.escape(strip_accents(k)) + r"(?![a-z0-9])"))
            for k in LOCAL_KW]


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/rss+xml, application/xml, text/xml, */*",
        "Accept-Language": "vi,en;q=0.8",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def gnews(query):
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(query) +
           "&hl=vi&gl=VN&ceid=VN:vi")
    raw = get(url)
    root = ET.fromstring(raw)
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate") or ""
        src = it.find("source")
        source = (src.text or "").strip() if src is not None else ""
        try:
            dt = parsedate_to_datetime(pub)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except Exception:
            dt = None
        out.append(dict(title=title, link=link, dt=dt, source=source))
    return out


def scrape_local():
    """Đọc tiêu đề mới trên trang TTĐT phường (không có RSS)."""
    url = "https://dongvan.ninhbinh.gov.vn/"
    try:
        raw = get(url).decode("utf-8", "ignore")
    except Exception:
        return []
    out, seen = [], set()
    for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', raw, re.S):
        href, text = m.group(1), re.sub(r"<[^>]+>", " ", m.group(2))
        text = html.unescape(re.sub(r"\s+", " ", text)).strip()
        if len(text) < 32 or text in seen:
            continue
        if not re.search(r"[àáảãạăâđêôơư]", text, re.I):
            continue
        if href.startswith("/"):
            href = urllib.parse.urljoin(url, href)
        if "dongvan.ninhbinh.gov.vn" not in href:
            continue
        seen.add(text)
        out.append(dict(title=text, link=href, dt=None, source="Cổng TTĐT phường Đồng Văn"))
    return out[:25]


def clean_title(t):
    # Google News: "Tieu de - Ten bao"
    return re.sub(r"\s+-\s+[^-]{3,60}$", "", t).strip()


def score(item):
    t = strip_accents(item["title"])
    s = 0
    local = any(r.search(t) for _, r in LOCAL_RE)
    if "dong van" in t and "ninh binh" in t:
        local = True
    mil = any(r.search(t) for _, r in MIL_RE)
    if local:
        s += 3
    if mil:
        s += 2
    if local and mil:
        s += 3
    if item["dt"]:
        age = (NOW - item["dt"]).total_seconds() / 86400
        if age <= 1:
            s += 3
        elif age <= 3:
            s += 2
        elif age <= 7:
            s += 1
    return s, local, mil


def pivot_ok(it):
    """Loai tin qua cu va tin 'Dong Van' cua Ha Giang."""
    if it["dt"] and (NOW - it["dt"]).days > 75:
        return False
    t = strip_accents(it["title"])
    if "dong van" in t and "ha giang" in t:
        return False
    return True


def collect():
    items, seen = [], set()
    for q, label in QUERIES:
        try:
            got = gnews(q)
        except Exception as e:
            print("  ! loi truy van '%s': %s" % (label, e))
            continue
        print("  + %-22s %d tin" % (label, len(got)))
        for it in got:
            key = strip_accents(clean_title(it["title"]))[:80]
            if key in seen:
                continue
            seen.add(key)
            it["query"] = label
            items.append(it)
    for it in scrape_local():
        key = strip_accents(it["title"])[:80]
        if key not in seen:
            seen.add(key)
            it["query"] = "Trang phường"
            items.append(it)
    for it in items:
        it["score"], it["local"], it["mil"] = score(it)
        it["clean"] = clean_title(it["title"])
    items = [i for i in items if pivot_ok(i)]
    items.sort(key=lambda x: (-x["score"], -(x["dt"].timestamp() if x["dt"] else 0)))
    return items


def ago(dt):
    if not dt:
        return ""
    d = (NOW - dt).total_seconds()
    if d < 3600:
        return "%d phút trước" % max(1, int(d / 60))
    if d < 86400:
        return "%d giờ trước" % int(d / 3600)
    n = int(d / 86400)
    return "hôm qua" if n == 1 else "%d ngày trước" % n


def esc(s):
    return html.escape(s, quote=True)


CSS = """
:root{--red:#7d0f16;--red2:#a5121b;--gold:#e8bf5c;--cream:#fff8ec;--ink:#26120f;--muted:#8a6f63}
*{box-sizing:border-box}
body{margin:0;background:#f4efe6;color:var(--ink);
 font:16px/1.5 "Segoe UI",system-ui,Arial,sans-serif}
header{background:linear-gradient(135deg,#5e0a10,#a5121b);color:#fff;padding:26px 22px 22px}
header h1{margin:0 0 4px;font-size:22px;letter-spacing:.4px}
header p{margin:0;color:#ffdca8;font-size:13px}
.wrap{max-width:980px;margin:0 auto;padding:18px 16px 60px}
.stats{display:flex;gap:10px;flex-wrap:wrap;margin:-30px 0 18px}
.stat{background:#fff;border:1px solid #e6d8c6;border-radius:12px;padding:10px 14px;
 box-shadow:0 6px 18px rgba(80,20,10,.08);font-size:13px;color:var(--muted)}
.stat b{display:block;font-size:20px;color:var(--red)}
h2{font-size:15px;text-transform:uppercase;letter-spacing:1.2px;color:var(--red);
 margin:30px 0 10px;padding-bottom:6px;border-bottom:2px solid var(--gold)}
.card{background:#fff;border:1px solid #e8dccb;border-left:5px solid #d8c6ae;
 border-radius:10px;padding:12px 14px;margin:0 0 10px}
.card.hot{border-left-color:#a5121b}
.card a{color:#231310;text-decoration:none;font-weight:600;font-size:16px}
.card a:hover{color:#a5121b;text-decoration:underline}
.meta{margin-top:6px;font-size:12px;color:var(--muted);display:flex;gap:12px;flex-wrap:wrap}
.tag{background:#fdf3dd;border:1px solid #efd9a8;color:#8a5a06;border-radius:20px;padding:1px 8px}
.tag.mil{background:#fdeaea;border-color:#f0c4c4;color:#951820}
.tag.local{background:#eaf5ea;border-color:#c8e3c8;color:#1d6b28}
footer{margin-top:34px;font-size:12px;color:var(--muted);text-align:center}
"""


def render(items):
    hot = [i for i in items if i["local"] and i["mil"]][:12]
    local = [i for i in items if i["local"] and not i["mil"]][:30]
    mil = [i for i in items if i["mil"] and not i["local"]][:30]
    rest = [i for i in items if not i["local"] and not i["mil"]][:12]

    def card(it, cls=""):
        tags = []
        if it["local"]:
            tags.append('<span class="tag local">Ninh Bình</span>')
        if it["mil"]:
            tags.append('<span class="tag mil">Quân sự – QP</span>')
        tags.append('<span class="tag">%s</span>' % esc(it["query"]))
        return ('<article class="card %s"><a href="%s" target="_blank" rel="noopener">%s</a>'
                '<div class="meta"><span>%s</span><span>%s</span>%s</div></article>'
                % (cls, esc(it["link"]), esc(it["clean"]),
                   esc(it["source"]), esc(ago(it["dt"])), "".join(tags)))

    def section(title, rows, hot=False):
        if not rows:
            return ""
        body = "".join(card(i, "hot" if hot else "") for i in rows)
        return "<h2>%s</h2>%s" % (esc(title), body)

    stamp = datetime.now().strftime("%H:%M – %d/%m/%Y")
    return """<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tin mới – Page Quân sự Đồng Văn</title><style>%s</style></head><body>
<header><div class="wrap" style="padding:0">
<h1>TIN MỚI ĐỂ ĐĂNG PAGE</h1>
<p>Quân sự – Quốc phòng phường Đồng Văn, tỉnh Ninh Bình &nbsp;•&nbsp; cập nhật %s</p>
</div></header>
<div class="wrap">
<div class="stats">
<div class="stat"><b>%d</b>tin đã lọc</div>
<div class="stat"><b>%d</b>tin Ninh Bình</div>
<div class="stat"><b>%d</b>tin quân sự – QP</div>
<div class="stat"><b>%d</b>gợi ý ưu tiên</div>
</div>
%s%s%s%s
<footer>Nguồn: Google News (tiếng Việt) + Cổng TTĐT phường Đồng Văn.<br>
Bấm vào tiêu đề để mở bài gốc. Kiểm tra lại nội dung trước khi đăng.</footer>
</div></body></html>""" % (
        CSS, stamp, len(items), len(local) + len(hot), len(mil) + len(hot), len(hot),
        section("Ưu tiên đăng – Ninh Bình & quân sự", hot, True),
        section("Tin Ninh Bình", local),
        section("Quân sự – Quốc phòng toàn quốc", mil),
        section("Tin khác đáng chú ý", rest),
    )


def render_md(items):
    lines = ["# Tin mới – Page Quân sự Đồng Văn",
             "_Cập nhật %s_" % datetime.now().strftime("%H:%M %d/%m/%Y"), ""]
    for it in items[:40]:
        mark = "**" if (it["local"] and it["mil"]) else ""
        lines.append("- %s%s%s — %s (%s) %s" % (
            mark, it["clean"], mark, it["source"], ago(it["dt"]), it["link"]))
    return "\n".join(lines)


def main():
    print("Dang lay tin...")
    items = collect()
    if not items:
        print("Khong lay duoc tin nao. Kiem tra ket noi mang.")
        return 1
    out_html = os.path.join(HERE, "tin-moi.html")
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(render(items))
    with open(os.path.join(HERE, "tin-moi.md"), "w", encoding="utf-8") as f:
        f.write(render_md(items))
    print("Da ghi %s  (%d tin)" % (out_html, len(items)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
