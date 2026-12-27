#!/usr/bin/env python3
"""Al-Nibras News static site builder.

Reads data/articles.json, renders templates/base.html into:
  index.html, c/<category>/index.html, a/<slug>/index.html, search/index.html,
  404.html, rss.xml, sitemap.xml, data/index.json
Standard library only. Output is deterministic (no build timestamps) so a
rebuild with unchanged data produces no diff.
"""
import hashlib
import html
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlparse, parse_qs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://alnibras.dpdns.org"
SITE_NAME = "النبراس"
KABUL = timezone(timedelta(hours=4, minutes=30))
DEFAULT_AUTHOR = "د النبراس خبریال"

CATS = [
    ("afghanistan", "افغانستان"),
    ("world", "نړۍ"),
    ("politics", "سیاست"),
    ("economy", "اقتصاد"),
    ("sports", "ورزش"),
    ("health", "روغتیا"),
    ("tech", "ټکنالوژي"),
    ("video", "وېډیو"),
]
CAT = dict(CATS)

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
SOLAR_MONTHS = ["حمل", "ثور", "جوزا", "سرطان", "اسد", "سنبله", "میزان", "عقرب", "قوس", "جدی", "دلو", "حوت"]
GREG_MONTHS = ["جنوري", "فبروري", "مارچ", "اپرېل", "مۍ", "جون", "جولای", "اګست", "سپټمبر", "اکتوبر", "نومبر", "ډسمبر"]
# Python weekday(): Monday=0
WEEKDAYS = ["دوشنبه", "درېشنبه", "څلورشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]


def fa(n):
    return str(n).translate(FA_DIGITS)


def g2j(gy, gm, gd):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 + gd + g_d_m[gm - 1]
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm, jd = 1 + days // 31, 1 + days % 31
    else:
        jm, jd = 7 + (days - 186) // 30, 1 + (days - 186) % 30
    return jy, jm, jd


def parse_dt(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=KABUL)
    return d.astimezone(KABUL)


def solar(d):
    jy, jm, jd = g2j(d.year, d.month, d.day)
    return f"{fa(jd)} {SOLAR_MONTHS[jm - 1]} {fa(jy)}"


def greg(d):
    return f"{fa(d.day)} {GREG_MONTHS[d.month - 1]} {fa(d.year)}"


def date_long(d):
    return f"{WEEKDAYS[d.weekday()]}، {solar(d)} ل – {greg(d)} م"


def date_short(d):
    return f"{solar(d)} – {fa(d.strftime('%H:%M'))}"


def esc(s):
    return html.escape(str(s or ""), quote=True)


def yt_id(url):
    if not url:
        return None
    u = urlparse(url)
    host = (u.hostname or "").lower()
    if host.endswith("youtu.be"):
        vid = u.path.strip("/").split("/")[0]
    elif "youtube" in host:
        if u.path.startswith("/watch"):
            vid = (parse_qs(u.query).get("v") or [""])[0]
        else:
            m = re.match(r"^/(?:embed|shorts|live|v)/([^/?#]+)", u.path)
            vid = m.group(1) if m else ""
    else:
        return None
    return vid if re.fullmatch(r"[A-Za-z0-9_-]{6,20}", vid or "") else None


def is_abs(u):
    return bool(re.match(r"^(https?:)?//", u or "")) or (u or "").startswith("data:")


def image_of(a):
    # our own branded poster first (user: no other outlet's image on the site; also gives Facebook a crawlable og:image)
    img = (a.get("poster") or a.get("image") or "").strip()
    if not img:
        vid = yt_id(a.get("video"))
        if vid:
            img = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    return img


def img_rel(a, root):
    img = image_of(a)
    if not img or img.startswith("data:"):
        return ""
    return img if is_abs(img) else root + img.lstrip("/")


def img_abs(a):
    img = image_of(a)
    if not img or img.startswith("data:"):
        return SITE + "/assets/og-default.jpg"
    if img.startswith("//"):
        return "https:" + img
    return img if is_abs(img) else SITE + "/" + img.lstrip("/")


SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")


def norm_slug(a):
    s = (a.get("slug") or "").strip().lower()
    if not SLUG_RE.match(s):
        d = parse_dt(a.get("published")) or datetime(2026, 1, 1, tzinfo=KABUL)
        aid = re.sub(r"[^a-z0-9]+", "-", str(a.get("id") or "").lower()).strip("-")
        if not aid:
            aid = hashlib.sha1((a.get("title") or "").encode()).hexdigest()[:8]
        s = f"{d.strftime('%Y-%m-%d')}-{aid}"[:80]
    return s


def load_articles():
    with open(os.path.join(ROOT, "data", "articles.json"), encoding="utf-8") as f:
        raw = json.load(f)
    items = raw.get("articles", raw if isinstance(raw, list) else [])
    out, seen = [], set()
    for a in items:
        if not isinstance(a, dict) or (a.get("status") or "published") != "published":
            continue
        if not (a.get("title") or "").strip():
            continue
        a = dict(a)
        a["slug"] = norm_slug(a)
        if a["slug"] in seen:
            continue
        seen.add(a["slug"])
        if a.get("category") not in CAT:
            a["category"] = "afghanistan"
        a["_pub"] = parse_dt(a.get("published")) or datetime(2026, 1, 1, tzinfo=KABUL)
        a["_upd"] = parse_dt(a.get("updated")) or a["_pub"]
        a["author"] = (a.get("author") or "").strip() or DEFAULT_AUTHOR
        if not (a.get("summary") or "").strip():
            body = re.sub(r"\s+", " ", a.get("body") or "").strip()
            a["summary"] = body[:180] + ("…" if len(body) > 180 else "")
        out.append(a)
    out.sort(key=lambda x: x["_pub"], reverse=True)
    return out


# ---------------------------------------------------------------- rendering
with open(os.path.join(ROOT, "templates", "base.html"), encoding="utf-8") as f:
    BASE = f.read()


def asset_version():
    h = hashlib.sha1()
    for p in ("assets/style.css", "assets/app.js", "assets/search.js"):
        fp = os.path.join(ROOT, p)
        if os.path.exists(fp):
            with open(fp, "rb") as f:
                h.update(f.read())
    return h.hexdigest()[:8]


V = asset_version()


def nav(root, active=None):
    items = [f'<li><a href="{root}"{" aria-current=page" if active == "home" else ""}>سرپاڼه</a></li>']
    for k, label in CATS:
        cur = ' aria-current="page"' if active == k else ""
        items.append(f'<li><a href="{root}c/{k}/"{cur}>{label}</a></li>')
    return "".join(items)


def navfoot(root):
    return "".join(f'<li><a href="{root}c/{k}/">{label}</a></li>' for k, label in CATS)


def ticker(arts, root):
    pool = [a for a in arts if a.get("breaking")] or arts[:5]
    if not pool:
        return ""
    links = "".join(f'<a href="{root}a/{a["slug"]}/">{esc(a["title"])}</a>' for a in pool[:8])
    return (
        '<div class="ticker" role="region" aria-label="تازه خبر"><div class="wrap ticker-in">'
        '<span class="ticker-tag">تازه خبر</span>'
        f'<div class="ticker-view"><div class="ticker-track"><div class="ticker-set">{links}</div>'
        f'<div class="ticker-set" aria-hidden="true">{links}</div></div></div></div></div>'
    )


def page(root, title, main, description="", meta="", active=None, arts=(), bodyclass="", scripts="", base="", today_d=None):
    today_d = today_d or (arts[0]["_upd"] if arts else datetime(2026, 12, 27, tzinfo=KABUL))
    rep = {
        "root": root,
        "title": esc(title),
        "description": esc(description or "النبراس – په پښتو ژبه د افغانستان او نړۍ تازه خبرونه"),
        "meta": meta,
        "main": main,
        "nav": nav(root, active),
        "navfoot": navfoot(root),
        "ticker": ticker(list(arts), root),
        "today": date_long(today_d),
        "year": fa(today_d.year),
        "site": SITE,
        "v": V,
        "bodyclass": bodyclass,
        "scripts": scripts,
        "base": base,
    }
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(rep.get(m.group(1), "")), BASE)


