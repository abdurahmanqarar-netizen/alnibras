#!/usr/bin/env python3
"""Post newly published Al-Nibras articles to the Facebook Page (Graph API)."""
import json, os, sys, urllib.request, urllib.parse
TOKEN = os.environ.get("FB_PAGE_TOKEN", "").strip()
PAGE = os.environ.get("FB_PAGE_ID", "").strip()
SITE = "https://alnibras.dpdns.org"
RAW = "https://raw.githubusercontent.com/abdurahmanqarar-netizen/alnibras/main/"
G = "https://graph.facebook.com/v21.0/"
if not TOKEN or not PAGE:
    print("FB secrets missing; skipping"); sys.exit(0)
arts = json.load(open("data/articles.json", encoding="utf-8")).get("articles", [])
try:
    state = json.load(open("data/fb_posted.json", encoding="utf-8"))
except Exception:
    state = {"posted": {}}
posted = state.setdefault("posted", {})
HASH = {"afghanistan": "#افغانستان", "world": "#نړۍ", "politics": "#سیاست", "economy": "#اقتصاد",
        "sports": "#ورزش", "health": "#روغتیا", "tech": "#ټکنالوژي", "video": "#وېډیو"}
def call(ep, data):
    req = urllib.request.Request(G + ep, data=urllib.parse.urlencode(data).encode())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode("utf-8", "replace")}
# A long-lived USER token works too: swap it for the Page token at run time.
try:
    with urllib.request.urlopen(G + PAGE + "?fields=access_token&access_token=" + urllib.parse.quote(TOKEN), timeout=30) as r:
        pt = json.load(r).get("access_token")
        if pt: TOKEN = pt; print("page token OK")
except Exception as e:
    print("page token lookup skipped:", str(e)[:200])
changed = False
resynced = False
# re-sync captions of posts whose article was corrected after posting
for a in arts:
    if a.get("fb_resync") and posted.get(a.get("id")) and not str(posted[a["id"]]).startswith("skip"):
        cap = "\n".join([a["title"], "", ((a.get("location") or "") + " – " if a.get("location") else "") + (a.get("summary") or ""), "",
                         "📰 بشپړ خبر: " + f"{SITE}/a/{a['slug']}/", "", "#النبراس #AlNibras"])
        r = call(str(posted[a["id"]]), {"message": cap, "access_token": TOKEN})
        print("resync", a["id"], r if "error" not in r else r["error"][:300])
        a.pop("fb_resync", None); changed = True; resynced = True
for a in arts:
    if a.get("status") != "published" or a.get("sample") or a.get("id") in posted:
        continue
    link = f"{SITE}/a/{a['slug']}/"
    lines = []
    if a.get("breaking"): lines.append("🔴 تازه خبر")
    loc = (a.get("location") or "").strip()
    lines.append(a["title"])
    if a.get("summary"): lines.append("")
    if a.get("summary"): lines.append((loc + " – " if loc else "") + a["summary"])
    lines += ["", "📰 بشپړ خبر: " + link, "", " ".join(x for x in [HASH.get(a.get("category"), ""), "#النبراس", "#AlNibras"] if x)]
    msg = "\n".join(lines)
    import fbapi
    fbapi._tok = TOKEN
    # never post the same story twice: check the page itself (state file can lag behind)
    if fbapi.already_on_page(a["title"]) or fbapi.already_on_page(link):
        posted[a["id"]] = "dup-skip"; changed = True; print("already on page, skip", a["id"]); continue
    img = a.get("poster") or a.get("image") or ""
    local = img if img and not img.startswith("http") and os.path.exists(img) else ""
    if img and not img.startswith("http"): img = RAW + img.lstrip("/")
    res = None
    if local:  # upload the file itself: the raw URL is not live until this run's commit is pushed
        import fbapi
        fbapi._tok = TOKEN
        res = fbapi.post_photo(local, msg)
        if "error" in res:
            print("upload failed:", res["error"][:300]); res = None
            # an upload can time out yet still land: re-check the page before any fallback
            import time; time.sleep(8); fbapi.refresh_recent()
            if fbapi.already_on_page(a["title"]):
                posted[a["id"]] = "posted-unconfirmed"; changed = True; print("landed anyway, skip fallback", a["id"]); continue
    if res is not None:
        pass
    elif img:
        res = call(f"{PAGE}/photos", {"url": img, "caption": msg, "access_token": TOKEN})
        if "error" in res:
            print("photo failed, trying link post:", res["error"][:300])
            res = call(f"{PAGE}/feed", {"message": msg, "link": link, "access_token": TOKEN})
    else:
        res = call(f"{PAGE}/feed", {"message": msg, "link": link, "access_token": TOKEN})
    if "error" in res:
        print("FAILED", a["id"], res["error"][:500]); continue
    posted[a["id"]] = res.get("post_id") or res.get("id")
    fbapi.remember(msg)
    changed = True
    print("posted", a["id"], posted[a["id"]])
if resynced:
    doc = json.load(open("data/articles.json", encoding="utf-8"))
    for a in doc["articles"]: a.pop("fb_resync", None)
    json.dump(doc, open("data/articles.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
if changed:
    json.dump(state, open("data/fb_posted.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
