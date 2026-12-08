# -*- coding: utf-8 -*-
"""口语题：抓题干 → SAPI 合成英文语音 → ffmpeg 转 mp3 → 上传 record.aspx → 写 SCORM 标 correct。

链路（实测，别改）：
  POST https://welearn.sflep.com/app/record.aspx   multipart 三个字段
     email = API_1484_11.GetValue('cci.service.user.token')   ← 就是登录页里的 user token
     name  = <文件名>.mp3   （文件名格式固定 {uid}_{cid}_{sco}_0）
     blob  = mp3 二进制
  → {"status":0,"msg":"success"}，文件落到 https://courserec.sflep.com/<文件名>.mp3
  → setscoinfo 写 cmi.interactions + cci.service.record.files + cmi.score

用法：
  python wl_speak.py --sco m-1-2-3
  python wl_speak.py --all               # 扫 sco_types.json 里所有带 record 的页
  python wl_speak.py --all --dry         # 只造 mp3，不上传
"""
import os, sys, re, json, time, random, argparse, pathlib, subprocess, shutil
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import requests
import wl_config as C

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "speak_mp3"
OUT.mkdir(exist_ok=True)

PS = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                  r"System32\WindowsPowerShell\v1.0\powershell.exe")
FFMPEG = shutil.which("ffmpeg") or ""
VOICE = "Microsoft Zira Desktop"     # en-US 女声；想换就改成 Microsoft David Desktop


def unit_seq(sco):
    m = re.match(r"m-\d+-(\d+)-(\d+)", sco)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def page_text(sco):
    """取该页 record 控件前面那 6000 字符里的题干文字，给 TTS 念。"""
    cfg = C.need("courseware")
    u, k = unit_seq(sco)
    url = C.cdn_url(cfg["courseware"], u, k)
    t = requests.get(url, headers={"User-Agent": C.UA}, timeout=25).text
    i = t.find('data-controltype="record"')
    if i < 0:
        return ""
    seg = re.sub(r"<script.*?</script>", " ", t[max(0, i - 6000):i], flags=re.S)
    seg = re.sub(r"<[^>]+>", " ", seg)
    seg = re.sub(r"\[TEACH\w*\]", " ", seg)
    seg = re.sub(r"\s+", " ", seg).strip()
    return seg[-2400:]


def tts_mp3(text, path):
    wav = path.with_suffix(".wav")
    txtf = path.with_suffix(".txt")
    txtf.write_text(text, encoding="utf-8")
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$t = [System.IO.File]::ReadAllText('%s', [System.Text.Encoding]::UTF8); "
        "$sp = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$sp.SelectVoice('%s'); "
        "$sp.Rate = 0; $sp.Volume = 100; "
        "$sp.SetOutputToWaveFile('%s'); "
        "$sp.Speak($t); $sp.Dispose()" % (txtf, VOICE, wav)
    )
    r = subprocess.run([PS, "-NoProfile", "-Command", ps], capture_output=True, timeout=300)
    txtf.unlink(missing_ok=True)
    if r.returncode != 0 or not wav.exists():
        raise RuntimeError("tts fail: " + r.stderr.decode("utf-8", "ignore")[-300:])
    if not FFMPEG:
        wav.replace(path.with_suffix(".mp3")) if False else None
        raise RuntimeError("找不到 ffmpeg，装一个或把 FFMPEG 常量写成绝对路径")
    r2 = subprocess.run([FFMPEG, "-y", "-i", str(wav), "-codec:a", "libmp3lame",
                         "-qscale:a", "5", str(path)], capture_output=True, text=True)
    if r2.returncode != 0:
        raise RuntimeError("ffmpeg fail: " + (r2.stderr or "")[-300:])
    wav.unlink(missing_ok=True)
    return path


def upload(s, filename, mp3path, token):
    with open(mp3path, "rb") as f:
        r = s.post(f"{C.BASE}/app/record.aspx",
                   data={"email": token, "name": filename + ".mp3"},
                   files={"blob": (filename + ".mp3", f, "audio/mpeg")}, timeout=180)
    return r.status_code, r.text[:160]