def thumb(a, root, cls="", eager=False):
    src = img_rel(a, root)
    play = '<span class="play" aria-hidden="true"></span>' if (a.get("video") or a["category"] == "video") else ""
    if not src:
        return f'<div class="ph {cls}"><img src="{root}assets/logo-mark.webp" alt="" width="44" height="44" loading="lazy">{play}</div>'
    load = 'fetchpriority="high"' if eager else 'loading="lazy"'
    return (
        f'<div class="ph {cls}"><img src="{esc(src)}" alt="" {load} decoding="async" '
        f'referrerpolicy="no-referrer" width="800" height="450" onerror="this.remove()">{play}</div>'
    )


def badge(a):
    b = ""
    if a.get("sample"):
        b += '<span class="badge sample">نمونه</span>'
    if a.get("breaking"):
        b += '<span class="badge brk">تازه</span>'
    return b


def card(a, root, size=""):
    href = f'{root}a/{a["slug"]}/'
    return (
        f'<article class="card {size}"><a href="{href}">{thumb(a, root)}'
        f'<div class="card-b"><span class="kicker">{CAT[a["category"]]}{badge(a)}</span>'
        f'<h3>{esc(a["title"])}</h3>'
        + (f'<p>{esc(a["summary"])}</p>' if size == "wide" else "")
        + f'<time datetime="{a["_pub"].isoformat()}">{date_short(a["_pub"])}</time></div></a></article>'
    )


