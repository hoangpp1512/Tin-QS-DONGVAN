# -*- coding: utf-8 -*-
"""
Ung dung tin tuc cho Page Quan su Phuong Dong Van.
Chay: python app_tin.py  ->  tao app.html (mo bang trinh duyet, khong can mang).
"""
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")
NOW = datetime.now(timezone.utc)
VN_TZ = timezone(timedelta(hours=7))

# Nguon truc tiep tai Ninh Binh
SRC_DONGVAN = "Cổng TTĐT phường Đồng Văn"
SRC_BAONB = "Báo Ninh Bình"
SRC_TINH = "Cổng TTĐT tỉnh Ninh Bình"
DONGVAN_SKIP = {
    "co-cau-to-chuc", "dang-uy-phuong", "thuong-truc-dang-uy", "van-phong-dang-uy",
    "uy-ban-kiem-tra", "ban-xay-dung-dang", "uy-ban-mttqvn", "hoi-dong-nhan-dan",
    "uy-ban-nhan-dan", "lanh-dao-ubnd-phuong", "van-phong-hdnd-va-ubnd",
    "phong-van-hoa-xa-hoi", "phong-kinh-te", "trung-tam-phuc-vu-hanh-chinh-cong",
    "doi-quan-ly", "toan-canh", "lich-su-van-hoa", "thang-canh-du-lich",
    "to-chuc-bo-may-hanh-chinh", "ban-do-hanh-chinh", "dieu-kien-tu-nhien",
    "thanh-tuu-kinh-te-xa-hoi", "tin-tuc-su-kien", "tin-hoat-dong-cua-tinh",
    "tin-hoat-dong-ubnd", "tin-hoat-dong-hdnd", "cong-tac-xay-dung-dang",
    "thu-tuc-hanh-chinh", "quyet-dinh-ban-hanh-tthc", "danh-sach", "van-ban-dieu-hanh",
    "cai-cach-hanh-chinh", "hoc-tap-lam-theo-tam-guong-bac", "van-hoa-xa-hoi",
    "y-te-giao-duc", "lich-lam-viec", "lien-he", "gop-y", "hoi-dap", "tim-kiem",
    "tuyen-dung", "thong-bao", "en",
}

LOCAL_Q = [
    '"Ninh Bình"',
    '"Ninh Bình" (quân sự OR quốc phòng OR "nghĩa vụ quân sự" OR "dân quân" OR "tuyển quân")',
    '"Đồng Văn" "Ninh Bình"',
    '"Ninh Bình" ("Hội Cựu chiến binh" OR "biên phòng" OR "diễn tập")',
]
NAT_Q = [
    '("quốc phòng" OR "quân đội") ("Bộ Quốc phòng" OR "Quân khu" OR "huấn luyện")',
    '"nghĩa vụ quân sự" (tuyển quân OR "Luật Nghĩa vụ quân sự" OR xử phạt)',
    '"dân quân tự vệ" OR "khu vực phòng thủ" OR "quốc phòng toàn dân"',
    '"Hội Cựu chiến binh" ("Bộ đội Cụ Hồ" OR "22/12" OR "phong trào")',
    '"biên phòng" (chủ quyền OR "an ninh biên giới" OR "cứu hộ")',
]

LOCAL_KW = ["ninh bình", "hoa lư", "tam điệp", "nho quan", "gia viễn", "yên mô",
            "yên khánh", "kim sơn", "vân long", "tràng an", "bái đính", "cúc phương",
            "phát diệm", "đồng giao", "hồng hà", "đồng văn"]
TOPICS = [
    ("tuyen-quan", "Tuyển quân", ["tuyển quân", "nhập ngũ", "gọi công dân", "khám sức khỏe",
                                  "sơ tuyển", "nghĩa vụ quân sự", "chốt quân số"]),
    ("chinh-sach", "Chính sách", ["chính sách", "chế độ", "trợ cấp", "thương binh",
                                  "liệt sĩ", "gia đình chính sách", "hậu phương"]),
    ("ccb", "Cựu chiến binh", ["cựu chiến binh", "bộ đội cụ hồ", "hội ccb"]),
    ("an-ninh", "An ninh – QP", ["an ninh", "quốc phòng", "diễn tập", "biên phòng",
                                 "phòng không", "sẵn sàng chiến đấu", "khu vực phòng thủ",
                                 "dân quân", "tự vệ", "cháy nổ", "trật tự"]),
]
MIL_KW = ["quân sự", "quốc phòng", "nghĩa vụ quân sự", "dân quân", "tự vệ", "tuyển quân",
          "nhập ngũ", "cựu chiến binh", "biên phòng", "bộ đội", "quân đội", "phòng không",
          "diễn tập", "khu vực phòng thủ", "sẵn sàng chiến đấu", "quốc phòng toàn dân",
          "an ninh", "trật tự", "22/12"]


def strip_accents(s):
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.replace("đ", "d").replace("Đ", "D").lower()


def rx(kw):
    return re.compile(r"(?<![a-z0-9])" + re.escape(strip_accents(kw)) + r"(?![a-z0-9])")


LOCAL_RE = [(k, rx(k)) for k in LOCAL_KW]
MIL_RE = [(k, rx(k)) for k in MIL_KW]
TOPIC_RE = [(slug, label, [rx(k) for k in kws]) for slug, label, kws in TOPICS]


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*",
        "Accept-Language": "vi,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def gnews(q):
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q)
           + "&hl=vi&gl=VN&ceid=VN:vi")
    root = ET.fromstring(get(url))
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate") or ""
        src = it.find("source")
        try:
            dt = parsedate_to_datetime(pub)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except Exception:
            dt = None
        out.append(dict(title=title, link=link, dt=dt,
                        source=(src.text or "").strip() if src is not None else ""))
    return out


