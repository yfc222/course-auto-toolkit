// WE Learn 课件自动填答 v3 —— 实测结论（2026-11-30）
// 关键发现：
//   1) 选择题的 li 必须让浏览器"跨任务"处理 click —— 同一 tick 内 mouseover/mousedown/mouseup/click
//      连发，页面 handler 不认；单个 Event('click') 或 li.click() 就够，但每次之间要隔 ~120ms。
//   2) filling 类（data-controltype="filling"）的 input 被回显成 readonly + 已经带正确答案，
//      这时不需要动；没值又被锁的，先摘 readonly 再写。
//   3) 已提交过的题容器带 data-submitted="" 且 submitinfo 首行是"首次答题正确率：X%"。
(async () => {
  const OUT = { fill: 0, choice: 0, resultFallback: 0, skip: 0, notes: [] };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const fire = (el, t) => el.dispatchEvent(new Event(t, { bubbles: true }));

  const setInput = (inp, val) => {
    try { inp.scrollIntoView({ block: 'center' }); } catch (e) {}
    try { inp.focus(); } catch (e) {}
    const v = String(val).trim();
    const proto = inp.tagName === 'TEXTAREA'
      ? window.HTMLTextAreaElement.prototype
      : window.HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, 'value');
    if (setter && setter.set) setter.set.call(inp, v); else inp.value = v;
    ['keydown', 'keypress', 'input', 'keyup', 'change', 'blur'].forEach(t => fire(inp, t));
  };

  // ---------- 1. 填空 / 判断 ----------
  const ins = [...document.querySelectorAll('input[data-solution], textarea[data-solution]')];
  for (const inp of ins) {
    const val = (inp.getAttribute('data-solution') || '').trim();
    if (!val) { OUT.skip++; continue; }
    if ((inp.value || '').trim() === val) { OUT.skip++; continue; }   // 回显已正确
    if (inp.disabled) { OUT.skip++; continue; }
    if (inp.readOnly) { try { inp.removeAttribute('readonly'); } catch (e) {} }
    setInput(inp, val);
    OUT.fill++;
    await sleep(45);
  }

  // ---------- 1b. fillinglong：textarea 的 data-solution 是空的，答案在同级 result 里 ----------
  const tAs = [...document.querySelectorAll('textarea[data-itemtype="textarea"], textarea')];
  for (const ta of tAs) {
    if (ta.disabled) continue;
    const box = ta.closest('[data-controltype]');
    if (!box) continue;
    let want = (ta.getAttribute('data-solution') || '').trim();
    if (!want) {
      const res = box.querySelector('[data-itemtype="result"]');
      if (!res) continue;
      // 富结构（Source term / Chinese equivalent / Simple definition）→ 拼成一段
      want = (res.innerText || res.textContent || '').replace(/\r/g, '')
        .split('\n').map(s => s.trim()).filter(Boolean).join(' ').trim();
      if (!want) continue;
    }
    if ((ta.value || '').trim() === want) { OUT.skip++; continue; }
    if (ta.readOnly) { try { ta.removeAttribute('readonly'); } catch (e) {} }
    setInput(ta, want);
    OUT.fill++;
    await sleep(45);
  }

  // ---------- 1c. writing：题目自带范文（samplePageBox/samplecon），直接抄进去 ----------
  const ws = [...document.querySelectorAll('[data-controltype="writing"] textarea')];
  for (const ta of ws) {
    if (ta.disabled) continue;
    const box = ta.closest('[data-controltype="writing"]');
    // 范文在同级后面的 samplePageBox 里
    let scope = box ? box.parentElement : document;
    let con = scope && scope.querySelector('.samplePageBox .samplecon, .samplecon');
    if (!con) con = document.querySelector('.samplePageBox .samplecon, .samplecon');
    if (!con) { OUT.notes.push('writing:无范文'); continue; }
    const want = (con.innerText || con.textContent || '')
      .replace(/\r/g, '')
      .split('\n')
      .map(s => s.trim())
      .filter(Boolean)
      .join('\n\n');
    if (!want) { OUT.notes.push('writing:范文空'); continue; }
    if ((ta.value || '').trim().length > 100) { OUT.skip++; continue; }
    setInput(ta, want);
    OUT.fill++;
    OUT.notes.push('writing:' + want.length + '字符');
    await sleep(60);
  }

  // ---------- 2. 选择：每个 options 容器点它的 data-solution 项 ----------
  const uls = [...document.querySelectorAll('[data-itemtype="options"]')];
  for (const ul of uls) {
    const lis = [...ul.querySelectorAll('li')];
    const si = lis.findIndex(li => li.hasAttribute('data-solution'));
    if (si < 0) continue;
    const t = lis[si];
    if (t.hasAttribute('data-choiced')) { OUT.skip++; continue; }
    try { t.scrollIntoView({ block: 'center' }); } catch (e) {}
    fire(t, 'click');
    await sleep(130);
    if (!t.hasAttribute('data-choiced')) { try { t.click(); } catch (e) {} await sleep(130); }
    if (t.hasAttribute('data-choiced')) OUT.choice++;
    else OUT.notes.push('click-fail:' + (ul.closest('[data-controltype]') || {}).getAttribute?.('data-id'));
  }

  // ---------- 3. 兜底：Key: C ----------
  for (const r of document.querySelectorAll('[data-itemtype="result"]')) {
    const txt = (r.textContent || '').trim();
    const m = txt.match(/Key\s*[:：]\s*([A-H])/i);
    if (!m) continue;
    const idx = m[1].toUpperCase().charCodeAt(0) - 65;
    const box = r.closest('[data-controltype]');
    if (!box) continue;
    if (box.querySelector('[data-itemtype="options"] li[data-solution]')) continue;
    const opts = box.querySelectorAll('[data-itemtype="options"] li');
    if (idx < 0 || idx >= opts.length) continue;
    if (opts[idx].hasAttribute('data-choiced')) continue;
    fire(opts[idx], 'click');
    await sleep(120);
    if (!opts[idx].hasAttribute('data-choiced')) { try { opts[idx].click(); } catch (e) {} }
    if (opts[idx].hasAttribute('data-choiced')) OUT.resultFallback++;
  }

  // ---------- 4. 残留空框 ----------
  const empty = [...document.querySelectorAll('input[type="text"], input:not([type]), textarea')]
    .filter(i => !i.value && !i.disabled && i.offsetParent !== null);
  if (empty.length) OUT.notes.push('仍有空输入框 ' + empty.length);

  return JSON.stringify(OUT);
})()