def mini(a, root, n=None):
    num = f'<span class="num">{fa(n)}</span>' if n else ""
    return (
        f'<li><a href="{root}a/{a["slug"]}/">{num}<span><b>{esc(a["title"])}</b>'
        f'<time datetime="{a["_pub"].isoformat()}">{date_short(a["_pub"])}</time></span></a></li>'
    )


def important_list(arts, root, exclude=()):
    imp = [a for a in arts if a.get("important") and a["slug"] not in exclude]
    rest = [a for a in arts if a not in imp and a["slug"] not in exclude]
    lst = (imp + rest)[:6]
    if not lst:
        return ""
    return (
        '<aside class="imp" aria-labelledby="imp-h"><h2 id="imp-h" class="sec-h"><span>مهم خبرونه</span></h2>'
        f'<ol>{"".join(mini(a, root, i + 1) for i, a in enumerate(lst))}</ol></aside>'
    )


def empty(msg="په دې برخه کې لا خبر نه دی خپور شوی."):
    return f'<p class="empty">{msg}</p>'


def og_meta(title, desc, url, image, kind="website", extra=""):
    t, d = esc(title), esc(desc)
    return (
        f'<link rel="canonical" href="{url}">\n'
        f'<meta property="og:site_name" content="{SITE_NAME}">\n<meta property="og:locale" content="ps_AF">\n'
        f'<meta property="og:type" content="{kind}">\n<meta property="og:title" content="{t}">\n'
        f'<meta property="og:description" content="{d}">\n<meta property="og:url" content="{url}">\n'
        f'<meta property="og:image" content="{esc(image)}">\n<meta property="og:image:alt" content="{t}">\n'
        f'<meta name="twitter:card" content="summary_large_image">\n<meta name="twitter:site" content="@al_nibras">\n'
        f'<meta name="twitter:title" content="{t}">\n<meta name="twitter:description" content="{d}">\n'
        f'<meta name="twitter:image" content="{esc(image)}">\n' + extra
    )


