"""Publish exact, source-locked constitution attachments to existing forum threads only."""
import datetime, hashlib, html, json, os, pathlib, re, shutil, subprocess, tempfile, time, unicodedata, urllib.request, urllib.error, uuid
from html.parser import HTMLParser

GUILD="1362524156465385674"
PARENT="1515918005278740601"
INDEX="1515918519345221676"
ROWS=json.loads("[{\"slug\":\"redraft\",\"path\":\"redraft-constitution.html\",\"id\":\"1515919460681253035\",\"sha\":\"03022c10b556759e9bcf3b72695392fb3a66d4cc\",\"heading\":\"Redraft League Constitution\",\"sections\":16},{\"slug\":\"redraft-bracket\",\"path\":\"bracket-constitution.html\",\"id\":\"1515919464187559976\",\"sha\":\"43171d65e3994f138bb7a67ac530891f6894bc50\",\"heading\":\"Redraft Bracket Constitution\",\"sections\":19},{\"slug\":\"32-team-redraft\",\"path\":\"32-team-redraft-constitution.html\",\"id\":\"1515919467517972481\",\"sha\":\"8f5a410be620a2cb84c038058f2f971640c5ca73\",\"heading\":\"32-Team Redraft Constitution\",\"sections\":15},{\"slug\":\"co-manager-redraft\",\"path\":\"co-manager-constitution.html\",\"id\":\"1515919469803733072\",\"sha\":\"799a7109f1dae6be8f3f06079c136ddfe7b1b71b\",\"heading\":\"Co-Manager Redraft Constitution\",\"sections\":15},{\"slug\":\"sacrifice-redraft\",\"path\":\"sacrifice-redraft-constitution.html\",\"id\":\"1515919472232370207\",\"sha\":\"ef817df7b1846cd7c4bea970deab52c09b20eef9\",\"heading\":\"Sacrifice Redraft Constitution\",\"sections\":18},{\"slug\":\"dynasty\",\"path\":\"dynasty-constitution.html\",\"id\":\"1515919474073538661\",\"sha\":\"76ecbada21561c0d74dd629355bf50e70a2203fa\",\"heading\":\"Dynasty League Constitution\",\"sections\":20},{\"slug\":\"dynasty-bracket\",\"path\":\"dynasty-bracket-constitution.html\",\"id\":\"1515919475998724228\",\"sha\":\"bc5b55e6f7253acb5312c7490b38ad339e94d788\",\"heading\":\"Dynasty Bracket Constitution\",\"sections\":20},{\"slug\":\"keeper\",\"path\":\"keeper-constitution.html\",\"id\":\"1515919479018881125\",\"sha\":\"9cabb9bbe01659b2e11d5403767e72aba9eed8c1\",\"heading\":\"Keeper League Constitution\",\"sections\":15},{\"slug\":\"best-ball-union\",\"path\":\"bestball-constitution.html\",\"id\":\"1515919481665487070\",\"sha\":\"ce70053c57d59d8248168b1dfc0de7e7a8b3e06d\",\"heading\":\"Best Ball Union Constitution\",\"sections\":18},{\"slug\":\"best-ball-gauntlet\",\"path\":\"bestball-gauntlet-constitution.html\",\"id\":\"1515919484903358476\",\"sha\":\"bb7b90982462a158c3d1a5e7cdf78eaa127be860\",\"heading\":\"VBP Best Ball Gauntlet Constitution\",\"sections\":18},{\"slug\":\"chopped\",\"path\":\"chopped-constitution.html\",\"id\":\"1515919487625592993\",\"sha\":\"e1e4a28681487d93bb4c2491dfaf2be4b8684013\",\"heading\":\"Chopped Constitution\",\"sections\":16},{\"slug\":\"pickem\",\"path\":\"pickem-constitution.html\",\"id\":\"1515919489407909889\",\"sha\":\"8dc35dac69f8b889c04503cb607c8f68c6803da4\",\"heading\":\"VBP Pick'em Extravaganza Constitution\",\"sections\":16}]")
ROOT=pathlib.Path.cwd()
BASE="https://discord.com/api/v10"
UA="DiscordBot (https://github.com/paulmwalker24-blip/vbp-fantasy-network, 1.0)"
TOKEN=os.environ.get("DISCORD_BOT_TOKEN","")
LIVE=os.environ.get("VBP_CONSTITUTION_LIVE")=="true"
if not TOKEN: raise SystemExit("Constitution forum bot credential is not configured")
if datetime.datetime.now(datetime.timezone.utc)>datetime.datetime(2026,12,30,tzinfo=datetime.timezone.utc): raise SystemExit("One-time authorization window expired")
def sha(data): return hashlib.sha256(data).hexdigest()
def request(path, method="GET", body=None, ctype="application/json"):
    headers={"User-Agent":UA,"Authorization":"Bot "+TOKEN}
    if body is not None: headers["Content-Type"]=ctype
    for attempt in range(4):
        try:
            req=urllib.request.Request(BASE+path,data=body,headers=headers,method=method)
            with urllib.request.urlopen(req,timeout=45) as res: return json.load(res)
        except urllib.error.HTTPError as e:
            if e.code==429 and attempt<3:
                wait=json.loads(e.read()).get("retry_after",1)
                time.sleep(min(float(wait)+.2,30));continue
            raise RuntimeError(f"Discord HTTP {e.code} {method} {path}") from None
        except Exception as e:
            raise RuntimeError(f"Discord request failed {method} {path}: {type(e).__name__}") from None
