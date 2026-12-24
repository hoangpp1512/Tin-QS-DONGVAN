# -*- coding: utf-8 -*-
"""
Ung dung tin tuc cho Page Quan su Phuong Dong Van.
Chay: python app_tin.py  ->  tao app.html (mo bang trinh duyet, khong can mang).
"""
import html
import json
import os
import queue
import re
import shutil
import sys
import threading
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


def _img_src(tag):
    for name in ("src", "data-src", "data-original"):
        val = _attr(tag, name).strip()
        if val and not val.startswith("data:"):
            return val
    return ""


# ---- Doc trang tu may chu nuoc ngoai (GitHub Actions) --------------------
# Mot so cong .gov.vn chan IP may chu nuoc ngoai:
#   - dung Jina Reader de doc HTML goc cua cong tinh,
#   - dung proxy HTTP Viet Nam (TLS van ma hoa dau-cuoi) cho cong phuong
#     va cac trang bai viet.
PROXY_LISTS = [
    "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies"
    "&country=vn&protocol=http&proxy_format=ipport&format=text",
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/countries/VN/data.txt",
]
PROXY_SEEDS = [
    "123.25.234.148:8090", "113.160.115.254:8080", "27.65.255.66:3128",
    "101.53.9.226:3128", "113.161.59.136:8080", "27.67.54.178:8080",
    "14.241.133.207:8080", "118.69.183.149:8080", "171.242.190.90:3128",
    "1.53.248.250:3128", "113.160.241.196:19132", "101.96.96.241:8080",
    "113.160.130.82:443", "27.72.244.228:8080", "14.248.84.131:8080",
    "103.161.16.194:60099",
]
_PROXY = {"loaded": False, "all": [], "good": [], "bad": set(), "fail": {}, "turn": 0}
_PROXY_LOCK = threading.Lock()
_PROXY_LOAD_LOCK = threading.Lock()
_DIRECT_BLOCKED = set()
_FETCH_STATS = {"proxy": 0, "jina": 0, "meta_fail": 0}
_JINA_LOCK = threading.Lock()
_JINA_LAST = [0.0]


def _decode(raw, ct=""):
    enc = "utf-8"
    m = re.search(r"charset=[\"']?([\w-]+)", ct or "", re.I)
    if m:
        enc = m.group(1)
    else:
        m2 = re.search(rb"charset=[\"']?([\w-]+)", raw[:5000], re.I)
        if m2:
            enc = m2.group(1).decode("ascii", "ignore")
    try:
        return raw.decode(enc, "ignore")
    except LookupError:
        return raw.decode("utf-8", "ignore")


def _valid_page(host, text):
    if not text or len(text) < 200:
        return False
    low = text.lower()
    if host.endswith("dongvan.ninhbinh.gov.vn"):
        return "dongvan.ninhbinh.gov.vn" in low and "<a " in low
    if host in ("ninhbinh.gov.vn", "www.ninhbinh.gov.vn"):
        return "ninhbinh.gov.vn" in low and "<a " in low
    return True


def _proxy_list():
    with _PROXY_LOCK:
        if _PROXY["loaded"]:
            return list(_PROXY["all"])
    with _PROXY_LOAD_LOCK:
        with _PROXY_LOCK:
            if _PROXY["loaded"]:
                return list(_PROXY["all"])
        found = list(PROXY_SEEDS)
        for u in PROXY_LISTS:
            try:
                req = urllib.request.Request(u, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=20) as r:
                    txt = r.read(200000).decode("utf-8", "ignore")
            except Exception:
                continue
            for line in txt.splitlines():
                m = re.match(r"^(?:https?://)?(\d{1,3}(?:\.\d{1,3}){3}):(\d{2,5})$", line.strip())
                if m:
                    hp = m.group(1) + ":" + m.group(2)
                    if hp not in found:
                        found.append(hp)
        with _PROXY_LOCK:
            _PROXY["all"] = found
            _PROXY["loaded"] = True
        return list(found)


def _proxy_ok(p):
    with _PROXY_LOCK:
        g = _PROXY["good"]
        if p in g:
            g.remove(p)
        g.insert(0, p)
        del g[8:]
        _PROXY["fail"].pop(p, None)


def _proxy_fail(p):
    with _PROXY_LOCK:
        n = _PROXY["fail"].get(p, 0) + 1
        _PROXY["fail"][p] = n
        if n >= 3:
            _PROXY["bad"].add(p)
        if n >= 2 and p in _PROXY["good"]:
            _PROXY["good"].remove(p)


def _proxy_get(proxy, url, timeout=8, limit=40000):
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": "http://" + proxy, "https": "http://" + proxy}))
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept-Language": "vi,en;q=0.8",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"})
    with opener.open(req, timeout=timeout) as r:
        return r.status, r.read(limit), r.geturl(), r.headers.get("Content-Type", "")


def fetch_via_proxy(url, limit=40000, ptimeout=8, max_batches=3, validator=None, budget=45):
    """Thu cac proxy VN theo lo 4 cai song song, tra ve ket qua dau tien hop le."""
    allp = _proxy_list()
    if not allp:
        return None
    with _PROXY_LOCK:
        good = list(_PROXY["good"])
        bad = set(_PROXY["bad"])
        turn = _PROXY["turn"]
        _PROXY["turn"] += 1
    if good:
        i = turn % len(good)
        good = good[i:] + good[:i]
    rest = [p for p in allp if p not in good and p not in bad]
    if len(rest) > 1:
        i = (turn * 5) % len(rest)
        rest = rest[i:] + rest[:i]
    cand = good + rest
    deadline_all = time.time() + budget
    for bi in range(max_batches):
        if time.time() >= deadline_all:
            break
        batch = cand[bi * 4:(bi + 1) * 4]
        if not batch:
            break
        q = queue.Queue()

        def work(p, q=q):
            try:
                st, raw, final, ct = _proxy_get(p, url, timeout=ptimeout, limit=limit)
                text = _decode(raw, ct)
                ok = st == 200 and len(text) >= 200 and (validator is None or validator(text))
                q.put((p, ok, text, final))
            except Exception:
                q.put((p, False, None, None))

        for p in batch:
            threading.Thread(target=work, args=(p,), daemon=True).start()
        deadline = min(deadline_all, time.time() + ptimeout + 1.5)
        got = 0
        while got < len(batch) and time.time() < deadline:
            try:
                p, ok, text, final = q.get(timeout=0.25)
            except queue.Empty:
                continue
            got += 1
            if ok:
                _proxy_ok(p)
                return text, final
            _proxy_fail(p)
    return None


