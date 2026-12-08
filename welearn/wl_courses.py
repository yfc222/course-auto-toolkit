# -*- coding: utf-8 -*-
"""登录之后跑这个：拉课程列表 → 选一门 → 抓 SCO 清单 / uid / classid / 课件目录。

用法：
  python wl_courses.py                # 列出账号里所有课程
  python wl_courses.py --pick 1       # 选第 1 门，写进 config.json + sco_list.json
  python wl_courses.py --pick 1 --index   # 只选课，不抓 SCO 清单
"""
import sys, re, json, time, argparse, pathlib
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from playwright.sync_api import sync_playwright
import wl_config as C

HERE = pathlib.Path(__file__).resolve().parent


def fetch_courses():
    """用已保存的登录态 fetch /ajax/authCourse.aspx?action=gmc"""
    if not C.has_state():
        raise SystemExit("[!] 没有登录态，先跑 python wl_login.py")
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel="msedge", headless=True,
                                args=["--disable-blink-features=AutomationControlled"])
        ctx = br.new_context(storage_state=str(C.state_path()), locale="zh-CN",
                             user_agent=C.UA, viewport={"width": 1400, "height": 1000})
        pg = ctx.new_page()
        pg.goto(f"{C.BASE}/student/index.aspx", wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(2000)
        data = pg.evaluate("""async () => {
            const r = await fetch('/ajax/authCourse.aspx?action=gmc', {credentials:'include'});
            const t = await r.text();
            try { return JSON.parse(t); } catch(e) { return {raw: t.slice(0,400)}; }
        }""")
        br.close()
    (HERE / "courses.json").write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
    return data


def parse_course_info(html):
    """课程页 -> [{sco, cls, title, raw}]，按页面顺序去重"""
    out, seen = [], set()
    for blk in re.split(r"(?=StartSCO\('m-)", html)[1:]:
        m = re.search(r"StartSCO\('(m-[\dA-Za-z-]+)'", blk)
        if not m:
            continue
        sco = m.group(1)
        if sco in seen:
            continue
        seen.add(sco)
        head = blk[:1100]
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", head)).strip()
        cls = re.search(r"stu_testlist_\d+", blk)
        out.append({"sco": sco, "cls": cls.group(0) if cls else "",
                    "t": txt[:160]})
    return out


def fetch_course_page(cid):
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel="msedge", headless=True,
                                args=["--disable-blink-features=AutomationControlled"])
        ctx = br.new_context(storage_state=str(C.state_path()), locale="zh-CN",
                             user_agent=C.UA, viewport={"width": 1440, "height": 1400})
        pg = ctx.new_page()
        pg.goto(f"{C.BASE}/student/course_info.aspx?cid={cid}",
                wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(4000)
        html = pg.content()
        br.close()
    (HERE / f"course_info_{cid}.html").write_text(html, encoding="utf-8")
    return html


def fetch_courseware_dir(cid, classid, sco):
    """打开第一个 SCO，从课件 iframe 的 url 里拿出课件目录名"""
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel="msedge", headless=True,
                                args=["--disable-blink-features=AutomationControlled"])
        ctx = br.new_context(storage_state=str(C.state_path()), locale="zh-CN",
                             user_agent=C.UA, viewport={"width": 1440, "height": 1000})
        ctx.add_init_script("try{sessionStorage.removeItem('lastscoid');}catch(e){}")
        pg = ctx.new_page()
        pg.goto(f"{C.BASE}/Student/StudyCourse.aspx?cid={cid}&classid={classid}&sco={sco}",
                wait_until="domcontentloaded", timeout=60000)
        dirname = ""
        for _ in range(40):
            for fr in pg.frames:
                u = fr.url or ""
                m = re.search(r"centercourseware\.sflep\.com/([^/]+)/unit_", u)
                if m:
                    import urllib.parse
                    dirname = urllib.parse.unquote(m.group(1))
                    break
            if dirname:
                break
            pg.wait_for_timeout(500)
        br.close()
    return dirname


def fetch_uid_classid(html):
    uid = re.search(r"['\"]uid['\"]\s*[:=]\s*['\"]?(\d+)", html)
    cid2 = re.search(r"classid['\"]?\s*[:=]\s*['\"]?(\w+)", html)
    return (uid.group(1) if uid else ""), (cid2.group(1) if cid2 else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pick", type=int, default=0, help="选第几门课（从 1 开始）")
    ap.add_argument("--index", action="store_true", help="只写 config，不抓 SCO 清单")
    a = ap.parse_args()

    data = fetch_courses()
    clist = data.get("clist") or []
    if not clist:
        print("[!] 课程列表是空的：先确认登录态有效（python wl_login.py）")
        print(json.dumps(data, ensure_ascii=False)[:300])
        return 2
    print(f"[+] 账号里 {len(clist)} 门课：")
    for i, c in enumerate(clist, 1):
        name = c.get("name") or c.get("coursename") or c.get("title") or ""
        print(f"  {i}. {name}   cid={c.get('id') or c.get('cid')}")
    if not a.pick:
        return 0

    c = clist[a.pick - 1]
    cid = str(c.get("id") or c.get("cid") or "")
    name = c.get("name") or c.get("coursename") or ""
    print(f"[+] 选中 {name} cid={cid}")
    html = fetch_course_page(cid)
    rows = parse_course_info(html)
    if not rows:
        print("[!] 课程页没解析出 SCO —— 可能登录态过期，或这门课是另一套课件")
        return 2
    uid, classid = fetch_uid_classid(html)
    print(f"[+] SCO {len(rows)} 个   uid={uid or '(未知)'} classid={classid or '(未知)'}")
    (HERE / "sco_list.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    C.save(cid=cid, uid=uid, classid=classid, course_name=name)
    if a.index:
        return 0

    dirname = fetch_courseware_dir(cid, classid, rows[0]["sco"])
    if dirname:
        C.save(courseware=dirname)
        print(f"[+] 课件目录：{dirname}")
    else:
        print("[!] 没抓到课件目录名，稍后手工填 config.json 的 courseware")
    print("[+] 已写 config.json / sco_list.json —— 下一步 python wl_types.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
