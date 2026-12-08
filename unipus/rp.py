"""Role-play / oral-state specific submitter."""
import json, re, sys, time
import sub as S
import solve


def strip(t):
    return re.sub('<[^>]+>', '', t or '').strip()


def child_text(ch):
    t = strip((ch.get('rule') or {}).get('text'))
    if t:
        return t
    for c in (ch.get('contents') or []):
        if c.get('text'):
            return strip(c['text'])
    return ''


def role_play_payload(gid):
    d, _ = solve.content(gid)
    m = d[0]
    c = json.loads(m['content']) if isinstance(m['content'], str) else m['content']
    chs = c.get('children') or []
    vals = [child_text(ch) or 'ok' for ch in chs]
    answer = json.dumps({'value': [], 'children': [{'value': [v], 'isDone': True} for v in vals],
                         'progress': {}, 'record': {'url': ''}})
    role = 'A'
    for ch in chs:
        r = (ch.get('role') or {}).get('value')
        if r:
            role = r
            break
    judge = {
        'role': role,
        'specific_scores': None,
        'payloads': [{'url': ''}],
        'versions': S.versions(),
        'question_type': c.get('type'),
        'reply_type': c.get('replyType'),
    }
    return {
        'quesDatas': [{'instanceId': str(m['id']), 'answer': answer,
                       'context': '{"state":"submitted"}', 'contextVersion': 1, 'answerVersion': 1}],
        'groupId': gid,
        'isCompleted': [True],
        'thirdPartyJudges': json.dumps([judge], ensure_ascii=False),
        'submitType': 1,
        'hideLoading': False,
        'associationGroupId': '',
        'courseId': S.COURSE,
        'openId': S.OPEN_ID,
        'version': 'default',
    }


if __name__ == '__main__':
    gid = sys.argv[1]
    go = '--go' in sys.argv
    p = role_play_payload(gid)
    if go:
        print(json.dumps(S.submit(p), ensure_ascii=False)[:400])
        time.sleep(8)
        print(json.dumps(S.state(gid), ensure_ascii=False))
    else:
        print(json.dumps(p, ensure_ascii=False)[:900])
