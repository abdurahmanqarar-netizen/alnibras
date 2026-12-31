#!/usr/bin/env python3
"""Every evening: pick the day's most important news, build a reel with the studio's reel page,
then post it to Facebook (safe digest) or put it in the review queue (political/sensitive)."""
import base64, datetime as dt, json, os, subprocess, sys
from playwright.sync_api import sync_playwright
from ai import gen, fix_terms
import fbapi

REEL = "https://abdurahmanqarar-netizen.github.io/bodyatlas/nibras/reel/"
RAW = "https://raw.githubusercontent.com/abdurahmanqarar-netizen/alnibras/main/"
SITE = "https://alnibras.dpdns.org"
KABUL = dt.timezone(dt.timedelta(hours=4, minutes=30))
now = dt.datetime.now(KABUL); today = now.date().isoformat()
def kiso(): return dt.datetime.now(KABUL).strftime("%Y-%m-%dT%H:%M:%S+04:30")
def load(p, d):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return d
if now.hour < 12 and os.environ.get("FORCE") != "1":
    print("late run of last evening's schedule (before 12:00 Kabul); not taking today's reel slot"); sys.exit(0)
STATE = "data/daily_posted.json"; state = load(STATE, {}); done = state.setdefault(today, {})
if done.get("reel") and os.environ.get("FORCE") != "1":
    print("reel already done today"); sys.exit(0)

arts = [a for a in load("data/articles.json", {"articles": []})["articles"] if not a.get("sample")]
queue = load("data/queue.json", {"items": []})
cands = []
for a in arts + [q for q in queue["items"] if q.get("status") == "pending" and q.get("type") != "reel"]:
    t = a.get("published") or a.get("queued") or ""
    if not t.startswith(today): continue
    img = a.get("image") or ""
    if img and not img.startswith("http"): img = RAW + img.lstrip("/")
    if not img: continue
    cands.append({"title": a.get("title", ""), "summary": a.get("summary", ""), "location": a.get("location", ""),
                  "image": img, "video": a.get("video") or "", "pending": a.get("status") == "pending"})
pub = [c for c in cands if not c["pending"]]
if len(pub) >= 5: cands = pub  # prefer already-published (reviewed) news
print(len(cands), "candidates")
if len(cands) < 3:
    print("not enough news today"); sys.exit(0)

lines = [f"### {i}\n{'(تر بیاکتنې لاندې) ' if c['pending'] else ''}سرلیک: {c['title']}\nلنډیز: {c['summary']}" for i, c in enumerate(cands[:40])]
SCHEMA = {"type": "OBJECT", "properties": {
    "picks": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {"i": {"type": "INTEGER"}, "text": {"type": "STRING"}}, "required": ["i", "text"]}},
    "political": {"type": "BOOLEAN"}, "reason": {"type": "STRING"}, "caption": {"type": "STRING"}},
    "required": ["picks", "political", "caption"]}
prompt = ("تاسو د «النبراس نیوز» مدیر یاست. له دې خبرونو څخه د نن ورځې ۶ تر ۸ تر ټولو مهم خبرونه د ماښام د لنډ ریل لپاره وټاکئ؛ "
          "لومړیتوب کورني (افغانستان) خبرونه دي. د هر یو لپاره text: یوه ځان بسیا روښانه جمله (۸ تر ۱۶ کلمې) چې څوک/څه/چېرته ووایي، یوازې د خبر حقایق. "
          "«طالبان» مه لیکئ، «اسلامي امارت» ولیکئ. political = true که په ټاکل شویو کې کوم خبر سیاسي وي (د افغانستان، اسلامي امارت یا پاکستان په اړه سیاست)، "
          "د افغانستان یا اسلامي امارت خلاف وي، جنجالي، متضاد یا حساس وي (جګړه، وژنې)؛ نو false. reason په پښتو. "
          "caption: د فیسبوک لپاره لنډ پښتو متن (۱-۲ جملې) د نن ورځې د مهمو خبرونو په اړه.\n\n" + "\n\n".join(lines))
res = gen(prompt, SCHEMA)
picks = [p for p in res.get("picks", []) if isinstance(p, dict) and 0 <= p.get("i", -1) < len(cands)][:8]
if len(picks) < 3:
    print("AI picked too few"); sys.exit(0)
items = []
for p in picks:
    c = cands[p["i"]]; o = fix_terms({"headline": p["text"]})
    items.append({"headline": o["headline"], "location": c["location"], "imageUrl": c["image"], "videoUrl": c["video"]})
political = bool(res.get("political")) or any(cands[p["i"]]["pending"] for p in picks)
caption = fix_terms({"summary": res.get("caption") or "د نن ورځې مهم خبرونه"})["summary"]
print("political:", political, res.get("reason", ""))

os.makedirs("videos/daily", exist_ok=True)
raw_out = f"/tmp/reel-{today}"
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
    ctx = b.new_context(viewport={"width": 1100, "height": 1600}, accept_downloads=True, service_workers="block")
    pg = ctx.new_page()
    pg.on("console", lambda m: print("console:", m.text[:200]) if m.type in ("error", "warning") else None)
    pg.goto(REEL, wait_until="domcontentloaded", timeout=60000)
    h = {"ts": int(dt.datetime.now().timestamp() * 1000), "items": items}
    pg.evaluate("h => localStorage.setItem('nibras-handoff', JSON.stringify(h))", h)
    pg.goto(REEL + "?from=news", wait_until="load", timeout=90000)
    pg.wait_for_function("() => window.__reelReady === true", timeout=180000)
    pg.wait_for_timeout(2500)
    try: pg.evaluate("() => { var r=document.querySelector('#e-quality input[value=\"720\"]'); if(r){r.checked=true; r.dispatchEvent(new Event('change',{bubbles:true}));} }")
    except Exception: pass
    with pg.expect_download(timeout=600000) as dl:
        pg.click("#e-go")
    d = dl.value
    ext = os.path.splitext(d.suggested_filename)[1] or ".mp4"
    raw_out += ext; d.save_as(raw_out)
    print("downloaded", d.suggested_filename, os.path.getsize(raw_out))
    b.close()
out = f"videos/daily/{today}.mp4"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw_out, "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                "-pix_fmt", "yuv420p", "-vf", "scale=720:-2", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out], check=True)
print("video", out, os.path.getsize(out))

title = "د نن ورځې مهم خبرونه – النبراس"
desc = f"🎬 {caption}\n\n🌐 {SITE}\n\n#النبراس #AlNibras #افغانستان #ورځني_خبرونه"
if political or os.environ.get("FORCE_REVIEW") == "1":
    queue["items"].insert(0, {"id": "reel-" + today, "type": "reel", "slug": "reel-" + today, "status": "pending",
        "title": title, "summary": caption, "video": out, "items": items, "reason": res.get("reason") or "په ریل کې سیاسي/حساس خبر شته",
        "queued": kiso(), "news_time": kiso(), "image": items[0]["imageUrl"], "category": "video"})
    json.dump(queue, open("data/queue.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    done["reel"] = "queued"; print("REEL QUEUED")
else:
    if fbapi.already_on_page(caption[:60], since_hours=20):
        r = {"id": "dup-skip"}; print("reel already on page, skip")
    else:
        r = fbapi.post_video(out, title, desc)
    if "error" in r: print("FB video failed", r["error"][:400]); done["reel"] = "failed"
    else: done["reel"] = r.get("id"); print("REEL POSTED", r.get("id"))
json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