def get(path): return request(path)
class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.on=False;self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag=="body": self.on=True
    def handle_endtag(self,tag):
        if tag=="body": self.on=False
    def handle_data(self,data):
        if self.on: self.parts.append(data)
def norm(s):
    s=unicodedata.normalize("NFKC",s)
    return re.sub(r"[\s\u200b\u00ad\u2022\u25cf\u25a0\u25cb\ufeff]","",s)
CSS="""
@page { size: Letter; margin: 0.65in 0.65in 0.7in; }
* { box-sizing: border-box; }
body { font-family: "Liberation Sans", Arial, sans-serif; font-size: 10.5pt; line-height: 1.45; color: #172033; margin: 0; background: white; }
h1 { font-size: 22pt; line-height: 1.15; margin-top: 12pt; margin-bottom: 6pt; color: #172033; }
h2 { font-size: 15pt; border-bottom: 1px solid #b4bdc8; margin: 14pt 0 6pt; color: #253b56; }
h3 {font-size: 12pt; margin: 10pt 0 5pt;}
h1,h2,h3,h4 { break-after: avoid; }
p,li { orphans: 2; widows: 2; }
p { margin: 5pt 0; }
ul,ol { padding-left: 20pt; margin: 5pt 0; }
li { margin: 3pt 0; }
img { max-width: 2.3in; max-height: 1.1in; object-fit: contain; }
a { color: #284b6e; text-decoration: none; overflow-wrap: anywhere; }
.constitution-toc a { display: block; font-size: 9pt; }
.constitution-glance-item { display: block; margin: 4pt 0; }
.constitution-glance-item span + span { margin-left: 7pt; }
.constitution-back-link,.constitution-jump-link {font-size: 8pt;}
table { border-collapse: collapse; width: 100%; font-size: 9pt; }
th,td { border: 1px solid #b4bdc8; padding: 4pt; text-align: left; overflow-wrap: anywhere; }
tr { break-inside: avoid; }
"""
def prepare(row,out):
    src=ROOT/row["path"]; raw=src.read_bytes()
    if hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=row["sha"]:
        raise RuntimeError("Original constitution changed: "+row["slug"])
    source=raw.decode("utf-8"); parser=Text();parser.feed(source)
    if source.count('class="constitution-section-card"')!=row["sections"]: raise RuntimeError("Section count mismatch")
    if not source.count("<body") or re.search(r"<script\b",source,re.I): raise RuntimeError("Unexpected dynamic constitution")
    # Original HTML is attached byte-for-byte. Print rendering only changes stylesheet, never body.
    updated,n=re.subn(r'<link rel="stylesheet" href="assets/css/styles.css"\s*/?>','<base href="'+ROOT.as_uri()+'/" /><style>'+CSS+'</style>',source,count=1)
    if n!=1 or updated.split("<body",1)[1]!=source.split("<body",1)[1]: raise RuntimeError("Print copy changed body")
    htmlpath=out/(row["slug"]+"-constitution.html");htmlpath.write_bytes(raw)
    printable=out/(row["slug"]+"-print.html");printable.write_text(updated,encoding="utf-8")
    pdf=out/(row["slug"]+"-constitution.pdf")
    chrome=shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    if not chrome: raise RuntimeError("Chrome is unavailable")
    subprocess.run([chrome,"--headless","--no-sandbox","--disable-dev-shm-usage","--disable-gpu","--allow-file-access-from-files","--no-pdf-header-footer",f"--user-data-dir={out/'chrome-profile'}",f"--print-to-pdf={pdf}",printable.as_uri()],check=True,timeout=80,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if not pdf.exists() or not pdf.read_bytes().startswith(b"%PDF"): raise RuntimeError("Missing PDF")
    extracted=subprocess.check_output(["pdftotext","-raw",str(pdf),"-"],timeout=30).decode("utf-8")
    expected=norm("".join(parser.parts)); actual=norm(extracted)
    if expected!=actual:
        # PDF list numbering, line wraps, and generated marks can vary. Every nonempty source
        # data run must appear in order (source markup and exact HTML are additionally preserved).
        cursor=0
        for part in parser.parts:
            k=norm(part)
            if not k: continue
            pos=actual.find(k,cursor)
            if pos<0: raise RuntimeError(f"PDF literal text verification failed for {row['slug']}; source run length {len(k)}")
            cursor=pos+len(k)
    print("FILE VERIFIED",row["slug"],"sections",row["sections"],"source",sha(raw),"PDF bytes",pdf.stat().st_size,flush=True)
    return [pdf,htmlpath]
def check_thread(tid):
    t=get("/channels/"+tid)
    if t.get("guild_id")!=GUILD or t.get("parent_id")!=PARENT or t.get("type")!=11 or t.get("thread_metadata",{}).get("locked"):
        raise RuntimeError("Unexpected forum thread identity or lock "+tid)
    orig=get(f"/channels/{tid}/messages/{tid}")
    if orig.get("id")!=tid or orig.get("channel_id")!=tid: raise RuntimeError("Original starter mismatch")
    return t
def messages(tid):
    return get(f"/channels/{tid}/messages?limit=100")
def publish(tid,caption,files=()):
    payload={"content":caption,"allowed_mentions":{"parse":[]},"attachments":[{"id":i,"filename":p.name} for i,p in enumerate(files)]}
    if not files: return request(f"/channels/{tid}/messages","POST",json.dumps(payload).encode())
    boundary="VBP"+uuid.uuid4().hex
    def part(name,data,filename=None,content_type=None):
        disp=f'Content-Disposition: form-data; name="{name}"'
        if filename: disp+=f'; filename="{filename}"'
        header=disp+"\r\n"
        if content_type: header+="Content-Type: "+content_type+"\r\n"
        return ("--"+boundary+"\r\n"+header+"\r\n").encode()+data+b"\r\n"
    b=part("payload_json",json.dumps(payload).encode(),content_type="application/json")
    for i,p in enumerate(files): b+=part(f"files[{i}]",p.read_bytes(),p.name,"application/pdf" if p.suffix==".pdf" else "text/html")
    b+=("--"+boundary+"--\r\n").encode()
    return request(f"/channels/{tid}/messages","POST",b,"multipart/form-data; boundary="+boundary)
def verify_message(tid,m,marker,files=()):
    got=get(f"/channels/{tid}/messages/{m['id']}")
    if got.get("channel_id")!=tid or got.get("author",{}).get("id")!=me["id"] or marker not in got.get("content",""):
        raise RuntimeError("Wrong published message")
    attached={a["filename"]:a for a in got.get("attachments",[])}
    if set(attached)!=set(p.name for p in files): raise RuntimeError("Unexpected attachments")
    for p in files:
        a=attached[p.name]
        if a["size"]!=p.stat().st_size: raise RuntimeError("Attachment size mismatch")
        # Re-download via the Discord attachment URL, without sending the bot credential.
        if not a["url"].startswith(("https://cdn.discordapp.com/attachments/","https://media.discordapp.net/attachments/")): raise RuntimeError("Unexpected attachment host")
        with urllib.request.urlopen(urllib.request.Request(a["url"],headers={"User-Agent":UA}),timeout=30) as q:
            if sha(q.read())!=sha(p.read_bytes()): raise RuntimeError("Attachment checksum mismatch")
    print("DISCORD VERIFIED",tid,got["id"],len(files),"attachments",flush=True)
me=get("/users/@me")
parent=get("/channels/"+PARENT)
if parent.get("guild_id")!=GUILD or parent.get("type")!=15 or parent.get("name")!="constitutions": raise RuntimeError("Constitution forum identity mismatch")
state=json.loads((ROOT/"data/discord-message-state.json").read_text(encoding="utf-8-sig"))
if state["constitution-index"]["threadId"]!=INDEX:raise RuntimeError("Index state mismatch")
for row in ROWS:
    if state["constitution-forum-posts"][row["slug"]]["threadId"]!=row["id"]:raise RuntimeError("Source thread mapping mismatch")
for tid in [r["id"] for r in ROWS]+[INDEX]:check_thread(tid)
print("ALL 13 EXISTING THREADS VERIFIED. Original starters will not be edited.",flush=True)
with tempfile.TemporaryDirectory() as td:
    out=pathlib.Path(td)
    prepared=[(r,prepare(r,out)) for r in ROWS]
    if not LIVE: print("DRY RUN ONLY; 12 PDFs and byte-identical HTML source files validated; no Discord writes.",flush=True);raise SystemExit(0)
    for r,files in prepared:
        tid=r["id"]; marker="VBP constitution source snapshot | 2026-12-29 | "+r["sha"]
        matches=[m for m in messages(tid) if marker in m.get("content","") and m.get("author",{}).get("id")==me["id"]]
        if len(matches)>1: raise RuntimeError("Duplicate marker detected")
        caption="**Full constitution — downloadable copy**\nPDF for reading/printing; original HTML source attached unchanged. No governing wording has been revised.\n"
        if r["slug"]=="dynasty-bracket":caption+="Historical Dynasty Bracket rules retained while the format is redeveloped. Not a new recruiting announcement.\n"
        caption+=marker
        m=matches[0] if matches else publish(tid,caption,files)
        verify_message(tid,m,marker,files)
    marker="VBP constitution index | 2026-12-29"
    caption="**VBP League Constitutions — complete rulebooks**\nEach existing post contains the full downloadable PDF and untouched original HTML. These are copies of the governing text; no rules or wording have changed.\n\n"
    for r in ROWS:
        title=html.unescape(r["heading"])
        caption+=f"- [{title}](https://discord.com/channels/{GUILD}/{r['id']})"+(" — historical; format under redevelopment" if r["slug"]=="dynasty-bracket" else "")+"\n"
    caption+="\n"+marker
    if len(caption)>2000:raise RuntimeError("Index exceeds message limit")
    matches=[m for m in messages(INDEX) if marker in m.get("content","") and m.get("author",{}).get("id")==me["id"]]
    if len(matches)>1:raise RuntimeError("Duplicate index marker")
    m=matches[0] if matches else publish(INDEX,caption)
    verify_message(INDEX,m,marker)
    print("CONSTITUTION INSTALL COMPLETE: 12 rules attachments and index; original starters preserved.",flush=True)
