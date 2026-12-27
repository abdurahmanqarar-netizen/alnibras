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
