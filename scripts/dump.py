"""Temporary: the text of one ad and of ads read since, phone numbers masked."""
import json, re, tomllib
from latastate.sources import Window, lun
s = tomllib.loads(open("settings.toml").read())
no = lambda ad: False
for a in lun.fetch(s["cities"][0], Window(None, no, no)):
    if "13336463" in a.url or "офіс" in a.description.lower()[:250]:
        t = re.sub(r"\+?\d[\d ()-]{8,}\d", "PHONE", a.description)
        print("ROW", json.dumps([a.url, a.kind, a.floor, a.area, a.street, t[:1500 if "13336463" in a.url else 500]], ensure_ascii=False))
