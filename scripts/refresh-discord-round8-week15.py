import concurrent.futures as cf
import datetime as dt
import importlib.util
import os, re
from decimal import Decimal
from pathlib import Path

spec=importlib.util.spec_from_file_location("vbp14",Path(__file__).with_name("refresh-discord-round16-week14.py"))
v=importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
QF=[(1,9),(4,12),(6,14),(7,15)]
SF=[(9,4),(14,7)]
names={1:'geno311',9:'Walker Texas Rangers',4:'MossMoons84',12:'DSnyder5',6:'iMystery',14:'joetheschmoe',7:'Imperialsalsa23',15:'Flavatown Boozehounds'}

def points(row):
    return Decimal(str(row['custom_points'] if row.get('custom_points') is not None else row['points']))
def season(league):
    return v.sleeper('league/'+league),{x['roster_id']:x for x in v.sleeper(f'league/{league}/rosters')},{x['roster_id']:x for x in v.sleeper(f'league/{league}/matchups/16')},{x['roster_id']:x for x in v.sleeper(f'league/{league}/matchups/14')},{x['roster_id']:x for x in v.sleeper(f'league/{league}/matchups/15')}
def posts(path):
    pg=v.d(path+'?limit=100')
    assert len(pg)<100,'Message listing incomplete'
    return pg
def existing():
    out=v.d('/guilds/'+v.guild+'/threads/active')['threads']
    url='/channels/'+v.forum+'/threads/archived/public?limit=100'
    for _ in range(10):
        page=v.d(url); out+=page['threads']
        if not page.get('has_more'): break
        url='/channels/'+v.forum+'/threads/archived/public?limit=100&before='+__import__('urllib.parse',fromlist=['quote']).quote(page['threads'][-1]['thread_metadata']['archive_timestamp'],safe='')
    else: raise RuntimeError('Cannot confirm whether duplicate threads exist')
    return {x['id']:x for x in out if x['parent_id']==v.forum}