def clean_title(t):
    return re.sub(r"\s+-\s+[^-]{3,70}$", "", t).strip()


def fetch_title(url):
    """Lay <title> cua bai bao, loi thi tra ve rong."""
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": UA, "Accept-Language": "vi,en;q=0.8"})
        raw = urllib.request.urlopen(req, timeout=12).read(300000)
        m = re.search(rb"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
        if not m:
            return ""
        txt = m.group(1)
        enc = "utf-8"
        head = raw[:2000].decode("latin-1", "ignore").lower()
        mm = re.search(r'charset=["\']?([\w-]+)', head)
        if mm:
            enc = mm.group(1)
        try:
            title = txt.decode(enc, "ignore")
        except Exception:
            title = txt.decode("utf-8", "ignore")
        title = html.unescape(re.sub(r"\s+", " ", title)).strip()
        return title[:200]
    except Exception:
        return ""


def clean_text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _attr(tag, name):
    m = re.search(r"\b" + name + r"\s*=\s*[\"']([^\"']*)", tag or "", re.I)
    return html.unescape(m.group(1)) if m else ""


def fetch_page(url, timeout=20):
    """Doc trang HTML, tu vuot cookie challenge (baoninhbinh.org.vn)."""
    cookie = None
    last = None
    for _ in range(2):
        headers = {"User-Agent": UA, "Accept-Language": "vi,en;q=0.8",
                   "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
        if cookie:
            headers["Cookie"] = cookie
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read(2500000)
                final = r.geturl()
                ct = r.headers.get("Content-Type", "")
        except Exception as e:
            last = e
            break
        enc = "utf-8"
        m = re.search(r"charset=[\"']?([\w-]+)", ct, re.I)
        if m:
            enc = m.group(1)
        else:
            m2 = re.search(rb"charset=[\"']?([\w-]+)", raw[:5000], re.I)
            if m2:
                enc = m2.group(1).decode("ascii", "ignore")
        text = raw.decode(enc, "ignore")
        mm = re.search(r'document\.cookie\s*=\s*"([^"]+)"', text)
        if len(text) < 800 and mm:
            cookie = mm.group(1).split(";")[0]
            continue
        return text, final
    if last:
        raise last
    return "", url


def extract_og_image(t):
    for pat in (
        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
        r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)',
    ):
        m = re.search(pat, t, re.I)
        if m:
            return html.unescape(m.group(1)).strip()
    return ""


def extract_published(t):
    pats = [
        r'"datePublished"\s*:\s*"([^"]+)"',
        r"name=['\"]DC\.Date['\"][^>]*content=['\"]([^'\"]+)",
        r"content=['\"]([^'\"]+)['\"][^>]*name=['\"]DC\.Date['\"]",
        r'property=["\']article:published_time["\'][^>]*content=["\']([^"\']+)',
        r'content=["\']([^"\']+)["\'][^>]*property=["\']article:published_time["\']',
        r'<time[^>]+datetime=["\']([^"\']+)',
    ]
    for p in pats:
        m = re.search(p, t, re.I)
        if not m:
            continue
        s = html.unescape(m.group(1)).strip().replace("\\/", "/")
        s = re.sub(r"^(\d{4}-\d{2}-\d{2})T(\d{2})-(\d{2})-(\d{2})", r"\1T\2:\3:\4", s)
        try:
            if len(s) > 10:
                dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=VN_TZ)
                return dt.astimezone(timezone.utc)
        except Exception:
            pass
        for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(s[:19], fmt).replace(tzinfo=VN_TZ).astimezone(timezone.utc)
            except Exception:
                pass
    return None


def article_meta(url, timeout=12):
    """Lay anh dai dien (og:image) va ngay dang cua bai bao."""
    try:
        t, _ = fetch_page(url, timeout=timeout)
    except Exception:
        return "", None
    return extract_og_image(t), extract_published(t)


def make_item(title, link, source, image="", dt=None, order=0, direct=True):
    title = re.sub(r"\s+", " ", title or "").strip()
    local, mil, topic = classify(title)
    return dict(title=title, link=link, source=source, image=image or "",
                ago=(ago(dt) if dt else ("vừa đăng" if direct else "")),
                ts=(dt.timestamp() if dt else max(0, NOW.timestamp() - order * 1800)),
                group="local", topic=topic, mil=mil, manual=False,
                direct=direct)


def dongvan_items(limit=24):
    home, _ = fetch_page("https://dongvan.ninhbinh.gov.vn/")
    found = {}
    for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', home, re.S | re.I):
        attrs, inner = m.group(1), m.group(2)
        href = html.unescape(_attr(attrs, "href"))
        if not href.startswith("https://dongvan.ninhbinh.gov.vn/"):
            continue
        path = urllib.parse.urlparse(href).path.strip("/")
        if not path or "/" in path or path in DONGVAN_SKIP:
            continue
        img_tag = re.search(r"<img\b[^>]*>", inner, re.I)
        img = _attr(img_tag.group(0), "src") if img_tag else ""
        alt = _attr(img_tag.group(0), "alt") if img_tag else ""
        text = clean_text(inner)
        title = ""
        for cand in (text, _attr(attrs, "title"), alt):
            if 16 <= len(cand) <= 260:
                title = cand
                break
        if not title:
            continue
        rec = found.setdefault(href, dict(title=title, link=href, image="", dt=None,
                                          order=len(found)))
        if len(title) > len(rec["title"]) and len(title) <= 260:
            rec["title"] = title
        if not rec["image"] and img:
            rec["image"] = img
        if rec["dt"] is None:
            chunk = home[max(0, m.start() - 400):m.end() + 400]
            dm = re.search(r"post-time[^>]*>\s*(\d{1,2})-(\d{1,2})(?:-(\d{4}))?", chunk)
            if dm:
                day, mon = int(dm.group(1)), int(dm.group(2))
                yr = int(dm.group(3)) if dm.group(3) else NOW.astimezone(VN_TZ).year
                try:
                    rec["dt"] = datetime(yr, mon, day, 7, 0, tzinfo=VN_TZ).astimezone(timezone.utc)
                except Exception:
                    pass
    cand = sorted(found.values(), key=lambda r: r["order"])[:limit]
    if not cand:
        return []
    with ThreadPoolExecutor(max_workers=6) as ex:
        metas = list(ex.map(lambda r: article_meta(r["link"]), cand))
    out = []
    for rec, (img, dt) in zip(cand, metas):
        use_dt = dt or rec["dt"]
        out.append(make_item(rec["title"], rec["link"], SRC_DONGVAN,
                             img or rec["image"], use_dt, rec["order"]))
    return out


