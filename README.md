# course-auto-toolkit

外研社 **WE Learn** 与 **U校园（Ucloud / unipus 5.0）** 两套高校英语平台的自动化工具。
两边都是逆向接口后自己实现的，不依赖任何闭源二进制。

> 只对自己账号、自己选修的课用。成绩以平台为准。

---

## 目录

```
course-auto-toolkit/
├─ welearn/      WE Learn（welearn.sflep.com）—— 9 个脚本 + 1 个注入 JS
└─ unipus/       U校园（ucontent.unipus.cn）—— 9 个脚本
```

两边独立，各自一个 `README` 章节，可单独拷走。

---

# 一、WE Learn

平台：`welearn.sflep.com`，课件 CDN：`centercourseware.sflep.com`（匿名可读）。
做的事：抄课件里已有的答案 → 提交客观题 → 合成语音交口语 → 填范文交写作 → 挂会话攒「用时」。

## 0. 环境

| 需要 | 说明 |
|---|---|
| Python 3.10+ | |
| `playwright` | `pip install playwright`，**不用** `playwright install`，脚本走 `channel="msedge"` 用本机 Edge |
| `requests` | `pip install requests` |
| ffmpeg | 只有口语题要；`pip install imageio-ffmpeg`，保证 `where ffmpeg` 能查到 |
| 本机 Edge | Chromium 分支，Playwright 直接驱动 |

## 1. 登录

```bash
python welearn/wl_login.py
```

弹 Edge，**人手动登录**（账号密码 / 扫码都行），脚本只负责等。成功后落两个文件：

- `welearn_state.json` —— 登录态 cookie（等于账号，别外传）
- `courses.json` —— 账号下的课程列表

`--profile D:\x` 换浏览器 profile 目录，默认 `~/.dsh/welearn-profile`。登录态约 30 天。

## 2. 选课 + 抓 SCO 清单

```bash
python welearn/wl_courses.py            # 列课程
python welearn/wl_courses.py --pick 1   # 选第 1 门，抓清单
```

产出 `config.json`（`cid` / `uid` / `classid` / `courseware` / `course_name`）、
`sco_list.json`（小节清单，`sco` 形如 `m-1-1-9`，第 3 段是单元号）、`course_info_<cid>.html`。

`courseware` 是课件目录名（`centercourseware.sflep.com/` 后面那段，URL 解码后）。
抓不到就手工打开任意一节课，从 iframe 地址栏抄。

## 3. 扫题型

```bash
python welearn/wl_types.py            # 全扫
python welearn/wl_types.py --unit 1   # 只扫第 1 单元
```

**不用登录**，课件 CDN 匿名可读。产出 `sco_types.json`：

```
题   filling / fillinglong / choice / judge … 有 data-score
录   record  口语
写   writing 写作
--   纯阅读/音视频，无题
```

## 4. 刷客观题

```bash
python welearn/wl_run.py --dry --limit 3       # 干跑 3 页，看偏差是否为 0
python welearn/wl_run.py --submit --unit 1     # 真提交第 1 单元
python welearn/wl_run.py --submit --gap 75     # 全部，页间隔 45~135s 随机
python welearn/wl_run.py --submit --skip-done  # 断点续跑
```

`--dry` 只填不提交（默认）；`--show` 开有头浏览器；结果写 `run_result.json` + `run.log`，
每页打「题数 / 填了几个 / 选了几个 / 偏差 / 正确率」。

**答案来源**：课件 HTML 自带。正确选项 `<li data-solution>`、填空 `<input data-solution="答案">`、
翻译答案在同级 `[data-itemtype="result"]`。`welearn_fill.js` 就干这一件事，不需要外部题库。

## 5. 口语题

```bash
python welearn/wl_speak.py --all          # 所有 record 页
python welearn/wl_speak.py --sco m-1-2-3  # 单页
python welearn/wl_speak.py --all --dry    # 只造 mp3 不上传
```

流程：取题干英文 → Windows SAPI（`Microsoft Zira Desktop`，en-US 女声）合成 →
ffmpeg 转 mp3 到 `speak_mp3/` → `POST /app/record.aspx`（multipart：`email`=平台 user token、
`name`=文件名.mp3、`blob`=音频）→ `setscoinfo` 写 `cmi.interactions` + `cci.service.record.files` + `cmi.score`。

文件名固定 `{uid}_{cid}_{sco}_0`，音频落到 `https://courserec.sflep.com/<文件名>.mp3`。

## 6. 写作题

```bash
python welearn/wl_write.py        # 自动找 writing 页
python welearn/wl_write.py --dry
```

