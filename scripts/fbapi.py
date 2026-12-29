"""Small Facebook Graph helpers shared by the scripts (page token swap, photo/video upload)."""
import json, os, urllib.parse, urllib.request, uuid
G = "https://graph.facebook.com/v21.0/"
GV = "https://graph-video.facebook.com/v21.0/"
PAGE = os.environ.get("FB_PAGE_ID", "").strip()
_tok = None

def token():
    global _tok
    if _tok: return _tok
    t = os.environ.get("FB_PAGE_TOKEN", "").strip()
    if not t or not PAGE: return ""
    try:
        with urllib.request.urlopen(G + PAGE + "?fields=access_token&access_token=" + urllib.parse.quote(t), timeout=30) as r:
            t = json.load(r).get("access_token") or t
    except Exception as e:
        print("page token lookup skipped", str(e)[:150])
    _tok = t
    return t

def _multipart(url, fields, fname, path, ctype):
    bnd = uuid.uuid4().hex; body = []
    for k, v in fields.items():
        body.append(f"--{bnd}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    body.append(f"--{bnd}\r\nContent-Disposition: form-data; name=\"source\"; filename=\"{fname}\"\r\nContent-Type: {ctype}\r\n\r\n".encode())
    body.append(open(path, "rb").read()); body.append(f"\r\n--{bnd}--\r\n".encode())
    req = urllib.request.Request(url, data=b"".join(body), headers={"Content-Type": "multipart/form-data; boundary=" + bnd})
    try:
        with urllib.request.urlopen(req, timeout=600) as r: return json.load(r)
    except urllib.error.HTTPError as e: return {"error": e.read().decode("utf-8", "replace")}

def post_video(path, title, description):
    t = token()
    if not t: return {"error": "no FB secrets"}
    return _multipart(GV + PAGE + "/videos", {"title": title, "description": description, "access_token": t}, "reel.mp4", path, "video/mp4")

def post_photo(path, caption):
    t = token()
    if not t: return {"error": "no FB secrets"}
    return _multipart(G + PAGE + "/photos", {"caption": caption, "access_token": t}, "p.jpg", path, "image/jpeg")

# ---- duplicate guard (user 2026-12-29: never post the same thing twice) ----
import re as _re, datetime as _dt
_recent = None
def _norm(s): return _re.sub(r"\s+", " ", (s or "")).strip()
def recent_posts(tok=None):
    """Page's last ~150 posts and videos: [{message, created_time}] (cached per run)."""
    global _recent
    if _recent is not None: return _recent
    t = tok or token(); out = []
    for ep in ("/posts?fields=message,created_time&limit=100", "/videos?fields=description,created_time&limit=50"):
        try:
            with urllib.request.urlopen(G + PAGE + ep + "&access_token=" + urllib.parse.quote(t), timeout=40) as r:
                for p in json.load(r).get("data", []):
                    out.append({"message": p.get("message") or p.get("description") or "", "created_time": p.get("created_time", "")})
        except Exception as e:
            print("recent posts check skipped", str(e)[:150])
    _recent = out
    return out
def refresh_recent(): 
    global _recent; _recent = None
def already_on_page(*needles, since_hours=None, tok=None):
    """True when a recent page post contains every needle (title, link...)."""
    ns = [_norm(n) for n in needles if _norm(n)]
    if not ns: return False
    lim = None
    if since_hours: lim = _dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(hours=since_hours)
    for p in recent_posts(tok):
        if lim:
            try:
                if _dt.datetime.strptime(p["created_time"], "%Y-%m-%dT%H:%M:%S%z") < lim: continue
            except Exception: pass
        m = _norm(p["message"])
        if all(n in m for n in ns): return True
    return False
def remember(msg):
    if _recent is not None: _recent.append({"message": msg, "created_time": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")})