def ninhbinh_items(limit=36):
    home, _ = fetch_page("https://ninhbinh.gov.vn/")
    found = {}
    for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', home, re.S | re.I):
        attrs, inner = m.group(1), m.group(2)
        title = clean_text(inner) or _attr(attrs, "title")
        if len(title) < 16:
            continue
        href = html.unescape(_attr(attrs, "href"))
        if not href:
            continue
        u = urllib.parse.urljoin("https://ninhbinh.gov.vn/", href)
        p = urllib.parse.urlparse(u)
        if p.netloc not in ("ninhbinh.gov.vn", "www.ninhbinh.gov.vn"):
            continue
        mm = re.match(r"^/([\w-]+)/([\w-]+)-(\d{4,9})$", p.path)
        if not mm or mm.group(1) == "tin-trong-nuoc-quoc-te":
            continue
        found.setdefault(u, dict(title=title, link=u, num=int(mm.group(3))))
    cand = sorted(found.values(), key=lambda r: -r["num"])[:limit]
    if not cand:
        return []
    with ThreadPoolExecutor(max_workers=6) as ex:
        metas = list(ex.map(lambda r: article_meta(r["link"]), cand))
    out = []
    for idx, (rec, (img, dt)) in enumerate(zip(cand, metas)):
        out.append(make_item(rec["title"], rec["link"], SRC_TINH, img, dt, idx))
    return out


def baoninhbinh_items(limit=80):
    home, _ = fetch_page("https://baoninhbinh.org.vn/")
    found = {}
    for blk in re.findall(r"<article\b[^>]*>(.*?)</article>", home, re.S | re.I):
        link, title = "", ""
        for am in re.finditer(r'<a\b([^>]*)>(.*?)</a>', blk, re.S | re.I):
            h = html.unescape(_attr(am.group(1), "href"))
            if "baoninhbinh.org.vn/" in h and re.search(r"-\d{12,15}\.html$", h):
                link = h
                title = _attr(am.group(1), "title") or clean_text(am.group(2))
                if title:
                    break
        if not link:
            continue
        if len(title) < 14:
            hm = re.search(r"<h[23][^>]*>(.*?)</h[23]>", blk, re.S | re.I)
            if hm:
                title = clean_text(hm.group(1))
        if len(title) < 14:
            continue
        im = re.search(r"<img\b[^>]*>", blk, re.I)
        img = _attr(im.group(0), "src") if im else ""
        if img.startswith("/"):
            img = "https://baoninhbinh.org.vn" + img
        dt = None
        dm = re.search(r"-(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})(\d{3})\.html$", link)
        if dm:
            yy, mo, dd, hh, mi, ss = [int(x) for x in dm.groups()[:6]]
            try:
                dt = datetime(2000 + yy, mo, dd, hh, mi, ss, tzinfo=VN_TZ).astimezone(timezone.utc)
            except Exception:
                dt = None
        prev = found.get(link)
        if prev is None or (dt and (prev["dt"] is None or dt > prev["dt"])):
            found[link] = dict(title=title, link=link, image=img, dt=dt)
    cand = sorted(found.values(),
                  key=lambda r: -(r["dt"].timestamp() if r["dt"] else 0))[:limit]
    missing = [r for r in cand if not r["image"]]
    if missing:
        with ThreadPoolExecutor(max_workers=6) as ex:
            metas = list(ex.map(lambda r: article_meta(r["link"]), missing))
        for r, (img, _dt) in zip(missing, metas):
            if img:
                r["image"] = img
    return [make_item(r["title"], r["link"], SRC_BAONB, r["image"], r["dt"], idx)
            for idx, r in enumerate(cand)]


def direct_items():
    out = []
    for name, fn in (("dongvan", dongvan_items), ("baoninhbinh", baoninhbinh_items),
                     ("ninhbinh", ninhbinh_items)):
        try:
            got = fn()
        except Exception as e:
            print("  ! nguon %s: %s" % (name, e))
            got = []
        print("  + %-11s %d tin" % (name, len(got)))
        out += got
    return out


def fetch_link_meta(url):
    """Lay title + og:image cua link tu them."""
    try:
        t, _ = fetch_page(url, timeout=12)
        m = re.search(r"<title[^>]*>(.*?)</title>", t, re.S | re.I)
        title = clean_text(m.group(1))[:200] if m else ""
        return title, extract_og_image(t)
    except Exception:
        return "", ""


def manual_items():
    """Doc links.txt: moi dong  URL | Tieu de (tuy chon) | local/national (tuy chon)."""
    path = os.path.join(HERE, "links.txt")
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split("|")]
            url = parts[0]
            if not re.match(r"^https?://", url, re.I):
                continue
            image = ""
            title = parts[1] if len(parts) > 1 and parts[1] else ""
            if not title or not image:
                t, image = fetch_link_meta(url)
                if not title:
                    title = t
            if not title:
                title = urllib.parse.urlparse(url).netloc
            hint = parts[2].lower() if len(parts) > 2 else ""
            local, mil, topic = classify(title + " " + url)
            if hint in ("local", "national"):
                group = hint
            else:
                group = "local" if local else "national"
            host = urllib.parse.urlparse(url).netloc.replace("www.", "")
            out.append(dict(title=title, link=url, source=host, image=image,
                            ago="vừa thêm", ts=NOW.timestamp(), group=group,
                            topic=topic, mil=mil or True, manual=True, direct=False))
    return out