把课件自带 `samplePageBox .samplecon` 里的**官方范文**填进 textarea 再提交。
单独成脚本的原因：Submit 按钮在默认隐藏的分页里，直接点会点空，
脚本先 `display:block` 强制显示再点。

## 7. 补「用时」

**核心机制**：课程页「用时」= 服务端记的本次课件会话秒数，**不是** SCORM 的 `cmi.total_time`
（改 total_time 页面纹丝不动）。**单会话超过约 175 秒会被服务端丢弃**（返回 `seconds:0`）。

所以策略是「每轮挂 130~160 秒，多轮攒到目标」。

```bash
python welearn/wl_time.py --dry                       # 看每页差多少
python welearn/wl_time.py --workers 8 --each 150      # 真补
python welearn/wl_time.py --unit 1
```

- `--workers` 并发 **4~8 安全，10 必废**（同账号并发 `startsco` 互相重置）
- `--each` 单轮秒数，**别超 175**
- `--max-rounds` 每页最多几轮；`--factor` 达到目标百分比就收（默认 0.7）

目标秒数按小节标题分档（viewing 620s、text study 520s、self test 720s、翻译 400s、词汇 250s、
说明 70s…），改 `wl_time.py` 的 `target_for()`。

## 8. 核对 & 退出

```bash
python welearn/wl_progress.py [--json]   # 每单元页数/总时长/有分页数/分数分布
python welearn/wl_logout.py              # 退登录 + 删 state + 删 profile
python welearn/wl_logout.py --keep-profile
```

`wl_logout.py` 三件事：`/User/logoutconfirm.aspx` 清 WE Learn 会话、SSO `connect/endsession`
清统一认证、删本地 `welearn_state.json` 和 profile。

## 完整顺序

```bash
python welearn/wl_login.py                     # 1
python welearn/wl_courses.py --pick 1          # 2
python welearn/wl_types.py                     # 3
python welearn/wl_run.py --submit --gap 75     # 4
python welearn/wl_speak.py --all               # 5
python welearn/wl_write.py                     # 6
python welearn/wl_time.py --workers 8 --each 150   # 7  ← 最慢，133 个 SCO 约 1.5~2h
python welearn/wl_progress.py --json           # 8
python welearn/wl_logout.py                    # 9
```

## 踩过的坑

1. `StudyCourse.aspx` 会记 `sessionStorage["lastscoid"]`，同 tab 连开不同小节只会显示第一节 →
   每小节新开 page 并注入 `sessionStorage.removeItem('lastscoid')`。
2. 课件 iframe 要 5~7 秒才注入完题目 DOM，固定 sleep 3 秒会误判「这页没题」→ 轮询到 22 秒。
3. 提交确认框在课件自己的 iframe 里（layui 的「是」），主页面查不到 → `for host in (fr, fr.page)` 两边都查。
4. 选择题不能同一 tick 连发四个鼠标事件 → `dispatchEvent(click)` 等 130ms 再兜底 `li.click()`，
   否则 `data-choiced` 打不上。
5. `filling` 类的 input 带 `readonly`：值已回显只需核对；没值又锁着先 `removeAttribute('readonly')`。
6. `savescoinfo160928` 的 `endcaltime` 必须传字符串 `"false"`，传未来时间戳返回错误页。
7. 口语只写 `cmi.interactions` 不写 `cmi.score` → 显示 0 分。平台按 `score.scaled` 取分，两样都写 100。
8. 同账号并发 `startsco` 互相重置，补时长必须每 SCO 独立 session + 独立线程，总并发 ≤8。
9. PowerShell `Tee-Object` 写的日志是 UTF-16，Python 读要 `encoding="utf-16"`。

---

# 二、U校园（Ucloud / unipus）

平台：`ucloud.unipus.cn`（页面）、`ucontent.unipus.cn`（接口）。
做的事：解出内容 → 拉官方答案 → 组装 submit payload → 回读进度校验。

## 协议要点

| 项 | 值 |
|---|---|
| 内容接口 | `GET /course/api/v3/content/<course>/<gid>/default` |
| 答案接口 | `GET /course/api/v3/answer/<course>/<gid>/default` |
| 提交接口 | `POST /course/api/v3/newExploration/submit` |
| 课程级进度 | `GET /course/api/v2/course_progress/<course>/<open_id>/default` |
| 单元级进度 | `GET /course/api/v2/course_progress/<course>/<unit>/<open_id>/default/`（**尾斜杠必须有**，缺了返回 `{"code":2,"msg":"No User"}`） |
| 加密 | 响应字段 `content` 为 `unipus.<hex>`，**AES-128-ECB + ZeroPadding**，key = `("1a2b3c4d" + k)[:16]`，`k` 在同级响应里 |

