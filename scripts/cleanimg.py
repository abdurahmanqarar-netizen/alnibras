"""Keep only clean photos: no other outlet's poster, logo, watermark or text (user rule 2026-12-27).
Gemini detects every overlaid mark (logo/text/icon/frame); we crop to the largest area free of them.
clean(path, out) -> out or None (None = no usable clean area)."""
import base64, io, json, time, urllib.request
from PIL import Image
from ai import KEY, MODELS, BASE

PROMPT = ("Detect every overlaid graphic element in this image: logos, watermarks, any text or letters, captions, banners, "
          "colored title panels, social-media handles, icons, map shapes, decorative rings or frames, borders. Return a JSON list "
          "where each entry is {\"label\": str, \"box_2d\": [ymin, xmin, ymax, xmax]} normalized to 0-1000. Include small ones. "
          "Return [] if the image is a clean photograph with nothing overlaid.")

def detect(jpeg_bytes):
    body = {"contents": [{"role": "user", "parts": [
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(jpeg_bytes).decode()}}, {"text": PROMPT}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
    for m in MODELS:
        for attempt in range(3):
            try:
                url = BASE + m + ":generateContent" + (("?key=" + KEY) if KEY else "")
                req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    d = json.load(r)
                out = json.loads("".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"]))
                if isinstance(out, dict): out = out.get("items") or out.get("boxes") or []
                return [o["box_2d"] for o in out if isinstance(o, dict) and isinstance(o.get("box_2d"), list) and len(o["box_2d"]) == 4]
            except Exception as e:
                print("vision", m, str(e)[:120]); time.sleep(4 + 4 * attempt)
    return None

def best_rect(marks, pad=12):
    """Largest rectangle in [0,1000]^2 that overlaps no (padded) mark. Returns (y0,x0,y1,x1)."""
    ms = []
    for b in marks:
        y0, x0, y1, x1 = [max(0, min(1000, int(v))) for v in b]
        if y1 > y0 and x1 > x0: ms.append((y0 - pad, x0 - pad, y1 + pad, x1 + pad))
    if not ms: return (0, 0, 1000, 1000)
    ys = sorted({0, 1000} | {max(0, min(1000, v)) for m in ms for v in (m[0], m[2])})
    xs = sorted({0, 1000} | {max(0, min(1000, v)) for m in ms for v in (m[1], m[3])})
    best, ba = None, 0
    for i, a in enumerate(ys):
        for b in ys[i + 1:]:
            if (b - a) < 220: continue
            # marks crossing this horizontal band block x ranges
            blk = sorted((m[1], m[3]) for m in ms if m[0] < b and m[2] > a)
            cur = 0
            for bx0, bx1 in blk + [(1000, 1000)]:
                w = bx0 - cur
                if w >= 300:
                    h = b - a
                    ar = w / h
                    area = w * h * (1.0 if 0.5 <= ar <= 2.4 else 0.7)
                    if area > ba: ba, best = area, (a, cur, b, bx0)
                cur = max(cur, bx1)
    return best

def clean(path, out):
    try:
        im = Image.open(path).convert("RGB")
    except Exception:
        return None
    small = im.copy(); small.thumbnail((768, 768))
    buf = io.BytesIO(); small.save(buf, "JPEG", quality=85)
    marks = detect(buf.getvalue())
    if marks is None:
        return None
    r = best_rect(marks)
    if not r:
        print("no clean area"); return None
    y0, x0, y1, x1 = r
    W, H = im.size
    if (y1 - y0) * (x1 - x0) < 0.25 * 1e6:
        print("clean area too small", r, len(marks), "marks"); return None
    if r != (0, 0, 1000, 1000):
        im = im.crop((int(x0 * W / 1000), int(y0 * H / 1000), int(x1 * W / 1000), int(y1 * H / 1000)))
        print("cropped", r, len(marks), "marks")
    if min(im.size) < 200: return None
    im.save(out, "JPEG", quality=90)
    return out