def classify(title):
    t = strip_accents(title)
    local = any(r.search(t) for _, r in LOCAL_RE)
    mil = any(r.search(t) for _, r in MIL_RE)
    topic = "hoat-dong"
    for slug, _, regs in TOPIC_RE:
        if any(r.search(t) for r in regs):
            topic = slug
            break
    return local, mil, topic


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


def collect():
    items, seen = [], set()
    for group, queries in (("local", LOCAL_Q), ("national", NAT_Q)):
        for q in queries:
            got = []
            for attempt in range(3):
                try:
                    got = gnews(q)
                    break
                except Exception as e:
                    if attempt == 2:
                        print("  ! loi:", q, e)
                    else:
                        time.sleep(3 * (attempt + 1))
            print("  + %-9s %d tin" % (group, len(got)))
            for it in got:
                key = strip_accents(clean_title(it["title"]))[:90]
                if key in seen:
                    continue
                seen.add(key)
                it["clean"] = clean_title(it["title"])
                local, mil, topic = classify(it["clean"])
                if group == "local" and not local:
                    continue
                if group == "national" and local:
                    continue
                if it["dt"] and (NOW - it["dt"]).days > 90:
                    continue
                it.update(group=group, mil=mil, topic=topic,
                          ago=ago(it["dt"]),
                          ts=it["dt"].timestamp() if it["dt"] else 0)
                items.append(it)
    items.sort(key=lambda x: -x["ts"])
    return items


