import concurrent.futures as cf
import datetime as dt
import json, os, pathlib, re, sys, time
from decimal import Decimal
from urllib import request, error, parse

forum='1569380664799920278'
guild='1362524156465385674'
overview='1569381739518886020'
base='https://discord.com/api/v10'
bot=os.environ['DISCORD_BOT_TOKEN']
webhook=os.environ['DISCORD_WEBHOOK_REDRAFT_BRACKET_PLAYOFFS']
assert bot and re.fullmatch(r'https://discord\.com/api(?:/v\d+)?/webhooks/\d+/[A-Za-z0-9_-]+',webhook)
state=json.loads(pathlib.Path('data/discord-bracket-matchups-state.json').read_text(encoding='utf-8-sig'))
field=json.loads(pathlib.Path('data/bracket-playoff-field-2026.json').read_text(encoding='utf-8-sig'))
g,=[x for x in field['groups'] if x['groupId']=='BRACKET-2026-1']
assert field['playoffFieldLocked'] and len(g['week13']['mainRound'])==15
matches=g['week13']['mainRound']+[g['week13']['wildCardPlayIn']]
keys=[f"2026-round1-{m['homeSeed']}-{m['awaySeed']}" for m in matches]
assert state['channelId']==forum and set(keys)==set(state['posts']) and len({p['threadId'] for p in state['posts'].values()})==16
assert all(len(p['teamMessageIds'])==2 and not p.get('obsoleteMessageIds') for p in state['posts'].values())
for s in [overview]+[str(v) for p in state['posts'].values() for v in [p['threadId'],p['messageId'],*p['teamMessageIds']]]:
    assert s.isdigit()

def call(url, method='GET', payload=None, auth=False):
    data=None if payload is None else json.dumps(payload).encode()
    headers={'User-Agent':'DiscordBot (https://github.com/paulmwalker24-blip/vbp-fantasy-network, 1.0)'}
    if auth: headers['Authorization']='Bot '+bot
    if data is not None: headers['Content-Type']='application/json'
    for attempt in range(5):
        try:
            with request.urlopen(request.Request(url,data=data,headers=headers,method=method),timeout=25) as r:
                raw=r.read()
                return json.loads(raw) if raw else {}
        except error.HTTPError as e:
            if e.code==429 and attempt<4:
                try: delay=float(json.loads(e.read()).get('retry_after',3))
                except ValueError: delay=3
                if delay<=55:
                    time.sleep(delay+0.5)
                    continue
            if method=='GET' and e.code>=500 and attempt<2:
                time.sleep(2)
                continue
            raise RuntimeError(f'{method} failed HTTP {e.code}; verify live state before retrying.') from None
        except (TimeoutError,error.URLError):
            if method=='GET' and attempt<2:
                time.sleep(2)
                continue
            raise RuntimeError(f'{method} response unavailable; verify live state before retrying.') from None
    raise RuntimeError('Retry limit reached')
def d(path,method='GET',payload=None): return call(base+path,method,payload,True)
def sleeper(path): return call('https://api.sleeper.app/v1/'+path)
def get_scores():
    ids={m[k]['sleeperLeagueId'] for m in matches for k in ['homeTeam','awayTeam']}
    with cf.ThreadPoolExecutor(max_workers=6) as e:
        rows=dict(zip(ids,e.map(lambda i:sleeper(f'league/{i}/matchups/13'),ids)))
    def team(t,seed):
        row,=[r for r in rows[t['sleeperLeagueId']] if r['roster_id']==t['rosterId']]
        assert row.get('custom_points') is None and row.get('points') is not None
        score=Decimal(str(row['points'])).quantize(Decimal('.01'))
        assert score.is_finite()
        name=re.sub(r'[\r\n*_~\x60>|@]', ' ', t['teamName'] or t['displayName']).strip()
        if len(name)>40: name=name[:37]+'...'
        return dict(name=name,seed=seed,score=str(score),league=t['sleeperLeagueId'],roster=t['rosterId'],division=t['localLeagueName'])
    scored=[]
    for k,m in zip(keys,matches):
        pair=[team(m[side+'Team'],m[side+'Seed']) for side in ['home','away']]
        a,b=[Decimal(t['score']) for t in pair]
        assert a!=b, 'Week 13 contains a tie; commissioner ruling required.'
        scored.append((k,pair,pair[0 if a>b else 1]))
    return scored

