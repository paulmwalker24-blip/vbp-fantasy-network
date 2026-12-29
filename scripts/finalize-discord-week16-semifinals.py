"""Close out exactly the two Week 16 semifinal threads; never create posts."""
import concurrent.futures as cf,datetime as dt,importlib.util,os,re
from decimal import Decimal
from pathlib import Path
spec=importlib.util.spec_from_file_location("vbp14",Path(__file__).with_name("refresh-discord-round16-week14.py"))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
MATCHES=[
 ("1585057517304553674","2026 Round 4 · SF1",[
   (9,"Walker Texas Rangers","1338005036122279936",1,"997375605035347968",Decimal("131.20")),
   (4,"MossMoons84","1338005075167035392",1,"398170998400102400",Decimal("116.88"))]),
 ("1585057525701681282","2026 Round 4 · SF2",[
   (14,"joetheschmoe","1338004997836640256",4,"471890047507886080",Decimal("148.83")),
   (7,"Imperialsalsa23","1338005158071660544",7,"604903194249736192",Decimal("66.04"))])]
def req(ok,msg):
    if not ok:raise RuntimeError(msg)
def amt(x):
    d=Decimal(str(x));req(d.is_finite(),"nonfinite score");return d.quantize(Decimal(".01"))
def points(m):return amt(m["custom_points"] if m.get("custom_points") is not None else m["points"])
def matchup(team):
    pos,name,lid,rid,oid,score=team
    meta=v.sleeper("league/"+lid);req(str(meta["season"])=="2026","league season mismatch")
    roster=[r for r in v.sleeper("league/"+lid+"/rosters") if r["roster_id"]==rid]
    req(len(roster)==1 and roster[0]["owner_id"]==oid,"owner mismatch")
    rows=[r for r in v.sleeper("league/"+lid+"/matchups/16") if r["roster_id"]==rid]
    req(len(rows)==1 and points(rows[0])==score,"Week 16 confirmed score mismatch")
    return meta,rows[0]
