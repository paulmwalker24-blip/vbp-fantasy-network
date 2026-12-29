import os,json,re,urllib.request,urllib.error,collections
GUILD='1362524156465385674'
bot=os.environ.get('DISCORD_BOT_TOKEN','')
BASE='https://discord.com/api/v10'
known_categories={'pinned channels','start here','community','league hubs','league openings','constitutions','staff','archive - old structure','bracket hubs'}
known_channels={'start-here','rules-and-links','announcements','general-discussion','general-chat','nfl-discussion','fantasy-football-discussion','fantasy-football-draft-questions','league-questions','redraft-bracket','redraft-bracket-chat','dynasty-bracket','dynasty-bracket-chat','best-ball-union','constitution','constitutions','commissioner-log','automation-test','open-leagues','playoffs-2026','32-team-redraft-testing','best-ball-gauntlet-testing','best-ball-union-testing','chopped-testing','co-manager-testing','dynasty-bracket-testing','dynasty-testing','keeper-testing','pickem-testing','redraft-bracket-testing','redraft-testing','sacrifice-testing','32-team-redraft','best-ball-gauntlet','best-ball-union-openings','chopped','co-manager-redraft','dynasty-bracket-openings','dynasty','keeper','pickem','redraft-bracket-openings','redraft','sacrifice-redraft','high-scorer','division-leaders','trade-tracker','waiver-tracker','power-rankings','standings','draft-updates','roster-updates'}
roles_known={'@everyone','Commissioner','Current Owner','Prospect','Bot'}
known_by_id={'1569380664799920278':'playoffs-2026','1538949281573118082':'Redraft Bracket rankings','1540207093133344768':'BBU rankings','1540365233636249692':'BBU high scorer','1540364355772616794':'BBU division leaders','1540122074893385796':'trade tracker','1540122228199268352':'waiver tracker'}
state=json.load(open('data/discord-message-state.json'))
opening_map={'32_TEAM_REDRAFT_TESTING':'redraft32-status','BEST_BALL_GAUNTLET_TESTING':'bbg-status','BEST_BALL_UNION_TESTING':'bbu-status','CHOPPED_TESTING':'chopped-status','CO_MANAGER_TESTING':'comanager-status','DYNASTY_BRACKET_TESTING':'dynasty-bracket-status','DYNASTY_TESTING':'dynasty-status','KEEPER_TESTING':'keeper-status','PICKEM_TESTING':'pickem-status','REDRAFT_BRACKET_TESTING':'redraft-bracket-status','REDRAFT_TESTING':'redraft-status','SACRIFICE_TESTING':'sacrifice-status'}
expected=['DISCORD_WEBHOOK_'+k for k in opening_map]
expected+=["DISCORD_WEBHOOK_BBU_HIGH_SCORER","DISCORD_WEBHOOK_BEST_BALL_UNION_POWER_RANKINGS","DISCORD_WEBHOOK_DIVISION_LEADERS","DISCORD_WEBHOOK_DRAFT_APEX","DISCORD_WEBHOOK_DRAFT_DOMINION","DISCORD_WEBHOOK_DRAFT_IRON","DISCORD_WEBHOOK_DRAFT_TITAN","DISCORD_WEBHOOK_DRAFT_VANGUARD","DISCORD_WEBHOOK_DRAFT_PULSE","DISCORD_WEBHOOK_TRADE_TRACKER","DISCORD_WEBHOOK_WAIVER_TRACKER","DISCORD_WEBHOOK_REDRAFT_BRACKET_POWER_RANKINGS","DISCORD_WEBHOOK_REDRAFT_BRACKET_STANDINGS","DISCORD_WEBHOOK_REDRAFT_BRACKET_PLAYOFFS"]
def get(url, auth=False):
    headers={'User-Agent':'DiscordBot (https://github.com/paulmwalker24-blip/vbp-fantasy-network, 1.0)'}
    if auth: headers['Authorization']='Bot '+bot
    req=urllib.request.Request(url,headers=headers,method='GET')
    try:
        with urllib.request.urlopen(req,timeout=15) as r: return r.status,json.load(r)
    except urllib.error.HTTPError as e: return e.code,None
    except Exception: return 'unavailable',None