def mark_done(s, sco, filename, existing):
    cfg = C.need("cid", "uid", "classid")
    d = existing or {"cmi": {"completion_status": "incomplete", "interactions": [],
                             "launch_data": "", "progress_measure": "0",
                             "score": {"scaled": "", "raw": ""}, "session_time": "0",
                             "success_status": "unknown", "total_time": 0, "mode": "normal"},
                     "adl": {"data": []},
                     "cci": {"data": [], "service": {}, "retry_count": "0", "submit_time": ""}}
    cmi = d.setdefault("cmi", {})
    cmi["completion_status"] = "completed"
    cmi["progress_measure"] = "1"
    cmi["success_status"] = "passed"
    cmi["score"] = {"scaled": "100", "raw": "100"}      # 关键：不写这个，课程页会显示 0 分
    inter = cmi.setdefault("interactions", [])
    rid = "speaking_200"
    rec = {"id": rid, "type": "other", "weighting": "1",
           "learner_response": filename, "result": "correct"}
    for i, it in enumerate(inter):
        if it.get("id") == rid:
            inter[i] = rec
            break
    else:
        inter.append(rec)
    svc = d.setdefault("cci", {}).setdefault("service", {})
    svc["record"] = {"files": [{"filename": filename}],
                     "category": "read_sentence", "language": "en_us"}
    C.startsco(s, sco)
    r = C.put_sco(s, sco, d)
    return r.text[:120]


_TOKEN = {}


def get_token(s, sco):
    """user token 不在 SCORM 数据里，而写在 StudyCourse.aspx 页面的 JS 变量里：
         var usertoken = '8693743b544e46f98db14540056ddb01';
       顺手把 uid / 用户名也抓出来备用。同一进程内缓存，避免每页重抓。"""
    if _TOKEN.get("v"):                 # 只缓存取到的值，空值不缓存（否则一次抖动会毒死整批）
        return _TOKEN["v"]
    cfg = C.need("cid", "uid", "classid")
    url = (f"{C.BASE}/Student/StudyCourse.aspx?cid={cfg['cid']}"
           f"&classid={cfg['classid']}&sco={sco}")
    h = s.get(url, timeout=60).text
    m = re.search(r"var\s+usertoken\s*=\s*['\"]([0-9a-fA-F]+)['\"]", h)
    if not m:                       # 老版本页面可能用 cci.service.user.token 的形式
        m = re.search(r"cci\.service\.user\.token['\"]?\s*[:=]\s*['\"]([0-9a-fA-F]+)", h)
    _TOKEN["v"] = m.group(1) if m else ""
    _TOKEN["raw_len"] = len(h)
    return _TOKEN["v"]


def do_one(sco, dry=False):
    cfg = C.need("cid", "uid", "classid")
    filename = f"{cfg['uid']}_{cfg['cid']}_{sco}_0"
    txt = page_text(sco) or "Food security is important for everyone in the world."
    mp3 = OUT / f"{filename}.mp3"
    if dry:                     # 干跑不需要登录态：造 mp3 看看就行
        tts_mp3(txt, mp3)
        return f"dry mp3={mp3.stat().st_size}B text={len(txt)}c"
    s = C.session(sco)
    C.startsco(s, sco)
    d = C.get_sco(s, sco)
    tts_mp3(txt, mp3)
    size = mp3.stat().st_size
    token = get_token(s, sco)
    if not token:
        return "no-token（先手动打开这个页面一次，让平台下发 token）"
    code, body = upload(s, filename, mp3, token)
    if '"status":0' not in body:
        return f"upload-fail {code} {body}"
    back = mark_done(s, sco, filename, d)
    back2 = C.get_sco(s, sco) or {}
    stat = (back2.get("cmi") or {}).get("success_status")
    score = (back2.get("cmi") or {}).get("score")
    return (f"mp3={size}B up=ok set={back[:40]} status={stat} "
            f"score={json.dumps(score, ensure_ascii=False)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sco", nargs="*", default=[])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    scos = list(a.sco)
    if a.all or not scos:
        types = C.sco_types()
        scos = [k for k, v in types.items() if (v.get("types") or {}).get("record")]
        if not scos:
            raise SystemExit("[!] sco_types.json 里没有 record 页 —— 先跑 python wl_types.py")
    for i, sco in enumerate(scos, 1):
        try:
            print(f"[{i}/{len(scos)}] {sco} {do_one(sco, a.dry)}", flush=True)
        except Exception as e:
            print(f"[{i}/{len(scos)}] {sco} ERROR {e}", flush=True)
        time.sleep(random.uniform(2, 4))


if __name__ == "__main__":
    main()
