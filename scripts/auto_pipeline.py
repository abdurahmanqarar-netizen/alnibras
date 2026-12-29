#!/usr/bin/env python3
"""Auto pipeline: news.json -> AI classify -> poster -> publish (auto) or review queue."""
import json, os, re, time, hashlib, datetime as dt, urllib.request
from ai import classify, headlines, fix_terms
from render_poster import render_many
from cleanimg import clean as clean_img
import base64
NEWS = "https://raw.githubusercontent.com/abdurahmanqarar-netizen/bodyatlas/main/nibras/data/news.json"
KABUL = dt.timezone(dt.timedelta(hours=4, minutes=30))
MAX_AGE_H = float(os.environ.get("MAX_AGE_H", "4"))
PER_RUN = 12
MAX_AUTO = int(os.environ.get("MAX_AUTO", "2"))
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}

def load(p, d):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return d
def save(p, o): json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
def now(): return dt.datetime.now(KABUL)
def kiso(d=None): return (d or now()).astimezone(KABUL).strftime("%Y-%m-%dT%H:%M:%S+04:30")
def toks(t):
    t = re.sub(r"[\u064B-\u065F\u0670]", "", (t or "").lower()); t = re.sub(r"[^\w\s]", " ", t)
    return {w for w in t.split() if len(w) > 2}

def fetch_img(url, out):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            b = r.read()
        if len(b) < 3000: return False
        open(out, "wb").write(b); return True
    except Exception as e:
        print("img fail", url[:100], e); return False

def get_clean_photo(it, news, out):
    """Clean photo for this item: its own image cropped free of logos/text, else a clean image of the same story
    from another source, else ''."""
    tk = toks(it["title"] + " " + (it.get("text") or "")[:200])
    cands = [it] + sorted([x for x in news if x is not it and x.get("image") and x["image"] != it["image"]
                           and len(tk & toks(x["title"] + " " + (x.get("text") or "")[:200])) / max(1, len(tk | toks(x["title"]))) > 0.25],
                          key=lambda x: -len(tk & toks(x["title"])))[:2]
    raw = out.replace(".jpg", "-src.jpg")
    for c in cands:
        if not fetch_img(c["image"], raw): continue
        try:
            ok = clean_img(raw, out)
        except Exception as e:
            print("clean error", e); ok = None
        os.path.exists(raw) and os.remove(raw)
        if ok:
            if c is not it: print("clean photo from other source", c.get("sourceName"))
            return out
    print("no clean photo for", it["title"][:60])
    return ""

def redo_pending():
    """Re-make pending (and today's published auto) posters: clean photo, fresh poster text, new poster."""
    q = load("data/queue.json", {"items": []}); jobs = []
    doc = load("data/articles.json", {"articles": []})
    today = now().strftime("%Y-%m-%d")
    pend = [it for it in q["items"] if it.get("status") == "pending" and it.get("type") != "reel"]
    pend += [a for a in doc["articles"] if a.get("auto") and (a.get("published") or "").startswith(today)]
    if os.environ.get("REDO_TEXT", "1") == "1":
        try:
            hl = headlines(pend)
            for n, it in enumerate(pend):
                if hl.get(n): it["headline"] = hl[n]
        except Exception as e:
            print("headline redo failed:", e)
    for it in pend:
        img = it.get("image") or ""
        if img and not img.startswith("http") and os.path.exists(img) and not it.get("img_clean"):
            src = img.replace(".jpg", "-src.jpg"); os.replace(img, src)
            try: ok = clean_img(src, img)
            except Exception as e: print("clean error", e); ok = None
            if not ok: img = ""; it["image"] = ""
            os.path.exists(src) and os.remove(src)
            it["img_clean"] = True
        elif img.startswith("http"):
            img = ""; it["image"] = ""
        purl = ("data:image/jpeg;base64," + base64.b64encode(open(img, "rb").read()).decode()) if img else ""
        p = it.get("poster") or f"images/auto/{it['slug']}-poster.jpg"
        p = p.replace("-poster-c.jpg", "-poster.jpg").replace("-poster-l.jpg", "-poster.jpg").replace("-poster.jpg", "-poster-c.jpg")
        jobs.append((it.get("headline") or it["title"], it.get("location", ""), purl, p)); it["poster"] = p
    ok = set(render_many(jobs))
    for it in pend:
        if it.get("poster") and it["poster"] not in ok and not os.path.exists(it["poster"]): it["poster"] = ""
    save("data/queue.json", q); save("data/articles.json", doc); print("redo", len(ok), "/", len(jobs))

