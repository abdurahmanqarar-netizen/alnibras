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
        print("no clean area -> inpaint"); return inpaint(im, marks, out)
    y0, x0, y1, x1 = r
    W, H = im.size
    if (y1 - y0) * (x1 - x0) < 0.55 * 1e6:
        # user 2026-12-30: keep the same photo and the same faces -> erase only the marks (inpaint), never redraw people
        print("crop would lose too much", r, len(marks), "marks -> inpaint")
        return inpaint(im, marks, out)
    if r != (0, 0, 1000, 1000):
        im = im.crop((int(x0 * W / 1000), int(y0 * H / 1000), int(x1 * W / 1000), int(y1 * H / 1000)))
        print("cropped", r, len(marks), "marks")
    if min(im.size) < 200: return None
    im.save(out, "JPEG", quality=90)
    return out


DESC = ("Describe this news photo as a prompt for an image generator, in English, 40-70 words: the scene, people (clothing, "
        "pose, number), objects, setting, light, camera angle and colors. Describe ONLY the real photographed scene; ignore and do not "
        "mention any logos, watermarks, text, captions, banners or graphic overlays. Return JSON {\"prompt\": str}.")

def describe(jpeg_bytes):
    small = Image.open(io.BytesIO(jpeg_bytes)).convert("RGB"); small.thumbnail((768, 768))
    buf = io.BytesIO(); small.save(buf, "JPEG", quality=85)
    body = {"contents": [{"role": "user", "parts": [
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}, {"text": DESC}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
    for m in MODELS:
        for attempt in range(3):
            try:
                url = BASE + m + ":generateContent" + (("?key=" + KEY) if KEY else "")
                req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    d = json.load(r)
                o = json.loads("".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"]))
                if isinstance(o, dict) and o.get("prompt"): return o["prompt"]
            except Exception as e:
                print("describe", m, str(e)[:100]); time.sleep(4 + 4 * attempt)
    return None

def generate_similar(src_bytes, hint, out):
    """User rule 2026-12-30: when the story's photo carries another outlet's marks, make a new picture that looks like it
    (Gemini describes the real scene, a free image model draws it). Returns out or None."""
    import urllib.parse
    prompt = describe(src_bytes) if src_bytes else None
    if not prompt:
        if not hint: return None
        prompt = "news photograph of: " + hint[:200]
    prompt = ("realistic documentary news photograph, natural light, " + prompt +
              ", no text, no letters, no logo, no watermark")[:900]
    for seed in (11, 23, 37):
        u = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt) +
             f"?width=1280&height=800&nologo=true&seed={seed}")
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "AlNibrasBot/1.0"}), timeout=120) as r:
                b = r.read()
            im = Image.open(io.BytesIO(b)).convert("RGB")
            W, H = im.size
            if W < 600: continue
            im = im.crop((0, 0, W, int(H * 0.92)))  # drop the generator's corner mark
            im.save(out, "JPEG", quality=90); return out
        except Exception as e:
            print("gen fail", seed, str(e)[:100]); time.sleep(5)
    return None


def inpaint(im, marks, out):
    """Erase the detected logos/text/banners from the photo itself; everything else (faces, people) stays untouched."""
    import numpy as np, cv2
    W, H = im.size
    a = np.array(im)[:, :, ::-1].copy()
    mask = np.zeros((H, W), np.uint8)
    for b in marks:
        y0, x0, y1, x1 = [max(0, min(1000, int(v))) for v in b]
        if y1 <= y0 or x1 <= x0: continue
        py, px = int(H * 0.012) + 2, int(W * 0.012) + 2
        cv2.rectangle(mask, (max(0, int(x0 * W / 1000) - px), max(0, int(y0 * H / 1000) - py)),
                      (min(W - 1, int(x1 * W / 1000) + px), min(H - 1, int(y1 * H / 1000) + py)), 255, -1)
    cover = mask.mean() / 255
    if cover > 0.45:
        print("marks cover", round(cover, 2), "of the photo; not usable"); return None
    # full-width bars at the very top/bottom (tickers, title panels) are cut off instead of painted over
    rows = mask.mean(axis=1) / 255
    top = 0
    while top < H * 0.3 and rows[top] > 0.8: top += 1
    bot = H
    while bot > H * 0.7 and rows[bot - 1] > 0.8: bot -= 1
    a, mask = a[top:bot], mask[top:bot]
    r = max(3, int(min(a.shape[:2]) * 0.01))
    res = cv2.inpaint(a, mask, r, cv2.INPAINT_TELEA)
    Image.fromarray(res[:, :, ::-1]).save(out, "JPEG", quality=90)
    print("inpainted", round(cover, 2), "of the photo")
    return out
