import concurrent.futures as cf
import datetime as dt
import json, os, re, time
from pathlib import Path
from decimal import Decimal
from urllib import request, error

forum='1569380664799920278'
guild='1362524156465385674'
webhook_id='1569381246000304339'
base='https://discord.com/api/v10'
bot=os.environ['DISCORD_BOT_TOKEN']
webhook=os.environ['DISCORD_WEBHOOK_REDRAFT_BRACKET_PLAYOFFS']
assert bot and re.fullmatch(r'https://discord\.com/api(?:/v\d+)?/webhooks/'+webhook_id+r'/[A-Za-z0-9_-]+',webhook)
pairs=[[1,16,"1579909187608117350"],[4,13,"1579909198223769781"],[5,12,"1579909207111630981"],[8,9,"1579909214250475521"],[6,11,"1579909226237526140"],[3,14,"1579909234567418038"],[7,10,"1579909245263159386"],[2,15,"1579909262103150774"]]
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

def clean(value):
    return re.sub(r'[\x00-\x1f\x7f*_~`>|@\[\]]', ' ', str(value or '')).strip()

def owner(tid, mid):
    row=call(f'{webhook}/messages/{mid}?thread_id={tid}')
    assert row['channel_id']==tid and row['id']==mid
    assert row.get('webhook_id')==webhook_id
    return row

def inputs():
    w=call(webhook)
    assert w['id']==webhook_id and w['channel_id']==forum
    f=d('/channels/'+forum)
    assert f['id']==forum and f['guild_id']==guild and f['type']==15
    print('Verified existing forum and webhook.',flush=True)
    prior=json.loads(Path(os.environ['VBP_ROUND16_STATE']).read_text())
    assert prior['forum']==forum and prior['week']==14 and len(prior['round2'])==8
    all_threads=[]
    for a,b,tid in pairs:
        print(f'Checking existing matchup {a}v{b}.',flush=True)
        thread=d('/channels/'+tid)
        assert thread['id']==tid and thread['parent_id']==forum and thread['guild_id']==guild and thread['type']==11
        assert not thread['thread_metadata'].get('locked'), 'A Round of 16 thread is locked; no changes made.'
        marker=f'2026 Round 2 · {a}v{b}'
        intro=owner(tid,tid)
        assert intro['content'].splitlines()[-1]=='-# '+marker
        saved=prior['round2'][str(a)]
        assert saved['positions']==[a,b] and saved['threadId']==tid and saved['messageId']==tid
        mids=saved['teamMessageIds']
        assert len(mids)==2 and len(set(mids))==2 and all(mid.isdecimal() and mid!=tid for mid in mids)
        roster_posts=[]
        for pos,mid in zip((a,b),mids):
            m=owner(tid,mid)
            assert m['content'].splitlines()[-1:]==['-# '+marker+' · roster '+str(pos)], f'Roster marker did not match saved position {pos}.'
            lines=m['content'].splitlines()
            assert lines[0].startswith(f'## #{pos} ')
            name=lines[0][len(f'## #{pos} '):]
            team_links=re.findall(r'\[View team in Sleeper\]\((https://sleeper\.com/leagues/(\d+)/team/(\d+))\)',m['content'])
            assert len(team_links)==1, f'Expected one Sleeper team link for position {pos}.'
            link=team_links[0]
            divseeds=[s for s in lines if ' · Original seed #' in s]
            assert len(divseeds)==1, f'Expected bracket metadata for position {pos}.'
            divseed=divseeds[0]
            roster_posts.append((pos,name,divseed,link,m))
        first,second=roster_posts
        assert thread['name']==f'R2 · #{a} {first[1]} vs #{b} {second[1]}'
        all_threads.append((marker,thread,intro,roster_posts))
    assert len({(t[3][1],t[3][2]) for _,_,_,ts in all_threads for t in ts})==16
    return all_threads

def snapshot(league):
    meta=sleeper(f'league/{league}')
    assert str(meta.get('season'))=='2026'
    return (meta,{str(x['roster_id']):x for x in sleeper(f'league/{league}/rosters')},
            {str(x['roster_id']):x for x in sleeper(f'league/{league}/matchups/14')})