def write(rel, content):
    p = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def build_home(arts):
    root = ""
    if not arts:
        main = empty("لا هېڅ خبر نه دی خپور شوی.")
    else:
        lead = next((a for a in arts if a.get("important")), arts[0])
        lead_html = (
            f'<article class="lead"><a href="a/{lead["slug"]}/">{thumb(lead, root, "big", eager=True)}'
            f'<div class="lead-b"><span class="kicker">{CAT[lead["category"]]}{badge(lead)}</span>'
            f'<h1>{esc(lead["title"])}</h1><p>{esc(lead["summary"])}</p>'
            f'<time datetime="{lead["_pub"].isoformat()}">{esc(lead.get("location") or "")}'
            f'{" – " if lead.get("location") else ""}{date_short(lead["_pub"])}</time></div></a></article>'
        )
        latest = [a for a in arts if a is not lead][:8]
        latest_html = (
            '<section class="block" aria-labelledby="latest-h"><h2 id="latest-h" class="sec-h"><span>وروستي خبرونه</span></h2>'
            f'<div class="grid">{"".join(card(a, root) for a in latest)}</div></section>'
            if latest else ""
        )
        secs = []
        for k, label in CATS:
            items = [a for a in arts if a["category"] == k][:4]
            if not items:
                continue
            secs.append(
                f'<section class="block" aria-labelledby="s-{k}"><h2 id="s-{k}" class="sec-h"><a href="c/{k}/">{label}</a>'
                f'<a class="more" href="c/{k}/">نور ←</a></h2>'
                f'<div class="grid">{"".join(card(a, root) for a in items)}</div></section>'
            )
        main = (
            f'<div class="top">{lead_html}{important_list(arts, root, exclude=(lead["slug"],))}</div>'
            f'{latest_html}{"".join(secs)}'
        )
    meta = og_meta("النبراس – پښتو خبرونه", "د افغانستان او نړۍ تازه خبرونه په پښتو ژبه", SITE + "/", SITE + "/assets/og-default.jpg")
    ld = {"@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME, "url": SITE + "/",
          "inLanguage": "ps", "potentialAction": {"@type": "SearchAction", "target": SITE + "/search/?q={q}", "query-input": "required name=q"}}
    meta += f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>'
    write("index.html", page(root, "النبراس – پښتو خبرونه", main, meta=meta, active="home", arts=arts, bodyclass="home"))


def build_categories(arts):
    root = "../../"
    for k, label in CATS:
        items = [a for a in arts if a["category"] == k]
        if items:
            first, rest = items[0], items[1:]
            body = (
                f'<div class="cat-top">{card(first, root, "wide")}</div>'
                + (f'<div class="grid">{"".join(card(a, root) for a in rest)}</div>' if rest else "")
            )
        else:
            body = empty()
        main = (
            f'<div class="crumbs"><a href="{root}">سرپاڼه</a> › <span>{label}</span></div>'
            f'<h1 class="page-h">{label}</h1><div class="cat-layout"><div>{body}</div>{important_list(arts, root)}</div>'
        )
        url = f"{SITE}/c/{k}/"
        meta = og_meta(f"{label} – النبراس", f"د {label} برخې تازه خبرونه – النبراس", url, SITE + "/assets/og-default.jpg")
        write(f"c/{k}/index.html", page(root, f"{label} – النبراس", main, f"د {label} برخې تازه خبرونه", meta, k, arts))


def body_html(text):
    paras = [p.strip() for p in re.split(r"\n\s*\n", (text or "").replace("\r\n", "\n")) if p.strip()]
    return "".join(f"<p>{esc(p).replace(chr(10), '<br>')}</p>" for p in paras)


def video_html(a, root):
    v = (a.get("video") or "").strip()
    if not v:
        return ""
    vid = yt_id(v)
    if vid:
        return (
            f'<div class="yt" data-yt="{vid}"><button type="button" aria-label="وېډیو وګورئ">'
            f'<img src="https://i.ytimg.com/vi/{vid}/hqdefault.jpg" alt="" loading="lazy" width="480" height="360">'
            '<span class="play big" aria-hidden="true"></span></button></div>'
        )
    src = v if is_abs(v) else root + v.lstrip("/")
    if re.search(r"\.(mp4|webm|m4v)(\?|$)", v, re.I):
        return f'<video class="vid" controls preload="none" src="{esc(src)}"></video>'
    return f'<p class="vlink"><a href="{esc(src)}" rel="noopener" target="_blank">وېډیو وګورئ ↗</a></p>'


