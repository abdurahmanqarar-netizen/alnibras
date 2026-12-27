"""Gemini helpers for the Al-Nibras auto pipeline."""
import json, os, time, urllib.request
KEY = os.environ.get("GEMINI_API_KEY", "").strip()
MODELS = ["gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash"]
BASE = "https://generativelanguage.googleapis.com/v1beta/models/"

def gen(prompt, schema=None, temp=0.3):
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temp, "responseMimeType": "application/json"}}
    if schema: body["generationConfig"]["responseSchema"] = schema
    last = None
    for m in MODELS:
        for attempt in range(2):
            url = BASE + m + ":generateContent" + (("?key=" + KEY) if KEY else "")
            req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    d = json.load(r)
                txt = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
                return json.loads(txt)
            except urllib.error.HTTPError as e:
                last = f"{m} {e.code} {e.read()[:200]!r}"
                if e.code == 429: time.sleep(8); continue
                break
            except Exception as e:
                last = f"{m} {e}"; break
    raise RuntimeError(last)

RULES = """تاسو د «النبراس نیوز» (افغان پښتو خبري رسنۍ) مدیر یاست. هر خبر وګورئ او دا کارونه وکړئ:
1) decision یو له دې څخه:
 - "auto": هغه خبرونه چې د افغانستان د ابادۍ، پرمختګ، اقتصاد، سوداګرۍ، بیارغونې، روغتیا، زده کړو، ورزش، یا د افغانستان اسلامي امارت د لاسته راوړنو/رسمي فعالیتونو په اړه وي او د وطن په ګټه وي، او تضاد یا جنجال پکې نه وي.
 - "review": وژنې، پېښې، طبیعي ناورینونه او مرګ‌ژوبله؛ سیاسي خبرونه د افغانستان، طالبانو/امارت، یا پاکستان په اړه؛ انتقادي، جنجالي، متضاد یا حساس خبرونه؛ جګړه، بشري حقونه، بندیزونه؛ او مهم نړیوال خبرونه.
 - "skip": هغه خبرونه چې د افغان لوستونکو لپاره ارزښت نه لري (عادي نړیوال، تفریحي، اعلانونه)، یا د امارت ضد پروپاګند او ناسم ادعاوې پرته له ثبوته.
2) د review لپاره reason په پښتو کې په یوه لنډه جمله.
3) خبر په روانه، معیاري پښتو بیا ولیکئ (کټ مټ ژباړه یا کاپي نه، خو حقایق، نومونه، شمېرې او نقل قولونه سم وساتئ؛ هېڅ شی مه زیاتوئ):
 - title: لنډ، روښانه سرلیک (تر ۱۲ کلمو).
 - headline: د پوسټر لپاره ډېر لنډ سرلیک (تر ۹ کلمو).
 - summary: یوه یا دوه جملې.
 - body: ۲ تر ۴ پاراګرافه (پاراګرافونه د \\n\\n په واسطه جلا).
 - location: ځای (ښار یا هېواد) په پښتو، که معلوم نه وي خالي.
 - category: یو له afghanistan, world, politics, economy, sports, health, tech
 - story: د همدې پېښې لپاره لنډ انګلیسي کلیدي (3-5 کلمې) چې د یوې پېښې ګڼ خبرونه سره وپېژندل شي."""

SCHEMA = {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "i": {"type": "INTEGER"}, "decision": {"type": "STRING", "enum": ["auto", "review", "skip"]},
    "reason": {"type": "STRING"}, "title": {"type": "STRING"}, "headline": {"type": "STRING"},
    "summary": {"type": "STRING"}, "body": {"type": "STRING"}, "location": {"type": "STRING"},
    "category": {"type": "STRING"}, "story": {"type": "STRING"}},
    "required": ["i", "decision", "title", "headline", "summary", "body", "location", "category", "story"]}}

def classify(items):
    lines = []
    for n, it in enumerate(items):
        lines.append(f"### {n}\nسرچینه: {it['sourceName']} ({it['lang']})\nسرلیک: {it['title']}\nمتن: {it.get('text','')[:1400]}")
    out = gen(RULES + "\n\nخبرونه:\n\n" + "\n\n".join(lines) + "\n\nد هر خبر لپاره یو JSON شی ورکړئ، i د خبر شمېره ده.", SCHEMA)
    return {o["i"]: o for o in out if isinstance(o, dict) and "i" in o}
