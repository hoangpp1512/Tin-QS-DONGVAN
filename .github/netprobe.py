# -*- coding: utf-8 -*-
import re, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
LISTS = [
    "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&country=vn&protocol=http&proxy_format=ipport&format=text",
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/countries/VN/data.txt",
]

def get_proxies():
    out = []
    for u in LISTS:
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=25)
            t = r.read(200000).decode("utf-8", "ignore")
        except Exception as e:
            print("list err", u[:60], e)
            continue
        for line in t.splitlines():
            line = line.strip()
            m = re.match(r"^(?:https?://)?(\d{1,3}(?:\.\d{1,3}){3}):(\d{2,5})$", line)
            if m:
                hp = m.group(1) + ":" + m.group(2)
                if hp not in out:
                    out.append(hp)
    return out

def try_proxy(proxy, url):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": "http://" + proxy, "https": "http://" + proxy}))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "vi,en;q=0.8"})
    t0 = time.time()
    try:
        with opener.open(req, timeout=12) as r:
            raw = r.read(700000)
            return r.status, len(raw), round(time.time() - t0, 1), raw[:80]
    except Exception as e:
        return None, 0, round(time.time() - t0, 1), repr(e)[:120]

proxies = get_proxies()
print("total proxies", len(proxies))
urls = {
    "dongvan": "https://dongvan.ninhbinh.gov.vn/",
    "ninhbinh": "https://ninhbinh.gov.vn/",
}
for name, url in urls.items():
    def work(p):
        st, n, sec, extra = try_proxy(p, url)
        return p, st, n, sec, extra
    with ThreadPoolExecutor(max_workers=12) as ex:
        res = list(ex.map(work, proxies))
    print("== target", name, "tried", len(res))
    ok = [r for r in res if r[1] == 200 and r[2] > 20000]
    for p, st, n, sec, extra in sorted(res, key=lambda r: r[3])[:40]:
        if st or n:
            print("  ", p, "status", st, "len", n, "sec", sec, "x", str(extra)[:80])
    print("  OK:", [(r[0], r[2], r[3]) for r in ok])
    # test lai cac proxy OK voi target con lai sau