def share_html(a):
    url = f"{SITE}/a/{a['slug']}/"
    u, t = quote(url, safe=""), quote(a["title"], safe="")
    return (
        '<div class="share" aria-label="شریکول"><span>شریک یې کړئ:</span>'
        f'<a class="s-wa" href="https://wa.me/?text={t}%20{u}" target="_blank" rel="noopener" aria-label="WhatsApp">'
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.3-.4.3-.4.7-1.4.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.1 5.1 0 0 0 1.1 2.7 11.6 11.6 0 0 0 4.4 3.9c1.6.7 2.3.8 3.1.6.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.1-1.2l-.5-.2z"/></svg></a>'
        f'<a class="s-fb" href="https://www.facebook.com/sharer/sharer.php?u={u}" target="_blank" rel="noopener" aria-label="Facebook">'
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M14 8h3V4h-3c-2.8 0-4 1.8-4 4.3V10H7v4h3v8h4v-8h3l1-4h-4V8.6c0-.4.3-.6.6-.6z"/></svg></a>'
        f'<a class="s-tg" href="https://t.me/share/url?url={u}&amp;text={t}" target="_blank" rel="noopener" aria-label="Telegram">'
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M21.9 4.3 18.7 19.4c-.2 1-.9 1.3-1.8.8l-4.9-3.6-2.4 2.3c-.3.3-.5.5-1 .5l.3-5 9.1-8.2c.4-.4-.1-.6-.6-.2L6.2 13.1 1.4 11.6c-1-.3-1-1 .2-1.5L20.5 2.8c.9-.3 1.6.2 1.4 1.5z"/></svg></a>'
        f'<a class="s-x" href="https://twitter.com/intent/tweet?url={u}&amp;text={t}&amp;via=al_nibras" target="_blank" rel="noopener" aria-label="X">'
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M17.8 3h3.1l-6.8 7.8L22 21h-6.2l-4.9-6.4L5.3 21H2.2l7.3-8.3L2 3h6.4l4.4 5.8L17.8 3zm-1.1 16.2h1.7L7.4 4.7H5.6l11.1 14.5z"/></svg></a>'
        f'<button type="button" class="s-copy" data-url="{url}" aria-label="لینک کاپي کړئ">'
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M10.6 13.4a1 1 0 0 1 0-1.4l3-3a1 1 0 1 1 1.4 1.4l-3 3a1 1 0 0 1-1.4 0zM8.5 19.5a4 4 0 0 1-2.8-6.8l2.1-2.1 1.4 1.4-2.1 2.1a2 2 0 0 0 2.8 2.8l2.1-2.1 1.4 1.4-2.1 2.1a4 4 0 0 1-2.8 1.2zm7.7-6.1-1.4-1.4 2.1-2.1a2 2 0 0 0-2.8-2.8L12 9.2 10.6 7.8l2.1-2.1a4 4 0 0 1 5.7 5.6l-2.2 2.1z"/></svg>'
        '<span class="copied" role="status"></span></button></div>'
    )


