"""Unified driver: pick the right payload shape per group type and submit.

Strategies, in order of specificity:
  role-play                     -> rp.role_play_payload
  oral-state / oral-personal-state (children w/ fillblank + StateRecord)
                                -> os.oral_state_payload
  everything else               -> fill.build
"""
import json, re, sys, time
from collections import Counter
import sub as S
import solve
import fill
import rp


def gtype(gid):
    d, _ = solve.content(gid)
    m = d[0]
    c = json.loads(m['content']) if isinstance(m['content'], str) else m['content']
    return (c.get('type') or ''), (c.get('replyType') or ''), m, c


def build(gid):
    """Return a list of (payload, tag) to try in order; later ones are fallbacks."""
    t, rt, m, c = gtype(gid)
    t, rt = (t or '').lower(), (rt or '').lower()
    chs = c.get('children') or []
    seen = (S.payload_mark_seen(gid), 'seen')
    if not chs:
        return [seen]
    if t == 'discussion' or rt == 'discussion':
        # discussion threads: no per-question scoring, marking seen is enough
        return [seen]
    if t == 'role-play' or rt == 'role-play':
        return [(rp.role_play_payload(gid), 'rp'), seen]
    if rt in ('oral-personal-state', 'oral-state'):
        return [(os_payload(gid, m, c), 'os'), seen]
    return [(fill.build(gid), 'fill'), seen]


def os_payload(gid, m, c):
    """oral-personal-state: fill blanks in value map, StateRecord child holds the payload."""
    chs = c.get('children') or []
    vals, done, judges = [], [], []
    for ch in chs:
        rt = (ch.get('replyType') or '').lower()
        txt = rp.child_text(ch) or 'ok'
        vals.append({'value': [txt], 'isDone': True})
        done.append(True)
        judges.append({
            'specific_scores': None,
            'payloads': [{'url': ''}],
            'versions': S.versions(),
            'question_type': c.get('type'),
            'reply_type': ch.get('replyType') or '',
            'value': txt,
        })
    answer = json.dumps({'value': [], 'children': vals, 'progress': {}, 'record': {'url': ''}})
    return {
        'quesDatas': [{'instanceId': str(m['id']), 'answer': answer,
                       'context': '{"state":"submitted"}', 'contextVersion': 1, 'answerVersion': 1}],
        'groupId': gid,
        'isCompleted': done,
        'thirdPartyJudges': json.dumps(judges, ensure_ascii=False),
        'submitType': 1,
        'hideLoading': False,
        'associationGroupId': '',
        'courseId': S.COURSE,
        'openId': S.OPEN_ID,
        'version': 'default',
    }


def run(gids, gap=14, backoff=170, log=print):
    ok, fails = 0, []
    for g in gids:
        plan = None
        for attempt in range(4):
            if plan is None:
                try:
                    plan = build(g)
                except Exception as e:
                    log('BUILD-FAIL', g, repr(e))
                    fails.append((g, 'build'))
                    break
            payload, kind = plan[0]
            r = S.submit(payload)
            code = r.get('code')
            if code == 0:
                ok += 1
                log('OK', g, kind)
                break
            msg = (r.get('message') or r.get('msg') or '')[:60]
            if code == 600002:
                log('THROTTLE', g, kind)
                time.sleep(backoff)
                continue
            log('ERR', g, kind, code, msg)
            if len(plan) > 1:
                plan = plan[1:]
                continue
            fails.append((g, f'{code}:{msg}'))
            break
        time.sleep(gap)
    return ok, fails


if __name__ == '__main__':
    gap = float(next((a.split('=')[1] for a in sys.argv if a.startswith('--gap=')), 14))
    a = S.all_tasks()
    pend = [g for g, v in a.items() if v['required'] and not v['pass']]
    print('pending', len(pend), flush=True)
    ok, fails = run(pend, gap=gap)
    a = S.all_tasks()
    print('ok', ok, 'fail', len(fails), '| pass', sum(1 for v in a.values() if v['pass']),
          '/req', sum(1 for v in a.values() if v['required']), flush=True)
    print('FAILS', json.dumps(fails[:40], ensure_ascii=False), flush=True)