def thread_meta(tid):
    m=d('/channels/'+tid)
    assert m['id']==tid and m['parent_id']==forum and m['guild_id']==guild and m['type']==11
    return m
def marker(s): return '-# '+s
def existing_threads():
    a=d(f'/guilds/{guild}/threads/active')['threads']
    archived=[]
    query='?limit=100'
    for _ in range(15):
        page=d(f'/channels/{forum}/threads/archived/public'+query)
        archived+=page['threads']
        if not page.get('has_more'): break
        query='?'+parse.urlencode({'limit':100,'before':page['threads'][-1]['thread_metadata']['archive_timestamp']})
    else: raise RuntimeError('Could not exhaust playoff forum thread inventory')
    return [t for t in a+archived if t.get('parent_id')==forum]
def content(s):
    return dict(username='VBP Bracket Playoffs',content=s,embeds=[],allowed_mentions={'parse':[]},flags=4)
def read_owner(tid,mid):
    return call(f'{webhook}/messages/{mid}?thread_id={tid}')
def verify(tid,mid,want):
    got=read_owner(tid,mid)
    assert got['content']==want and got['channel_id']==tid
def update(tid,mid,want):
    call(f'{webhook}/messages/{mid}?thread_id={tid}','PATCH',content(want))
    verify(tid,mid,want)
def reply_once(tid,want,key):
    msgs=d(f'/channels/{tid}/messages?limit=100')
    matching=[m for m in msgs if m.get('webhook_id')==state['webhookId'] and marker(key) in m.get('content','')]
    assert len(matching)<=1
    if matching:
        mid=matching[0]['id']
        if matching[0]['content']!=want: update(tid,mid,want)
        else: verify(tid,mid,want)
    else:
        response=call(f'{webhook}?wait=true&thread_id={tid}','POST',content(want))
        mid=response['id']
        verify(tid,mid,want)
    return mid

nfl=sleeper('state/nfl')
assert nfl['season']=='2026' and nfl['season_type']=='regular' and int(nfl['week'])>=14
scores=get_scores()
winners=sorted([x[2] for x in scores[:-1]],key=lambda x:x['seed'])
winners.insert(8,scores[-1][2])
pairs=[(i,17-i,winners[i-1],winners[16-i]) for i in [1,4,5,8,6,3,7,2]]
titles={f"R2 · #{i} {a['name']} vs #{j} {b['name']}" for i,j,a,b in pairs}
assert len(titles)==8 and max(map(len,titles))<=100
if sys.argv[1]=='check':
    wh=call(webhook)
    f=d('/channels/'+forum)
    assert wh['channel_id']==forum and wh['id']==state['webhookId']
    assert f['type']==15 and f['guild_id']==guild
    for p in state['posts'].values():
        meta=thread_meta(p['threadId'])
        assert not meta['thread_metadata'].get('locked')
    thread_meta(overview)
    inv=existing_threads()
    for i,j,a,b in pairs:
        name=f"R2 · #{i} {a['name']} vs #{j} {b['name']}"
        suspects=[x for x in inv if a['name'].casefold() in x['name'].casefold() and b['name'].casefold() in x['name'].casefold() and x['id'] not in {p['threadId'] for p in state['posts'].values()}]
        assert all(x['name']==name for x in suspects) and len(suspects)<=1, 'A possible existing Round 2 thread needs review.'
        print(f"Bracket {i}v{j}: {a['name']} vs {b['name']}",flush=True)
    pathlib.Path('/tmp/vbp-week13-snapshot.json').write_text(json.dumps(scores))
    print('Preflight verified all 16 prior threads and eight planned matchups.',flush=True)
    sys.exit()
