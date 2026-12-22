"""Temporary: dump pages as a GitHub runner sees them (phone numbers masked)."""
import base64, gzip, re, time, urllib.request, urllib.error
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
URLS = """
https://rieltor.ua/robots.txt
https://rieltor.ua/commercials-rent/
https://bon.ua/robots.txt
https://bon.ua/nedvizhimost/arenda-komercheskoy-nedvizhimosti/kiev
https://lun.ua/robots.txt
https://lun.ua/rent/kyiv/commercial
https://domik.ua/robots.txt
https://domik.ua/uk
""".split()
def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "uk"}), timeout=25)
        return r.status, r.geturl(), r.read()
    except urllib.error.HTTPError as e:
        return e.code, u, e.read()
    except Exception as e:
        return 0, u, repr(e).encode()
for u in URLS:
    time.sleep(1.5)
    s, final, b = get(u)
    t = re.sub(r"(?:\+?38)?[ (-]*0\d{2}[ )-]*\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)", "PHONE", b.decode("utf8", "replace"))
    print("PAGE", s, len(b), u, final, flush=True)
    z = base64.b64encode(gzip.compress(t.encode())).decode()
    for i in range(0, len(z), 8000): print("DATA", z[i:i + 8000])
