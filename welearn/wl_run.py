# -*- coding: utf-8 -*-
"""刷题主程序：打开每个 SCO → 注入 welearn_fill.js 填空/选择/写作 → 可选提交。

坑点（实测，别改掉）：
  1) StudyCourse.aspx 会优先读 sessionStorage["lastscoid"]，同一个 tab 连续 goto 不同 sco
     会一直显示第一次那个课件 → 每个 SCO 必须开新 page + 清 lastscoid。
  2) 课件 iframe 要等 5~7 秒才注入完题目 DOM，固定 sleep 会误判「无题目」→ 轮询到 22s。
  3) 提交确认框是 layui，长在课件自己的 iframe 里，主页面查不到 → 两边都查。
  4) 提交后读 [data-controltype="submitinfo"]，里面有「首次答题正确率：100%（时间）」。

用法：
  python wl_run.py --dry --limit 3          # 只填不提交，看偏差
  python wl_run.py --submit --unit 1        # 第 1 单元真提交
  python wl_run.py --submit --gap 75        # 全部，页间隔随机 45~135s（像个活人）
  python wl_run.py --submit --skip-done     # 跳过 done.json 里已提交的
"""
import sys, re, json, time, random, argparse, pathlib, urllib.parse
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from playwright.sync_api import sync_playwright
import wl_config as C

HERE = pathlib.Path(__file__).resolve().parent
JS_FILL = (HERE / "welearn_fill.js").read_text(encoding="utf-8")
DONE = HERE / "done.json"
LOG = []

Q_SEL = '[data-solution],[data-itemtype="result"],[data-controltype="writing"] textarea'


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    LOG.append(s)


def unit_of(sco):
    return int(re.match(r"m-\d+-(\d+)-", sco).group(1))


def wait_question_frame(pg, timeout_ms=22000):
    t0 = time.time()
    while (time.time() - t0) * 1000 < timeout_ms:
        for fr in pg.frames:
            if fr == pg.main_frame:
                continue
            try:
                if fr.evaluate("s => document.querySelectorAll(s).length", Q_SEL):
                    return fr
            except Exception:
                pass
        pg.wait_for_timeout(600)
    return None


CHECK_JS = """() => {
  let bad=[];
  document.querySelectorAll('input[data-solution],textarea[data-solution]').forEach(el=>{
    const want=(el.getAttribute('data-solution')||'').trim();
    if(!want) return;
    if((el.value||'').trim()!==want) bad.push('fill:'+(el.value||'')+'!='+want);
  });
  document.querySelectorAll('[data-itemtype="options"]').forEach(ul=>{
    const lis=[...ul.querySelectorAll('li')];
    const si=lis.findIndex(li=>li.hasAttribute('data-solution'));
    const ci=lis.findIndex(li=>li.hasAttribute('data-choiced'));
    if(si>=0 && si!==ci) bad.push('opt:'+si+'!='+ci);
  });
  return bad.slice(0,5);
}"""

SUBMITINFO_JS = """() => {
  const e=document.querySelector('[data-controltype="submitinfo"]');
  return e? e.textContent.trim():null;}"""


def solve_frame(fr, submit):
    n = fr.evaluate("s => document.querySelectorAll(s).length", Q_SEL)
    if not n:
        return None
    r = json.loads(fr.evaluate(JS_FILL))
    r["q"] = n
    fr.page.wait_for_timeout(800)
    r["bad"] = fr.evaluate(CHECK_JS)

    if submit:
        sub = fr.query_selector('[data-controltype="submit"]')
        if sub and sub.is_visible():
            try:
                sub.click()
                fr.page.wait_for_timeout(1200)
                hit = False
                for host in (fr, fr.page):
                    for sel in ("a.layui-layer-btn0", ".layui-layer-btn0"):
                        try:
                            b = host.query_selector(sel)
                        except Exception:
                            b = None
                        if b and b.is_visible():
                            b.click()
                            hit = True
                            break
                    if hit:
                        break
                fr.page.wait_for_timeout(2600)
                r["confirm"] = hit
                r["info"] = fr.evaluate(SUBMITINFO_JS)
            except Exception as e:
                r["err"] = str(e)[:120]
        else:
            r["info"] = "no-submit-btn" if not sub else "not-visible"
    return r