def build_articles(arts):
    root = "../../"
    for a in arts:
        url = f"{SITE}/a/{a['slug']}/"
        rel = [x for x in arts if x is not a and x["category"] == a["category"]]
        rel += [x for x in arts if x is not a and x not in rel]
        rel = rel[:4]
        src = ""
        if a.get("show_source") and (a.get("source_url") or a.get("source_name")):  # user: hide source unless very important
            name = esc(a.get("source_name") or a.get("source_url"))
            src = (f'<p class="source">سرچینه: <a href="{esc(a["source_url"])}" target="_blank" rel="noopener nofollow">{name}</a></p>'
                   if a.get("source_url") else f'<p class="source">سرچینه: {name}</p>')
        img = img_rel(a, root)
        fig = ""
        if img and not (a.get("video") and yt_id(a.get("video")) and not a.get("image")):
            fig = (f'<figure class="hero-img"><img src="{esc(img)}" alt="{esc(a["title"])}" fetchpriority="high" '
                   f'decoding="async" referrerpolicy="no-referrer" width="800" height="450" onerror="this.parentNode.remove()"></figure>')
        loc = esc(a.get("location") or "")
        upd = ""
        if a["_upd"] > a["_pub"] + timedelta(minutes=5):
            upd = f'<span class="upd">تازه شوی: <time datetime="{a["_upd"].isoformat()}">{date_short(a["_upd"])}</time></span>'
        main = (
            f'<div class="art-layout"><article class="art">'
            f'<div class="crumbs"><a href="{root}">سرپاڼه</a> › <a href="{root}c/{a["category"]}/">{CAT[a["category"]]}</a></div>'
            f'<h1>{esc(a["title"])}</h1>{("<p class=" + chr(34) + "badges" + chr(34) + ">" + badge(a) + "</p>") if badge(a) else ""}'
            f'<p class="art-meta"><span>{loc}{" – " if loc else ""}<time datetime="{a["_pub"].isoformat()}">{date_long(a["_pub"])}، {fa(a["_pub"].strftime("%H:%M"))}</time></span>'
            f'<span class="by">{esc(a["author"])}</span>{upd}</p>'
            f'{share_html(a)}{fig}{video_html(a, root)}'
            f'<p class="lede">{esc(a["summary"])}</p><div class="art-body">{body_html(a.get("body"))}</div>{src}'
            f'{share_html(a)}</article>{important_list(arts, root, exclude=(a["slug"],))}</div>'
            + (f'<section class="block related" aria-labelledby="rel-h"><h2 id="rel-h" class="sec-h"><span>اړوند خبرونه</span></h2>'
               f'<div class="grid">{"".join(card(x, root) for x in rel)}</div></section>' if rel else "")
        )
        image = img_abs(a)
        extra = (
            f'<meta property="article:published_time" content="{a["_pub"].isoformat()}">\n'
            f'<meta property="article:modified_time" content="{a["_upd"].isoformat()}">\n'
            f'<meta property="article:section" content="{CAT[a["category"]]}">\n'
        )
        ld = {
            "@context": "https://schema.org", "@type": "NewsArticle",
            "headline": a["title"][:110], "description": a["summary"], "image": [image],
            "datePublished": a["_pub"].isoformat(), "dateModified": a["_upd"].isoformat(),
            "inLanguage": "ps", "articleSection": CAT[a["category"]],
            "author": {"@type": "Person", "name": a["author"]},
            "publisher": {"@type": "NewsMediaOrganization", "name": SITE_NAME, "url": SITE + "/",
                          "logo": {"@type": "ImageObject", "url": SITE + "/assets/icon-192.png"}},
            "mainEntityOfPage": {"@type": "WebPage", "@id": url}, "url": url,
        }
        if a.get("location"):
            ld["contentLocation"] = {"@type": "Place", "name": a["location"]}
        if a.get("source_url"):
            ld["isBasedOn"] = a["source_url"]
        meta = og_meta(a["title"], a["summary"], url, image, "article", extra)
        meta += f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>'
        write(f"a/{a['slug']}/index.html",
              page(root, f"{a['title']} – النبراس", main, a["summary"], meta, a["category"], arts, "article-page"))


def build_search(arts):
    root = "../"
    main = (
        '<h1 class="page-h">لټون</h1>'
        '<form class="bigsearch" role="search" onsubmit="return false"><input id="q" type="search" name="q" '
        'placeholder="د خبر سرلیک، ځای یا برخه ولیکئ…" aria-label="لټون" autocomplete="off" autofocus></form>'
        '<p id="count" class="count" role="status"></p><div id="results" class="grid"></div>'
        '<noscript><p class="empty">د لټون لپاره جاواسکرېپټ ته اړتیا ده.</p></noscript>'
    )
    meta = og_meta("لټون – النبراس", "په النبراس خبرونو کې لټون", SITE + "/search/", SITE + "/assets/og-default.jpg")
    meta += '<meta name="robots" content="noindex">'
    write("search/index.html", page(root, "لټون – النبراس", main, "په النبراس خبرونو کې لټون", meta, None, arts,
                                    "search-page", f'<script src="{root}assets/search.js?v={V}" defer></script>'))
    idx = [{"t": a["title"], "s": a["summary"][:200], "c": a["category"], "l": a.get("location") or "",
            "u": f"a/{a['slug']}/", "d": date_short(a["_pub"]), "i": img_rel(a, "")} for a in arts]
    write("data/index.json", json.dumps({"cats": CAT, "items": idx}, ensure_ascii=False, separators=(",", ":")))


