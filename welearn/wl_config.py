# -*- coding: utf-8 -*-
"""WE Learn 工具箱公共层：配置、登录态会话、SCO 读写。

所有账号相关的东西（cid / uid / classid / 课件目录）都从 config.json 读，
代码里不再写死任何一个账号。换人只要重跑 wl_login.py + wl_courses.py。
"""
import sys, json, random, pathlib
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass
import requests

HERE = pathlib.Path(__file__).resolve().parent
CFG = HERE / "config.json"
BASE = "https://welearn.sflep.com"
CDN = "https://centercourseware.sflep.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0")

DEFAULT = {
    "cid": "",            # 课程 id
    "uid": "",            # 学生 id
    "classid": "",        # 班级 id
    "courseware": "",     # 课件目录名，例如 English for New Agricultural Sciences 1
    "course_name": "",
    "state": "welearn_state.json",
}


def load():
    d = dict(DEFAULT)
    if CFG.exists():
        d.update(json.loads(CFG.read_text(encoding="utf-8")))
    return d


def save(**kw):
    d = load()
    d.update({k: v for k, v in kw.items() if v is not None})
    CFG.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def need(*keys):
    d = load()
    miss = [k for k in keys if not d.get(k)]
    if miss:
        print(f"[!] config.json 缺 {miss} —— 先跑 wl_courses.py 自动填，或手工改 config.json",
              file=sys.stderr)
        raise SystemExit(2)
    return d


def state_path():
    return HERE / load()["state"]


def has_state():
    p = state_path()
    if not p.exists():
        return False
    try:
        return bool(json.loads(p.read_text(encoding="utf-8")).get("cookies"))
    except Exception:
        return False


def session(sco=""):
    """每调一次拿一个独立的 requests.Session，cookie 来自 welearn_state.json。"""
    c = load()
    st = json.loads(state_path().read_text(encoding="utf-8"))
    s = requests.Session()
    ref = f"{BASE}/Student/StudyCourse.aspx?cid={c['cid']}&classid={c['classid']}"
    if sco:
        ref += f"&sco={sco}"
    s.headers.update({"User-Agent": UA, "Referer": ref,
                      "X-Requested-With": "XMLHttpRequest"})
    for k in st.get("cookies", []):
        s.cookies.set(k["name"], k["value"], domain=k["domain"], path=k.get("path", "/"))
    return s


def ajax():
    return f"{BASE}/Ajax/SCO.aspx?uid={load()['uid']}"


def startsco(s, sco, cls=None):
    c = load()
    return s.post(ajax(), data={"action": "startsco160928", "cid": c["cid"], "scoid": sco,
                                "uid": c["uid"], "classid": cls or c["classid"],
                                "tid": "-1", "nocache": random.random()}, timeout=30)


def get_sco(s, sco):
    c = load()
    r = s.post(ajax(), data={"action": "getscoinfo_v7", "cid": c["cid"], "scoid": sco,
                             "uid": c["uid"], "nocache": random.random()}, timeout=30)
    try:
        return json.loads(r.json().get("comment") or "")
    except Exception:
        return None


def put_sco(s, sco, d):
    c = load()
    return s.post(ajax(), data={"action": "setscoinfo", "cid": c["cid"], "scoid": sco,
                                "uid": c["uid"], "tid": "-1", "isend": "False",
                                "data": json.dumps(d, ensure_ascii=False) + "[INTERACTIONINFO]",
                                "nocache": random.random()}, timeout=40)


def hhmmss(sec):
    sec = int(sec)
    return f"{sec // 3600:04d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def secs(hms):
    """SCORM 的 hh:mm:ss 或纯数字秒 -> int"""
    s = str(hms or "0")
    if s.isdigit():
        return int(s)
    try:
        p = [int(x) for x in s.split(":")]
    except Exception:
        return 0
    while len(p) < 3:
        p.insert(0, 0)
    return p[0] * 3600 + p[1] * 60 + p[2]


def sco_list():
    p = HERE / "sco_list.json"
    if not p.exists():
        raise SystemExit("[!] 没有 sco_list.json —— 先跑 python wl_courses.py")
    return json.loads(p.read_text(encoding="utf-8"))


def sco_types():
    p = HERE / "sco_types.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def cdn_url(courseware, unit, k):
    """课件 html 的地址（%20 编码的目录名）"""
    import urllib.parse
    return f"{CDN}/{urllib.parse.quote(courseware)}/unit_{int(unit):02d}/main{k}.html"
