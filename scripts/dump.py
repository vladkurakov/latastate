"""Temporary: dump the matching ads' texts, phone numbers masked."""
import base64, gzip, importlib, json, re, sys, tomllib
from latastate import filters
from latastate.sources import Window, olx, lun, web
s = tomllib.loads(open("settings.toml").read())
name = sys.argv[1]
mask = lambda t: re.sub(r"\+?\d[\d ()-]{8,}\d", "PHONE", t)
def put(out):
    z = base64.b64encode(gzip.compress(json.dumps(out, ensure_ascii=False).encode())).decode()
    print("COUNT", len(out))
    for i in range(0, len(z), 8000): print("DATA", z[i:i + 8000])
if name == "pages":
    out = {}
    for u in ["https://www.olx.ua/d/uk/obyavlenie/orenda-robochogo-mstsya-perukarya-kiv-solomyanskiy-rayon-1200-grn-den-IDYsnwk.html",
              "https://www.olx.ua/d/uk/obyavlenie/arenda-ofisa-pl-sportivnaya-shevchenkovskiy-r-n-IDWAfLW.html",
              "https://www.olx.ua/d/uk/obyavlenie/orenda-komertsya-z-remontom-115-kv-tsokol-z-vknami-novobudova-z-bomboshovischem-IDZKHyA.html",
              "https://rieltor.ua/commercials-rent/view/13336360/"]:
        try: p = web.download(u)
        except Exception as e: out[u] = "ERR " + repr(e); continue
        out[u] = mask(p)
    put(out); sys.exit()
site = importlib.import_module("latastate.sources." + name)
extra = {}
mod = {"olx": olx, "lun": lun}.get(name)
if mod:
    orig = mod.parse_ad
    def parse(ad):
        r = orig(ad)
        if name == "olx": extra[r.id] = {p["key"]: p.get("value") for p in ad["params"]}
        else: extra[r.id] = {k: (mask(v) if isinstance(v, str) else v) for k, v in ad.items() if k not in ("text", "images", "photos")}
        return r
    mod.parse_ad = parse
out, ids = [], set()
for check in site.checks(s):
    try:
        for a in check.read(Window(None, lambda ad: False, lambda ad: False)):
            if a.id in ids or filters.rejection(a, s["filters"]): continue
            ids.add(a.id)
            out.append([a.source, a.id, a.url, check.area, a.area, a.price, a.title, mask(a.description), extra.get(a.id), a.floor, a.kind])
    except Exception as e:
        print("FAILED", check.name, repr(e))
put(out)
