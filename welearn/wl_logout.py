# -*- coding: utf-8 -*-
"""退出登录 + 抹掉本地凭据。

做三件事：
  1) 打 /User/logoutconfirm.aspx（清 WE Learn 会话）
  2) 打 SSO 的 connect/endsession（清统一认证会话）
  3) 删本地登录态文件（welearn_state.json / courses.json）和浏览器 profile

用法：
  python wl_logout.py
  python wl_logout.py --keep-profile     # 只退登录态，不删浏览器 profile
"""
import sys, re, shutil, argparse, pathlib
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import wl_config as C

HERE = pathlib.Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=str(pathlib.Path.home() / ".dsh" / "welearn-profile"))
    ap.add_argument("--keep-profile", action="store_true")
    ap.add_argument("--keep-files", action="store_true")
    a = ap.parse_args()

    if C.has_state():
        s = C.session()
        r = s.get(f"{C.BASE}/User/logoutconfirm.aspx", timeout=40)
        print(f"[+] WE Learn 登出 {r.status_code} ({len(r.content)}B)")
        r2 = s.get("https://sso.sflep.com/idsvr/connect/endsession", timeout=40)
        print(f"[+] SSO 登出 {r2.status_code}")

        # 验证：课程接口应该跳回登录页
        try:
            chk = s.get(f"{C.BASE}/ajax/authCourse.aspx?action=gmc", timeout=40).text
            if "prelogin" in chk or "loginSSO" in chk:
                print("[=] 已掉登录（authCourse 返回跳转脚本）")
            elif '"clist"' in chk or "cid" in chk[:400]:
                print("[!] 还能拿到课程列表，会话可能没清干净 —— 手动去网页点退出")
            else:
                print("[=] authCourse 返回：", re.sub(r"\s+", " ", chk)[:120])
        except Exception as e:
            print("[!] 验证失败：", str(e)[:100])
    else:
        print("[=] 本地没有登录态文件，跳过在线登出")

    if not a.keep_files:
        for n in ("welearn_state.json", "courses.json", "after_login.png"):
            p = HERE / n
            if p.exists():
                p.unlink()
                print(f"[-] 删除 {n}")

    if not a.keep_profile:
        prof = pathlib.Path(a.profile)
        if prof.exists():
            n = sum(1 for _ in prof.rglob("*"))
            shutil.rmtree(prof, ignore_errors=True)
            print(f"[-] 删除浏览器 profile（{n} 项）{prof}")
        else:
            print(f"[=] profile 不存在：{prof}")

    print("[=] 干净了")


if __name__ == "__main__":
    main()
