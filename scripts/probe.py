"""Temporary: print what OLX returns to a GitHub runner."""
import json, re, time, urllib.request, urllib.error
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
def get(u):
    time.sleep(1)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "uk"}), timeout=30)
        return r.status, r.geturl(), r.read().decode("utf8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, u, e.read().decode("utf8", "replace")[:300]
    except Exception as e:
        return 0, u, repr(e)
base = "https://www.olx.ua/uk/nedvizhimost/kommercheskaya-nedvizhimost/arenda-kommercheskoy-nedvizhimosti/"
for c in ["kiev", "irpen", "bucha", "vorzel", "brovary", "borispol"]:
    s, u, b = get(base + c + "/")
    ids = {k: sorted(set(re.findall(k + r'\\?"\s*:\s*\\?"?(\d+)', b)))[:8] for k in ("category_id", "city_id", "region_id", "cityId", "regionId", "categoryId")}
    t = re.search(r"<title[^>]*>(.*?)</title>", b, re.S)
    print("PAGE", c, s, u, len(b), t and t.group(1), ids, "PRERENDERED" in b)
    if c == "kiev":
        i = b.find("__PRERENDERED_STATE__"); print(b[i:i+1500])
        print(set(re.findall(r'filter_\w+', b)))
s, u, b = get("https://www.olx.ua/robots.txt"); print(b[:3000])
s, u, b = get("https://www.olx.ua/api/v1/offers/?offset=0&limit=3&category_id=1614&sort_by=created_at:desc")
print("API", s, b[:9000])