PAGE = r"""<!doctype html>
<html lang="vi"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tin cho Page Quân sự Đồng Văn</title>
<style>
:root{--red:#7d0f16;--red2:#a5121b;--gold:#e8bf5c;--cream:#fff8ec;
--ink:#241310;--muted:#856c60;--line:#eadccb;--bg:#f4efe7}
*{box-sizing:border-box}
html,body{margin:0}
body{background:var(--bg);color:var(--ink);font:15px/1.55 "Segoe UI",system-ui,Arial,sans-serif}
header{background:linear-gradient(140deg,#5b0a10,#8e1017 55%,#a5121b);color:#fff;
padding:22px 20px 18px;position:sticky;top:0;z-index:20;box-shadow:0 6px 20px rgba(70,10,10,.18)}
.hd{max-width:1060px;margin:0 auto}
.k{font-size:11px;letter-spacing:2.6px;color:#f2cf95;text-transform:uppercase}
h1{margin:4px 0 2px;font-size:21px;letter-spacing:.2px}
.sub{font-size:12.5px;color:#ffddb4}
.tools{max-width:1060px;margin:14px auto 0;display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.search{flex:1 1 260px;position:relative}
.search input{width:100%;padding:11px 14px 11px 38px;border-radius:11px;border:1px solid #f0d9b4;
background:#fffdf8;color:var(--ink);font:15px inherit;outline:none}
.search input:focus{border-color:var(--gold);box-shadow:0 0 0 3px rgba(232,191,92,.25)}
.search svg{position:absolute;left:12px;top:12px;opacity:.5}
.tabs{display:flex;background:rgba(0,0,0,.18);border-radius:11px;padding:3px;gap:2px}
.tabs button{border:0;background:transparent;color:#ffe6c6;padding:8px 14px;border-radius:8px;
font:600 13.5px inherit;cursor:pointer;white-space:nowrap}
.tabs button.on{background:#fff8ec;color:var(--red)}
.tabs b{font-weight:700;opacity:.75;font-size:11.5px}
main{max-width:1060px;margin:0 auto;padding:16px 18px 70px}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin:2px 0 14px}
.chip{border:1px solid var(--line);background:#fff;color:#6d5549;border-radius:20px;
padding:5px 12px;font:600 12.5px inherit;cursor:pointer}
.chip.on{background:var(--red);border-color:var(--red);color:#fff}
.meta{font-size:12px;color:var(--muted);margin-bottom:12px;display:flex;gap:14px;flex-wrap:wrap}
#list{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:16px;align-items:stretch}
.card{background:#fff;border:1px solid var(--line);border-radius:12px;overflow:hidden;
display:flex;flex-direction:column;min-width:0;transition:.16s}
.card:hover{border-color:#e2cdb2;box-shadow:0 10px 24px rgba(90,20,10,.1);transform:translateY(-2px)}
.thumb{position:relative;display:block;aspect-ratio:16/10;background:#3a0a0f;overflow:hidden}
.thumb .ph{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;
text-align:center;padding:14px;background:
radial-gradient(circle at 25% 18%,rgba(240,196,84,.38),transparent 46%),
radial-gradient(circle at 82% 86%,rgba(198,26,32,.55),transparent 55%),
linear-gradient(135deg,#5b0d12,#240507);color:#ffe2a0;font:700 12.5px/1.32 "Segoe UI",system-ui,Arial,sans-serif;
letter-spacing:.4px;text-transform:uppercase}
.thumb .ph::before{content:"★";display:block;font-size:22px;line-height:1;color:var(--gold);margin-bottom:6px}
.thumb .ph span{display:block;max-width:88%}
.thumb img{position:absolute;inset:0;z-index:1;width:100%;height:100%;object-fit:cover;display:block;background:#eee}
.card .body{display:flex;flex-direction:column;gap:10px;padding:11px 12px 12px;flex:1;min-width:0}
.card a.title{color:#22120f;text-decoration:none;font-weight:700;font-size:14.6px;line-height:1.42;
display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;min-height:42px}
.card a.title:hover{color:var(--red2)}
.tag{border-radius:20px;padding:1px 9px;border:1px solid #efd9a8;background:#fdf4de;color:#8a5a06}
.tag.qp{background:#fdeaea;border-color:#f0c4c4;color:#951820}
.tag.new{background:#e8f6e9;border-color:#bfe0c0;color:#1d6b28}
.info{margin-top:auto;background:#faf5ec;border:1px solid #efe2cf;border-radius:8px;padding:7px 8px;
display:flex;gap:5px 6px;flex-wrap:wrap;align-items:center;font-size:11px;line-height:1.3;color:var(--muted)}
.info .time{white-space:nowrap}
.info .tag{font-size:10.5px;padding:0 7px;line-height:1.55}
.info .tag.src{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
background:#f3e7d2;border-color:#e8d5b2;color:#6d4412}
.empty{grid-column:1/-1;background:#fff;border:1px dashed var(--line);border-radius:12px;padding:36px;text-align:center;color:var(--muted)}
footer{max-width:1060px;margin:0 auto;padding:0 18px 40px;font-size:11.5px;color:var(--muted)}
footer a{color:var(--muted)}
.btn{border:1px solid #f0d9b4;background:#fff8ec;color:var(--red);border-radius:10px;
padding:9px 13px;font:700 13px inherit;cursor:pointer;display:inline-flex;gap:6px;align-items:center}
.btn:hover{background:#fff}
.btn:disabled{opacity:.6;cursor:wait}
.btn.ghost{background:transparent;color:#ffe6c6;border-color:rgba(255,255,255,.4)}
.modal{position:fixed;inset:0;background:rgba(30,5,8,.55);display:none;align-items:center;
justify-content:center;padding:18px;z-index:50}
.modal.on{display:flex}
.box{background:#fffdf8;border-radius:16px;padding:20px;width:min(470px,100%);
box-shadow:0 24px 60px rgba(0,0,0,.35)}
.box h3{margin:0 0 4px;color:var(--red);font-size:17px}
.box p{margin:0 0 14px;font-size:12.5px;color:var(--muted);line-height:1.5}
.field{display:block;margin-bottom:11px}
.field span{display:block;font-size:12px;font-weight:700;color:#6d5549;margin-bottom:5px}
.field input,.field select{width:100%;padding:10px 12px;border:1px solid var(--line);
border-radius:9px;font:14px inherit;background:#fff;color:var(--ink)}
.actions{display:flex;gap:8px;justify-content:flex-end;margin-top:6px}
.toast{position:fixed;left:50%;bottom:26px;transform:translateX(-50%) translateY(20px);
background:#26120f;color:#ffe9c9;padding:11px 16px;border-radius:10px;font-size:13px;
opacity:0;pointer-events:none;transition:.25s;z-index:60;max-width:90vw;text-align:center}
.toast.on{opacity:1;transform:translateX(-50%) translateY(0)}
@media(max-width:560px){h1{font-size:18px}.tabs button{padding:7px 10px;font-size:12.5px}
 main{padding:12px 12px 50px}#list{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
 .card .body{padding:9px 9px 10px;gap:8px}.card a.title{font-size:13px;line-height:1.38;min-height:36px;-webkit-line-clamp:4}
 .info{padding:6px;font-size:10px;gap:4px 5px}.info .tag{font-size:9.5px;padding:0 5px}
 .thumb .ph{font-size:10.5px;padding:8px}.thumb .ph::before{font-size:16px}}
@media(max-width:340px){#list{grid-template-columns:1fr}}
</style></head><body>
<header><div class="hd">
<div class="k">Page Quân sự – Phường Đồng Văn</div>
<h1>Tin mới đáng đăng</h1>
<div class="sub">Cập nhật __TIME__ &nbsp;•&nbsp; __TOTAL__ tin &nbsp;•&nbsp; Google News + nguồn Ninh Bình</div>
<div class="tools">
  <div class="search">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#7a6459" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
    <input id="q" type="search" placeholder="Tìm theo từ khóa: tuyển quân, CCB, biên phòng…">
  </div>
  <div class="tabs" id="tabs">
    <button data-g="local" class="on">Trong Ninh Bình <b id="cl"></b></button>
    <button data-g="national">Ngoài Ninh Bình <b id="cn"></b></button>
  </div>
  <button class="btn" id="btnAdd">＋ Thêm link</button>
  <button class="btn" id="btnRefresh">⟳ Cập nhật</button>
  <button class="btn ghost" id="btnCfg" title="Cài đặt">⚙</button>
</div>
</div></header>

<main>
  <div class="chips" id="chips"></div>
  <div class="meta"><span id="count"></span><span>Bấm tiêu đề để mở bài gốc</span></div>
  <div id="list"></div>
</main>

<footer>
  Dữ liệu tổng hợp tự động, chỉ để chọn bài. Kiểm tra lại nội dung và bản quyền ảnh trước khi đăng.<br>
  Nguồn: Google News VN • Cổng TTĐT phường Đồng Văn • Báo Ninh Bình • Cổng TTĐT tỉnh Ninh Bình • Báo Quân đội nhân dân.
</footer>

<div class="modal" id="mAdd"><div class="box">
  <h3>Thêm link báo</h3>
  <p>Dán link bài viết, hệ thống sẽ lấy tiêu đề và đưa vào danh sách. Cần đăng nhập GitHub.</p>
  <label class="field"><span>Link bài báo</span>
    <input id="lnkUrl" type="url" placeholder="https://..."></label>
  <label class="field"><span>Tiêu đề (không bắt buộc)</span>
    <input id="lnkTitle" type="text" placeholder="Để trống sẽ tự lấy tiêu đề"></label>
  <label class="field"><span>Nhóm tin</span>
    <select id="lnkGroup">
      <option value="auto">Tự động</option>
      <option value="local">Trong Ninh Bình</option>
      <option value="national">Ngoài Ninh Bình</option>
    </select></label>
  <div class="actions">
    <button class="btn ghost" style="color:#6d5549;border-color:#e3d3be" data-close="mAdd">Hủy</button>
    <button class="btn" id="btnSend">Gửi</button>
  </div>
</div></div>

<div class="modal" id="mCfg"><div class="box">
  <h3>Cập nhật ngay</h3>
  <p>Dán GitHub token (quyền <b>Actions: Read and write</b>) để bấm cập nhật không cần chờ 6 giờ.
     Token chỉ lưu trên trình duyệt này.</p>
  <label class="field"><span>GitHub token</span>
    <input id="cfgToken" type="password" placeholder="github_pat_..."></label>
  <p id="cfgInfo" style="font-size:12px;color:#6d5549;margin:0 0 10px"></p>
  <p><a href="https://github.com/settings/personal-access-tokens/new" target="_blank"
        rel="noopener">Tạo token mới</a> — chọn đúng repo, mục Actions: Read and write.
     Token classic thì cần quyền <b>repo</b> + <b>workflow</b>.</p>
  <div class="actions">
    <button class="btn ghost" style="color:#6d5549;border-color:#e3d3be" id="btnTest">Kiểm tra</button>
    <button class="btn ghost" style="color:#6d5549;border-color:#e3d3be" data-close="mCfg">Đóng</button>
    <button class="btn" id="btnSaveCfg">Lưu</button>
  </div>
</div></div>

<div class="toast" id="toast"></div>

<script>
const DATA = __DATA__;
const REPO = "__REPO__";
const LABEL = {local:"Ninh Bình", national:"Toàn quốc"};
const TOPIC_LABEL = {"tuyen-quan":"Tuyển quân", "chinh-sach":"Chính sách", "ccb":"Cựu chiến binh",
  "an-ninh":"An ninh – QP", "hoat-dong":"Hoạt động"};
let group = "local", topic = "uu-tien", text = "";

const listEl = document.getElementById("list");
const chipsEl = document.getElementById("chips");
document.getElementById("cl").textContent = DATA.filter(d=>d.group==="local").length;
document.getElementById("cn").textContent = DATA.filter(d=>d.group==="national").length;

function chipHtml(){
  const items = [["uu-tien","Ưu tiên QP"],["all","Tất cả"]].concat(Object.entries(TOPIC_LABEL));
  chipsEl.innerHTML = items.map(([k,v])=>`<button class="chip ${topic===k?"on":""}" data-t="${k}">${v}</button>`).join("");
}
function esc(s){
  return String(s == null ? "" : s).replace(/[&<>"']/g, c =>
    ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
function render(){
  const q = text.trim().toLowerCase();
  const rows = DATA.filter(d =>
    d.group === group &&
    (topic === "all" || (topic === "uu-tien" ? d.mil : d.topic === topic)) &&
    (!q || d.title.toLowerCase().includes(q) || (d.source||"").toLowerCase().includes(q))
  );
  document.getElementById("count").textContent =
    rows.length + " tin" + (topic==="uu-tien" ? " quân sự – quốc phòng" :
                            topic==="all" ? "" : " • "+TOPIC_LABEL[topic]);
  if(!rows.length){ listEl.innerHTML = '<div class="empty">Không có tin phù hợp. Thử bỏ bộ lọc hoặc từ khóa khác.</div>'; return; }
  listEl.innerHTML = rows.map(d=>{
    const isNew = d.manual || (d.ts && (Date.now()/1000 - d.ts) < 43200);
    const link = esc(d.link);
    const source = esc(d.source || "Tin mới");
    const img = d.image
      ? `<img src="${esc(d.image)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`
      : "";
    return `<article class="card">
      <a class="thumb" href="${link}" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true">
        <span class="ph"><span>${source}</span></span>${img}
      </a>
      <div class="body">
        <a class="title" href="${link}" target="_blank" rel="noopener">${esc(d.title)}</a>
        <div class="info">
          <span class="tag src">${source}</span>
          <span class="time">${esc(d.manual ? "vừa thêm" : (d.ago || ""))}</span>
          ${d.manual ? '<span class="tag new">Tự thêm</span>' : (isNew ? '<span class="tag new">Mới</span>' : "")}
          ${d.mil ? '<span class="tag qp">Quân sự – QP</span>' : ""}
          ${d.topic !== "hoat-dong" ? '<span class="tag">' + esc(TOPIC_LABEL[d.topic] || "") + '</span>' : ""}
        </div>
      </div>
    </article>`;
  }).join("");
}
document.getElementById("tabs").addEventListener("click", e=>{
  const b = e.target.closest("button"); if(!b) return;
  group = b.dataset.g;
  [...document.querySelectorAll("#tabs button")].forEach(x=>x.classList.toggle("on", x===b));
  topic = "uu-tien"; chipHtml(); render();
});
chipsEl.addEventListener("click", e=>{
  const b = e.target.closest(".chip"); if(!b) return;
  topic = b.dataset.t; chipHtml(); render();
});
document.getElementById("q").addEventListener("input", e=>{ text = e.target.value; render(); });
document.addEventListener("keydown", e=>{ if(e.key==="/" && document.activeElement.id!=="q"){ e.preventDefault(); document.getElementById("q").focus(); }});

/* ---------------- them link ---------------- */
const toastEl = document.getElementById("toast");
let toastTimer = null;
function toast(msg, ms){
  toastEl.textContent = msg; toastEl.classList.add("on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(()=>toastEl.classList.remove("on"), ms||4000);
}
function openModal(id){ document.getElementById(id).classList.add("on"); }
function closeModal(id){ document.getElementById(id).classList.remove("on"); }

document.getElementById("btnAdd").onclick = ()=>{
  if(!REPO){ toast("Chưa cấu hình repo GitHub."); return; }
  const saved = localStorage.getItem("tin_last_url") || "";
  document.getElementById("lnkUrl").value = "";
  document.getElementById("lnkTitle").value = "";
  openModal("mAdd");
  setTimeout(()=>document.getElementById("lnkUrl").focus(), 60);
};

document.getElementById("btnSend").onclick = ()=>{
  const url = document.getElementById("lnkUrl").value.trim();
  const title = document.getElementById("lnkTitle").value.trim();
  const grp = document.getElementById("lnkGroup").value;
  if(!/^https?:\/\/.+/i.test(url)){ toast("Link chưa đúng. Phải bắt đầu bằng http:// hoặc https://"); return; }
  const body = `Link: ${url}\nTieu de: ${title}\nNhom: ${grp}\n\n(Gui tu trang tin Quan su Dong Van)`;
  const issue = `https://github.com/${REPO}/issues/new?title=${encodeURIComponent("[Link] " + (title || url))}` +
                `&body=${encodeURIComponent(body)}`;
  localStorage.setItem("tin_last_url", url);
  window.open(issue, "_blank");
  closeModal("mAdd");
  toast("Đã mở GitHub. Bấm Create để gửi link.");
};

/* ---------------- cap nhat ngay ---------------- */
const btnRefresh = document.getElementById("btnRefresh");

async function getBranch(){
  const saved = localStorage.getItem("tin_branch");
  if(saved) return saved;
  try{
    const r = await fetch(`https://api.github.com/repos/${REPO}`, {headers:{Accept:"application/vnd.github+json"}});
    if(r.ok){
      const j = await r.json();
      if(j.default_branch){ localStorage.setItem("tin_branch", j.default_branch); return j.default_branch; }
    }
  }catch(e){}
  return "main";
}

btnRefresh.onclick = async ()=>{
  if(!REPO){ toast("Chưa cấu hình repo GitHub."); return; }
  const token = localStorage.getItem("tin_gh_token");
  if(!token){
    window.open(`https://github.com/${REPO}/actions/workflows/pages.yml`, "_blank");
    toast("Đã mở tab Actions — bấm nút Run workflow ở đó. Muốn 1 nút là chạy, lưu token ở ⚙.", 9000);
    return;
  }
  btnRefresh.disabled = true;
  const old = btnRefresh.textContent;
  btnRefresh.textContent = "Đang cập nhật…";
  try{
    const branch = await getBranch();
    const t0 = Date.now();
    const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/pages.yml/dispatches`, {
      method: "POST",
      headers: {Authorization: "Bearer " + token, Accept: "application/vnd.github+json"},
      body: JSON.stringify({ref: branch})
    });
    if(!r.ok){
      const hint = r.status === 401 ? "Token sai hoặc đã hết hạn"
        : r.status === 403 ? "Token thiếu quyền Actions: Read and write"
        : r.status === 404 ? "Sai tên repo, hoặc token không được cấp cho repo này"
        : r.status === 422 ? `Nhánh '${branch}' không tồn tại — vào ⚙ bấm Kiểm tra`
        : "HTTP " + r.status;
      throw new Error(hint);
    }
    toast("Đã gửi yêu cầu, chờ 1–2 phút…", 8000);
    for(let i=0;i<40;i++){
      await new Promise(s=>setTimeout(s, 6000));
      const rr = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/pages.yml/runs?event=workflow_dispatch&per_page=5`,
        {headers: {Authorization: "Bearer " + token, Accept: "application/vnd.github+json"}});
      if(!rr.ok) continue;
      const j = await rr.json();
      const runs = j.workflow_runs || [];
      const run = runs.find(x => new Date(x.created_at).getTime() >= t0 - 20000);
      if(!run) continue;                     // chua thay lan chay moi, cho tiep
      if(run.status === "completed"){
        if(run.conclusion === "success"){ toast("Xong, đang tải lại…"); setTimeout(()=>{ location.replace(location.pathname + "?t=" + Date.now()); }, 900); }
        else { toast("Lần chạy bị lỗi (" + run.conclusion + "). Mở tab Actions để xem log.", 9000); }
        return;
      }
    }
    toast("Vẫn đang chạy, xem tab Actions.");
  }catch(e){
    toast("Không chạy được: " + e.message, 9000);
  }finally{
    btnRefresh.disabled = false; btnRefresh.textContent = old;
  }
};

/* ---------------- cau hinh token ---------------- */
document.getElementById("btnCfg").onclick = ()=>{
  document.getElementById("cfgToken").value = localStorage.getItem("tin_gh_token") || "";
  const info = document.getElementById("cfgInfo");
  info.textContent = REPO ? ("Repo: " + REPO + (localStorage.getItem("tin_branch") ? " • nhánh: " + localStorage.getItem("tin_branch") : "")) : "Chưa cấu hình repo.";
  openModal("mCfg");
};
document.getElementById("btnTest").onclick = async ()=>{
  const info = document.getElementById("cfgInfo");
  if(!REPO){ info.textContent = "Chưa cấu hình repo."; return; }
  info.textContent = "Đang kiểm tra…";
  try{
    const token = localStorage.getItem("tin_gh_token");
    const headers = {Accept: "application/vnd.github+json"};
    if(token) headers.Authorization = "Bearer " + token;

    const r = await fetch(`https://api.github.com/repos/${REPO}`, {headers});
    if(!r.ok){ info.textContent = "Không truy cập được repo (HTTP " + r.status + ")."; return; }
    const j = await r.json();
    const branch = j.default_branch || "main";
    localStorage.setItem("tin_branch", branch);

    let pages = "Pages: cần token để kiểm tra";
    try{
      const p = await fetch(`https://api.github.com/repos/${REPO}/pages`, {headers});
      if(p.ok){
        const pj = await p.json();
        const st = pj.status === "built" ? "đã build" : (pj.status || "đã bật");
        pages = "Pages: " + st + (pj.html_url ? " • " + pj.html_url : "");
      } else if(p.status === 404){
        pages = token
          ? "Pages: chưa bật (404)"
          : "Pages: không đọc được vì thiếu token";
      } else if(p.status === 403){
        pages = "Pages: token thiếu quyền đọc Pages";
      }
    }catch(e){}

    info.textContent = "Repo OK • nhánh: " + branch + " • " + pages;
  }catch(e){
    info.textContent = "Lỗi kết nối: " + e.message;
  }
};
document.getElementById("btnSaveCfg").onclick = ()=>{
  const v = document.getElementById("cfgToken").value.trim();
  if(v) localStorage.setItem("tin_gh_token", v);
  else localStorage.removeItem("tin_gh_token");
  closeModal("mCfg");
  toast(v ? "Đã lưu token trên trình duyệt này." : "Đã xoá token.");
};
document.querySelectorAll("[data-close]").forEach(b=>b.onclick = ()=>closeModal(b.dataset.close));
document.querySelectorAll(".modal").forEach(m=>m.addEventListener("click", e=>{
  if(e.target === m) closeModal(m.id);
}));

if(!REPO){
  ["btnAdd","btnRefresh","btnCfg"].forEach(id=>{ document.getElementById(id).style.display = "none"; });
}

chipHtml(); render();
</script></body></html>"""


