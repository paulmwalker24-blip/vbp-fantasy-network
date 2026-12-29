"""Update only the three verified Week 17 championship messages. Never create posts."""
import concurrent.futures as cf
import datetime as dt
import importlib.util
import math
import os
import re
from decimal import Decimal
from pathlib import Path

spec = importlib.util.spec_from_file_location("vbp14", Path(__file__).with_name("refresh-discord-round16-week14.py"))
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
TID = "1587524174421958708"
MIDS = (TID, "1587524177764552774", "1587524179098337424")
TITLE = "R5 · #9 Walker Texas Rangers vs #14 joetheschmoe"
MARKER = "2026 Round 5 · FINAL"
TEAMS = (
    (9, "Walker Texas Rangers", "1338005036122279936", 1, "997375605035347968", Decimal("131.20")),
    (14, "joetheschmoe", "1338004997836640256", 4, "471890047507886080", Decimal("148.83")),
)
EXPECTED = {tuple(sorted(x.split("-"))) for x in (
    "BAL-CIN", "WSH-JAX", "KC-LAC", "NO-ATL", "SEA-CAR", "IND-CLE", "NYG-DAL", "BUF-MIA",
    "MIN-NYJ", "LAR-TB", "PIT-TEN", "LV-ARI", "DET-CHI", "PHI-SF", "DEN-NE", "HOU-GB")}
SCOREBOARDS = ("https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates=20261231-20270105&limit=100", "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates=2026&seasontype=2&week=17&limit=100")
def require(ok, message):
    if not ok:
        raise RuntimeError(message)
def instant(value):
    return dt.datetime.fromisoformat(value).replace(tzinfo=dt.timezone.utc)
LIVE_WINDOWS = tuple((instant(a), instant(b)) for a,b in (
    ("2027-01-01T01:10", "2027-01-01T06:00"),
    ("2027-01-02T21:25", "2027-01-03T06:00"),
    ("2027-01-03T17:55", "2027-01-04T06:00"),
    ("2027-01-05T01:10", "2027-01-05T06:00"),
))
FINAL_START = instant("2027-01-05T15:00")
CUTOFF = instant("2027-01-08T00:00")
def state_ok(state):
    return str(state.get("season")) == "2026" and state.get("season_type") == "regular" and int(state.get("week",0)) >= 17
def phase(now):
    if any(a<=now<b for a,b in LIVE_WINDOWS):
        return "live"
    if FINAL_START<=now<CUTOFF:
        return "reconcile"
    return "closed"
def amount(raw):
    n=Decimal(str(raw))
    require(n.is_finite(), "Non-finite points")
    return n.quantize(Decimal(".01"))
def points(row):
    return amount(row["custom_points"] if row.get("custom_points") is not None else row["points"])
def scoreboard(data):
    events=data.get("events", [])
    games={}
    aliases={"WAS":"WSH","JAC":"JAX","LA":"LAR"}
    for e in events:
        if int(e.get("season",{}).get("year",0))!=2026 or int(e.get("season",{}).get("type",0))!=2 or int(e.get("week",{}).get("number",0))!=17:
            continue
        cc=e.get("competitions",[])
        require(len(cc)==1,"Unexpected schedule event")
        teams=[x["team"]["abbreviation"] for x in cc[0]["competitors"]]
        key=tuple(sorted(aliases.get(x,x) for x in teams))
        require(key in EXPECTED and key not in games,"Schedule mismatch or duplicate matchup")
        status=cc[0].get("status",{}).get("type",{})
        games[key]=status.get("completed") is True and status.get("state")=="post"
    return len(games),sum(games.values()),set(games)==EXPECTED and all(games.values())
def get_games():
    # ESPN's date-window and explicit season/week forms differ in coverage.
    best=(0,0,False)
    for idx,url in enumerate(SCOREBOARDS):
        try:
            data=v.call(url)
            events=data.get("events",[])
            if events:
                first=events[0]
                print(f"Schedule source {idx+1}: {len(events)} events; season={first.get('season',{}).get('year')}; type={first.get('season',{}).get('type')}; week={first.get('week',{}).get('number')}",flush=True)
            else: print(f"Schedule source {idx+1}: no events",flush=True)
            result=scoreboard(data)
            if result[0]>best[0] or result[2]: best=result
            if best[0]==16: return best
        except Exception as exc:
            print(f"Schedule source {idx+1} unavailable: {type(exc).__name__}",flush=True)
    return best