def build_404(arts):
    base = ("<script>document.write('<base href=\"'+(/github\\.io$/.test(location.hostname)?'/alnibras/':'/')+'\">')</script>\n")
    main = (
        '<div class="notfound"><p class="big">۴۰۴</p><h1>دا پاڼه ونه موندل شوه</h1>'
        '<p>کېدای شي دا خبر لرې شوی وي یا لینک غلط وي.</p>'
        '<p><a class="btn" href="./">سرپاڼې ته ستنېدل</a> <a class="btn alt" href="search/">لټون</a></p></div>'
        + (f'<section class="block"><h2 class="sec-h"><span>وروستي خبرونه</span></h2>'
           f'<div class="grid">{"".join(card(a, "") for a in arts[:4])}</div></section>' if arts else "")
    )
    write("404.html", page("", "پاڼه ونه موندل شوه – النبراس", main, meta='<meta name="robots" content="noindex">',
                           arts=arts, base=base))


def build_feeds(arts):
    def x(s):
        return html.escape(str(s or ""), quote=False)
    newest = arts[0]["_upd"] if arts else datetime(2026, 12, 27, tzinfo=KABUL)
    items = []
    for a in arts[:50]:
        url = f"{SITE}/a/{a['slug']}/"
        items.append(
            f"<item><title>{x(a['title'])}</title><link>{url}</link><guid isPermaLink=\"true\">{url}</guid>"
            f"<pubDate>{a['_pub'].strftime('%a, %d %b %Y %H:%M:%S %z')}</pubDate><category>{x(CAT[a['category']])}</category>"
            f"<description>{x(a['summary'])}</description>"
            f"<enclosure url=\"{x(img_abs(a))}\" type=\"image/jpeg\" length=\"0\"/></item>"
        )
    rss = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        f"<title>النبراس</title><link>{SITE}/</link><description>په پښتو ژبه تازه خبرونه</description><language>ps</language>"
        f'<atom:link href="{SITE}/rss.xml" rel="self" type="application/rss+xml"/>'
        f"<lastBuildDate>{newest.strftime('%a, %d %b %Y %H:%M:%S %z')}</lastBuildDate>{''.join(items)}</channel></rss>\n"
    )
    write("rss.xml", rss)
    urls = [(SITE + "/", newest)] + [(f"{SITE}/c/{k}/", newest) for k, _ in CATS]
    urls += [(f"{SITE}/a/{a['slug']}/", a["_upd"]) for a in arts]
    sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    sm += "".join(f"<url><loc>{u}</loc><lastmod>{d.isoformat()}</lastmod></url>" for u, d in urls)
    sm += "</urlset>\n"
    write("sitemap.xml", sm)
    write("robots.txt", f"User-agent: *\nAllow: /\nDisallow: /admin/\nSitemap: {SITE}/sitemap.xml\n")


def main():
    arts = load_articles()
    for d in ("a", "c", "search"):
        shutil.rmtree(os.path.join(ROOT, d), ignore_errors=True)
    build_home(arts)
    build_categories(arts)
    build_articles(arts)
    build_search(arts)
    build_404(arts)
    build_feeds(arts)
    cname = os.path.join(ROOT, "CNAME")
    if not os.path.exists(cname):
        write("CNAME", "alnibras.dpdns.org\n")
    print(f"built {len(arts)} articles, {len(CATS)} categories")


if __name__ == "__main__":
    sys.exit(main())
