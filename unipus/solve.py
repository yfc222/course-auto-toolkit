"""Answer-driven submitter for Ucloud (U校园).
- content: /course/api/v3/content/<course>/<gid>/default   (AES-128-ECB, key='1a2b3c4d'+k)
- answers: /course/api/v3/answer/<course>/<gid>/default     (same cipher) -> real correct answers
- submit : /course/api/v3/newExploration/submit             (submitType=1)
"""
import json, io, os, sys, time
import sub as S
import up

AURL = S.BASE + '/course/api/v3/answer/%s/%s/%%s' % (S.COURSE, '%s')


def answers(gid, ver='default'):
    r = S.req(S.BASE + '/course/api/v3/answer/%s/%s/%s' % (S.COURSE, gid, ver))
    if r.get('code') != 0:
        return None, r
    try:
        return json.loads(up.dec(r['data'], r.get('k'))), r
    except Exception as e:
        return None, {'_err': repr(e)}


def content(gid):
    d, meta = up.fetch(gid)
    return d, meta


def norm_answer(a):
    """Answer blob -> {child_index: value-str}."""
    out = {}
    if not a:
        return out
    ch = a.get('children') or []
    for i, c in enumerate(ch):
        v = c.get('answers')
        if isinstance(v, list) and v:
            out[i] = ','.join(str(x) for x in v) if len(v) > 1 else str(v[0])
        elif isinstance(v, str) and v:
            out[i] = v
    return out


def build(gid, modules, ans_map, rec_url=''):
    ques, done, judges = [], [], []
    for m in modules:
        c = json.loads(m['content']) if isinstance(m.get('content'), str) else m['content']
        iid = str(m['id'])
        a = ans_map.get(iid) or norm_answer(m.get('answer'))
        children = []
        idx = 0
        for ch in (c.get('children') or []):
            val = a.get(idx, '')
            rt = (ch.get('replyType') or '').lower()
            if not val:
                v = []
            elif rt == 'multichoice':
                v = [x.strip() for x in val.split(',') if x.strip()]
            else:
                v = [val]
            children.append({'value': v, 'isDone': bool(val)})
            done.append(bool(val))
            judges.append({'value': val, 'question_type': ch.get('type'), 'reply_type': rt,
                           'versions': S.versions(), 'payloads': []})
            idx += 1
        answer = json.dumps({'value': [], 'children': children, 'progress': {},
                             'record': {'url': rec_url}})
        ques.append({'instanceId': iid, 'answer': answer, 'context': '{"state":"submitted"}',
                     'contextVersion': 1, 'answerVersion': 1})
    return {'quesDatas': ques, 'groupId': gid, 'isCompleted': done,
            'thirdPartyJudges': json.dumps(judges, ensure_ascii=False),
            'submitType': 1, 'hideLoading': False, 'associationGroupId': '',
            'courseId': S.COURSE, 'openId': S.OPEN_ID, 'version': 'default'}


def solve(gid, dry=True, rec_url=''):
    d, meta = content(gid)
    a, araw = answers(gid)
    ans_map = {}
    if a:
        for m in a:
            ans_map[str(m['id'])] = norm_answer(json.loads(m['answer']) if isinstance(m['answer'], str) and m['answer'] else {})
    p = build(gid, d, ans_map, rec_url)
    if dry:
        return {'gid': gid, 'payload': p, 'meta': {k: meta.get(k) for k in ('version', 'publish_version')}}
    r = S.submit(p)
    return {'gid': gid, 'resp': r}


if __name__ == '__main__':
    gid = sys.argv[1]
    dry = '--go' not in sys.argv
    out = solve(gid, dry)
    print(json.dumps(out, ensure_ascii=False)[:3000])
