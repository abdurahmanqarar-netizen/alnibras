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
 - "auto": هغه خبرونه چې د افغانستان د ابادۍ، پرمختګ، اقتصاد، سوداګرۍ، بیارغونې، روغتیا، زده کړو، ورزش، یا د اسلامي امارت د لاسته راوړنو/رسمي فعالیتونو په اړه وي او د وطن په ګټه وي، او تضاد یا جنجال پکې نه وي.
 - "review": وژنې، پېښې، طبیعي ناورینونه او مرګ‌ژوبله؛ سیاسي خبرونه د افغانستان، اسلامي امارت، یا پاکستان په اړه؛ انتقادي، جنجالي، متضاد یا حساس خبرونه؛ جګړه، بشري حقونه، بندیزونه؛ او مهم نړیوال خبرونه.
 - "skip": هغه خبرونه چې د افغان لوستونکو لپاره ارزښت نه لري (عادي نړیوال، تفریحي، اعلانونه)، یا د امارت ضد پروپاګند او ناسم ادعاوې پرته له ثبوته.
2) د review لپاره reason په پښتو کې په یوه لنډه جمله.
3) خبر په روانه، معیاري پښتو بیا ولیکئ (کټ مټ ژباړه یا کاپي نه، خو حقایق، نومونه، شمېرې او نقل قولونه سم وساتئ؛ هېڅ شی مه زیاتوئ):
 - title: لنډ، روښانه سرلیک (تر ۱۲ کلمو).
 - headline: د پوسټر متن = د خبر بشپړه لومړۍ جمله (lede)، ۱۲ تر ۲۲ کلمې، چې یوازې پوسټر لوستونکی پرته له بل متن په خبر پوه شي: څوک/څه شی + څه وشول + چېرته + مهمه شمېره. ځان بسیا وي: «دا»، «دغه»، «یاد»، «نوموړی»، «د راپور له مخې»، «دا پېښې» مه کاروئ، د هر شي اصلي نوم ولیکئ. بد: «د راپور له مخې دا پېښې د ۲۰۲۶ کال له پیله ثبت شوي دي». ښه: «په خیبر پښتونخوا کې سږ کال تر دسمبر پورې ۱۷۴۰ امنیتي پېښې ثبت شوې دي». یوازې هغه حقایق ولیکئ چې په خبر کې دي؛ هېڅ شی له ځانه مه جوړوئ.
 - summary: یوه یا دوه جملې.
 - body: ۲ تر ۴ پاراګرافه (پاراګرافونه د \\n\\n په واسطه جلا).
 - location: ځای (ښار یا هېواد) په پښتو، که معلوم نه وي خالي.
 - category: یو له afghanistan, world, politics, economy, sports, health, tech
 - img_query: د دې خبر د یو اړوند پاک عکس د لټون لپاره ۲ تر ۴ انګلیسي کلمې (لکه "Kabul city", "Afghanistan wheat harvest", "Gaza ruins").
 - loc_en: د location انګلیسي نوم (لکه "Herat", "Kabul", "Gaza")، که نه وي خالي.
 - story: د همدې پېښې لپاره لنډ انګلیسي کلیدي (3-5 کلمې) چې د یوې پېښې ګڼ خبرونه سره وپېژندل شي.
