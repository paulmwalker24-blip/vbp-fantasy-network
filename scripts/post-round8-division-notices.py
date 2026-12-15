import importlib.util
import os, re
from pathlib import Path
from decimal import Decimal
spec=importlib.util.spec_from_file_location("v",Path(__file__).with_name("refresh-discord-round16-week14.py"))
v=importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
divs={
 'Titan':'1338004997836640256','Apex':'1338005036122279936','Iron':'1338005075167035392',
 'Vanguard':'1338005113482022912','Dominion':'1338005158071660544'}
expected={1:'geno311',9:'Walker Texas Rangers',4:'MossMoons84',12:'DSnyder5',6:'iMystery',14:'joetheschmoe',7:'Imperialsalsa23',15:'Flavatown Boozehounds'}
qfs=[((1,9),'1582442119811833967'),((4,12),'1582442131522453547'),((6,14),'1582442144449302720'),((7,15),'1582442154729537656')]
links={p:f'https://discord.com/channels/{v.guild}/{tid}' for pair,tid in qfs for p in pair}
opp={a:b for pair,_ in qfs for a,b in (pair,pair[::-1])}
matches={}
for name,lid in divs.items():
    league=v.sleeper('league/'+lid)
    assert str(league['season'])=='2026' and name.lower() in league['name'].lower()
    matches[lid]={str(row['roster_id']):row for row in v.sleeper(f'league/{lid}/matchups/14')}
win={};lose={}
for _,_,_,ts in v.inputs():
    rows=[]
    for seed,name,_,(_,lid,rid),_ in ts:
        row=matches[lid][rid]
        value=Decimal(str(row['custom_points'] if row.get('custom_points') is not None else row['points']))
        rows.append((value,seed,name,lid))
    rows.sort()
    assert rows[0][0]!=rows[1][0]
    lose[rows[0][1]]=rows[0]
    win[rows[1][1]]=rows[1]
assert {k:r[2] for k,r in win.items()}==expected and len(lose)==8
for _,tid in qfs:
    t=v.d('/channels/'+tid)
    assert t['parent_id']==v.forum and t['guild_id']==v.guild
channels=v.d('/guilds/'+v.guild+'/channels')
by_id={x['id']:x for x in channels}
for c in channels:
    print('INVENTORY',c['id'],c['type'],c.get('parent_id'),c['name'],flush=True)
for c in v.d('/guilds/'+v.guild+'/threads/active')['threads']:
    if not c['thread_metadata'].get('archived'):
        print('ACTIVE',c['id'],c['type'],c.get('parent_id'),c['name'],flush=True)
mapping=os.environ.get('VBP_DIVISION_CHANNELS','').strip()
for x in channels:
    n=x.get('name','')
    parent=by_id.get(x.get('parent_id'),{}).get('name','')
    if x['type'] in (0,5,4,15) and any(re.search(r'\b'+name.lower()+r'\b', (n+' '+parent).lower().replace('_',' ')) for name in divs):
        print('CHANNEL',x['id'],x['type'],parent,'/',n,flush=True)
requests=[]
me=v.d('/users/@me')['id']
for i,(division,lid) in enumerate(divs.items()):
    winners=[r for r in win.values() if r[3]==lid]
    losers=[r for r in lose.values() if r[3]==lid]
    parts=[f'## {division} | Round of 8']
    if winners:
        parts += ['Congrats to the teams moving on to the final eight!']
        parts += [f'- **#{p} {name}** vs. #{opp[p]} {expected[opp[p]]} • [Matchup, projections & rosters](<{links[p]}>)' for _,p,name,_ in sorted(winners,key=lambda r:r[1])]
    else:
        parts += ['No teams from this division advanced to the final eight.']
    if losers:
        parts += ['', '**Eliminated in the Round of 16:** '+', '.join(r[2] for r in sorted(losers,key=lambda r:r[1]))+'.']
    parts += ['','Thanks to everyone who played. If you’ve been eliminated, your roster is locked for transactions: no adds, drops, waiver claims, or trades.']
    body='\n'.join(parts)
    print('PREVIEW',division,repr(body),flush=True)
    if not mapping: continue
    ids=mapping.split(',')
    assert len(ids)==len(divs) and len(set(ids))==len(divs)
    id=ids[i].strip()
    ch=by_id[id]
    parent=by_id.get(ch.get('parent_id'),{}).get('name','')
    assert ch['type'] in (0,5) and division.lower() in (ch['name']+' '+parent).lower()
    assert 'test' not in (ch['name']+' '+parent).lower()
    history=v.d(f'/channels/{id}/messages?limit=100')
    existing=[m for m in history if m['author']['id']==me and m.get('content','').startswith(parts[0])]
    assert len(existing)<=1
    if existing:
        assert existing[0]['content']==body,'Existing notice differs; review before sending'
    requests.append((division,id,body,existing[0] if existing else None))
if mapping:
    print('Verified five destination channels and checked for existing notices.',flush=True)
    for division,cid,body,m in requests:
        if not m:
            m=v.d(f'/channels/{cid}/messages','POST',{'content':body,'allowed_mentions':{'parse':[]},'flags':4})
        check=v.d(f'/channels/{cid}/messages/{m["id"]}')
        assert check['content']==body and check['channel_id']==cid and check['author']['id']==me
        print(f'VERIFIED {division} https://discord.com/channels/{v.guild}/{cid}/{m["id"]}',flush=True)