def main():
    print("Dang lay tin...")
    items = collect()
    if not items:
        print("Khong co tin. Kiem tra mang.")
        return 1
    print("Dang lay nguon truc tiep Ninh Binh...")
    direct = direct_items()
    manual = manual_items()

    # thu tu: link tu them -> nguon truc tiep + Google News (moi nhat truoc)
    have = {m["link"] for m in manual}
    seen_titles = {strip_accents(m["title"])[:90] for m in manual}
    rest = []
    for it in direct + items:
        title = it.get("clean") or it.get("title") or ""
        if not title:
            continue
        key = strip_accents(title)[:90]
        if it["link"] in have or key in seen_titles:
            continue
        have.add(it["link"])
        seen_titles.add(key)
        rest.append(dict(title=title, link=it["link"], source=it.get("source", ""),
                         image=it.get("image", ""), ago=it.get("ago", ""),
                         ts=it.get("ts", 0), group=it["group"],
                         topic=it.get("topic", "hoat-dong"), mil=it.get("mil", False),
                         manual=False, direct=bool(it.get("direct"))))
    rest.sort(key=lambda x: -(x["ts"] or 0))
    data = manual + rest

    out_dir = os.environ.get("TIN_OUT_DIR") or HERE
    os.makedirs(out_dir, exist_ok=True)
    notify = os.environ.get("TIN_NO_NOTIFY") != "1"

    # --- theo doi tin moi so voi lan chay truoc -------------------------
    new_count = 0
    fresh = []
    if notify:
        seen_path = os.path.join(out_dir, "seen.json")
        seen = {}
        first_run = not os.path.exists(seen_path)
        if not first_run:
            try:
                with open(seen_path, encoding="utf-8") as f:
                    seen = json.load(f)
            except Exception:
                seen = {}

        for d in data:
            key = strip_accents(d["title"])[:90]
            if key not in seen:
                fresh.append(d)
            seen[key] = d["ts"] or NOW.timestamp()

        if len(seen) > 6000:
            keep = sorted(seen.items(), key=lambda kv: -kv[1])[:6000]
            seen = dict(keep)

        with open(seen_path, "w", encoding="utf-8") as f:
            json.dump(seen, f, ensure_ascii=False)
        new_count = 0 if first_run else len(fresh)

    with open(os.path.join(out_dir, "tin.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    stamp = datetime.now().strftime("%H:%M – %d/%m/%Y")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    out = (PAGE.replace("__DATA__", payload)
               .replace("__TIME__", stamp)
               .replace("__TOTAL__", str(len(data)))
               .replace("__REPO__", repo))
    name = "app.html" if out_dir == HERE else "index.html"
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(out)

    n_local = sum(1 for d in data if d["group"] == "local")
    n_nat = sum(1 for d in data if d["group"] == "national")

    print("Da tao", path)
    print("  trong Ninh Binh:", n_local)
    print("  ngoai Ninh Binh:", n_nat)
    print("NEW=%d TOTAL=%d LOCAL=%d NATIONAL=%d" % (new_count, len(data), n_local, n_nat))

    if notify and new_count:
        notify_telegram(fresh, new_count)
    return 0


def notify_telegram(fresh, new_count):
    """Gui thong bao neu co file telegram.txt (dong 1: token, dong 2: chat_id)."""
    cfg = os.path.join(HERE, "telegram.txt")
    if not os.path.exists(cfg):
        return
    try:
        with open(cfg, encoding="utf-8") as f:
            lines = [x.strip() for x in f.read().splitlines() if x.strip()]
        token, chat = lines[0], lines[1]
    except Exception:
        return

    top = fresh[:6]
    msg = "PAGE QUAN SU DONG VAN - %d tin moi\n\n" % new_count
    for i, d in enumerate(top, 1):
        msg += "%d. %s (%s)\n" % (i, d["title"], d["source"])
    if new_count > len(top):
        msg += "\n... va %d tin khac. Mo app de xem." % (new_count - len(top))

    data = urllib.parse.urlencode({"chat_id": chat, "text": msg}).encode()
    try:
        req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % token, data=data)
        urllib.request.urlopen(req, timeout=20).read()
        print("  da gui Telegram")
    except Exception as e:
        print("  ! loi Telegram:", e)


if __name__ == "__main__":
    sys.exit(main())