def run():
    nfl=v.sleeper('state/nfl')
    assert nfl['season']=='2026' and nfl['season_type']=='regular' and int(nfl['week'])==16
    prior=v.inputs()
    leagues=sorted({x[3][1] for _,_,_,ts in prior for x in ts})
    with cf.ThreadPoolExecutor(8) as pool:
        players=pool.submit(v.sleeper,'players/nfl')
        projections=pool.submit(v.call,'https://api.sleeper.app/projections/nfl/2026/16?season_type=regular')
        sources=dict(zip(leagues,pool.map(season,leagues)))
        players=players.result(); rows=projections.result()
    assert len(players)>1000 and len(rows)>100
    proj={}
    for p in rows:
        if p.get('week')!=16 or p.get('season')!='2026' or p.get('category')!='proj' or not p.get('stats'):continue
        pid=str(p['player_id'])
        if pid not in proj or p.get('updated_at',0)>proj[pid].get('updated_at',0):proj[pid]=p
    def player(pid):
        p=players.get(pid,{})
        return v.clean(p.get('full_name') or (pid+' D/ST' if p.get('position')=='DEF' else pid))[:44]
    winners={}
    for _,_,_,ts in prior:
        contenders=[]
        for pos,name,divseed,(link,league,rid),_ in ts:
            rid=int(rid); score=points(sources[league][3][rid])
            contenders.append((score,pos,name,divseed,link,league,rid))
        assert contenders[0][0]!=contenders[1][0],'Week 14 tie requires review'
        best=max(contenders);winners[best[1]]=best
    assert {p:r[2] for p,r in winners.items()}==names,'Week 14 winners differ from approved bracket'
    expected_threads=['1582442119811833967','1582442131522453547','1582442144449302720','1582442154729537656']
    confirmed={1:Decimal('92.60'),9:Decimal('141.75'),4:Decimal('140.48'),12:Decimal('107.40'),6:Decimal('96.23'),14:Decimal('109.93'),7:Decimal('130.93'),15:Decimal('126.39')}
    finalists={}
    for i,((a,b),tid) in enumerate(zip(QF,expected_threads),1):
        t=v.d('/channels/'+tid)
        assert t['id']==tid and t['parent_id']==v.forum and t['guild_id']==v.guild
        old=v.owner(tid,tid)['content']
        assert old.startswith('## ROUND OF 8 · WEEK 15 · FINAL') and old.splitlines()[-1]==f'-# 2026 Round 3 · QF{i}'
        for pos in (a,b):
            _,_,name,_,_,league,rid=winners[pos]
            assert points(sources[league][4][rid])==confirmed[pos], 'Week 15 score changed since closeout'
            assert f'**#{pos} {name} — {confirmed[pos]:.2f}**' in old
        winner=a if confirmed[a]>confirmed[b] else b
        assert f'**Winner: #{winner} {names[winner]}**' in old
        finalists[winner]=(confirmed[winner],*winners[winner][1:])
    assert set(finalists)=={9,4,14,7}
    winners=finalists
    refresh=False
    threads=existing()
    stamp=dt.datetime.now(dt.timezone.utc).strftime('%b %d, %H:%M UTC')
    def roster(pos,marker):
        score,_,name,divseed,url,league,rid=winners[pos]
        meta,rosters,week,_,_=sources[league]; r,m=rosters[rid],week[rid]
        assert str(meta['season'])=='2026' and r.get('owner_id')
        slots=[s for s in meta['roster_positions'] if s not in ('BN','IR','TAXI')]
        starters=[str(x or '0') for x in m['starters']]
        assert len(slots)==len(starters) and slots
        cfg=meta['scoring_settings']
        total=0; missing=0
        body=[f'## #{pos} {name}',divseed,f'[View team in Sleeper]({url})','', '**WEEK 16 STARTERS · PROJECTED**']
        for slot,pid in zip(slots,starters):
            if pid=='0':
                body.append(f'{slot} | Empty slot');continue
            data=proj.get(pid)
            if data:
                stats=data['stats']
                est=sum(float(weight)*float(stats.get(k,0) or 0) for k,weight in cfg.items() if isinstance(weight,(int,float)))
                total+=est; out=f'{est:.2f}'
            else:
                missing+=1;out='no projection'
            body.append(f'{slot} | {player(pid)} · {out}')
        ir=[str(x) for x in (r.get('reserve') or [])]
        taxi=[str(x) for x in (r.get('taxi') or [])]
        bench=[str(x) for x in (r.get('players') or []) if str(x) not in set(starters+ir+taxi)]
        for label,items in [('BENCH',bench),('IR',ir),('TAXI',taxi)]:
            if items:body.extend(['',f'**{label}**',', '.join(player(x) for x in items)])
        body.extend(['',f'-# Sleeper snapshot: {stamp}',f'-# {marker} · roster {pos}'])
        return (score,points(m),total,missing,'\n'.join(body))
    plans=[]
    for i,(a,b) in enumerate(SF,1):
        marker=f'2026 Round 4 · SF{i}'
        title=f'R4 · #{a} {names[a]} vs #{b} {names[b]}'
        ra,rb=roster(a,marker),roster(b,marker)
        def scoreline(seed,rr):
            old,current,total,missing,_=rr
            tail=f' ({missing} unavailable)' if missing else ''
            return f'**#{seed} {names[seed]}** · {current:.2f} scored · {total:.2f} proj.{tail}\nWeek 15: {old:.2f}'
        intro='\n\n'.join(['## FINAL FOUR · WEEK 16',scoreline(a,ra),scoreline(b,rb),'Projections are estimates based on available Sleeper/RotoWire player projections scored with each division’s settings.',f'-# Fixed bracket · Sleeper snapshot: {stamp}\n-# {marker}'])
        payloads=[intro,ra[-1],rb[-1]]
        assert all(len(s.encode('utf-16-le'))//2<=2000 for s in payloads)
        found=[x for x in threads.values() if x['name']==title or ('semifinal' in x['name'].lower() or 'final four' in x['name'].lower() or x['name'].startswith('R4')) and all(names[p].lower() in x['name'].lower() for p in (a,b))]
        assert len(found)<=1,'Duplicate candidates; no writes'
        if refresh:
            assert len(found)==1 and found[0]['id']==expected_threads[i-1],'Pinned quarterfinal thread missing or moved'
        known={}
        if found:
            t=found[0]; assert not t['thread_metadata'].get('locked')
            starter=v.owner(t['id'],t['id'])
            assert starter.get('content','').splitlines()[-1:]==payloads[0].splitlines()[-1:], 'Pinned quarterfinal starter marker differs'
            known[0]=starter
            for summary in posts('/channels/'+t['id']+'/messages'):
                if summary['id']==starter['id'] or summary.get('webhook_id')!=v.webhook_id:
                    continue
                message=v.owner(t['id'],summary['id'])
                for n,s in list(enumerate(payloads))[1:]:
                    if message.get('content','').splitlines()[-1:]==s.splitlines()[-1:]:
                        assert n not in known and message.get('webhook_id')==v.webhook_id
                        known[n]=message
            assert 0 in known,'Existing semifinal thread is not owned by the playoff publisher'
            if refresh:
                assert set(known)=={0,1,2},'Missing an existing quarterfinal message; no scheduled writes'
        plans.append((i,title,found[0] if found else None,payloads,known))
        print('PREFLIGHT',title,f'{ra[2]:.2f} vs {rb[2]:.2f}', 'missing projection counts',ra[3],rb[3],flush=True)
    if os.environ.get('VBP_QF_PUBLISH')!='true':
        print('DRY RUN VERIFIED · two semifinals · no Discord changes')
        return
    def stable(s):
        return '\n'.join(x.split(' · Sleeper snapshot:')[0] for x in s.splitlines() if not x.startswith('-# Sleeper snapshot:'))
    for i,title,thread,payloads,known in plans:
        def body(s):return {'content':s,'embeds':[],'allowed_mentions':{'parse':[]},'flags':4}
        if thread:
            tid=thread['id']
            unchanged=refresh and all(stable(known[n]['content'])==stable(s) for n,s in enumerate(payloads))
            if unchanged:
                print(f'VERIFIED SF{i} unchanged https://discord.com/channels/{v.guild}/{tid}',flush=True)
                continue
            if thread['thread_metadata'].get('archived'):
                assert not refresh,'Quarterfinal is archived; scheduled refresh will not reopen it'
                v.d('/channels/'+tid,'PATCH',{'archived':False})
        else:
            msg=v.call(v.webhook+'?wait=true','POST',dict(body(payloads[0]),thread_name=title))
            tid=msg['channel_id']; known[0]=msg
        for idx,s in enumerate(payloads):
            old=known.get(idx)
            if old:
                if refresh and stable(old['content'])==stable(s): continue
                msg=old if old.get('content')==s else v.call(f'{v.webhook}/messages/{old["id"]}?thread_id={tid}','PATCH',body(s))
            else:
                msg=v.call(f'{v.webhook}?wait=true&thread_id={tid}','POST',body(s))
            assert v.owner(tid,msg['id'])['content']==s
        th=v.d('/channels/'+tid)
        assert th['parent_id']==v.forum and th['guild_id']==v.guild
        print(f'VERIFIED QF{i} https://discord.com/channels/{v.guild}/{tid} {title}',flush=True)
    print('DONE: two semifinal threads and six messages verified',flush=True)

if __name__=='__main__':
    try:run()
    except Exception as e:
        print('STOPPED: '+type(e).__name__+' '+str(e)[:250],flush=True)
        raise SystemExit(1) from None
