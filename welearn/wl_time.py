# -*- coding: utf-8 -*-
"""补「用时」：服务端只认真实会话秒数，且单会话超过约 175 秒会被丢弃（seconds=0）。
所以策略是「每轮只挂 120~160 秒，多轮累积到目标」。

流程（每轮）：startsco160928 → 边等边发 keepsco 心跳 → savescoinfo160928（endcaltime 必须是字符串 "false"）
→ 读返回的 seconds。并发 4~8 个安全，10 个必废。

用法：
  python wl_time.py --dry                      # 看每页还差多少
  python wl_time.py --workers 8 --each 150     # 真补
  python wl_time.py --unit 1                   # 只补第 1 单元
"""
import sys, re, json, time, random, argparse, pathlib, threading
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import wl_config as C

HERE = pathlib.Path(__file__).resolve().parent
LOCK = threading.Lock()
LOGF = open(HERE / "time.log", "a", encoding="utf-8")


def say(m):
    with LOCK:
        print(m, flush=True)
        LOGF.write(m + "\n")
        LOGF.flush()


def page_durs(s):
    """课程页 HTML 里每页的「用时」→ {sco: "mm:ss"}"""
    cfg = C.need("cid")
    h = s.get(f"{C.BASE}/student/course_info.aspx?cid={cfg['cid']}", timeout=60).text
    d = {}
    for blk in re.split(r"(?=onclick=\"javascript:StartSCO\('m-)", h)[1:]:
        m = re.search(r"StartSCO\('(m-[\dA-Za-z-]+)'", blk)
        if m:
            x = re.search(r"用时\s*([0-9]{1,3}:[0-9]{2}(?::[0-9]{2})?)", blk[:1100])
            d[m.group(1)] = x.group(1) if x else "00:00"
    return d


def target_for(title):
    t = (title or "").lower()
    if "intro" in t or "课程说明" in t:
        return 70
    if "viewing" in t:
        return 620
    if "text a study" in t or "text b study" in t:
        return 520
    if "words &" in t or "word power" in t:
        return 250
    if "translation" in t or "abstract" in t or "paraphrasing" in t:
        return 400
    if "self test" in t:
        return 720
    if "reading comprehension" in t or "understanding the text" in t:
        return 360
    if "china" in t or "creative" in t or "wisdom" in t:
        return 220
    if "vocabulary" in t:
        return 300
    return 300


def session_once(sco, wait):
    cfg = C.need("cid", "uid", "classid")
    s = C.session(sco)
    r = C.startsco(s, sco)
    if '"ret":0' not in r.text:
        return None
    t0 = time.time()
    while time.time() - t0 < wait:
        time.sleep(min(25, max(1, wait - (time.time() - t0))))
        el = int(time.time() - t0)
        s.post(C.ajax(), data={"action": "keepsco_with_getticket_with_updatecmitime",
                               "cid": cfg["cid"], "scoid": sco, "uid": cfg["uid"],
                               "session_time": el, "total_time": el, "timelimitsec": 0,
                               "endcaltime": int((time.time() + 900) * 1000),
                               "nocache": random.random()})
    d = C.get_sco(s, sco) or {}
    c = d.get("cmi", {})
    r = s.post(C.ajax(), data={"action": "savescoinfo160928", "cid": cfg["cid"],
                               "scoid": sco, "uid": cfg["uid"],
                               "progress": c.get("progress_measure") or "1",
                               "crate": (c.get("score") or {}).get("scaled") or "0",
                               "tid": "-1", "status": c.get("success_status") or "unknown",
                               "cstatus": c.get("completion_status") or "completed",
                               "trycount": "0",
                               "endcaltime": "false",          # 关键：只能传 "false"
                               "nocache": random.random()}, timeout=40)
    try:
        return r.json().get("seconds")
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8, help="并发数，4~8 安全，10 会全废")
    ap.add_argument("--each", type=int, default=150, help="每轮挂多少秒，>175 会被丢弃")
    ap.add_argument("--max-rounds", type=int, default=8)
    ap.add_argument("--unit", type=int, default=0)
    ap.add_argument("--factor", type=float, default=0.7, help="达到目标的比例就不再补")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    C.need("cid", "uid", "classid")
    if not C.has_state():
        raise SystemExit("[!] 没有登录态 —— 先跑 python wl_login.py")

    rows = C.sco_list()
    if a.unit:
        rows = [r for r in rows if int(re.match(r"m-\d+-(\d+)-", r["sco"]).group(1)) == a.unit]
    s0 = C.session(rows[0]["sco"])
    dur = page_durs(s0)
    todo = []
    for r in rows:
        sco = r["sco"]
        cur = C.secs(dur.get(sco, "0"))
        tgt = target_for(r.get("t") or "")
        if cur < tgt * a.factor:
            todo.append((sco, tgt, cur))
    say(f"=== {time.strftime('%H:%M:%S')} 需补 {len(todo)}/{len(rows)}，{a.workers} 并发，每轮 {a.each}s")
    if a.dry:
        for sco, tgt, cur in todo:
            print(f"  {sco} cur={cur}s target={tgt}s")
        return

    random.seed(time.time())
    q = list(todo)
    qlock = threading.Lock()

    def worker(n):
        while True:
            with qlock:
                if not q:
                    return
                sco, tgt, cur = q.pop(0)
            for rnd in range(a.max_rounds):
                w = int(a.each * random.uniform(0.78, 1.05))
                sec = session_once(sco, w)
                got = sec if isinstance(sec, int) else 0
                cur += got
                say(f"  {sco} r{rnd + 1} wait={w}s got={got} cur≈{cur}s/{tgt}s")
                if cur >= tgt * 0.8:
                    break
                time.sleep(random.uniform(2, 6))

    ths = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(a.workers)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    dur2 = page_durs(s0)
    nz = [k for k, v in dur2.items() if C.secs(v) > 0]
    tot = sum(C.secs(v) for v in dur2.values())
    say(f"=== 完成，非零用时 {len(nz)}/{len(dur2)}，合计 {tot // 3600}h{tot % 3600 // 60}m")
    (HERE / "durs.json").write_text(json.dumps(dur2, ensure_ascii=False, indent=1),
                                    encoding="utf-8")


if __name__ == "__main__":
    main()
