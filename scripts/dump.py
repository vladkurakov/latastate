"""Temporary: dump the matching ads' texts, phone numbers masked."""
import base64, gzip, importlib, json, re, sys, tomllib
from latastate import filters
from latastate.sources import Window, olx, lun
s = tomllib.loads(open("settings.toml").read())
name = sys.argv[1]
site = importlib.import_module("latastate.sources." + name)
extra = {}
if name == "olx":
    orig = olx.parse_ad
    def parse(ad):
        r = orig(ad); extra[r.id] = {p["key"]: p.get("value") for p in ad["params"] if p["key"].startswith(("comm_re", "office", "purpose", "premises", "object"))}; return r
    olx.parse_ad = parse
if name == "lun":
    orig2 = lun.parse_ad
    def parse2(ad):
        r = orig2(ad); extra[r.id] = {k: ad.get(k) for k in ("aim", "sectionId", "houseTypeName")}; return r
    lun.parse_ad = parse2
out, ids = [], set()
for check in site.checks(s):
    try:
        for a in check.read(Window(None, lambda *x: False)):
            if a.id in ids or filters.rejection(a, s["filters"]): continue
            ids.add(a.id)
            d = re.sub(r"\+?\d[\d ()-]{8,}\d", "PHONE", a.description)
            out.append([a.source, a.id, a.url, check.area, a.area, a.price, a.title, d[:1200], extra.get(a.id)])
    except Exception as e:
        print("FAILED", check.name, repr(e))
z = base64.b64encode(gzip.compress(json.dumps(out, ensure_ascii=False).encode())).decode()
print("COUNT", len(out))
for i in range(0, len(z), 8000): print("DATA", z[i:i + 8000])
