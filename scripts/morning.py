#!/usr/bin/env python3
"""Every morning: render 3 posters with the studio's rates page (date, weather, currency) and post them to Facebook."""
import base64, datetime as dt, json, os, sys, urllib.parse, urllib.request
from playwright.sync_api import sync_playwright

RATES = "https://abdurahmanqarar-netizen.github.io/bodyatlas/nibras/rates/"
RAW = "https://raw.githubusercontent.com/abdurahmanqarar-netizen/alnibras/main/"
SITE = "https://alnibras.dpdns.org"
G = "https://graph.facebook.com/v21.0/"
KABUL = dt.timezone(dt.timedelta(hours=4, minutes=30))
today = dt.datetime.now(KABUL).date().isoformat()
STATE = "data/daily_posted.json"
try:
    state = json.load(open(STATE, encoding="utf-8"))
except Exception:
    state = {}
done = state.setdefault(today, {})
KINDS = [("date", "📅 د نن ورځې نېټه"), ("wx", "🌤 د نن ورځې د هوا حال"), ("fx", "💱 د نن ورځې د اسعارو نرخونه")]
todo = [k for k in KINDS if k[0] not in done]
if not todo:
    print("already posted today"); sys.exit(0)

os.makedirs("images/daily", exist_ok=True)
paths = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1200, "height": 1400}, service_workers="block")
    for kind, _ in todo:
        pg = ctx.new_page()
        try:
            pg.goto(RATES, wait_until="domcontentloaded", timeout=60000)
            pg.evaluate("t => { var s={}; try{s=JSON.parse(localStorage.getItem('nibras-poster-v1')||'{}')||{}}catch(e){} s.type=t; s.day=0; s.wxAt=0; s.ratesAt=0; s.saraiAt=0; localStorage.setItem('nibras-poster-v1', JSON.stringify(s)); }", kind)
            pg.goto(RATES, wait_until="networkidle", timeout=90000)
            pg.wait_for_timeout(9000)
            st = pg.evaluate("() => (document.getElementById('status')||{}).textContent || ''")
            print(kind, "status:", st[:160])
            data = pg.evaluate("() => document.getElementById('poster').toDataURL('image/jpeg', 0.92)")
            out = f"images/daily/{today}-{kind}.jpg"
            open(out, "wb").write(base64.b64decode(data.split(",", 1)[1]))
            paths[kind] = out
        except Exception as e:
            print("render error", kind, e)
        pg.close()
    b.close()

if os.environ.get("NO_POST") == "1":
    print("rendered", paths); sys.exit(0)
TOKEN = os.environ.get("FB_PAGE_TOKEN", "").strip(); PAGE = os.environ.get("FB_PAGE_ID", "").strip()
if not TOKEN or not PAGE:
    print("FB secrets missing"); sys.exit(0)
def call(ep, data):
    req = urllib.request.Request(G + ep, data=urllib.parse.urlencode(data).encode())
    try:
        with urllib.request.urlopen(req, timeout=90) as r: return json.load(r)
    except urllib.error.HTTPError as e: return {"error": e.read().decode("utf-8", "replace")}
try:
    with urllib.request.urlopen(G + PAGE + "?fields=access_token&access_token=" + urllib.parse.quote(TOKEN), timeout=30) as r:
        TOKEN = json.load(r).get("access_token") or TOKEN
except Exception as e:
    print("page token lookup skipped", str(e)[:150])
# photos must be reachable: upload bytes directly (multipart) instead of a raw URL that is not pushed yet
import uuid
def post_photo(path, caption):
    bnd = uuid.uuid4().hex
    body = []
    for k, v in (("caption", caption), ("access_token", TOKEN)):
        body.append(f"--{bnd}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    body.append(f"--{bnd}\r\nContent-Disposition: form-data; name=\"source\"; filename=\"p.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n".encode())
    body.append(open(path, "rb").read()); body.append(f"\r\n--{bnd}--\r\n".encode())
    req = urllib.request.Request(G + PAGE + "/photos", data=b"".join(body), headers={"Content-Type": "multipart/form-data; boundary=" + bnd})
    try:
        with urllib.request.urlopen(req, timeout=120) as r: return json.load(r)
    except urllib.error.HTTPError as e: return {"error": e.read().decode("utf-8", "replace")}
for kind, title in todo:
    if kind not in paths: continue
    cap = f"{title}\n\n🌐 {SITE}\n\n#النبراس #AlNibras #افغانستان"
    import sys as _s; _s.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fbapi
    if fbapi.already_on_page(title, since_hours=14, tok=TOKEN):
        done[kind] = "dup-skip"; print("already posted today, skip", kind); continue
    res = post_photo(paths[kind], cap)
    if "error" in res:
        print("FAILED", kind, res["error"][:400]); continue
    done[kind] = res.get("post_id") or res.get("id"); print("posted", kind, done[kind])
for d in list(state):
    if d < (dt.date.fromisoformat(today) - dt.timedelta(days=10)).isoformat(): state.pop(d)
json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
