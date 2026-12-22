"""Temporary: print the structure of OLX listing data as seen by a GitHub runner."""
import json, re, time, urllib.request, urllib.error
from collections import Counter
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
base = "https://www.olx.ua/uk/nedvizhimost/kommercheskaya-nedvizhimost/arenda-kommercheskoy-nedvizhimosti/"
def get(u):
    time.sleep(1)
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "uk"}), timeout=30).read().decode("utf8")
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, u); return None
    m = re.search(r'__PRERENDERED_STATE__\s*=\s*("(?:[^"\\]|\\.)*")', b)
    return json.loads(json.loads(m.group(1)))["listing"]["listing"]
S = "search%5Border%5D=created_at:desc"
A = "&search%5Bfilter_float_total_area:from%5D=50&search%5Bfilter_float_total_area:to%5D=200"
def show(name, u):
    l = get(u)
    if not l: return
    ads = l["ads"]
    print("==", name, {k: v for k, v in l.items() if k in ("pageNumber","totalElements","visibleElements","totalPages")}, len(ads),
          "promoted", sum(a["isPromoted"] for a in ads), Counter(a["location"].get("cityName") for a in ads))
    print([(p["key"]) for p in ads[0]["params"]], [a.get("createdTime") for a in ads[:12]], [a.get("lastRefreshTime") for a in ads[-3:]])
    return ads
ads = show("kiev plain", base + "kiev/")
print(json.dumps(ads[0], ensure_ascii=False)[:5000])
ads = show("sorted", base + "kiev/?" + S)
ads = show("sorted+area", base + "kiev/?" + S + A)
for a in ads: print(json.dumps({"t": a["title"], "p": {p["key"]: (p.get("value"), p.get("normalizedValue")) for p in a["params"]}, "price": a["price"].get("displayValue"), "loc": a["location"].get("pathName")}, ensure_ascii=False))
show("page2", base + "kiev/?page=2&" + S + A)
for c in ["irpen", "vorzel", "bucha", "brovary", "borispol"]: show(c, base + c + "/?" + S + A)
