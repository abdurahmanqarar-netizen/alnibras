"""Render an Al-Nibras poster with the studio's own poster page (headless Chromium)."""
import base64, datetime as dt, json, os, random, sys, time
from playwright.sync_api import sync_playwright
POSTER = "https://abdurahmanqarar-netizen.github.io/bodyatlas/nibras/poster/"
# user 2026-12-27: use the «کلاسیک» template (user 17:15) most of the time
def pick_template():
    return "classic" if random.random() < float(os.environ.get("HALF_SHARE", "1")) else "classic"

FRESH_H = float(os.environ.get("TAG_FRESH_HOURS", "2"))  # user 2026-12-29: no «تازه خبر» pill once the news is older than this
def is_fresh(t):
    if not t: return True
    try:
        d = dt.datetime.fromisoformat(str(t).replace("Z", "+00:00"))
        if d.tzinfo is None: d = d.replace(tzinfo=dt.timezone.utc)
        return (dt.datetime.now(dt.timezone.utc) - d).total_seconds() <= FRESH_H * 3600
    except Exception: return True

def render_many(jobs):
    """jobs: list of (headline, location, image_url, out_path[, template[, news_time]]). Returns list of ok paths."""
    ok = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--disable-web-security", "--disable-features=IsolateOrigins,site-per-process"])
        ctx = b.new_context(viewport={"width": 1200, "height": 1400}, service_workers="block")
        for job in jobs:
            headline, loc, img, out = job[:4]
            tpl = job[4] if len(job) > 4 and job[4] else pick_template()
            tag = is_fresh(job[5] if len(job) > 5 else "")
            pg = ctx.new_page()
            try:
                pg.goto(POSTER, wait_until="domcontentloaded", timeout=60000)
                h = {"ts": int(time.time() * 1000), "time": int(time.time() * 1000),
                     "headline": headline, "location": loc, "imageUrl": img, "template": tpl, "tag": tag,
                     "hScale": (0.62 if len(headline.split()) > 18 else 0.7 if len(headline.split()) > 14 else 0.8 if len(headline.split()) > 10 else 0.92 if len(headline.split()) > 6 else 1)}
                pg.evaluate("h => { localStorage.setItem('nibras-handoff', JSON.stringify(h)); var st={}; try{st=JSON.parse(localStorage.getItem('nibras-poster-settings')||'{}')||{}}catch(e){} st.logo='brand'; st.tag=h.tag; st.template=h.template; st.hScale=h.hScale; localStorage.setItem('nibras-poster-settings', JSON.stringify(st)); }", h)
                pg.goto(POSTER + "?from=news", wait_until="networkidle", timeout=60000)
                if img:
                    try:
                        pg.wait_for_function("() => { const n=document.getElementById('handoff-note'); return window.__x || (n && !n.hidden) || true }", timeout=3000)
                    except Exception: pass
                    pg.wait_for_timeout(4500)
                else:
                    pg.wait_for_timeout(1500)
                data = pg.evaluate("() => document.getElementById('poster').toDataURL('image/jpeg', 0.9)")
                note_hidden = pg.evaluate("() => { const n=document.getElementById('handoff-note'); return !n || n.hidden }")
                if img and not note_hidden:
                    print("poster: photo failed for", img[:120]); pg.close(); continue
                open(out, "wb").write(base64.b64decode(data.split(",", 1)[1]))
                ok.append(out)
            except Exception as e:
                print("poster error:", e)
            pg.close()
        b.close()
    return ok

if __name__ == "__main__":
    print(render_many([(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "", "/tmp/test-poster.jpg")]))