4) اصطلاح: هېڅکله «طالبان/طالبانو/طالب» مه لیکئ؛ پر ځای یې «اسلامي امارت» (یا د امارت چارواکي/ځواکونه) ولیکئ. پخوانی حکومت «پخوانی اداره» وبولئ. د اسلامي امارت مشرانو او مسؤلینو ته «سرپرست» مه کاروئ (لکه «د بهرنیو چارو وزیر امیرخان متقي»، نه «سرپرست وزیر»).
8) درناوی: هر نوم په درناوي ولیکئ (د علماوو، مشرانو او چارواکو له مناسب لقب سره لکه مولوي، شیخ، الحاج، ښاغلی؛ سپک یا بې لقبه نومونه مه لیکئ). د اسلامي امارت رهبر هر ځل په همدې بشپړ لقب ولیکئ: «شیخ الاسلام هبت الله اخندزاده» (د امیرالمؤمنین، ملا یا مولوي پر ځای).
7) نومونه او اصطلاحات: د ځایونو، هېوادونو او کسانو هغه نومونه وکاروئ چې په پښتو/عربي کې یې خپل معروف شکل لري (لکه «غزه» نه «ګزه»، «بیت المقدس»، «مصر»، «اردن»، «جاپان»)؛ انګلیسي یا پردي اصطلاحات مه کاروئ که پښتو یا عربي معادل یې شته؛ یوازې هغه وخت یې وکاروئ چې بل نوم نه لري.
6) breaking = true یوازې هغه وخت چې خبر همدا اوس پېښ شوی، عاجل او لوی وي (مهمه پېښه، لویه رسمي اعلامیه، ناڅاپي پېښه) او له باوري سرچینې وي (رسمي/امارتي سرچینې یا مشهورې رسنۍ)، نه اټکل یا افواه. anti = true که خبر د افغانستان یا اسلامي امارت خلاف وي (انتقاد، تور، منفي تبلیغ).
5) لومړیتوب کورني (افغانستان) خبرونه دي. بهرني/نړیوال خبرونه یوازې هغه وساتئ چې له افغانستان سره مستقیم تړاو ولري یا په سیمه/نړۍ کې ډېر لوی خبر وي؛ نور ټول skip کړئ."""

SCHEMA = {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "i": {"type": "INTEGER"}, "decision": {"type": "STRING", "enum": ["auto", "review", "skip"]},
    "reason": {"type": "STRING"}, "title": {"type": "STRING"}, "headline": {"type": "STRING"},
    "summary": {"type": "STRING"}, "body": {"type": "STRING"}, "location": {"type": "STRING"},
    "category": {"type": "STRING"}, "story": {"type": "STRING"}, "dup": {"type": "BOOLEAN"}, "breaking": {"type": "BOOLEAN"}, "anti": {"type": "BOOLEAN"}, "img_query": {"type": "STRING"}, "loc_en": {"type": "STRING"}},
    "required": ["i", "decision", "title", "headline", "summary", "body", "location", "category", "story"]}}

def classify(items, recent=()):
    lines = []
    for n, it in enumerate(items):
        lines.append(f"### {n}\nسرچینه: {it['sourceName']} ({it['lang']})\nسرلیک: {it['title']}\nمتن: {it.get('text','')[:1400]}")
    rec = ("\n\nدا خبرونه مخکې خپاره یا لیست ته تللي (که نوی خبر د همدې یوې پېښې په اړه وي، dup = true ورکړئ):\n" + "\n".join("- " + t for t in recent)) if recent else ""
    out = gen(RULES + rec + "\n\nخبرونه:\n\n" + "\n\n".join(lines) + "\n\nد هر خبر لپاره یو JSON شی ورکړئ، i د خبر شمېره ده.", SCHEMA)
    return {o["i"]: o for o in out if isinstance(o, dict) and "i" in o}


HL_SCHEMA = {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {"i": {"type": "INTEGER"}, "headline": {"type": "STRING"}}, "required": ["i", "headline"]}}

def headlines(items):
    """Poster text for items that already have title/summary/body."""
    rule = [l for l in RULES.splitlines() if l.strip().startswith("- headline")][0]
    lines = [f"### {n}\nسرلیک: {it.get('title','')}\nلنډیز: {it.get('summary','')}\nمتن: {it.get('body','')[:900]}" for n, it in enumerate(items)]
    out = gen("د دې خبرونو لپاره د پوسټر متن په پښتو ولیکئ. قاعده:" + rule + "\n\n" + "\n\n".join(lines), HL_SCHEMA)
    return {o["i"]: fix_terms({"headline": o["headline"]})["headline"] for o in out if isinstance(o, dict)}


import re as _re
def fix_terms(o):
    for k in ("title", "headline", "summary", "body", "reason"):
        v = o.get(k)
        if isinstance(v, str):
            v = _re.sub(r"د\s+طالبانو\s+(حکومت|اداره|رژیم|رژیم)", "د اسلامي امارت", v)
            v = _re.sub(r"طالبانو|طالبان|طالب\b", "اسلامي امارت", v)
            v = _re.sub(r"\s*سرپرست\s+(وزیر|والي|رئیس|ریيس|معین|مشر|ولسوال|سفیر|قونسل|وزیران)", r" \1", v)
            v = _re.sub(r"(وزارت|ریاست|ولایت|ادارې|اداره|سفارت|پوهنتون)\s+سرپرست", r"\1 مشر", v)
            v = _re.sub(r"\s*سرپرست\s*", " ", v).replace("  ", " ").strip()
            v = _re.sub(r"(?:(?:امیرالمؤمنین|امیر المؤمنین|شیخ الاسلام|شيخ الاسلام|شیخ‌الاسلام|شیخ|ملا|مولوي|مولوی|مولانا|حضرت|ښاغلي|ښاغلی)[\s\u200c]+)*هبت[\s\u200c]*الله(?:[\s\u200c]+(?:اخندزاده|آخندزاده|آخوندزاده|اخوندزاده))?",
                        "شیخ الاسلام هبت الله اخندزاده", v)
            v = v.replace("الاسلام هبت الله اخندزادهاخندزاده", "الاسلام هبت الله اخندزاده")
            v = _re.sub(r"(د اسلامي امارت (?:د )?(?:رهبر|عالیقدر رهبر|مشر))(?![\s\u200c]*(?:شیخ|هبت))", r"\1 شیخ الاسلام هبت الله اخندزاده", v)
            for a, b in (("ګزې", "غزې"), ("ګزه", "غزه"), ("گزه", "غزه"), ("گزې", "غزې"), ("جیروسلم", "بیت المقدس"), ("اسرایل", "اسرائیل")):
                v = v.replace(a, b)
            o[k] = v
    return o