def d(path): return get(BASE+path,True)
status, channels=d('/guilds/'+GUILD+'/channels')
print('GUILD_CHANNELS',status,flush=True)
if status==200 and isinstance(channels,list):
    directory={c['id']:c for c in channels}
    cats={c['id']:c for c in channels if c['type']==4}
    def category(c):
        p=cats.get(c.get('parent_id'))
        if not p: return 'uncategorized'
        return p['name'] if p['name'].casefold() in known_categories else 'unlisted category'
    def public_name(c):
        n=c['name']
        return n if n.casefold() in known_channels else known_by_id.get(c['id'],'unlisted channel')
    print('COUNTS',json.dumps(dict(collections.Counter(str(c['type']) for c in channels)),sort_keys=True))
    for c in sorted(channels,key=lambda c:(str(c.get('parent_id')),c.get('position',0))):
        if c['type']==4:
            if c['name'].casefold() in known_categories:
                print('CATEGORY',c['name'],'children',sum(x.get('parent_id')==c['id'] for x in channels))
        elif public_name(c)!='unlisted channel':
            print('KNOWN_CHANNEL',public_name(c),'category',category(c),'type',c['type'])
    print('UNLISTED_NONCATEGORY',sum(c['type']!=4 and public_name(c)=='unlisted channel' for c in channels))
    print('UNLISTED_CATEGORIES',sum(c['type']==4 and c['name'].casefold() not in known_categories for c in channels))
else:
    directory={}
role_status, roles=d('/guilds/'+GUILD+'/roles')
if role_status==200 and isinstance(roles,list):
    print('ROLE_INFO','known',sorted(r['name'] for r in roles if r['name'] in roles_known),'other_count',sum(r['name'] not in roles_known for r in roles))
else: print('ROLE_INFO',role_status)
for var in sorted(set(expected)):
    url=os.environ.get(var,'').rstrip('/')
    label=var.removeprefix('DISCORD_WEBHOOK_')
    if not url: print('WEBHOOK',label,'not configured');continue
    if not re.fullmatch(r'https://discord\.com/api(?:/v\d+)?/webhooks/\d+/[A-Za-z0-9_-]+',url):
        print('WEBHOOK',label,'invalid URL shape');continue
    status,w=get(url)
    if status!=200: print('WEBHOOK',label,'GET',status);continue
    if w.get('guild_id')!=GUILD:
        print('WEBHOOK',label,'different guild: not inspected further');continue
    c=directory.get(w.get('channel_id'))
    dest=public_name(c) if c and directory else 'unverified destination name'
    cat=category(c) if c and directory else 'unverified category'
    msg='not checked'
    k=opening_map.get(label)
    if k and state.get(k,{}).get('messageId'):
        st,m=get(url+'/messages/'+state[k]['messageId'])
        msg=str(st)
        if st==200 and (m.get('channel_id')!=w.get('channel_id') or m.get('webhook_id')!=w.get('id')):msg='identity mismatch'
    print('WEBHOOK',label,'metadata OK','destination',dest,'category',cat,'saved_message',msg)
for slug,entry in [('constitution-index',state.get('constitution-index',{}))]+list(state.get('constitution-forum-posts',{}).items()):
    tid=entry.get('threadId'); mid=entry.get('messageId')
    if not tid or not mid:print('CONSTITUTION',slug,'missing state');continue
    status,t=d('/channels/'+tid)
    if status!=200:print('CONSTITUTION',slug,'thread',status);continue
    if t.get('guild_id')!=GUILD:print('CONSTITUTION',slug,'guild mismatch');continue
    parent=directory.get(t.get('parent_id'))
    p=public_name(parent) if parent and directory else 'unverified parent'
    if p=='unlisted channel':p='unlisted parent'
    st,m=d('/channels/'+tid+'/messages/'+mid)
    print('CONSTITUTION',slug,'thread OK','parent',p,'archived',t.get('thread_metadata',{}).get('archived',False),'locked',t.get('thread_metadata',{}).get('locked',False),'starter',st)
print('AUDIT COMPLETE: read-only requests; no Discord modifications.')
