# -*- coding: utf-8 -*-
"""登录一次，把登录态存成 welearn_state.json（后续所有脚本靠它）。

不开无头——你手动把账号密码填进去，脚本只负责等、保存、抓课程列表。
登录态 30 天左右有效；过期了重跑一次就行。

用法：
  python wl_login.py
  python wl_login.py --profile D:\\wl_profile --timeout 600
"""
import sys, json, time, argparse, pathlib
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from playwright.sync_api import sync_playwright
import wl_config as C

HERE = pathlib.Path(__file__).resolve().parent
ENTRY = ("https://welearn.sflep.com/user/prelogin.aspx"
         "?loginret=http://welearn.sflep.com/user/loginredirect.aspx")


def logged_in(pg):
    u = pg.url
    if "student/index.aspx" in u:
        return True
    try:
        return bool(pg.query_selector("a[onclick*='logout']"))
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=str(pathlib.Path.home() / ".dsh" / "welearn-profile"))
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--show", action="store_true", help="（默认就是有头的，留着兼容）")
    a = ap.parse_args()
    prof = pathlib.Path(a.profile)
    prof.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(prof), channel="msedge", headless=False,
            viewport={"width": 1400, "height": 900}, locale="zh-CN",
            args=["--disable-blink-features=AutomationControlled", "--start-maximized"])
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        pg.goto(ENTRY, wait_until="domcontentloaded", timeout=90000)
        print(f"[+] 浏览器已打开，请在窗口里登录（{a.timeout}s 内完成）", flush=True)

        t0 = time.time()
        ok = False
        while time.time() - t0 < a.timeout:
            try:
                if logged_in(pg):
                    ok = True
                    break
            except Exception:
                pass
            pg.wait_for_timeout(2000)

        if not ok:
            print("[!] 超时没等到登录状态", flush=True)
            ctx.close()
            raise SystemExit(1)

        print("[+] 登录成功，正在保存登录态…", flush=True)
        pg.goto("https://welearn.sflep.com/student/index.aspx",
                wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(2500)
        ctx.storage_state(path=str(C.state_path()))
        try:
            data = pg.evaluate("""async () => {
              const r = await fetch('/ajax/authCourse.aspx?action=gmc', {credentials:'include'});
              return await r.text(); }""")
            (HERE / "courses.json").write_text(data, encoding="utf-8")
            print(f"[+] 课程列表已存 courses.json（{len(data)} 字节）", flush=True)
        except Exception as e:
            print("[!] 抓课程列表失败：", str(e)[:120], flush=True)
        try:
            pg.screenshot(path=str(HERE / "after_login.png"))
        except Exception:
            pass
        ctx.close()

    print(f"[=] 登录态 -> {C.state_path()}")
    print("[=] 下一步：python wl_courses.py --index   看有哪些课，再挑一门")


if __name__ == "__main__":
    main()