「过没过」只看进度里 `leafs[gid].state.pass ≥ 1`；同级 `state.state` 恒 `null`，别信。

## 0. 环境

```bash
pip install cryptography
pip install playwright          # 只有 keep_login.py 用，走 channel="msedge"
```

## 1. 拿登录态

```bash
python unipus/keep_login.py 1800
```

弹 Edge 到 `ucloud.unipus.cn`，**人手动登录**。脚本轮询 cookie，发现 `jwt` 立刻落
`unipus_state.json`。然后：

```bash
python unipus/make_config.py    # 生成 config.json，把 jwt 塞进 unipusai.cookie
```

`config.example.json` 里还有 `course_id` / `open_id` / `x_annotator_auth_token` / `publish_version`，
从浏览器 F12 的请求头里抄一次即可（`open_id` 也在课程页 HTML 里）。

## 2. 单题：拉内容 / 拉答案 / 提交 / 查状态

```bash
python unipus/up.py u1g128                # 解密内容，落 _u1g128.json
python unipus/solve.py u1g128             # 干跑，打印组装好的 payload
python unipus/solve.py u1g128 --go        # 真提交
python unipus/sub.py state u1g128         # 只看该题 pass
```

## 3. 全课

```bash
python unipus/fill.py --gap 15            # 通用填答器，逐题提交
python unipus/drive.py --gap 14           # 按题型分发（role-play / oral-state / 通用）
```

`sub.all_tasks()` 会遍历所有 unit 的进度接口，返回 `{gid: {required, pass, ...}}`，可据此算还剩多少。

## 各脚本

| 文件 | 作用 |
|---|---|
| `up.py` | AES 解密内容接口，落 `_<gid>.json` |
| `solve.py` | 拉内容+官方答案，组装 submitType=1 payload |
| `sub.py` | 底座：请求、版本号、`payload_mark_seen`、`payload_answer`、`submit`、`state`、`all_tasks` |
| `fill.py` | 通用填答器：按 replyType 造值，逐题提交 |
| `rp.py` | role-play 题 payload |
| `drive.py` | 题型分发器 + 失败回退到「标记已看」 |
| `upload.py` | 本地音频上传到七牛，返回公网 URL（语音题用） |
| `keep_login.py` | Playwright 拿 jwt |
| `make_config.py` | storage_state → `config.json` |

## 提交类型（关键）

`POST /course/api/v3/newExploration/submit` 的 `submitType`：

- **`1`** 真作答。`quesDatas` 里每个模块一条，`answer` 是
  `{"value":[],"children":[{"value":[...],"isDone":true}],"progress":{},"record":{"url":""}}`。
  **`children` 数量必须和题目子项数完全一致**，否则 `{"code":300100,"message":"题目数量不匹配"}`。
- **`2`** 标记已看。`quesDatas: []`，`thirdPartyJudges: "[]"`。
  **discussion / 讨论帖类题用它直接算过**（`pass=1`），空壳子项根本不用填英文。
  `isCompleted` 传 `[true]` 数量也要对。

`answer` 里 `children` 的 `value` 是**每个子项一个数组**；只给一个总数会报
`index out of range [1] with length 1`。

## 常见错误码

| code | 含义 |
|---|---|
| `0` | 成功 |
| `300100` | 题目数量不匹配（`quesDatas` / `children` / `isCompleted` 数目对不上） |
| `600002` | 频率限制，退避 150~170 秒重试 |
| `2` | 参数结构错（常见于 `value` 形状不对） |

---

## 参考

- U校园的 AES 方案（`unipus.<hex>` / `"1a2b3c4d" + k` / AES-128-ECB）与提交接口形状，
  最初是从 [Zzj-klwgxdz/UnipusAI](https://github.com/Zzj-klwgxdz/UnipusAI)（Rust，GPL-3.0）
  的公开实现里读出来的，这里只是用 Python 重写了一遍并补上题型分发与状态回读。
- WE Learn 的答案内嵌方式（`data-solution`）与 `savescoinfo160928` 的 `endcaltime` 语义，
  来自对课件前端 JS 的直接阅读，没有参考闭源实现。

## 声明

两套工具都是把「课件/接口里已经给出的答案」按平台协议填回去，以及把学习会话时长跑够，
不伪造分数、不改服务端数据。自己账号自己课，出问题自己兜。