def finalized(now,state,games):
    return phase(now)=="reconcile" and state_ok(state) and int(state["week"])>=18 and games[2]
def stable(s):
    return "\n".join(re.sub(r" · Sleeper snapshot:.*","",x) for x in s.splitlines() if not x.startswith("-# Sleeper snapshot:"))
def check_previous():
    w=v.call(v.webhook)
    f=v.d("/channels/"+v.forum)
    t=v.d("/channels/"+TID)
    require(w["id"]==v.webhook_id and w["channel_id"]==v.forum and f["id"]==v.forum and f["guild_id"]==v.guild and f["type"]==15,"Wrong webhook or forum")
    require(t["id"]==TID and t["guild_id"]==v.guild and t["parent_id"]==v.forum and t["type"]==11 and t["name"]==TITLE,"Wrong championship thread")
    require(not t["thread_metadata"].get("locked"),"Championship thread is locked")
    old=[v.owner(TID,mid) for mid in MIDS]
    require(old[0]["content"].splitlines()[-1]=="-# "+MARKER,"Starter marker mismatch")
    seeds=[]
    for team,msg in zip(TEAMS,old[1:]):
        pos,name,league,rid,_,_=team
        lines=msg["content"].splitlines()
        require(lines[0]==f"## #{pos} {name}" and lines[-1]==f"-# {MARKER} · roster {pos}","Roster content marker mismatch")
        require(re.findall(r"\[View team in Sleeper\]\((https://sleeper\.com/leagues/\d+/team/\d+)\)",msg["content"])==[f"https://sleeper.com/leagues/{league}/team/{rid}"],"Roster link mismatch")
        seed=[x for x in lines if " · Original seed #" in x]
        require(len(seed)==1,"Original seed metadata missing")
        seeds.append(seed[0])
    return t,old,seeds
def matchup(team):
    pos,name,league,rid,owner,confirmed=team
    meta=v.sleeper("league/"+league)
    require(str(meta["season"])=="2026","Wrong league season")
    r=[x for x in v.sleeper("league/"+league+"/rosters") if x["roster_id"]==rid]
    require(len(r)==1 and r[0]["owner_id"]==owner,"Roster owner mismatch")
    old=[x for x in v.sleeper("league/"+league+"/matchups/16") if x["roster_id"]==rid]
    require(len(old)==1 and points(old[0])==confirmed,"Week 16 confirmed score differs")
    game=[x for x in v.sleeper("league/"+league+"/matchups/17") if x["roster_id"]==rid]
    require(len(game)==1,"Week 17 matchup missing or duplicated")
    return meta,r[0],game[0]
