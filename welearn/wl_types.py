# -*- coding: utf-8 -*-
"""扫一遍课件页（匿名可读，不用登录），统计每页有哪些题型。

产出 sco_types.json：{sco: {"page": "main9.html", "types": {"filling":10,"choice":5}, "has_q": true}}
有题才需要跑 wl_run.py；record/writing 页分别交给 wl_speak.py / wl_run.py 的写作分支。

用法：
  python wl_types.py              # 全扫
  python wl_types.py --unit 1     # 只扫第 1 单元
"""
import sys, re, json, time, argparse, pathlib, random
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import requests
import wl_config as C

HERE = pathlib.Path(__file__).resolve().parent
Q_TYPES = ("filling", "fillinglong", "choice", "judge", "writing", "correction",
           "response", "radiobox", "multi", "record", "myaudio")


def unit_seq(sco):
    m = re.match(r"m-\d+-(\d+)-(\d+)", sco)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def probe(sco, courseware):
    u, k = unit_seq(sco)
    if not u:
        return None
    url = C.cdn_url(courseware, u, k)
    try:
        r = requests.get(url, headers={"User-Agent": C.UA}, timeout=25)
    except Exception as e:
        return {"page": f"main{k}.html", "err": str(e)[:60], "types": {}, "has_q": False}
    if r.status_code != 200:
        return {"page": f"main{k}.html", "err": f"HTTP {r.status_code}", "types": {}, "has_q": False}
    t = r.text
    types, scored = {}, 0
    for ty in Q_TYPES:
        n = len(re.findall(r'data-controltype="%s"' % re.escape(ty), t))
        if n:
            types[ty] = n
    # 只有带 data-score 的才是真题目；radiobox 还兼做生词本开关（data-id="___newwordsshowradio"）
    for m in re.finditer(r'<[a-zA-Z][^>]*data-controltype="([a-z]+)"[^>]*>', t):
        if "data-score" in m.group(0):
            scored += 1
    has_q = scored > 0 and any(types.get(x) for x in
                               ("filling", "fillinglong", "choice", "judge",
                                "correction", "response", "radiobox", "multi"))
    return {"page": f"main{k}.html", "url": url, "types": types,
            "scored": scored, "has_q": has_q}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", type=int, default=0)
    ap.add_argument("--units", default="")
    a = ap.parse_args()
    cfg = C.need("courseware")
    rows = C.sco_list()
    if a.unit:
        rows = [r for r in rows if unit_seq(r["sco"])[0] == a.unit]
    elif a.units:
        p = [int(x) for x in a.units.split("-")]
        lo, hi = p[0], p[-1]
        rows = [r for r in rows if lo <= unit_seq(r["sco"])[0] <= hi]

    out = {}
    for i, r in enumerate(rows, 1):
        sco = r["sco"]
        info = probe(sco, cfg["courseware"])
        if info is None:
            continue
        out[sco] = info
        mark = "题" if info.get("has_q") else ("录" if info["types"].get("record") else
                                              ("写" if info["types"].get("writing") else "--"))
        print(f"[{i}/{len(rows)}] {sco:14s} {info['page']:12s} {mark:2s} "
              f"{json.dumps(info['types'], ensure_ascii=False)[:70]}", flush=True)
        time.sleep(random.uniform(0.15, 0.4))
    p = HERE / "sco_types.json"
    old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    old.update(out)
    p.write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding="utf-8")

    q = [k for k, v in out.items() if v.get("has_q")]
    rec = [k for k, v in out.items() if v["types"].get("record")]
    wr = [k for k, v in out.items() if v["types"].get("writing")]
    print(f"\n[=] 扫了 {len(out)} 页：有题 {len(q)} / 口语 {len(rec)} / 写作 {len(wr)}")
    print(f"[=] 已写 {p.name}")


if __name__ == "__main__":
    main()