def stable(s):return "\n".join(re.sub(r" · Sleeper snapshot:.*","",x) for x in s.splitlines() if not x.startswith("-# Sleeper snapshot:"))
def run():
    state=v.sleeper("state/nfl")
    req(str(state["season"])=="2026" and state["season_type"]=="regular" and int(state["week"])>=17,"Week 16 closeout not ready")
    w=v.call(v.webhook);f=v.d("/channels/"+v.forum)
    req(w["id"]==v.webhook_id and w["channel_id"]==v.forum and f["guild_id"]==v.guild and f["type"]==15,"wrong forum or webhook")
    teams=[team for _,_,ts in MATCHES for team in ts]
    with cf.ThreadPoolExecutor(5) as pool:
        pf=pool.submit(v.sleeper,"players/nfl");data=dict(zip([t[0] for t in teams],pool.map(matchup,teams)));players=pf.result()
    req(len(players)>1000,"player data incomplete")
    stamp=dt.datetime.now(dt.timezone.utc).strftime("%b %d, %H:%M UTC")
    def player(pid):
        p=players.get(pid,{})
        return v.clean(p.get("full_name") or ((p.get("team") or pid)+" D/ST" if p.get("position")=="DEF" else pid))[:44]
    plans=[]
    for tid,marker,ts in MATCHES:
        t=v.d("/channels/"+tid)
        title=f"R4 · #{ts[0][0]} {ts[0][1]} vs #{ts[1][0]} {ts[1][1]}"
        req(t["id"]==tid and t["guild_id"]==v.guild and t["parent_id"]==v.forum and t["type"]==11 and t["name"]==title,"semifinal thread mismatch")
        req(not t["thread_metadata"].get("locked"),"thread locked")
        intro=v.owner(tid,tid)
        req(intro["content"].splitlines()[-1]=="-# "+marker,"semifinal marker mismatch")
        page=v.d("/channels/"+tid+"/messages?limit=100");req(len(page)<100,"incomplete message list")
        owned=[v.owner(tid,x["id"]) for x in page if x.get("webhook_id")==v.webhook_id and x["id"]!=tid]
        old=[intro];body=[];scores=[]
        for pos,name,lid,rid,oid,score in ts:
            meta,m=data[pos]
            exact=[x for x in owned if x.get("content","").splitlines()[-1:]==[f"-# {marker} · roster {pos}"]]
            req(len(exact)==1,"missing or duplicate existing roster message")
            prev=v.owner(tid,exact[0]["id"]);old.append(prev)
            lines=prev["content"].splitlines()
            req(lines[0]==f"## #{pos} {name}","roster name mismatch")
            url=f"https://sleeper.com/leagues/{lid}/team/{rid}"
            req(re.findall(r"\[View team in Sleeper\]\((https://sleeper\.com/leagues/\d+/team/\d+)\)",prev["content"])==[url],"roster team link mismatch")
            seed=[x for x in lines if " · Original seed #" in x];req(len(seed)==1,"seed metadata unavailable")
            slots=[x for x in meta["roster_positions"] if x not in ("BN","IR","TAXI")]
            starters=[str(x or "0") for x in m["starters"]]
            sp=m.get("starters_points");pp=m.get("players_points") or {}
            req(slots and len(starters)==len(slots) and (sp is None or len(sp)==len(starters)),"historical lineup length mismatch")
            roster=[f"## #{pos} {name}",seed[0],f"[View team in Sleeper]({url})","", "**WEEK 16 STARTERS · FINAL**"]
            for i,(slot,pid) in enumerate(zip(slots,starters)):
                if pid=="0":roster.append(f"{slot} | Empty slot");continue
                raw=sp[i] if sp is not None and sp[i] is not None else pp.get(pid)
                req(raw is not None,"historical starter points unavailable")
                roster.append(f"{slot} | {player(pid)} · {amt(raw):.2f} scored")
            bench=list(dict.fromkeys(str(x) for x in (m.get("players") or []) if x and str(x) not in set(starters+["0"])))
            if bench:roster.extend(["","**WEEK 16 NON-STARTERS**",", ".join(player(x) for x in bench)])
            roster.extend(["",f"**Final team score: {score:.2f}**",f"-# Sleeper snapshot: {stamp}",f"-# {marker} · roster {pos}"])
            body.append("\n".join(roster));scores.append(f"**#{pos} {name} — {score:.2f}**")
        req(ts[0][-1]>ts[1][-1],"Unexpected winner")
        text="\n\n".join(["## FINAL FOUR · WEEK 16 · FINAL",*scores,f"**Winner: #{ts[0][0]} {ts[0][1]}** — advances to the championship.",f"Eliminated: #{ts[1][0]} {ts[1][1]}", "-# Results use final Week 16 Sleeper scores.",f"-# Fixed bracket · Sleeper snapshot: {stamp}\n-# {marker}"])
        desired=[text,*body];req(len(set(x["id"] for x in old))==3 and all(0<len(s.encode("utf-16-le"))//2<=2000 for s in desired),"invalid message count or length")
        plans.append((t,old,desired));print("PREFLIGHT",tid,"|"," | ".join(scores),"| verified IDs",",".join(x["id"] for x in old),flush=True)
    if os.environ.get("VBP_SF_FINAL_PUBLISH")!="true":print("DRY RUN VERIFIED: two exact semifinal threads; six existing messages; no Discord writes.");return
    for t,old,desired in plans:
        tid=t["id"];archived=t["thread_metadata"].get("archived")
        edits=[i for i in (1,2,0) if stable(old[i]["content"])!=stable(desired[i])]
        if edits and archived:v.d("/channels/"+tid,"PATCH",{"archived":False})
        try:
            for i in edits:
                mid=old[i]["id"];req(v.owner(tid,mid)["content"]==old[i]["content"],"message changed after preflight")
                v.call(f"{v.webhook}/messages/{mid}?thread_id={tid}","PATCH",{"content":desired[i],"embeds":[],"allowed_mentions":{"parse":[]},"flags":4})
                req(v.owner(tid,mid)["content"]==desired[i],"readback mismatch")
            for i in range(3):req(stable(v.owner(tid,old[i]["id"])["content"])==stable(desired[i]),"full thread readback mismatch")
        finally:
            if edits and archived:v.d("/channels/"+tid,"PATCH",{"archived":True})
        print("VERIFIED FINAL SEMIFINAL",tid,"3 existing messages; zero created",flush=True)
    print("DONE: 2 Week 16 final threads, 6 messages verified; Week 17 untouched.",flush=True)
if __name__=="__main__":
    try:run()
    except Exception as e:
        print("STOPPED",type(e).__name__,str(e)[:200] if isinstance(e,RuntimeError) else "check validated progress",flush=True)
        raise SystemExit(1) from None
