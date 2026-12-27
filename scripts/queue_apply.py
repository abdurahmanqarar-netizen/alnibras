#!/usr/bin/env python3
"""Apply review decisions from data/queue.json (admin page): approved -> published (re-render poster if edited), rejected -> removed."""
import json, datetime as dt, os
from render_poster import render_many
KABUL = dt.timezone(dt.timedelta(hours=4, minutes=30))
def kiso(): return dt.datetime.now(KABUL).strftime("%Y-%m-%dT%H:%M:%S+04:30")
q = json.load(open("data/queue.json", encoding="utf-8"))
doc = json.load(open("data/articles.json", encoding="utf-8")); arts = doc["articles"]
keep, jobs, pub = [], [], []
import fbapi
for it in q["items"]:
    st = it.get("status")
    if st == "rejected": continue
    if it.get("type") == "reel":
        if st != "approved": keep.append(it); continue
        cap = (it.get("summary") or "د نن ورځې مهم خبرونه") + "\n\n🌐 https://alnibras.dpdns.org\n\n#النبراس #AlNibras #افغانستان"
        r = fbapi.post_video(it["video"], it.get("title") or "د نن ورځې مهم خبرونه – النبراس", "🎬 " + cap)
        if "error" in r: print("REEL FB FAILED", r["error"][:300]); it["status"] = "pending"; it["reason"] = "فیسبوک ته ونه لېږل شو، بیا هڅه وکړئ"; keep.append(it)
        else: print("REEL POSTED", r.get("id"))
        continue
    if st != "approved": keep.append(it); continue
    if it.get("rerender") or not it.get("poster"):
        p = it.get("poster") or f"images/auto/{it['slug']}-poster.jpg"
        if it.get("rerender"):
            p = p.replace("-poster", "-poster-e").replace("-e-e", "-e")
        img = it.get("image") or ""
        if img and not img.startswith("http"): img = "https://raw.githubusercontent.com/abdurahmanqarar-netizen/alnibras/main/" + img
        jobs.append((it.get("headline") or it["title"], it.get("location", ""), img, p)); it["poster"] = p
    pub.append(it)
ok = set(render_many(jobs)) if jobs else set()
ids = {a.get("id") for a in arts}
for it in pub:
    if it["poster"] and not os.path.exists(it["poster"]) and it["poster"] not in ok: it["poster"] = ""
    for k in ("reason", "queued", "rerender"): it.pop(k, None)
    it["status"] = "published"; it["published"] = kiso(); it["updated"] = kiso()
    if it["id"] not in ids: arts.append(it); print("PUBLISHED", it["title"])
q["items"] = keep
json.dump(q, open("data/queue.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(doc, open("data/articles.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
