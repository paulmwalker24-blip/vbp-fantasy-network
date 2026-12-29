import concurrent.futures as cf
import datetime as dt
import importlib.util
import os, re
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

spec=importlib.util.spec_from_file_location("vbp14",Path(__file__).with_name("refresh-discord-round16-week14.py"))
v=importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
title="R5 · #9 Walker Texas Rangers vs #14 joetheschmoe"
marker="2026 Round 5 · FINAL"
teams=[
 (9,"Walker Texas Rangers","1338005036122279936",1,"997375605035347968",Decimal("131.20"),"1585057517304553674"),
 (14,"joetheschmoe","1338004997836640256",4,"471890047507886080",Decimal("148.83"),"1585057525701681282"),
]
losers=[("1338005075167035392",1,"398170998400102400",Decimal("116.88")),("1338005158071660544",7,"604903194249736192",Decimal("66.04"))]
def require(b,msg):
    if not b: raise RuntimeError(msg)
def points(row):
    return Decimal(str(row['custom_points'] if row.get('custom_points') is not None else row['points'])).quantize(Decimal('.01'))
def find_threads():
    active=v.d('/guilds/'+v.guild+'/threads/active')['threads']
    result=[t for t in active if t['parent_id']==v.forum]
    url='/channels/'+v.forum+'/threads/archived/public?limit=100'
    for _ in range(20):
        page=v.d(url)
        result+=page['threads']
        if not page.get('has_more'): return result
        require(bool(page['threads']),"Archived thread listing incomplete")
        cursor=page['threads'][-1]['thread_metadata']['archive_timestamp']
        url='/channels/'+v.forum+'/threads/archived/public?limit=100&before='+quote(cursor,safe='')
    raise RuntimeError("Archive listing exceeded limit; no writes")
def matchup(league,rid,owner,score,week):
    meta=v.sleeper('league/'+league)
    require(str(meta['season'])=='2026',"League season mismatch")
    rr=next(x for x in v.sleeper('league/'+league+'/rosters') if x['roster_id']==rid)
    require(rr['owner_id']==owner,"Roster owner mismatch")
    result=next(x for x in v.sleeper(f'league/{league}/matchups/16') if x['roster_id']==rid)
    require(points(result)==score,"Confirmed semifinal score has changed")
    m=next(x for x in v.sleeper(f'league/{league}/matchups/{week}') if x['roster_id']==rid)
    return meta,rr,m