def run_one(ctx, sco, submit):
    pg = ctx.new_page()
    try:
        cfg = C.load()
        url = (f"{C.BASE}/Student/StudyCourse.aspx?cid={cfg['cid']}"
               f"&classid={cfg['classid']}&sco={sco}")
        pg.goto(url, wait_until="domcontentloaded", timeout=60000)
        fr = wait_question_frame(pg)
        if not fr:
            return []
        r = solve_frame(fr, submit)
        if r:
            r["cfile"] = urllib.parse.unquote(fr.url.split("?")[0]).split("/")[-1]
            return [r]
        return []
    finally:
        try:
            pg.close()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--submit", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--unit", type=int, default=0)
    ap.add_argument("--units", default="")
    ap.add_argument("--sco", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--show", action="store_true", help="开有头浏览器")
    ap.add_argument("--wait", type=float, default=1.4)
    ap.add_argument("--gap", type=float, default=0.0)
    ap.add_argument("--skip-done", action="store_true")
    a = ap.parse_args()
    if not C.has_state():
        raise SystemExit("[!] 没有登录态 —— 先跑 python wl_login.py")

    submit = a.submit and not a.dry
    done = set(json.loads(DONE.read_text(encoding="utf-8"))) if DONE.exists() else set()
    rows = [r for r in C.sco_list()]
    if a.sco:
        rows = [r for r in rows if r["sco"] == a.sco]
    elif a.unit:
        rows = [r for r in rows if unit_of(r["sco"]) == a.unit]
    elif a.units:
        p = [int(x) for x in a.units.split("-")]
        rows = [r for r in rows if p[0] <= unit_of(r["sco"]) <= p[-1]]
    if a.skip_done and done:
        before = len(rows)
        rows = [r for r in rows if r["sco"] not in done]
        log(f"[+] 跳过已提交 {before - len(rows)} 个")
    log(f"[+] SCO {len(rows)} 个  submit={submit}")

    ok = fills = choices = 0
    results = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel="msedge", headless=not a.show,
                                args=["--disable-blink-features=AutomationControlled"])
        ctx = br.new_context(storage_state=str(C.state_path()), locale="zh-CN",
                             user_agent=C.UA, viewport={"width": 1440, "height": 1000})
        ctx.add_init_script("try{sessionStorage.removeItem('lastscoid');}catch(e){}")
        for i, s in enumerate(rows, 1):
            if a.limit and i > a.limit:
                break
            sco = s["sco"]
            tag = f"[{i}/{len(rows)}] {sco:14s}"
            try:
                rs = run_one(ctx, sco, submit)
            except Exception as e:
                log(tag, "!!", str(e)[:110])
                continue
            if not rs:
                log(tag, "-- 无题目")
                continue
            for r in rs:
                fills += r.get("fill", 0)
                choices += r.get("choice", 0)
                bad = r.get("bad") or []
                info = r.get("info") or ""
                log(tag, f"{r['cfile'][:12]:12s} 题{r.get('q',0):3d} 填{r.get('fill',0):2d} "
                         f"选{r.get('choice',0):2d} 偏差{len(bad)}"
                         f"{(' ' + str(bad[:2])) if bad else ''} {info[:42]}")
                m = re.search(r"(\d+)%", info)
                if info and "正确率" in info:
                    ok += 1
                results.append({"sco": sco, "file": r["cfile"], "q": r.get("q"),
                                "fill": r.get("fill"), "choice": r.get("choice"),
                                "bad": bad, "info": info,
                                "acc": int(m.group(1)) if m else None})
                if submit and info and "正确率" in info:
                    done.add(sco)
                    DONE.write_text(json.dumps(sorted(done), ensure_ascii=False, indent=1),
                                    encoding="utf-8")
            if a.gap and rs:
                g = a.gap * random.uniform(0.6, 1.8)
                log(f"      … 等 {g:.0f}s")
                time.sleep(g)
            else:
                time.sleep(a.wait + random.uniform(0, 0.7))
        br.close()

    log(f"\n[=] 完成 {len(results)} 页，拿到正确率 {ok} 页，累计填 {fills} 空 / 选 {choices} 项")
    (HERE / "run_result.json").write_text(json.dumps(results, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    (HERE / "run.log").write_text("\n".join(LOG), encoding="utf-8")


if __name__ == "__main__":
    main()