assert sys.argv[1]=='publish'
assert json.loads(pathlib.Path('/tmp/vbp-week13-snapshot.json').read_text())==json.loads(json.dumps(scores)), 'Sleeper scores changed during refresh; no advancement posted.'
inventory=existing_threads()
existing={t['name']:t for t in inventory if t['name'] in titles}
assert sum(t['name'] in titles for t in inventory)==len(existing)
out={'week':14,'forum':forum,'round1':{},'round2':{}}
for k,pair,w in scores:
    rec=state['posts'][k]
    tid,mid=rec['threadId'],rec['messageId']
    rows=[f"**#{t['seed']} {t['name']}** - {t['score']}" for t in pair]
    label='Wild Card Play-In' if k.endswith('31-32') else 'Round 1'
    score_line='\n\n'.join(rows)
    old=read_owner(tid,mid)['content']
    # Ensure the standard refresh landed both scores before marking final.
    assert all(line in old for line in rows)
    result=f"**Advanced:** #{w['seed']} {w['name']}"
    final=f"## SCORE · FINAL\n\n{score_line}\n\n{result}\n\n-# Week 13 · {label} · Completed"
    update(tid,mid,final)
    key=f'2026 Week 13 · {label} completion'
    status=f"**Week 13 {label} complete**\n{score_line}\n\n{result}\n\n{marker(key)}"
    final_id=reply_once(tid,status,key)
    out['round1'][k]={'threadId':tid,'scoreMessageId':mid,'finalMessageId':final_id}
    print(f'VERIFIED WEEK 13 COMPLETE {tid} {final_id}',flush=True)
for i,j,a,b in pairs:
    name=f"R2 · #{i} {a['name']} vs #{j} {b['name']}"
    key=f'2026 Round 2 · {i}v{j}'
    start=f"## SCORE · WEEK 14\n\n**#{i} {a['name']}** - --\n\n**#{j} {b['name']}** - --\n\n-# Round of 16 · Reseeded bracket positions · Scores pending\n{marker(key)}"
    if name in existing:
        meta=existing[name]
        tid=meta['id']
        mid=tid
        assert marker(key) in read_owner(tid,mid)['content']
        if meta['thread_metadata'].get('archived'):
            assert not meta['thread_metadata'].get('locked')
            d('/channels/'+tid,'PATCH',{'archived':False})
    else:
        response=call(webhook+'?wait=true','POST',dict(content(start),thread_name=name))
        tid,mid=response['channel_id'],response['id']
    assert thread_meta(tid)['name']==name
    verify(tid,mid,start)
    teams=[]
    for seed,t in [(i,a),(j,b)]:
        rk=f'{key} · roster {seed}'
        rt=f"## #{seed} {t['name']}\n{t['division']} · Original seed #{t['seed']}\n[View team in Sleeper](https://sleeper.com/leagues/{t['league']}/team/{t['roster']})\n\n{marker(rk)}"
        teams.append(reply_once(tid,rt,rk))
    out['round2'][str(i)]={'threadId':tid,'messageId':mid,'teamMessageIds':teams,'positions':[i,j],'originalSeeds':[a['seed'],b['seed']]}
    print(f'VERIFIED WEEK 14 MATCHUP {i}v{j} {tid}',flush=True)
refs='\n'.join(f"**{i} vs. {j}**: <#{out['round2'][str(i)]['threadId']}>" for i,j,a,b in pairs)
over=f"## Round 1 complete · Round of 16\n\nThe 15 Round 1 winners were reordered by original seed. The Wild Card winner slots in at #9 and faces #8. This is the only reseed; the bracket stays fixed after this.\n\n{refs}\n\n{marker('2026 Round of 16 handoff')}"
out['overviewMessageId']=reply_once(overview,over,'2026 Round of 16 handoff')
pathlib.Path('vbp-week14-discord-state.json').write_text(json.dumps(out,indent=2)+'\n')
print('VERIFIED ALL 16 WEEK 13 COMPLETIONS, 8 ROUND 2 THREADS AND OVERVIEW '+out['overviewMessageId'],flush=True)
