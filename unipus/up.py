import json, io, sys, base64, urllib.request, urllib.error
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

CFG = json.load(io.open('config.json', encoding='utf-8'))['unipusai']
COOKIE = CFG['cookie'].strip()
AT = CFG['x_annotator_auth_token'].strip()
COURSE = CFG['course_id']
OPEN_ID = CFG['open_id']

H = {
    'Cookie': COOKIE,
    'x-annotator-auth-token': AT,
    'Content-Type': 'application/json',
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36',
    'Origin': 'https://ucontent.unipus.cn',
    'Referer': 'https://ucontent.unipus.cn/_explorationpc_default/pc.html',
}


def req(url, data=None, method=None):
    body = json.dumps(data, ensure_ascii=False).encode() if data is not None else None
    headers = dict(H)
    if body:
        headers['Content-Type'] = 'application/json'
    r = urllib.request.Request(url, data=body, headers=headers, method=method or ('POST' if body else 'GET'))
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            return resp.status, resp.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'replace')


def dec(s, k):
    s = s[len('unipus.'):] if s.startswith('unipus.') else s
    raw = bytes.fromhex(s)
    key = ('1a2b3c4d' + str(k))[:16].encode()
    c = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
    out = c.update(raw) + c.finalize()
    return out.rstrip(b'\x00').decode('utf-8', 'replace')


def fetch(gid):
    url = 'https://ucontent.unipus.cn/course/api/v3/content/%s/%s/default' % (COURSE, gid)
    st, body = req(url)
    j = json.loads(body)
    if j.get('code') != 0:
        raise SystemExit('code %s %s' % (j.get('code'), j.get('msg')))
    return json.loads(dec(j['content'], j['k'])), j


if __name__ == '__main__':
    gid = sys.argv[1] if len(sys.argv) > 1 else 'u1g128'
    data, meta = fetch(gid)
    print('version', meta['version'], 'publish', meta['publish_version'])
    io.open('_%s.json' % gid, 'w', encoding='utf-8').write(json.dumps(data, ensure_ascii=False, indent=1))
    print(json.dumps(data, ensure_ascii=False)[:1500])
