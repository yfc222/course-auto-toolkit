# -*- coding: utf-8 -*-
"""保持浏览器窗口打开，等人登录 U 校园；登录成功后每次跳转都刷新 storage_state。"""
import sys, time, pathlib, json

sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PROFILE = HERE / "_profile"
STATE = HERE / "unipus_state.json"
PROFILE.mkdir(exist_ok=True)

WAIT = int(sys.argv[1]) if len(sys.argv) > 1 else 1800

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PROFILE), channel="msedge", headless=False,
        args=["--disable-blink-features=AutomationControlled"],
        viewport={"width": 1360, "height": 900},
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto("https://ucloud.unipus.cn/", wait_until="domcontentloaded", timeout=60000)
    print("READY 请在这个窗口里登录（扫码或账号密码都行）", flush=True)

    t0 = time.time()
    logged = False
    while time.time() - t0 < WAIT:
        time.sleep(4)
        try:
            cks = {c["name"]: c["value"] for c in ctx.cookies()}
            urls = [pg.url for pg in ctx.pages if not pg.is_closed()]
        except Exception as e:
            print("ctx closed:", e, flush=True)
            break
        flag = "jwt" in cks or "token" in " ".join(cks).lower()
        if flag and not logged:
            logged = True
            ctx.storage_state(path=str(STATE))
            print(f"[{int(time.time()-t0)}s] LOGIN DETECTED cookies={list(cks)}", flush=True)
            print("URLS:", urls, flush=True)
        if logged and int(time.time() - t0) % 20 < 4:
            ctx.storage_state(path=str(STATE))
    try:
        ctx.storage_state(path=str(STATE))
        print("final cookies:", sorted({c["name"] for c in ctx.cookies()}), flush=True)
    except Exception:
        pass
