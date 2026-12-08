"""Self-built submitter: mark-seen / answer payload, with server state readback."""
import json, io, os, sys, time, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(io.open(os.path.join(HERE, 'config.json'), encoding='utf-8'))['unipusai']
BASE = 'https://ucontent.unipus.cn'
COURSE = CFG['course_id']
OPEN_ID = CFG['open_id']
PUBLISH = CFG.get('publish_version', '117315')

H = {
    'Cookie': CFG['cookie'].strip(),
    'x-annotator-auth-token': CFG['x_annotator_auth_token'].strip(),
    'Content-Type': 'application/json',
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36',
    'Origin': BASE,
    'Referer': BASE + '/_explorationpc_default/pc.html',
}


def req(url, data=None, timeout=40):
    body = json.dumps(data, ensure_ascii=False).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, headers=H, method='POST' if body else 'GET')
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8', 'replace'))
    except urllib.error.HTTPError as e:
        return {'_http': e.code, '_body': e.read().decode('utf-8', 'replace')[:500]}


def versions():
    return {'course': int(PUBLISH), 'group': 1, 'template': 1, 'answer': 3, 'content': 0}


def payload_mark_seen(gid):
    return {
        'quesDatas': [],
        'groupId': gid,
        'isCompleted': [],
        'thirdPartyJudges': '[]',
        'submitType': 2,
        'hideLoading': True,
        'associationGroupId': '',
        'courseId': COURSE,
        'openId': OPEN_ID,
        'version': 'default',
    }


def payload_answer(gid, modules):
    """modules: [{"instanceId":..., "children":[{"value":..., "reply_type":..., "question_type":...}]}]"""
    ques, done, judges = [], [], []
    for m in modules:
        children = []
        for c in m['children']:
            val = c.get('value', '')
            if val == '':
                v = []
            elif c['reply_type'] == 'multichoice':
                v = [x.strip() for x in val.split(',') if x.strip()]
            else:
                v = [val]
            children.append({'value': v, 'isDone': bool(val)})
            done.append(bool(val))
            judges.append({
                'value': val,
                'question_type': c['question_type'],
                'reply_type': c['reply_type'],
                'versions': versions(),
                'payloads': [],
            })
        answer = json.dumps({'value': [], 'children': children, 'progress': {}, 'record': {'url': ''}})
        ques.append({
            'instanceId': m['instanceId'],
            'answer': answer,
            'context': '{"state":"submitted"}',
            'contextVersion': 1,
            'answerVersion': 1,
        })
    return {
        'quesDatas': ques,
        'groupId': gid,
        'isCompleted': done,
        'thirdPartyJudges': json.dumps(judges, ensure_ascii=False),
        'submitType': 1,
        'hideLoading': False,
        'associationGroupId': '',
        'courseId': COURSE,
        'openId': OPEN_ID,
        'version': 'default',
    }


def submit(p):
    return req(BASE + '/course/api/v3/newExploration/submit', p)


def state(gid, unit=None):
    """Per-group record state from unit progress (/course_progress/<course>/<unit>/<open_id>/default/)."""
    unit = unit or gid.split('g')[0]
    j = req('%s/course/api/v2/course_progress/%s/%s/%s/default/' % (BASE, COURSE, unit, OPEN_ID))
    rt = j.get('rt') or {}
    leaf = (rt.get('leafs') or {}).get(gid)
    if not leaf:
        return {'group_id': gid, 'unit': unit, 'missing': True, 'code': j.get('code'), 'msg': j.get('msg')}
    st = leaf.get('state') or {}
    strat = leaf.get('strategies') or {}
    return {
        'group_id': gid,
        'unit': unit,
        'state': st.get('state'),
        'pass': st.get('pass'),
        'score': st.get('score'),
        'pct': st.get('score_pct'),
        'real': st.get('real_score_pct'),
        'lastSubmit': st.get('lastSubmit'),
        'required': strat.get('required'),
        'counted': bool(st.get('state')),
    }


def all_tasks():
    """Every group in the course with its pass flag, from all unit progress endpoints."""
    out = {}
    j = req('%s/course/api/v2/course_progress/%s/%s/default' % (BASE, COURSE, OPEN_ID))
    units = list(((j.get('rt') or {}).get('units') or {}).keys())
    for u in units:
        jj = req('%s/course/api/v2/course_progress/%s/%s/%s/default/' % (BASE, COURSE, u, OPEN_ID))
        for gid, leaf in ((jj.get('rt') or {}).get('leafs') or {}).items():
            st = leaf.get('state') or {}
            strat = leaf.get('strategies') or {}
            out[gid] = {
                'unit': u,
                'required': bool(strat.get('required')),
                'pass': int(st.get('pass') or 0) >= 1,
                'state': st.get('state'),
                'pct': st.get('score_pct'),
                'tab': leaf.get('tab_type'),
            }
    return out


def user_rows(gid):
    ts = int(time.time())
    return req('%s/api/mobile/user_module/%s/%s-%s' % (BASE, COURSE, gid, ts))


if __name__ == '__main__':
    mode, gid = sys.argv[1], sys.argv[2]
    if mode == 'state':
        print(json.dumps(state(gid), ensure_ascii=False))
    elif mode == 'seen':
        print('before', json.dumps(state(gid), ensure_ascii=False))
        r = submit(payload_mark_seen(gid))
        print('resp', json.dumps(r, ensure_ascii=False)[:600])
        time.sleep(2)
        print('after', json.dumps(state(gid), ensure_ascii=False))
