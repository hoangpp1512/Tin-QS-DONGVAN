# -*- coding: utf-8 -*-
import re, time, threading, queue, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
LISTS = [
    "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&country=vn&protocol=http&proxy_format=ipport&format=text",
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/countries/VN/data.txt",
]
SEEDS = ["123.25.234.148:8090", "113.160.115.254:8080", "27.65.255.66:3128", "101.53.9.226:3128",
         "113.161.59.136:8080", "27.67.54.178:8080", "14.241.133.207:8080", "118.69.183.149:8080",
         "171.242.190.90:3128", "1.53.248.250:3128", "113.160.241.196:19132", "101.96.96.241:8080",
         "113.160.130.82:443", "27.72.244.228:8080", "14.248.84.131:8080", "103.161.16.194:60099"]

def get_proxies():
    out = list(SEEDS)
    for u in LISTS:
        try:
            t = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=25).read(120000).decode("utf-8", "ignore")
        except Exception as e:
            print("list err", e)
            continue
        for line in t.splitlines():
            line = line.strip()
            m = re.match(r"^(?:https?://)?(\d{1,3}(?:\.\d{1,3}){3}):(\d{2,5})$", line)
            if m:
                hp = m.group(1) + ":" + m.group(2)
                if hp not in out:
                    out.append(hp)
    return out

def pget(proxy, url, timeout=9, limit=80000):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": "http://" + proxy, "https": "http://" + proxy}))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "vi,en;q=0.8"})
    with opener.open(req, timeout=timeout) as r:
        raw = r.read(limit)
        return r.status, raw

def race(url, proxies, good, timeout=9, batch_size=4):
    # uu tien proxy vua thanh cong, sau do den danh sach con lai (xoay vong)
    cand = []
    for p in list(good) + proxies:
        if p not in cand:
            cand.append(p)
    for start in range(0, len(cand), batch_size):
        batch = cand[start:start + batch_size]
        q = queue.Queue()
        def work(p):
            try:
                st, raw = pget(p, url, timeout=timeout)
                q.put((p, st, raw))
            except Exception as e:
                q.put((p, None, None))
        for p in batch:
            threading.Thread(target=work, args=(p,), daemon=True).start()
        end = time.time() + timeout + 1.5
        got = 0
        while got < len(batch) and time.time() < end:
            try:
                p, st, raw = q.get(timeout=0.25)
            except queue.Empty:
                continue
            got += 1
            if st == 200 and raw and len(raw) > 500:
                if p in good:
                    good.remove(p)
                good.insert(0, p)
                return p, raw, got
        # het batch nay, thu batch tiep
    return None, None, 0

def jina(url, headers=None, timeout=75):
    h = {"User-Agent": UA}
    if headers: h.update(headers)
    t0 = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request("https://r.jina.ai/" + url, headers=h), timeout=timeout)
        raw = r.read(1500000)
        return r.status, raw, round(time.time() - t0, 1)
    except Exception as e:
        return None, str(e).encode(), round(time.time() - t0, 1)

proxies = get_proxies()
print("proxies", len(proxies))
good = []

# 1) dongvan homepage
t0 = time.time()
p, raw, tries = race("https://dongvan.ninhbinh.gov.vn/", proxies, good, timeout=10)
print("DV home:", "OK" if p else "FAIL", "proxy", p, "tries", tries, "sec", round(time.time() - t0, 1), "len", len(raw or b""))
if raw:
    home = raw.decode("utf-8", "ignore")
    hrefs = []
    for m in re.finditer(r'<a\b[^>]*href="(https://dongvan\.ninhbinh\.gov\.vn/[^"#?]+)"[^>]*>(.*?)</a>', home, re.S | re.I):
        u = m.group(1)
        path = urllib.parse.urlparse(u).path.strip("/")
        if path and "/" not in path and u not in hrefs and len(re.sub(r"<[^>]+>", "", m.group(2)).strip()) > 15:
            hrefs.append(u)
    print("DV article candidates", len(hrefs), hrefs[:3])
    ok = 0
    for i, u in enumerate(hrefs[:6]):
        t1 = time.time()
        pp, rr, tr = race(u, proxies, good, timeout=8)
        t = (rr or b"").decode("utf-8", "ignore")
        has_img = bool(re.search(r'property=["\']og:image["\']', t))
        has_dt = bool(re.search(r'"datePublished"', t))
        print("  DV art", i + 1, "OK" if pp else "FAIL", "proxy", pp, "tries", tr, "sec", round(time.time() - t1, 1), "len", len(t), "og", has_img, "date", has_dt)
        ok += 1 if pp else 0
    print("DV arts OK", ok)

# 2) ninhbinh homepage via Jina
st, raw, sec = jina("https://ninhbinh.gov.vn/", {"X-Return-Format": "html", "X-Timeout": "60", "X-No-Cache": "true"})
print("NB Jina home:", st, "sec", sec, "len", len(raw or b""))
nb_art = []
if st == 200:
    nb = raw.decode("utf-8", "ignore")
    print("  ArticleItem", nb.count("ArticleItem"), "hrefs", len(re.findall(r'<a\b[^>]*href="(/[a-z0-9-]+/[a-z0-9-]+-\d{4,9})"', nb)))
    for m in re.finditer(r'<a\b[^>]*href="(/[a-z0-9-]+/[a-z0-9-]+-\d{4,9})"', nb):
        u = "https://ninhbinh.gov.vn" + m.group(1)
        if u not in nb_art:
            nb_art.append(u)
    print("  NB candidates", len(nb_art), nb_art[:3])

# ninhbinh homepage via proxy (test)
t0 = time.time()
p2, raw2, tries2 = race("https://ninhbinh.gov.vn/", proxies, good, timeout=10)
print("NB proxy home:", "OK" if p2 else "FAIL", "proxy", p2, "tries", tries2, "sec", round(time.time() - t0, 1), "len", len(raw2 or b""))

# 3) article fetch via proxy vs Jina
for i, u in enumerate(nb_art[:4]):
    t1 = time.time()
    pp, rr, tr = race(u, proxies, good, timeout=8)
    t = (rr or b"").decode("utf-8", "ignore")
    has_img = bool(re.search(r'og:image', t))
    has_dt = bool(re.search(r'DC\.Date|datePublished', t))
    print("  NB art proxy", i + 1, "OK" if pp else "FAIL", "proxy", pp, "tries", tr, "sec", round(time.time() - t1, 1), "len", len(t), "og", has_img, "date", has_dt)
for i, u in enumerate(nb_art[4:7]):
    st2, raw3, sec2 = jina(u, {"X-Return-Format": "html", "X-Timeout": "45"})
    t = (raw3 or b"").decode("utf-8", "ignore")
    has_img = bool(re.search(r'og:image', t))
    has_dt = bool(re.search(r'DC\.Date|datePublished', t))
    print("  NB art jina", i + 5, st2, "sec", sec2, "len", len(t), "og", has_img, "date", has_dt)
