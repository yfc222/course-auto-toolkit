# -*- coding: utf-8 -*-
"""核对：抓课程页，逐页统计「用时」和「分数」，给出总览。

用法：
  python wl_progress.py
  python wl_progress.py --json           # 顺手写 progress.json
"""
import sys, re, json, argparse, pathlib
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import wl_config as C

HERE = pathlib.Path(__file__).resolve().parent


def fetch_html():
    from playwright.sync_api import sync_playwright
    cfg = C.need("cid")
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel="msedge", headless=True,
                                args=["--disable-blink-features=AutomationControlled"])
        ctx = br.new_context(storage_state=str(C.state_path()), locale="zh-CN",
                             user_agent=C.UA, viewport={"width": 1440, "height": 1000})
        pg = ctx.new_page()
        pg.goto(f"{C.BASE}/student/course_info.aspx?cid={cfg['cid']}",
                wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(4500)
        h = pg.content()
        br.close()
    return h


def parse(h):
    out = []
    for blk in re.split(r"(?=StartSCO\('m-)", h)[1:]:
        m = re.search(r"StartSCO\('(m-[\dA-Za-z-]+)'", blk)
        if not m:
            continue
        sco = m.group(1)
        head = re.sub(r"<[^>]+>", " ", blk[:1100])
        d = re.search(r"用时\s*([0-9]{1,3}:[0-9]{2}(?::[0-9]{2})?)", head)
        sc = re.search(r"([0-9]{1,3})\s*分", head)
        out.append({"sco": sco,
                    "unit": int(re.match(r"m-\d+-(\d+)-", sco).group(1)),
                    "dur": d.group(1) if d else "00:00",
                    "score": int(sc.group(1)) if sc else None})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--html", default="")
    a = ap.parse_args()
    if not a.html and not C.has_state():
        raise SystemExit("[!] 没有登录态 —— 先跑 python wl_login.py")
    h = pathlib.Path(a.html).read_text(encoding="utf-8") if a.html else fetch_html()
    rows = parse(h)
    tot = sum(C.secs(r["dur"]) for r in rows)
    nz = sum(1 for r in rows if C.secs(r["dur"]) > 0)
    scored = [r for r in rows if r["score"] is not None]
    print(f"SCO {len(rows)}  有计时 {nz}  总时长 {tot // 3600}h{tot % 3600 // 60}m{tot % 60}s  "
          f"平均 {tot // max(1, len(rows)) // 60}min")
    from collections import Counter
    print("分数分布", Counter(str(r["score"]) for r in scored))
    for u in sorted({r["unit"] for r in rows}):
        g = [r for r in rows if r["unit"] == u]
        sec = sum(C.secs(r["dur"]) for r in g)
        print(f"  U{u}: {len(g)}页 {sec // 60}min 有分{sum(1 for r in g if r['score'] is not None)}页")
    if a.json:
        (HERE / "progress.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
        print("[=] 已写 progress.json")


if __name__ == "__main__":
    main()