def main():
    if os.environ.get("REDO_POSTERS") == "1": redo_pending()
    state = load("data/auto_state.json", {"seen": {}, "stories": {}})
    arts_doc = load("data/articles.json", {"articles": []}); arts = arts_doc["articles"]
    queue = load("data/queue.json", {"items": []})
    nf = os.environ.get("NEWS_FILE")
    if nf and os.path.exists(nf):
        news = json.load(open(nf, encoding="utf-8"))["items"]
    else:
        news = json.load(urllib.request.urlopen(urllib.request.Request(NEWS, headers=UA), timeout=60))["items"]
    t0 = time.time()
    # forget old memory
    cut = t0 - 3 * 86400
    state["seen"] = {k: v for k, v in state["seen"].items() if v > cut}
    state["stories"] = {k: v for k, v in state["stories"].items() if v > t0 - 86400}
    first = not state.get("init")
    fresh = []
    for it in news:
        if it["id"] in state["seen"]: continue
        try: age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(it["time"].replace("Z", "+00:00"))).total_seconds() / 3600
        except Exception: age = 0
        if age > MAX_AGE_H or not it.get("image"):
            state["seen"][it["id"]] = t0; continue
        fresh.append(it)
    if first:
        for it in fresh[PER_RUN:]: state["seen"][it["id"]] = t0
        fresh = fresh[:PER_RUN]; state["init"] = True
    fresh.sort(key=lambda x: (bool(x.get("intl")), not x.get("important"), x.get("group") not in ("emirate", "official")))
    batch = fresh[:PER_RUN]
    if not batch:
        save("data/auto_state.json", state); print("nothing new"); return
    recent = [a.get('title', '') for a in arts[-40:]] + [q.get('title', '') for q in queue['items'][:40]]
    res = classify(batch, recent)
    known = [toks(a.get("title")) for a in arts[-80:]] + [toks(q.get("title")) for q in queue["items"]]
    jobs, plans, auto_n = [], [], 0
    os.makedirs("images/auto", exist_ok=True)
    for n, it in enumerate(batch):
        state["seen"][it["id"]] = t0
        o = res.get(n)
        if not o or o["decision"] == "skip" or o.get("dup"): continue
        fix_terms(o)
        sk = re.sub(r"\W+", "-", (o.get("story") or "").lower()).strip("-")
        if sk and sk in state["stories"]: continue
        tk = toks(o["title"])
        if any(k and tk and len(tk & k) / len(tk | k) > 0.35 for k in known): continue
        dec = o["decision"]
        brk = bool(o.get("breaking")) and not o.get("anti") and it.get("group") in ("emirate", "official", "media", "intl") 
        if brk: dec = "breaking"  # user 2026-12-27: urgent, accurate, not anti-IEA -> breaking poster, publish without asking
        if dec == "auto" and o.get("anti"): dec = "review"
        if dec == "auto" and auto_n >= MAX_AUTO: dec = "review"
        if dec == "auto": auto_n += 1
        if sk: state["stories"][sk] = t0
        known.append(tk)
        aid = "a" + it["id"][:9]
        date = now().strftime("%Y-%m-%d")
        photo = f"images/auto/{date}-{aid}.jpg"
        photo = get_clean_photo(it, news, photo)  # user rule: never another outlet's poster/logo
        poster = f"images/auto/{date}-{aid}-poster.jpg"
        purl = ("data:image/jpeg;base64," + base64.b64encode(open(photo, "rb").read()).decode()) if photo else ""
        jobs.append((o["headline"] or o["title"], o.get("location", ""), purl, poster, "breaking" if dec == "breaking" else None, it.get("time", "")))
        plans.append((dec, it, o, aid, photo, poster))
    done = set(render_many(jobs)) if jobs else set()
    for dec, it, o, aid, photo, poster in plans:
        art = {"id": aid, "title": o["title"], "headline": o["headline"], "summary": o["summary"],
               "body": o["body"], "category": o["category"] if o["category"] in ("afghanistan", "world", "politics", "economy", "sports", "health", "tech") else "afghanistan",
               "location": o.get("location", ""), "image": photo, "poster": poster if poster in done else "",
               "video": it.get("video", ""), "source_name": it["sourceName"], "source_url": it["url"],
               "breaking": dec == "breaking", "important": bool(it.get("important")), "auto": True,
               "news_time": it.get("time", ""), "published": kiso(), "updated": kiso(), "slug": f"{now().strftime('%Y-%m-%d')}-{aid}"}
        if dec in ("auto", "breaking"):
            art["status"] = "published"; arts.append(art); print("AUTO", art["title"])
        else:
            art["status"] = "pending"; art["reason"] = o.get("reason", ""); art["queued"] = kiso()
            queue["items"].insert(0, art); print("QUEUE", art["title"], "|", art["reason"])
    queue["items"] = queue["items"][:120]
    save("data/articles.json", arts_doc); save("data/queue.json", queue); save("data/auto_state.json", state)

if __name__ == "__main__":
    main()
