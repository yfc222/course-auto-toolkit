# -*- coding: utf-8 -*-
"""从 Playwright storage_state 生成 UnipusAI 的 config.json。"""
import json, pathlib, sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = pathlib.Path(__file__).resolve().parent
st = json.load(open(HERE / "unipus_state.json", encoding="utf-8"))
ck = {c["name"]: c["value"] for c in st["cookies"]}
jwt = ck.get("jwt", "").strip('"')
if not jwt:
    raise SystemExit("[!] 没有 jwt cookie")

ex = json.load(open(HERE / "config.example.json", encoding="utf-8"))
ex["unipusai"]["cookie"] = f"jwt={jwt}"
ex["unipusai"]["authorization"] = ""
ex["site"] = "unipusai"
ex["interval_ms"] = 5000

out = HERE / "config.json"
out.write_text(json.dumps(ex, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote", out, "jwt len", len(jwt))
print("jwt head:", jwt[:60])
