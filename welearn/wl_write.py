# -*- coding: utf-8 -*-
"""写作题：把作文页强制显示出来 → 填课件自带范文 → 提交。

为什么单独一个脚本：写作页的 Submit 按钮默认藏在没显示的分页里，直接点会点空。
这里先把 data-id 对应的 page 强制 display:block、把别的 page 藏掉，再点。
范文取自课件自己的 `.samplePageBox .samplecon`（不是编的，是课件给的参考答案）。

用法：
  python wl_write.py                      # 自动找 sco_types.json 里的 writing 页
  python wl_write.py --sco m-1-3-22
  python wl_write.py --dry                # 只填不提交
"""
import sys, re, json, time, random, argparse, pathlib, urllib.parse
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from playwright.sync_api import sync_playwright
import wl_config as C

HERE = pathlib.Path(__file__).resolve().parent
JS_FILL = (HERE / "welearn_fill.js").read_text(encoding="utf-8")


def show_page_js(sco):
    return """(sco) => {
      const p = document.querySelector('[data-controltype="page"][data-id="' + sco + '"]');
      if (p) { p.removeAttribute('style'); p.style.display = 'block'; }
      document.querySelectorAll('[data-controltype="page"]').forEach(e => {
        if (e !== p && e.getAttribute('data-id') !== 'exercisepage') e.style.display = 'none';
      });
      const ex = document.querySelector('[data-id="exercisepage"]');
      if (ex) ex.style.display = 'none';
      const w = document.querySelector('[data-controltype="writing"]');
      return { page: !!p, writing: !!w,
               wvis: w ? !!(w.offsetWidth || w.offsetHeight) : null };
    }"""


def find_frame(pg, timeout_ms=25000):
    t0 = time.time()
    while (time.time() - t0) * 1000 < timeout_ms:
        for fr in pg.frames:
            if fr == pg.main_frame:
                continue
            try:
                if fr.evaluate('() => document.querySelectorAll(\'[data-controltype="writing"]\').length'):
                    return fr
            except Exception:
                pass
        pg.wait_for_timeout(700)
    return None


def do_one(ctx, sco, dry=False):
    cfg = C.need("cid", "classid")
    pg = ctx.new_page()
    try:
        pg.goto(f"{C.BASE}/Student/StudyCourse.aspx?cid={cfg['cid']}"
                f"&classid={cfg['classid']}&sco={sco}",
                wait_until="domcontentloaded", timeout=60000)
        fr = find_frame(pg)
        if not fr:
            return "no-writing-frame"
        st = fr.evaluate(show_page_js(sco), sco)
        pg.wait_for_timeout(800)
        fill = json.loads(fr.evaluate(JS_FILL))
        pg.wait_for_timeout(1200)
        n = fr.evaluate("""() => {const t=document.querySelector('[data-controltype="writing"] textarea');
                                   return t? t.value.length : -1;}""")
        if dry:
            return f"dry fill={json.dumps(fill, ensure_ascii=False)} textarea={n}字 page={st}"
        r = fr.evaluate("""() => {const s=document.querySelector('[data-controltype="submit"]');
                                  if(!s) return 'no-submit'; s.click(); return 'clicked';}""")
        pg.wait_for_timeout(1500)
        hit = False
        for host in (fr, pg):
            for sel in ("a.layui-layer-btn0", ".layui-layer-btn0"):
                try:
                    b = host.query_selector(sel)
                except Exception:
                    b = None
                if b:
                    try:
                        b.click(force=True)
                    except Exception:
                        b.evaluate("e=>e.click()")
                    hit = True
                    break
            if hit:
                break
        pg.wait_for_timeout(7000)
        info = fr.evaluate("""() => {const e=document.querySelector('[data-controltype="submitinfo"]');
                                     return e? e.textContent.trim() : null;}""")
        return f"fill={json.dumps(fill, ensure_ascii=False)} textarea={n}字 submit={r} confirm={hit} info={info}"
    finally:
        try:
            pg.close()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sco", nargs="*", default=[])
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    if not C.has_state():
        raise SystemExit("[!] 没有登录态 —— 先跑 python wl_login.py")
    scos = list(a.sco)
    if not scos:
        types = C.sco_types()
        scos = [k for k, v in types.items() if (v.get("types") or {}).get("writing")]
        if not scos:
            raise SystemExit("[!] sco_types.json 里没有 writing 页 —— 先跑 python wl_types.py")

    with sync_playwright() as pw:
        br = pw.chromium.launch(channel="msedge", headless=not a.show,
                                args=["--disable-blink-features=AutomationControlled"])
        ctx = br.new_context(storage_state=str(C.state_path()), locale="zh-CN",
                             user_agent=C.UA, viewport={"width": 1440, "height": 1400})
        ctx.add_init_script("try{sessionStorage.removeItem('lastscoid');}catch(e){}")
        for i, sco in enumerate(scos, 1):
            try:
                print(f"[{i}/{len(scos)}] {sco} {do_one(ctx, sco, a.dry)}", flush=True)
            except Exception as e:
                print(f"[{i}/{len(scos)}] {sco} ERROR {e}", flush=True)
            time.sleep(random.uniform(2, 4))
        br.close()


if __name__ == "__main__":
    main()