def run():
    now=dt.datetime.now(dt.timezone.utc)
    publish=os.environ.get("VBP_W17_PUBLISH")=="true"
    require(not publish or phase(now)!="closed","Outside authorized Week 17 update windows")
    state=v.sleeper("state/nfl")
    require(state_ok(state),"2026 Week 17 unavailable")
    t,old,seeds=check_previous()
    with cf.ThreadPoolExecutor(5) as pool:
        pf=pool.submit(v.sleeper,"players/nfl")
        rf=pool.submit(v.call,"https://api.sleeper.app/projections/nfl/2026/17?season_type=regular")
        sf=pool.submit(get_games)
        data=list(pool.map(matchup,TEAMS))
        players=pf.result()
        try: rows=rf.result()
        except Exception: rows=[]
        try: games=sf.result()
        except Exception: games=(0,0,False)
    require(len(players)>1000,"Player data incomplete")
    print(f"SCOREBOARD: {games[0]}/16 scheduled; {games[1]}/16 complete; Sleeper week {state['week']}",flush=True)
    final=finalized(now,state,games)
    # Never accidentally revert a finalized championship to live during upstream outages.
    was_final=old[0]["content"].startswith("## CHAMPIONSHIP · WEEK 17 · FINAL")
    require(not was_final or final,"Existing final result preserved; final evidence unavailable")
    projected={}
    for p in rows:
        if p.get("week")==17 and str(p.get("season"))=="2026" and p.get("category")=="proj" and p.get("stats"):
            pid=str(p["player_id"])
            if pid not in projected or p.get("updated_at",0)>projected[pid].get("updated_at",0): projected[pid]=p
    def player(pid):
        p=players.get(pid,{})
        return v.clean(p.get("full_name") or ((p.get("team") or pid)+" D/ST" if p.get("position")=="DEF" else pid))[:44]
    stamp=now.strftime("%b %d, %H:%M UTC")
    summaries=[]
    rosters=[]
    scores=[]
    for team,seed,(meta,r,m) in zip(TEAMS,seeds,data):
        pos,name,league,rid,owner,prior=team
        slots=[x for x in meta["roster_positions"] if x not in ("BN","IR","TAXI")]
        starters=[str(x or "0") for x in m["starters"]]
        require(slots and len(slots)==len(starters),"Week 17 lineup slot mismatch")
        score=points(m)
        scores.append(score)
        player_points=m.get("players_points") or {}
        sp=m.get("starters_points")
        require(sp is None or isinstance(sp,list) and len(sp)==len(starters),"Week 17 starter points mismatch")
        total=0.0
        missing=0
        actual_missing=0
        body=[f"## #{pos} {name}",seed,f"[View team in Sleeper](https://sleeper.com/leagues/{league}/team/{rid})","", "**WEEK 17 STARTERS · FINAL**" if final else "**WEEK 17 STARTERS · SCORED / PROJ.**"]
        for i,(slot,pid) in enumerate(zip(slots,starters)):
            if pid=="0":
                body.append(f"{slot} | Empty slot")
                continue
            raw=sp[i] if sp is not None and sp[i] is not None else player_points.get(pid)
            if raw is None: actual_missing+=1
            actual="unavailable" if raw is None else f"{amount(raw):.2f}"
            projection=projected.get(pid)
            if projection and not final:
                est=sum(float(w)*float(projection["stats"].get(k,0) or 0) for k,w in meta["scoring_settings"].items() if isinstance(w,(int,float)))
                require(math.isfinite(est),"Non-finite projection")
                total+=est
                proj=f" / {est:.2f} proj."
            else:
                missing+=1
                proj="" if final else " / no proj."
            body.append(f"{slot} | {player(pid)} · {actual} scored{proj}")
        require(not final or actual_missing==0,"Final starter points incomplete")
        allp=[str(x) for x in (m.get("players") or []) if x and str(x)!="0"]
        bench=list(dict.fromkeys(x for x in allp if x not in set(starters)))
        if bench: body.extend(["","**WEEK 17 NON-STARTERS**",", ".join(player(x) for x in bench)])
        body.extend(["",f"-# Sleeper snapshot: {stamp}",f"-# {MARKER} · roster {pos}"])
        rosters.append("\n".join(body))
        suffix="" if final else (f" · {total:.2f} proj." + (f" ({missing} unavailable)" if missing else ""))
        summaries.append(f"**#{pos} {name}** · {score:.2f} {'final' if final else 'scored'}{suffix}\nWeek 16: {prior:.2f}")
        print(f"PREFLIGHT #{pos} {name}: {score:.2f} scored; {actual_missing} missing starter actuals; {missing} missing projections",flush=True)
    result=""
    if final:
        if scores[0]==scores[1]:
            result="**Tied final score — commissioner review required.**"
        else:
            winner=TEAMS[int(scores[1]>scores[0])]
            runner=TEAMS[int(scores[0]>scores[1])]
            result=f"**Champion: #{winner[0]} {winner[1]}**\nRunner-up: #{runner[0]} {runner[1]}"
    else:
        result=f"NFL games complete: {games[1]}/16. Scores are provisional." if games[0]==16 else "Scores are provisional; game completion feed unavailable."
    extra="Final Week 17 Sleeper scores; no payment or allocation action taken." if final else "Projections are estimates from available Week 17 player projections, not live rest-of-game forecasts."
    starter="\n\n".join(["## CHAMPIONSHIP · WEEK 17"+(" · FINAL" if final else ""),*summaries,result,"Champion: $1,380 · Runner-up: $500",extra,f"-# Fixed bracket · Sleeper snapshot: {stamp}\n-# {MARKER}"])
    payloads=[starter,*rosters]
    require(all(0<len(s.encode("utf-16-le"))//2<=2000 for s in payloads),"Discord message exceeds 2,000 characters")
    print("PREFLIGHT OK: exact Week 17, 2 owners, exact thread and 3 existing webhook messages.",flush=True)
    if not publish:
        if games[0]!=16: print("Independent score feed unavailable; final result will require verified completion evidence.",flush=True)
        print("DRY RUN VERIFIED: no Discord writes.",flush=True)
        return
    edits=[i for i in (1,2,0) if stable(old[i]["content"])!=stable(payloads[i])]
    if edits and t["thread_metadata"].get("archived"):
        v.d("/channels/"+TID,"PATCH",{"archived":False})
        require(not v.d("/channels/"+TID)["thread_metadata"]["archived"],"Thread could not be reopened")
    for i in edits:
        require(v.owner(TID,MIDS[i])["content"]==old[i]["content"],"Message changed after preflight; wait for next refresh")
        v.call(f"{v.webhook}/messages/{MIDS[i]}?thread_id={TID}","PATCH",{"content":payloads[i],"embeds":[],"allowed_mentions":{"parse":[]},"flags":4})
        require(v.owner(TID,MIDS[i])["content"]==payloads[i],"Discord readback mismatch")
    for i,mid in enumerate(MIDS):
        require(stable(v.owner(TID,mid)["content"])==stable(payloads[i]),"Full three-message readback mismatch")
    print(f"VERIFIED {'FINAL' if final else 'LIVE'}: championship {TID}; {len(edits)} edited; {3-len(edits)} unchanged; zero posts created",flush=True)
def self_test():
    mock={"season":"2026","season_type":"regular","week":18}
    fake={"events":[{"season":{"year":2026,"type":2},"week":{"number":17},"competitions":[{"competitors":[{"team":{"abbreviation":team}} for team in pair],"status":{"type":{"completed":True,"state":"post"}}}]} for pair in EXPECTED]}
    assert scoreboard(fake)==(16,16,True)
    assert finalized(instant("2027-01-05T15:03"),mock,scoreboard(fake))
    assert not finalized(instant("2027-01-05T15:03"),dict(mock,week=17),scoreboard(fake))
    assert not finalized(instant("2027-01-05T04:03"),mock,scoreboard(fake))
    assert not finalized(instant("2027-01-05T15:03"),mock,scoreboard({"events":fake["events"][:-1]}))
    fake["events"][0]["competitions"][0]["status"]["type"]={"completed":False,"state":"in"}
    assert not finalized(instant("2027-01-05T15:03"),mock,scoreboard(fake))
    assert points({"points":23.1,"custom_points":0})==Decimal("0.00")
    assert state_ok(mock) and not state_ok(dict(mock,season="2027"))
    assert phase(instant("2027-01-01T01:10"))=="live" and phase(instant("2027-01-01T06:00"))=="closed"
    assert phase(instant("2028-01-01T01:10"))=="closed"
    assert stable("-# Fixed bracket · Sleeper snapshot: one")==stable("-# Fixed bracket · Sleeper snapshot: two")
    print("SELF TEST PASS: exact schedule, partial/final gates, rollover, custom scores, date cutoff and stable diff",flush=True)
if __name__=="__main__":
    try:
        self_test()
        if os.environ.get("VBP_W17_TEST_ONLY")!="true": run()
    except Exception as e:
        print("STOPPED: "+type(e).__name__+" "+(str(e)[:220] if isinstance(e,RuntimeError) else "see validated progress; no credential data logged"),flush=True)
        raise SystemExit(1) from None
