"""Upload a local audio file to Unipus qiniu storage and return its public URL.

Usage:  python upload.py <file.wav> [--name oldname.wav]
Prints JSON: {"ok":true,"key":..., "url":...}
"""
import base64
import json
import os
import sys
import urllib.parse
import urllib.request

BASE = "https://ucontent.unipus.cn"
CFG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def cfg():
    with open(CFG, encoding="utf-8") as f:
        return json.load(f)["unipusai"]


def headers(d):
    tok = d["cookie"].split("=", 1)[1]
    return {
        "Authorization": tok,
        "x-annotator-auth-token": d["x_annotator_auth_token"],
        "u-app-id": "1501",
        "u-platform": "2",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Edg/158.0.0.0",
        "Origin": BASE,
        "Referer": BASE + "/",
        "Accept": "application/json, text/plain, */*",
    }


def get_token(d, filename, filetype="audio"):
    q = urllib.parse.urlencode(
        {
            "name": filename,
            "filetype": filetype,
            "isconvert": "0",
            "courseid": d["course_id"],
            "userid": d["open_id"],
        }
    )
    req = urllib.request.Request(BASE + "/media/user_resource/cms/token?" + q, headers=headers(d))
    with urllib.request.urlopen(req, timeout=20) as r:
        j = json.loads(r.read())
    if j.get("code") != 200:
        raise RuntimeError("token failed: %r" % j)
    return j


def policy(upToken):
    p = upToken.split(":")[2]
    p += "=" * (-len(p) % 4)
    return json.loads(base64.urlsafe_b64decode(p))


def upload(path, oldname=None, zone="zone0"):
    d = cfg()
    fn = oldname or os.path.basename(path)
    info = get_token(d, fn)
    pol = policy(info["upToken"])
    key = pol.get("saveKey") or info["fileKey"]

    boundary = "----WebKitFormBoundary" + os.urandom(8).hex()
    body = bytearray()

    def field(k, v):
        body.extend(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, k, v)).encode())

    field("token", info["upToken"])
    field("key", key)
    field("fname", fn)
    with open(path, "rb") as f:
        data = f.read()
    body.extend(("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"%s\"\r\nContent-Type: audio/wav\r\n\r\n" % (boundary, fn)).encode())
    body.extend(data)
    body.extend(("\r\n--%s--\r\n" % boundary).encode())

    zone = (info.get("zone") or "zone0")
    url = "https://up-z1.qiniup.com/" if zone == "zone1" else "https://upload.qiniup.com/"
    req = urllib.request.Request(
        url,
        data=bytes(body),
        headers={
            "Content-Type": "multipart/form-data; boundary=" + boundary,
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Edg/158.0.0.0",
            "Origin": BASE,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            txt = r.read().decode("utf-8", "replace")
            status = r.status
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code, "body": e.read().decode("utf-8", "replace")[:800], "key": key}
    try:
        j = json.loads(txt)
    except Exception:
        return {"ok": False, "raw": txt[:800], "key": key}
    domain = info.get("domain", "").rstrip("/")
    return {"ok": True, "status": status, "key": key, "domain": domain, "url": domain + "/" + key, "resp": j}


if __name__ == "__main__":
    p = sys.argv[1]
    out = upload(p)
    print(json.dumps(out, ensure_ascii=False)[:1500])
