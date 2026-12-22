"""Temporary: dump pages as a GitHub runner sees them (phone numbers masked)."""
import base64, gzip, re, time, urllib.request, urllib.error
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
URLS = """
https://lun.ua/rent/kyiv/commercial-pecherskyi-district
https://lun.ua/rent/kyiv/commercial-irpin
https://lun.ua/rent/kyiv/commercial-bucha
https://lun.ua/rent/kyiv/commercial-vorzel
https://lun.ua/rent/kyiv/commercial-brovary
https://lun.ua/rent/kyiv/commercial-boryspil
https://bon.ua/nedvizhimost/arenda-komercheskoy-nedvizhimosti/kv
https://bon.ua/nedvizhimost/arenda-komercheskoy-nedvizhimosti/kiev/page/5
https://bon.ua/obyavlenie/torgovi-ploshchi-kiyiv-obolonskii-obolonskii-51b-e273f1
https://bon.ua/obyavlenie/ofisne-primishchennya-kiyiv-darnickii-dniprovska-26zh-ef537c
https://domik.ua/uk/znyati-primischennya-vilnogo-priznachennya-ukrayina
https://domik.ua/uk/znyati-primischennya-vilnogo-priznachennya-kiyiv
https://domik.ua/uk/znyati-ofis-ukrayina
https://domik.ua/uk/znyati-torgovelne-primischennya-ukrayina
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