def _jina_get(url, timeout=45, limit=None, fresh=False):
    with _JINA_LOCK:
        wait = 3.0 - (time.time() - _JINA_LAST[0])
        if wait > 0:
            time.sleep(wait)
        _JINA_LAST[0] = time.time()
    headers = {
        "User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
        "X-Return-Format": "html", "X-Timeout": str(max(10, min(int(timeout), 60))),
    }
    if fresh:
        headers["X-No-Cache"] = "true"
    req = urllib.request.Request("https://r.jina.ai/" + url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout + 10) as r:
        raw = r.read(limit if limit else 2500000)
    return raw.decode("utf-8", "ignore")


def _direct_get(url, timeout, limit=None):
    cookie = None
    for _ in range(2):
        headers = {"User-Agent": UA, "Accept-Language": "vi,en;q=0.8",
                   "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
        if cookie:
            headers["Cookie"] = cookie
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(limit if limit else 2500000)
            final = r.geturl()
            ct = r.headers.get("Content-Type", "")
        text = _decode(raw, ct)
        mm = re.search(r'document\.cookie\s*=\s*"([^"]+)"', text)
        if len(text) < 800 and mm:
            cookie = mm.group(1).split(";")[0]
            continue
        if len(text) < 800:
            raise ValueError("trang rong")
        return text, final
    raise ValueError("cookie challenge")


def fetch_page(url, timeout=20, limit=None):
    """Doc trang HTML. Tu vuot cookie challenge (baoninhbinh.org.vn) va
    tu chuyen sang Jina/proxy VN voi 2 cong .gov.vn chan IP nuoc ngoai."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    gov = host == "ninhbinh.gov.vn" or host.endswith(".ninhbinh.gov.vn")
    direct_to = min(timeout, 7) if gov else timeout
    if not (gov and host in _DIRECT_BLOCKED):
        try:
            text, final = _direct_get(url, direct_to, limit=limit)
            if not gov or _valid_page(host, text):
                return text, final
            raise ValueError("noi dung khong hop le")
        except Exception:
            if not gov:
                raise
            _DIRECT_BLOCKED.add(host)
    if not gov:
        raise RuntimeError("Khong doc duoc " + host)
    lim = limit if limit else 2500000
    main_portal = host in ("ninhbinh.gov.vn", "www.ninhbinh.gov.vn")
    path = urllib.parse.urlparse(url).path
    is_home = path.strip("/") == ""
    valid = lambda t: _valid_page(host, t)
    if main_portal and is_home:
        try:
            text = _jina_get(url, timeout=45, limit=lim, fresh=True)
            if valid(text):
                _FETCH_STATS["jina"] += 1
                return text, url
        except Exception:
            pass
        res = fetch_via_proxy(url, limit=lim, ptimeout=12, max_batches=6,
                              validator=valid, budget=70)
        if res:
            _FETCH_STATS["proxy"] += 1
            return res
    else:
        batches = 6 if is_home else 3
        pt = 10 if is_home else 8
        res = fetch_via_proxy(url, limit=lim, ptimeout=pt, max_batches=batches,
                              validator=valid, budget=70 if is_home else 30)
        if res:
            _FETCH_STATS["proxy"] += 1
            return res
        if main_portal:
            try:
                text = _jina_get(url, timeout=35, limit=lim, fresh=False)
                if valid(text):
                    _FETCH_STATS["jina"] += 1
                    return text, url
            except Exception:
                pass
    raise RuntimeError("Khong doc duoc " + url)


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


META_LIMIT = 120000


def article_meta(url, timeout=12):
    """Lay anh dai dien (og:image) va ngay dang cua bai bao."""
    try:
        t, _ = fetch_page(url, timeout=timeout, limit=META_LIMIT)
    except Exception:
        _FETCH_STATS["meta_fail"] += 1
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
    home, base = fetch_page("https://dongvan.ninhbinh.gov.vn/")
    base = base if base and base.startswith("http") else "https://dongvan.ninhbinh.gov.vn/"
    date_map = {}
    for dm in re.finditer(
            r'post-time[^>]*>\s*(\d{1,2})-(\d{1,2})(?:-(\d{2,4}))?\s*</div>\s*'
            r'<div[^>]*class="post-link"[^>]*>\s*<a[^>]*href="([^"]+)"',
            home, re.S | re.I):
        dd, mo, yr, href = dm.groups()
        u = urllib.parse.urljoin(base, html.unescape(href).strip()).split("#")[0]
        if yr:
            y = int(yr)
            yr = y + 2000 if y < 100 else y
        else:
            yr = None
        date_map.setdefault(u, (int(dd), int(mo), yr))
    now_vn = datetime.now(VN_TZ)
    found = {}
    for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', home, re.S | re.I):
        attrs, inner = m.group(1), m.group(2)
        href = html.unescape(_attr(attrs, "href")).strip()
        if not href or href.startswith("#"):
            continue
        href = urllib.parse.urljoin(base, href).split("#")[0]
        p = urllib.parse.urlparse(href)
        if p.scheme not in ("http", "https"):
            continue
        if p.netloc.lower() not in ("dongvan.ninhbinh.gov.vn", "www.dongvan.ninhbinh.gov.vn"):
            continue
        path = p.path.strip("/")
        if not path or "/" in path or path in DONGVAN_SKIP:
            continue
        img_tag = re.search(r"<img\b[^>]*>", inner, re.I)
        img = _img_src(img_tag.group(0)) if img_tag else ""
        if not img:
            img = _attr(attrs, "data-thumb").strip()
        if img:
            img = urllib.parse.urljoin(base, img)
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
        if rec["dt"] is None and href in date_map:
            dd, mo, yr = date_map[href]
            year = yr or now_vn.year
            try:
                dt = datetime(year, mo, dd, 7, 0, tzinfo=VN_TZ)
                if yr is None and dt > now_vn + timedelta(hours=6):
                    dt = dt.replace(year=year - 1)
                rec["dt"] = dt.astimezone(timezone.utc)
            except Exception:
                pass
    cand = sorted(found.values(), key=lambda r: r["order"])[:limit]
    if not cand:
        return []
    with ThreadPoolExecutor(max_workers=4) as ex:
        metas = list(ex.map(lambda r: article_meta(r["link"]), cand))
    out = []
    for rec, (img, dt) in zip(cand, metas):
        use_dt = dt or rec["dt"]
        out.append(make_item(rec["title"], rec["link"], SRC_DONGVAN,
                             img or rec["image"], use_dt, rec["order"]))
    return out


def ninhbinh_items(limit=36):
    home, base = fetch_page("https://ninhbinh.gov.vn/")
    base = base if base and base.startswith("http") else "https://ninhbinh.gov.vn/"
    found = {}
    for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', home, re.S | re.I):
        attrs, inner = m.group(1), m.group(2)
        title = clean_text(inner) or _attr(attrs, "title")
        if len(title) < 16:
            continue
        href = html.unescape(_attr(attrs, "href")).strip()
        if not href:
            continue
        u = urllib.parse.urljoin(base, href).split("#")[0]
        p = urllib.parse.urlparse(u)
        if p.netloc.lower() not in ("ninhbinh.gov.vn", "www.ninhbinh.gov.vn"):
            continue
        mm = re.match(r"^/([\w-]+)/([\w-]+)-(\d{4,9})$", p.path)
        if not mm or mm.group(1) == "tin-trong-nuoc-quoc-te":
            continue
        old = found.get(u)
        if old is None:
            found[u] = dict(title=title[:260], link=u, num=int(mm.group(3)),
                            order=len(found))
        elif len(title) > len(old["title"]):
            old["title"] = title[:260]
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
        img = _img_src(im.group(0)) if im else ""
        if img:
            img = urllib.parse.urljoin("https://baoninhbinh.org.vn/", img)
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
    if _FETCH_STATS["proxy"] or _FETCH_STATS["jina"] or _FETCH_STATS["meta_fail"]:
        print("  (tai qua proxy: %d, Jina: %d, meta loi: %d)" %
              (_FETCH_STATS["proxy"], _FETCH_STATS["jina"], _FETCH_STATS["meta_fail"]))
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
padding:18px 20px 16px;position:sticky;top:0;z-index:20;box-shadow:0 6px 20px rgba(70,10,10,.18)}
.hd{max-width:1060px;margin:0 auto}
.brand{display:flex;align-items:center;gap:13px;min-width:0}
.logo{height:56px;width:56px;object-fit:contain;display:block;flex:0 0 auto;filter:drop-shadow(0 3px 8px rgba(0,0,0,.28))}
h1{margin:0;font-size:21px;line-height:1.25;letter-spacing:.2px;display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
h1 b{font-size:24px;letter-spacing:1.8px;color:#ffe4ad}
.hdate{font-size:14px;font-weight:600;color:#ffe1bd}
.tools{max-width:1060px;margin:13px auto 0;display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.search{flex:1 1 260px;position:relative}
.search input{width:100%;padding:11px 14px 11px 38px;border-radius:11px;border:1px solid #f0d9b4;
background:#fffdf8;color:var(--ink);font:15px inherit;outline:none}
.search input:focus{border-color:var(--gold);box-shadow:0 0 0 3px rgba(232,191,92,.25)}
.search svg{position:absolute;left:12px;top:12px;opacity:.5}
.tabs{display:flex;background:rgba(0,0,0,.18);border-radius:11px;padding:3px;gap:2px;flex-wrap:wrap}
.tabs button{border:0;background:transparent;color:#ffe6c6;padding:8px 14px;border-radius:8px;
font:600 13.5px inherit;cursor:pointer;white-space:nowrap}
.tabs button.on{background:#fff8ec;color:var(--red)}
.tabs b{font-weight:700;opacity:.75;font-size:11.5px}
main{max-width:1060px;margin:0 auto;padding:16px 18px 70px}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin:2px 0 14px}
.chip{border:1px solid var(--line);background:#fff;color:#6d5549;border-radius:20px;
padding:5px 12px;font:600 12.5px inherit;cursor:pointer}
.chip.on{background:var(--red);border-color:var(--red);color:#fff}
.meta{font-size:12px;color:var(--muted);margin-bottom:12px;display:flex;gap:10px 14px;flex-wrap:wrap;align-items:center}
.syncinfo{font-size:12px;color:var(--muted)}
.syncinfo.ok{color:#1d6b28}
.syncinfo.warn{color:#8a5a06}
.syncinfo.err{color:#a5121b}
#list{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:16px;align-items:stretch}
.card{background:#fff;border:1px solid var(--line);border-radius:12px;overflow:hidden;
display:flex;flex-direction:column;min-width:0;transition:.16s}
.card:hover{border-color:#e2cdb2;box-shadow:0 10px 24px rgba(90,20,10,.1);transform:translateY(-2px)}
.thumbwrap{position:relative}
.pick{position:absolute;top:8px;right:8px;z-index:4;display:inline-flex;align-items:center;gap:5px;
background:rgba(255,248,236,.95);border:1px solid #e6c68b;border-radius:999px;padding:3px 9px 3px 6px;
font:700 11px/1 "Segoe UI",system-ui,Arial,sans-serif;color:#7d0f16;cursor:pointer;
box-shadow:0 2px 8px rgba(20,5,5,.28);user-select:none;transition:.15s}
.pick input{width:15px;height:15px;margin:0;accent-color:#7d0f16;cursor:pointer}
.pick:hover{background:#fff}
.pick.on{background:#7d0f16;border-color:#7d0f16;color:#fff8ec}
.pick.on input{accent-color:#ffd98a}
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
.info .tag.uu{background:#7d0f16;border-color:#7d0f16;color:#fff8ec}
.mini{padding:5px 10px;font-size:12px;border-radius:8px}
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
@media(max-width:560px){header{padding:14px 12px 12px}.logo{height:44px;width:44px}
 h1{font-size:17px;gap:5px 6px}h1 b{font-size:20px}.hdate{font-size:12.5px}
 .tools{gap:8px;margin-top:10px}.tabs button{padding:7px 8px;font-size:11.8px}
 main{padding:12px 12px 50px}#list{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
 .card .body{padding:9px 9px 10px;gap:8px}.card a.title{font-size:13px;line-height:1.38;min-height:36px;-webkit-line-clamp:4}
 .info{padding:6px;font-size:10px;gap:4px 5px}.info .tag{font-size:9.5px;padding:0 5px}
 .pick{top:6px;right:6px;font-size:10px;padding:2px 7px 2px 5px;gap:4px}.pick input{width:13px;height:13px}
 .thumb .ph{font-size:10.5px;padding:8px}.thumb .ph::before{font-size:16px}}
@media(max-width:340px){#list{grid-template-columns:1fr}}
</style></head><body>
<header><div class="hd">
<div class="brand">
  <img class="logo" src="LogoPDongVan@4x.png" alt="Logo Công an phường Đồng Văn" onerror="this.style.display='none'">
  <h1><b>NEWS</b> <span class="hdate">- Cập nhật __TIME__</span></h1>
</div>
<div class="tools">
  <div class="search">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#7a6459" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
    <input id="q" type="search" placeholder="Tìm theo từ khóa: tuyển quân, CCB, biên phòng…">
  </div>
  <div class="tabs" id="tabs">
    <button data-g="local" class="on">Trong Ninh Bình</button>
    <button data-g="national">Ngoài Ninh Bình</button>
    <button data-g="priority">Ưu tiên đăng</button>
  </div>
  <button class="btn" id="btnAdd">＋ Thêm link</button>
  <button class="btn" id="btnRefresh">⟳ Cập nhật</button>
  <button class="btn" id="btnLogin" title="Đăng nhập để tích chọn ưu tiên">Đăng nhập</button>
  <button class="btn ghost" id="btnCfg" title="Cài đặt">⚙</button>
</div>
</div></header>

<main>
  <div class="chips" id="chips"></div>
  <div class="meta"><span id="count"></span><span>Bấm tiêu đề để mở bài gốc</span>
    <span id="syncInfo" class="syncinfo" style="display:none"></span>
    <button class="btn mini" id="btnSyncUu" style="display:none" title="Tải lại danh sách ưu tiên mới nhất từ GitHub">↻ Đồng bộ</button>
    <button class="btn mini" id="btnCopyUu" style="display:none">Sao chép danh sách</button>
    <button class="btn mini" id="btnClearUu" style="display:none">Bỏ chọn tất cả</button>
  </div>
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
  <h3>Cài đặt GitHub</h3>
  <p>Dán GitHub token để bấm <b>Cập nhật ngay</b> không cần chờ lịch và <b>lưu danh sách Ưu tiên đăng lên GitHub</b> để đồng bộ giữa các thiết bị.
     Token chỉ lưu trên trình duyệt này.</p>
  <label class="field"><span>GitHub token</span>
    <input id="cfgToken" type="password" placeholder="github_pat_..."></label>
  <p id="cfgInfo" style="font-size:12px;color:#6d5549;margin:0 0 10px"></p>
  <p><a href="https://github.com/settings/personal-access-tokens/new" target="_blank"
        rel="noopener">Tạo token mới</a> — chọn đúng repo, cấp quyền <b>Contents: Read and write</b> (lưu danh sách ưu tiên)
     và <b>Actions: Read and write</b> (cập nhật ngay). Token classic thì cần quyền <b>repo</b> + <b>workflow</b>.</p>
  <div class="actions">
    <button class="btn ghost" style="color:#6d5549;border-color:#e3d3be" id="btnTest">Kiểm tra</button>
    <button class="btn ghost" style="color:#6d5549;border-color:#e3d3be" data-close="mCfg">Đóng</button>
    <button class="btn" id="btnSaveCfg">Lưu</button>
  </div>
</div></div>

<div class="modal" id="mLogin"><div class="box">
  <h3>Đăng nhập</h3>
  <p>Đăng nhập để tích chọn các bài cần <b>ưu tiên viết và đăng</b>. Để đồng bộ danh sách lên GitHub, cấu hình token ở nút ⚙.</p>
  <label class="field"><span>Tài khoản</span>
    <input id="lgUser" type="text" placeholder="admin" autocomplete="username"></label>
  <label class="field"><span>Mật khẩu</span>
    <input id="lgPass" type="password" placeholder="Nhập mật khẩu" autocomplete="current-password"></label>
  <p id="lgErr" style="color:#a5121b;font-size:12.5px;margin:-4px 0 12px;display:none"></p>
  <div class="actions">
    <button class="btn ghost" style="color:#6d5549;border-color:#e3d3be" data-close="mLogin">Hủy</button>
    <button class="btn" id="btnLoginOk">Đăng nhập</button>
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
const PICK_KEY = "tin_uu_tien_v1";
const PICKS_FILE = "uu_tien.json";
const AUTH_KEY = "tin_auth_v1";
const ADMIN_USER = "admin", ADMIN_PASS = "admin";
let picks = [], tombstones = {}, maxSeen = 0, stateRev = 0;
let authed = false, pendingPick = "";
let syncState = "idle", syncMsg = "", lastPull = 0, lastSyncAt = 0;
let syncChain = Promise.resolve();

const listEl = document.getElementById("list");
const chipsEl = document.getElementById("chips");
const countEl = document.getElementById("count");
const btnLogin = document.getElementById("btnLogin");
const btnCopyUu = document.getElementById("btnCopyUu");
const btnClearUu = document.getElementById("btnClearUu");
const btnSyncUu = document.getElementById("btnSyncUu");
const syncInfo = document.getElementById("syncInfo");

/* ---------------- du lieu uu tien + dong bo GitHub ---------------- */
function ghToken(){ return localStorage.getItem("tin_gh_token") || ""; }
function normalizePick(p){
  if(!p || typeof p !== "object") return null;
  if(typeof p.link !== "string" || !/^https?:\/\//i.test(p.link)) return null;
  if(typeof p.title !== "string" || !p.title.trim()) return null;
  const ts = Number(p.ts);
  return {
    link:p.link, title:p.title, source:String(p.source || ""),
    image:String(p.image || ""), group:p.group === "national" ? "national" : "local",
    topic:String(p.topic || "hoat-dong"), mil:!!p.mil,
    ts:isFinite(ts) && ts > 0 ? ts : 0, ago:String(p.ago || ""),
    manual:!!p.manual, direct:!!p.direct, pickedAt:Number(p.pickedAt) || 0
  };
}
function normalizeState(obj){
  const arr = Array.isArray(obj) ? obj : (obj && Array.isArray(obj.picks) ? obj.picks : []);
  const seen = new Set(), list = [];
  for(const raw of arr){
    const p = normalizePick(raw);
    if(!p || seen.has(p.link)) continue;
    seen.add(p.link); list.push(p);
  }
  const removed = {};
  if(obj && !Array.isArray(obj) && obj.removed && typeof obj.removed === "object"){
    for(const k of Object.keys(obj.removed)){
      const v = Number(obj.removed[k]);
      if(/^https?:\/\//i.test(k) && isFinite(v) && v > 0) removed[k] = v;
    }
  }
  return {picks:list, removed:removed};
}
function pruneRemoved(removed, list){
  const links = new Set(list.map(p => p.link));
  return Object.keys(removed)
    .filter(k => !links.has(k))
    .sort((a,b) => removed[b] - removed[a])
    .slice(0, 300)
    .reduce((o,k) => { o[k] = removed[k]; return o; }, {});
}
function mergeStates(a, b){
  const removed = {};
  for(const src of [a && a.removed, b && b.removed]){
    if(!src) continue;
    for(const k of Object.keys(src)){
      const ts = Number(src[k]) || 0;
      if(ts > 0 && (!removed[k] || ts > removed[k])) removed[k] = ts;
    }
  }
  const byLink = new Map();
  for(const src of [a && a.picks, b && b.picks]){
    if(!src) continue;
    for(const p of src){
      const prev = byLink.get(p.link);
      if(!prev || (p.pickedAt || 0) > (prev.pickedAt || 0)) byLink.set(p.link, p);
    }
  }
  const out = [];
  for(const p of byLink.values()){
    const rm = removed[p.link] || 0;
    if((p.pickedAt || 0) >= rm) out.push(p);
  }
  out.sort((x,y) => (y.pickedAt || 0) - (x.pickedAt || 0));
  return {picks:out, removed:pruneRemoved(removed, out)};
}
function trackSeen(st){
  if(!st) return;
  for(const p of (st.picks || [])) if(p.pickedAt > maxSeen) maxSeen = p.pickedAt;
  for(const k of Object.keys(st.removed || {})) if(st.removed[k] > maxSeen) maxSeen = st.removed[k];
}
function nextTick(){
  const t = Math.max(Date.now(), maxSeen + 1);
  maxSeen = t;
  return t;
}
function loadLocalState(){
  try{
    const raw = localStorage.getItem(PICK_KEY);
    if(!raw) return null;
    const obj = JSON.parse(raw);
    const st = normalizeState(obj);
    if(Array.isArray(obj)){
      let t = Date.now();
      st.picks.forEach(p => { if(!p.pickedAt) p.pickedAt = ++t; });
    }
    trackSeen(st);
    return st;
  }catch(e){ return null; }
}
function saveLocal(){
  try{ localStorage.setItem(PICK_KEY, JSON.stringify({v:2, picks:picks, removed:tombstones})); }catch(e){}
}
function applyState(st){
  picks = st.picks; tombstones = st.removed;
  trackSeen(st); saveLocal(); render();
}
function stateKey(st){
  const p = (st.picks || []).slice()
    .sort((x,y) => x.link < y.link ? -1 : (x.link > y.link ? 1 : 0))
    .map(x => [x.link, x.title, x.source, x.image, x.group, x.topic, x.mil, x.ts, x.ago, x.manual, x.direct, x.pickedAt]);
  const r = Object.keys(st.removed || {}).sort().map(k => [k, st.removed[k]]);
  return JSON.stringify([p, r]);
}
function sameState(a, b){ return stateKey(a) === stateKey(b); }

function ghHint(status){
  if(status === 401) return "token sai hoặc đã hết hạn";
  if(status === 403) return "token thiếu quyền Contents: Read and write";
  if(status === 404) return "không thấy repo hoặc token không được cấp cho repo này";
  if(status === 409) return "xung đột dữ liệu, thử lại";
  if(status === 422) return "dữ liệu gửi lên không hợp lệ";
  return "HTTP " + status;
}
function b64Encode(str){
  const bytes = new TextEncoder().encode(str);
  let bin = "";
  for(let i = 0; i < bytes.length; i += 0x8000){
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  }
  return btoa(bin);
}
function b64Decode(b64){
  const bin = atob(String(b64 || "").replace(/\s+/g, ""));
  const bytes = new Uint8Array(bin.length);
  for(let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new TextDecoder("utf-8").decode(bytes);
}
function parsePicksText(text){
  let obj = {};
  try{ obj = JSON.parse(text || "{}"); }
  catch(e){ throw new Error("tệp " + PICKS_FILE + " trên GitHub không hợp lệ"); }
  return normalizeState(obj);
}
async function ghGetRemote(branch, token){
  const headers = {Accept:"application/vnd.github+json"};
  if(token) headers.Authorization = "Bearer " + token;
  const url = `https://api.github.com/repos/${REPO}/contents/${PICKS_FILE}?ref=${encodeURIComponent(branch)}&t=${Date.now()}`;
  const r = await fetch(url, {headers:headers, cache:"no-store"});
  if(r.status === 404) return {sha:null, state:{picks:[], removed:{}}, exists:false};
  if(!r.ok) throw new Error(ghHint(r.status));
  const j = await r.json();
  return {sha:j.sha || null, state:parsePicksText(b64Decode(j.content)), exists:true};
}
async function ghGetRaw(branch){
  const url = `https://raw.githubusercontent.com/${REPO}/${encodeURIComponent(branch)}/${PICKS_FILE}?t=${Date.now()}`;
  const r = await fetch(url, {cache:"no-store"});
  if(r.status === 404) return {sha:null, state:{picks:[], removed:{}}, exists:false};
  if(!r.ok) throw new Error(ghHint(r.status));
  return {sha:null, state:parsePicksText(await r.text()), exists:true};
}
function fmtClock(ts){
  try{ return new Date(ts).toLocaleTimeString("vi-VN", {hour:"2-digit", minute:"2-digit"}); }
  catch(e){ return ""; }
}
function updateSyncUI(){
  if(!syncInfo || !btnSyncUu) return;
  if(!REPO){
    syncInfo.style.display = "none";
    btnSyncUu.style.display = "none";
    return;
  }
  let text = "", cls = "";
  if(syncState === "saving") text = "Đang lưu lên GitHub…";
  else if(syncState === "syncing") text = "Đang đồng bộ GitHub…";
  else if(syncState === "saved"){
    text = "Đã đồng bộ GitHub" + (lastSyncAt ? " lúc " + fmtClock(lastSyncAt) : "");
    cls = "ok";
  }else if(syncState === "local"){
    text = "Chưa lưu GitHub — chỉ lưu trên máy này (thiếu token ở ⚙)";
    cls = "warn";
  }else if(syncState === "error"){
    text = "Lỗi GitHub: " + syncMsg;
    cls = "err";
  }
  syncInfo.textContent = text;
  syncInfo.className = "syncinfo" + (cls ? " " + cls : "");
  syncInfo.style.display = text ? "" : "none";
  btnSyncUu.style.display = group === "priority" ? "" : "none";
  const busy = syncState === "syncing" || syncState === "saving";
  btnSyncUu.disabled = busy;
  btnSyncUu.textContent = busy ? "Đang đồng bộ…" : "↻ Đồng bộ";
}
function queueSync(reason){
  if(!REPO) return syncChain;
  syncState = reason === "save" ? "saving" : "syncing";
  syncMsg = "";
  updateSyncUI();
  syncChain = syncChain.then(() => syncWithGitHub(reason)).catch(e => {
    syncState = "error";
    syncMsg = (e && e.message) || "không rõ";
    updateSyncUI();
    if(reason === "save" || reason === "pull"){
      toast("Không đồng bộ được GitHub: " + syncMsg, 8000);
    }
  });
  return syncChain;
}
async function syncWithGitHub(reason){
  if(!REPO) return;
  lastPull = Date.now();
  const token = ghToken();
  const branch = await getBranch();
  if(!token){
    syncState = "syncing"; updateSyncUI();
    const remote = await ghGetRaw(branch);
    const rev = stateRev;
    const local = normalizeState({picks:picks, removed:tombstones});
    if(!remote.exists){
      const hasLocal = local.picks.length > 0 || Object.keys(local.removed).length > 0;
      syncState = hasLocal ? "local" : "saved";
      if(!hasLocal) lastSyncAt = Date.now();
      if(hasLocal && reason === "save"){
        toast("Đã lưu trên máy này — chưa có GitHub token để lưu lên GitHub (⚙).", 6500);
      }
      updateSyncUI();
      return;
    }
    const merged = mergeStates(remote.state, local);
    if(stateRev === rev) applyState(merged); else saveLocal();
    const unsynced = !sameState(merged, remote.state);
    syncState = unsynced ? "local" : "saved";
    if(unsynced){
      if(reason === "save"){
        toast("Đã lưu trên máy này — chưa có GitHub token để lưu lên GitHub (⚙).", 6500);
      }
    }else{
      lastSyncAt = Date.now();
    }
    updateSyncUI();
    return;
  }
  for(let attempt = 0; attempt < 4; attempt++){
    syncState = reason === "save" ? "saving" : "syncing";
    updateSyncUI();
    const rev = stateRev;
    const remote = await ghGetRemote(branch, token);
    const local = normalizeState({picks:picks, removed:tombstones});
    const merged = remote.exists ? mergeStates(remote.state, local)
                                 : mergeStates(local, {picks:[], removed:{}});
    const identical = remote.exists && sameState(merged, remote.state);
    const emptyNew = !remote.exists && merged.picks.length === 0 && Object.keys(merged.removed).length === 0;
    if(identical || emptyNew){
      if(stateRev === rev) applyState(merged);
      lastSyncAt = Date.now();
      syncState = "saved"; syncMsg = "";
      updateSyncUI();
      return;
    }
    const content = JSON.stringify({
      v:2, updated_at:new Date().toISOString(),
      picks:merged.picks, removed:merged.removed
    }, null, 1) + "\n";
    const body = {
      message:"Cập nhật danh sách ưu tiên đăng (" + merged.picks.length + " bài)",
      content:b64Encode(content),
      branch:branch
    };
    if(remote.sha) body.sha = remote.sha;
    const r = await fetch(`https://api.github.com/repos/${REPO}/contents/${PICKS_FILE}`, {
      method:"PUT",
      headers:{Authorization:"Bearer " + token, Accept:"application/vnd.github+json", "Content-Type":"application/json"},
      body:JSON.stringify(body)
    });
    if(r.ok){
      if(stateRev === rev) applyState(merged); else saveLocal();
      lastSyncAt = Date.now();
      syncState = "saved"; syncMsg = "";
      updateSyncUI();
      if(reason === "save") toast("Đã lưu lên GitHub.");
      return;
    }
    if(r.status === 409 || r.status === 422) continue;
    throw new Error(ghHint(r.status));
  }
  throw new Error("xung đột dữ liệu trên GitHub, thử lại sau");
}

function pickOf(link){ return picks.find(x => x.link === link); }
function pickSnap(d){
  return {link:d.link, title:d.title, source:d.source || "", image:d.image || "",
          group:d.group || "local", topic:d.topic || "hoat-dong", mil:!!d.mil,
          ts:d.ts || 0, ago:d.ago || "", manual:!!d.manual, direct:!!d.direct,
          pickedAt:nextTick()};
}
function agoText(ts){
  if(!ts) return "";
  const s = Date.now()/1000 - ts;
  if(s < 3600) return Math.max(1, Math.round(s/60)) + " phút trước";
  if(s < 86400) return Math.floor(s/3600) + " giờ trước";
  const n = Math.floor(s/86400);
  return n === 1 ? "hôm qua" : n + " ngày trước";
}
function pickedList(){
  const live = new Map(DATA.map(d => [d.link, d]));
  return picks.map(p => {
    const d = live.get(p.link);
    return d ? Object.assign({}, d, {pickedAt:p.pickedAt || 0})
             : Object.assign({}, p, {ago:agoText(p.ts)});
  }).sort((a,b) => ((b.ts||0) - (a.ts||0)) || ((b.pickedAt||0) - (a.pickedAt||0)));
}
function updateLoginBtn(){
  btnLogin.textContent = authed ? "Thoát (admin)" : "Đăng nhập";
  btnLogin.title = authed ? "Đang đăng nhập admin — bấm để đăng xuất" : "Đăng nhập để tích chọn ưu tiên";
}
function touchState(){
  stateRev++;
  saveLocal();
  render();
  queueSync("save");
}
function setPicked(link, on){
  const idx = picks.findIndex(x => x.link === link);
  if(on){
    if(idx >= 0) return;
    const d = DATA.find(x => x.link === link) || pickOf(link);
    if(!d) return;
    picks.push(pickSnap(d));
    delete tombstones[link];
    toast("Đã thêm vào tab Ưu tiên đăng.");
  }else{
    if(idx < 0) return;
    picks.splice(idx, 1);
    tombstones[link] = nextTick();
    tombstones = pruneRemoved(tombstones, picks);
    toast("Đã bỏ khỏi Ưu tiên đăng.");
  }
  touchState();
}

try{
  authed = localStorage.getItem(AUTH_KEY) === "1";
}catch(e){}
(function initPicks(){
  const st = loadLocalState();
  if(st){ picks = st.picks; tombstones = st.removed; }
})();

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
  const isPriority = group === "priority";
  chipsEl.style.display = isPriority ? "none" : "";
  let rows;
  if(isPriority){
    const all = pickedList();
    btnCopyUu.style.display = all.length ? "" : "none";
    btnClearUu.style.display = (all.length && authed) ? "" : "none";
    rows = all.filter(d => !q || d.title.toLowerCase().includes(q) || (d.source||"").toLowerCase().includes(q));
    countEl.textContent = rows.length + " tin ưu tiên đăng";
    if(!rows.length){
      const msg = q ? "Không có bài ưu tiên nào khớp từ khóa."
        : (authed ? 'Chưa có bài nào được tích. Sang tab <b>Trong Ninh Bình</b> hoặc <b>Ngoài Ninh Bình</b>, tích ô <b>Ưu tiên</b> trên bài cần viết, đăng.'
                  : 'Chưa có bài nào được tích. Bấm <b>Đăng nhập</b> (tài khoản admin) rồi tích ô <b>Ưu tiên</b> trên bài cần viết, đăng.');
      listEl.innerHTML = '<div class="empty">' + msg + '</div>';
      updateSyncUI();
      return;
    }
  }else{
    btnCopyUu.style.display = "none";
    btnClearUu.style.display = "none";
    rows = DATA.filter(d =>
      d.group === group &&
      (topic === "all" || (topic === "uu-tien" ? d.mil : d.topic === topic)) &&
      (!q || d.title.toLowerCase().includes(q) || (d.source||"").toLowerCase().includes(q))
    );
    countEl.textContent =
      rows.length + " tin" + (topic==="uu-tien" ? " quân sự – quốc phòng" :
                              topic==="all" ? "" : " • "+TOPIC_LABEL[topic]);
    if(!rows.length){ listEl.innerHTML = '<div class="empty">Không có tin phù hợp. Thử bỏ bộ lọc hoặc từ khóa khác.</div>'; updateSyncUI(); return; }
  }
  listEl.innerHTML = rows.map(d=>{
    const isNew = d.manual || (d.ts && (Date.now()/1000 - d.ts) < 43200);
    const link = esc(d.link);
    const source = esc(d.source || "Tin mới");
    const img = d.image
      ? `<img src="${esc(d.image)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`
      : "";
    const picked = !!pickOf(d.link);
    const shownAgo = d.ago || agoText(d.ts);
    return `<article class="card">
      <div class="thumbwrap">
        <a class="thumb" href="${link}" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true">
          <span class="ph"><span>${source}</span></span>${img}
        </a>
        <label class="pick${picked?" on":""}" title="Tích để đưa bài vào tab Ưu tiên đăng">
          <input class="pickbox" type="checkbox" data-link="${link}"${picked?" checked":""}><span>Ưu tiên</span>
        </label>
      </div>
      <div class="body">
        <a class="title" href="${link}" target="_blank" rel="noopener">${esc(d.title)}</a>
        <div class="info">
          <span class="tag src">${source}</span>
          <span class="time">${esc(d.manual ? "vừa thêm" : shownAgo)}</span>
          ${picked ? '<span class="tag uu">Ưu tiên đăng</span>' : ''}
          ${d.manual ? '<span class="tag new">Tự thêm</span>' : ((!picked && isNew) ? '<span class="tag new">Mới</span>' : "")}
          ${d.mil ? '<span class="tag qp">Quân sự – QP</span>' : ""}
          ${d.topic !== "hoat-dong" ? '<span class="tag">' + esc(TOPIC_LABEL[d.topic] || "") + '</span>' : ""}
        </div>
      </div>
    </article>`;
  }).join("");
  updateSyncUI();
}
listEl.addEventListener("change", e=>{
  const inp = e.target.closest("input.pickbox"); if(!inp) return;
  const link = inp.dataset.link;
  if(!authed){
    inp.checked = !inp.checked;
    pendingPick = link;
    openLogin();
    return;
  }
  setPicked(link, inp.checked);
});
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

/* ---------------- dang nhap + uu tien dang ---------------- */
function openLogin(){
  document.getElementById("lgErr").style.display = "none";
  document.getElementById("lgUser").value = "";
  document.getElementById("lgPass").value = "";
  openModal("mLogin");
  setTimeout(()=>document.getElementById("lgUser").focus(), 60);
}
function loginTip(){ return ghToken() ? "" : " Chưa có GitHub token — vào ⚙ để đồng bộ."; }
function doLogin(){
  const u = document.getElementById("lgUser").value.trim();
  const p = document.getElementById("lgPass").value;
  if(u === ADMIN_USER && p === ADMIN_PASS){
    authed = true;
    try{ localStorage.setItem(AUTH_KEY, "1"); }catch(e){}
    document.getElementById("lgErr").style.display = "none";
    document.getElementById("lgPass").value = "";
    closeModal("mLogin");
    updateLoginBtn();
    if(pendingPick){
      const link = pendingPick; pendingPick = "";
      setPicked(link, true);
      toast("Đã đăng nhập và thêm bài vào tab Ưu tiên đăng." + loginTip(), 5500);
    }else{
      render();
      toast("Đã đăng nhập." + loginTip(), 5500);
      if(REPO) queueSync("auto");
    }
  }else{
    const err = document.getElementById("lgErr");
    err.textContent = "Sai tài khoản hoặc mật khẩu.";
    err.style.display = "block";
    document.getElementById("lgPass").select();
  }
}
btnLogin.onclick = ()=>{
  if(authed){
    authed = false; pendingPick = "";
    try{ localStorage.removeItem(AUTH_KEY); }catch(e){}
    updateLoginBtn(); render(); toast("Đã đăng xuất.");
  }else{
    pendingPick = ""; openLogin();
  }
};
document.getElementById("btnLoginOk").onclick = doLogin;
document.getElementById("lgPass").addEventListener("keydown", e=>{ if(e.key === "Enter") doLogin(); });
document.getElementById("lgUser").addEventListener("keydown", e=>{ if(e.key === "Enter") document.getElementById("lgPass").focus(); });
btnCopyUu.onclick = async ()=>{
  const list = pickedList();
  if(!list.length) return;
  const txt = list.map((d,i)=>(i+1) + ". " + d.title + "\n" + d.link).join("\n");
  try{
    await navigator.clipboard.writeText(txt);
    toast("Đã sao chép danh sách " + list.length + " bài ưu tiên.");
  }catch(e){
    const ta = document.createElement("textarea");
    ta.value = txt; document.body.appendChild(ta); ta.select();
    try{ document.execCommand("copy"); toast("Đã sao chép danh sách ưu tiên."); }
    catch(_){ toast("Không sao chép được, hãy sao chép thủ công."); }
    ta.remove();
  }
};
btnClearUu.onclick = ()=>{
  if(!authed || !picks.length) return;
  if(!confirm("Bỏ chọn toàn bộ " + picks.length + " bài ưu tiên?")) return;
  toast("Đã bỏ chọn toàn bộ.");
  const now = nextTick();
  for(const p of picks) tombstones[p.link] = now;
  picks = [];
  tombstones = pruneRemoved(tombstones, picks);
  touchState();
};
if(btnSyncUu) btnSyncUu.onclick = ()=>{ if(REPO) queueSync("pull"); };
updateLoginBtn();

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
    const headers = {Accept:"application/vnd.github+json"};
    const token = ghToken();
    if(token) headers.Authorization = "Bearer " + token;
    const r = await fetch(`https://api.github.com/repos/${REPO}`, {headers});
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
    window.open(`https://github.com/${REPO}/actions/workflows/main.yml`, "_blank");
    toast("Đã mở tab Actions — bấm nút Run workflow ở đó. Muốn 1 nút là chạy, lưu token ở ⚙.", 9000);
    return;
  }
  btnRefresh.disabled = true;
  const old = btnRefresh.textContent;
  btnRefresh.textContent = "Đang cập nhật…";
  try{
    const branch = await getBranch();
    const t0 = Date.now();
    const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/main.yml/dispatches`, {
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
      const rr = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/main.yml/runs?event=workflow_dispatch&per_page=5`,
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
  if(v){
    localStorage.setItem("tin_gh_token", v);
    closeModal("mCfg");
    toast("Đã lưu token trên trình duyệt này.");
    queueSync("save");
  }else{
    localStorage.removeItem("tin_gh_token");
    closeModal("mCfg");
    toast("Đã xoá token.");
    if(REPO) queueSync("auto");
  }
};
document.querySelectorAll("[data-close]").forEach(b=>b.onclick = ()=>closeModal(b.dataset.close));
document.querySelectorAll(".modal").forEach(m=>m.addEventListener("click", e=>{
  if(e.target === m) closeModal(m.id);
}));

if(!REPO){
  ["btnAdd","btnRefresh","btnCfg"].forEach(id=>{ document.getElementById(id).style.display = "none"; });
}

chipHtml(); render();
if(REPO){
  queueSync("load");
  function autoSync(){
    if(document.hidden || !REPO) return;
    if(syncState === "syncing" || syncState === "saving" || syncState === "error") return;
    if(Date.now() - lastPull < 20000) return;
    queueSync("auto");
  }
  document.addEventListener("visibilitychange", autoSync);
  setInterval(autoSync, 60000);
  window.addEventListener("online", ()=>{ queueSync("auto"); });
}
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
    logo_src = os.path.join(HERE, "LogoPDongVan@4x.png")
    logo_dst = os.path.join(out_dir, "LogoPDongVan@4x.png")
    if os.path.exists(logo_src) and os.path.abspath(logo_src) != os.path.abspath(logo_dst):
        try:
            shutil.copyfile(logo_src, logo_dst)
        except Exception as e:
            print("  ! loi copy logo:", e)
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
    stamp = datetime.now(VN_TZ).strftime("%H:%M - %d/%m/%Y")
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