def run():
    state=v.sleeper('state/nfl')
    require(state['season']=='2026' and state['season_type']=='regular' and int(state['week'])==17,"Week 17 not available")
    w=v.call(v.webhook); forum=v.d('/channels/'+v.forum)
    require(w['id']==v.webhook_id and w['channel_id']==v.forum and forum['id']==v.forum and forum['guild_id']==v.guild and forum['type']==15,"Wrong destination")
    tags=forum.get('available_tags',[])
    require(not (int(forum.get('flags',0)) & 16),"Forum requires tags; stop for review")
    found=[t for t in find_threads() if t['name']==title or all(name.lower() in t['name'].lower() for _,name,*_ in teams) or t['name'].lower().startswith('r5 ·')]
    require(not found,"Possible championship already exists: "+','.join(t['id'] for t in found))
    sides=[]
    for pos,name,league,rid,owner,score,sf in teams:
        t=v.d('/channels/'+sf)
        require(t['guild_id']==v.guild and t['parent_id']==v.forum,"Semifinal thread mismatch")
        require(name.lower() in t['name'].lower(),"Semifinal team mismatch")
        pg=v.d('/channels/'+sf+'/messages?limit=100')
        require(len(pg)<100,"Semifinal message listing incomplete")
        owned=[v.owner(sf,p['id']) for p in pg if p['id']!=sf and p.get('webhook_id')==v.webhook_id]
        matches=[p for p in owned if p.get('content','').startswith(f'## #{pos} {name}\n') and p.get('content','').splitlines()[-1].endswith(f'· roster {pos}')]
        require(len(matches)==1,"Missing/duplicate verified semifinal roster")
        p=v.owner(sf,matches[0]['id'])
        links=re.findall(r'\[View team in Sleeper\]\((https://sleeper\.com/leagues/\d+/team/\d+)\)',p['content'])
        require(links==[f'https://sleeper.com/leagues/{league}/team/{rid}'],"Semifinal roster link mismatch")
        seeding=[line for line in p['content'].splitlines() if ' · Original seed #' in line]
        require(len(seeding)==1,"Missing original seed metadata")
        sides.append((pos,name,league,rid,owner,score,seeding[0],links[0]))
    with cf.ThreadPoolExecutor(6) as pool:
        players_f=pool.submit(v.sleeper,'players/nfl')
        rows_f=pool.submit(v.call,'https://api.sleeper.app/projections/nfl/2026/17?season_type=regular')
        tasks=[pool.submit(matchup,l,r,o,s,17) for _,_,l,r,o,s,_,_ in sides]
        loss_tasks=[pool.submit(matchup,l,r,o,s,16) for l,r,o,s in losers]
        for f in loss_tasks: f.result()
        data=[t.result() for t in tasks]
        players=players_f.result(); rows=rows_f.result()
    require(len(players)>1000 and isinstance(rows,list) and len(rows)>100,"Week 17 player/projection data incomplete")
    proj={}
    for p in rows:
        if p.get('week')==17 and p.get('season')=='2026' and p.get('category')=='proj' and p.get('stats'):
            pid=str(p['player_id'])
            if pid not in proj or p.get('updated_at',0)>proj[pid].get('updated_at',0): proj[pid]=p
    require(len(proj)>100,"Week 17 projection rows incomplete")
    stamp=dt.datetime.now(dt.timezone.utc).strftime('%b %d, %H:%M UTC')
    def player(pid):
        p=players.get(pid,{})
        return v.clean(p.get('full_name') or (pid+' D/ST' if p.get('position')=='DEF' else pid))[:44]
    payloads=[]; scores=[]
    for side,(meta,r,m) in zip(sides,data):
        pos,name,league,rid,owner,score,seed,url=side
        slots=[s for s in meta['roster_positions'] if s not in ('BN','IR','TAXI')]
        starters=[str(p or '0') for p in m['starters']]
        require(len(slots)==len(starters) and slots,"Lineup slots mismatch")
        cfg=meta['scoring_settings']; total=0; missing=0
        body=[f'## #{pos} {name}',seed,f'[View team in Sleeper]({url})','','**WEEK 17 STARTERS · PROJECTED**']
        for slot,pid in zip(slots,starters):
            if pid=='0': body.append(f'{slot} | Empty slot'); continue
            if pid in proj:
                stats=proj[pid]['stats']
                est=sum(float(weight)*float(stats.get(k,0) or 0) for k,weight in cfg.items() if isinstance(weight,(int,float)))
                total+=est; out=f'{est:.2f}'
            else: missing+=1; out='no projection'
            body.append(f'{slot} | {player(pid)} · {out}')
        ir=[str(x) for x in (r.get('reserve') or [])]; taxi=[str(x) for x in (r.get('taxi') or [])]
        bench=[str(x) for x in (r.get('players') or []) if str(x) not in set(starters+ir+taxi)]
        for label,items in [('BENCH',bench),('IR',ir),('TAXI',taxi)]:
            if items: body.extend(['',f'**{label}**',', '.join(player(x) for x in items)])
        body.extend(['',f'-# Sleeper snapshot: {stamp}',f'-# {marker} · roster {pos}'])
        payloads.append('\n'.join(body))
        tail=f' ({missing} unavailable)' if missing else ''
        scores.append(f'**#{pos} {name}** · {points(m):.2f} scored · {total:.2f} proj.{tail}\nWeek 16: {score:.2f}')
        print('PREFLIGHT',pos,name,'projection',f'{total:.2f}','missing',missing,flush=True)
    intro='\n\n'.join(['## CHAMPIONSHIP · WEEK 17',*scores,'Champion: $1,380 · Runner-up: $500','Projections are estimates based on available Sleeper/RotoWire player projections scored with each division’s settings.',f'-# Fixed bracket · Sleeper snapshot: {stamp}\n-# {marker}'])
    payloads.insert(0,intro)
    require(all(0<len(s.encode('utf-16-le'))//2<=2000 for s in payloads),"Discord message limit exceeded")
    print("PREFLIGHT VERIFIED: exact forum, both semifinal winners and all four Week 16 scores; no duplicate championship, three valid messages.",flush=True)
    if os.environ.get('VBP_FINAL_PUBLISH')!='true':
        print("DRY RUN: no Discord changes",flush=True); return
    def body(content): return {'content':content,'embeds':[],'allowed_mentions':{'parse':[]},'flags':4}
    create=body(payloads[0]);create['thread_name']=title
    m=v.call(v.webhook+'?wait=true','POST',create)
    tid=m['channel_id']; mid=m['id']
    print('CREATED',tid,mid,flush=True)
    t=v.d('/channels/'+tid)
    require(t['name']==title and t['parent_id']==v.forum and t['guild_id']==v.guild and mid==tid,"Created thread check failed; do not retry")
    require(v.owner(tid,mid)['content']==payloads[0],"Starter readback failed; do not retry")
    ids=[mid]
    for content in payloads[1:]:
        m=v.call(v.webhook+'?wait=true&thread_id='+tid,'POST',body(content))
        ids.append(m['id']); print('CREATED ROSTER',m['id'],flush=True)
        require(v.owner(tid,m['id'])['content']==content,"Roster readback failed; do not retry")
    require(len(set(ids))==3,"Three distinct messages required")
    print("VERIFIED CHAMPIONSHIP https://discord.com/channels/"+v.guild+"/"+tid+" · three messages "+','.join(ids),flush=True)
if __name__=='__main__':
    try: run()
    except Exception as e:
        print('STOPPED: '+type(e).__name__+' '+str(e)[:250],flush=True)
        raise SystemExit(1) from None