def prepare(threads):
    leagues=sorted({t[3][1] for _,_,_,ts in threads for t in ts})
    assert len(leagues)<=5
    with cf.ThreadPoolExecutor(max_workers=6) as pool:
        fp=pool.submit(sleeper,'players/nfl')
        data=dict(zip(leagues,pool.map(snapshot,leagues)))
        players=fp.result()
    assert len(players)>1000
    stamp=(os.environ.get('VBP_SNAPSHOT_TIME') or dt.datetime.now(dt.timezone.utc).strftime('%b %d, %H:%M UTC'))
    def player(pid):
        record=players.get(pid,{})
        name=record.get('full_name') or ' '.join(str(record.get(k) or '') for k in ('first_name','last_name')).strip() or f'Player {pid}'
        if record.get('position')=='DEF': name=(record.get('team') or pid)+' D/ST'
        return clean(name)[:42]
    def unique(xs):
        return list(dict.fromkeys(str(x) for x in (xs or []) if x and str(x)!='0'))
    def points(x):
        q=Decimal(str(x))
        assert q.is_finite()
        return format(q.quantize(Decimal('.01')),'.2f')
    out=[]
    for marker,thread,intro,ts in threads:
        scorelines=[]; updates=[]; total=0
        for pos,name,divseed,(url,league,rid),old in ts:
            meta,current,weekly=data[league]
            r,m=current[rid],weekly[rid]
            assert r.get('owner_id') and isinstance(m.get('starters'),list)
            score=points(m['custom_points'] if m.get('custom_points') is not None else m['points'])
            total+=1
            scorelines.append(f'**#{pos} {name}** - **{score}**')
            starters=[str(x or '0') for x in m['starters']]
            slots=[x for x in meta.get('roster_positions',[]) if x not in ('BN','IR','TAXI')]
            assert slots and len(starters)==len(slots), 'Sleeper lineup slot count differs; no edits.'
            ir,taxi=unique(r.get('reserve')),unique(r.get('taxi'))
            bench=[x for x in unique(r.get('players')) if x not in set(starters+ir+taxi)]
            lines=[f'## #{pos} {name}',divseed,f'[View team in Sleeper]({url})','','**WEEK 14 STARTERS**']
            lines.extend(f'{slot} | '+ (player(pid) if pid!='0' else 'Empty slot') for slot,pid in zip(slots,starters))
            for label,parts in [('BENCH (current)',bench),('IR (current)',ir),('TAXI (current)',taxi)]:
                if parts: lines.extend(['',f'**{label}**',*(player(pid) for pid in parts)])
            lines.extend(['',f'-# Sleeper snapshot: {stamp}',f'-# {marker} · roster {pos}'])
            text='\n'.join(lines)
            assert len(text.encode('utf-16-le'))//2<=2000, 'Roster message exceeds Discord limit; no edits.'
            updates.append((old,text))
        assert total==2
        scoretext='\n\n'.join(['## SCORE · WEEK 14',*scorelines,
            f'-# Round of 16 · Reseeded bracket positions · Sleeper snapshot: {stamp}\n-# {marker}'])
        out.append((thread,updates+[(intro,scoretext)],scorelines))
    assert len(out)==8 and sum(len(x[1]) for x in out)==24
    return out

def apply(plans):
    for thread,edits,scorelines in plans:
        tid=thread['id']
        archived=thread['thread_metadata'].get('archived')
        if archived:
            d('/channels/'+tid,'PATCH',{'archived':False})
        try:
            for old,want in edits:
                mid=old['id']
                assert owner(tid,mid)['content']==old['content'], 'Message changed after preflight; stopping.'
                call(f'{webhook}/messages/{mid}?thread_id={tid}','PATCH',
                     {'content':want,'embeds':[],'allowed_mentions':{'parse':[]},'flags':4})
                assert owner(tid,mid)['content']==want, 'Discord readback mismatch.'
                time.sleep(.25)
        finally:
            if archived:
                d('/channels/'+tid,'PATCH',{'archived':True})
        print('VERIFIED WEEK 14 THREAD '+tid+' | '+' | '.join(scorelines),flush=True)

if __name__=='__main__':
    try:
        nfl=sleeper('state/nfl')
        assert nfl['season']=='2026' and nfl['season_type']=='regular' and int(nfl['week'])>=14
        print('Week 14 is available from Sleeper.',flush=True)
        existing=inputs()
        print('Confirmed existing Discord destinations; preparing Sleeper lineups.',flush=True)
        plans=prepare(existing)
        print('PREFLIGHT OK: 8 existing Round of 16 threads, 16 Week 14 lineups, 24 existing messages.',flush=True)
        if os.environ.get('VBP_ROUND16_DRY_RUN','').lower()=='true':
            print('DRY RUN: 8 existing threads and all 24 messages validated; Discord unchanged.',flush=True)
        else:
            apply(plans)
            print('DONE: 8 threads and 24 messages verified; zero posts created.',flush=True)
    except Exception as e:
        print(f'Stopped: {type(e).__name__}: '+(str(e) if isinstance(e,(AssertionError,RuntimeError)) else 'see readback progress; no credential data logged'),flush=True)
        raise SystemExit(1)
