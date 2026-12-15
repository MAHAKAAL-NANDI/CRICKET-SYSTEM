import asyncio, html, json, logging, os, re, sqlite3, time, urllib.request, urllib.error, threading
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BASE=os.getenv("SPORTBEX_BASE_URL","https://trial-api.sportbex.com/api").rstrip("/")
KEY=os.getenv("sportbex-api-key","").strip() or os.getenv("SPORTBEX_API_KEY","").strip()
DB=Path(os.getenv("STATE_DB","/data/cricket-monitor.sqlite3"))
LOG=logging.getLogger("sportbex-cricket")
IST=ZoneInfo("Asia/Kolkata")
CURRENCY=os.getenv("SPORTBEX_CURRENCY","GBP").upper()

def norm(v): return re.sub(r"[^a-z0-9]+"," ",str(v or "").casefold()).strip()

# Discovery endpoints are shared by both match workers. Cache them to avoid
# duplicate competition/event-list calls and handle provider throttling safely.
_API_CACHE={}
_API_CACHE_LOCK=threading.Lock()
_API_COOLDOWN_UNTIL=0.0
_API_COOLDOWN_REASON=""
def api(path, cache_ttl=0):
    global _API_COOLDOWN_UNTIL, _API_COOLDOWN_REASON
    if not KEY: raise RuntimeError("Missing sportbex-api-key in Railway.")
    with _API_CACHE_LOCK:
        if time.monotonic() < _API_COOLDOWN_UNTIL:
            raise RuntimeError("SportBex trial API cooldown active after HTTP 429; not sending more requests. "+_API_COOLDOWN_REASON)
        cached=_API_CACHE.get(path)
        if cache_ttl and cached and time.monotonic()-cached[0]<cache_ttl:
            return cached[1]
        req=urllib.request.Request(BASE+path,headers={"sportbex-api-key":KEY,"Accept":"application/json"})
        last=None
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req,timeout=20) as r: x=json.loads(r.read())
                if isinstance(x,dict):
                    if x.get("status") is False: raise RuntimeError("SportBex API rejected request: "+str(x)[:250])
                    result=x.get("data",x)
                else: result=x
                if cache_ttl: _API_CACHE[path]=(time.monotonic(),result)
                return result
            except urllib.error.HTTPError as exc:
                last=exc
                if exc.code==429:
                    try: detail=exc.read().decode("utf-8","replace")[:500]
                    except Exception: detail=""
                    _API_COOLDOWN_UNTIL=time.monotonic()+900
                    _API_COOLDOWN_REASON=("Provider response: "+detail) if detail else "Provider trial quota/rate limit still active."
                    LOG.error("SportBex trial API HTTP 429 on %s; pausing ALL API requests for 15 minutes. %s",path,_API_COOLDOWN_REASON)
                    raise RuntimeError("SportBex trial API returned HTTP 429; global 15-minute cooldown applied. "+_API_COOLDOWN_REASON) from exc
                if exc.code not in (500,502,503,504) or attempt==4: raise
                retry=exc.headers.get("Retry-After") if exc.headers else None
                try: delay=float(retry) if retry else min(30,2**attempt*3)
                except (TypeError,ValueError): delay=min(30,2**attempt*3)
                LOG.warning("SportBex throttled/error HTTP %s on %s; retry %s/5 in %.1fs",exc.code,path,attempt+1,delay)
                time.sleep(delay)
            except (TimeoutError,urllib.error.URLError) as exc:
                last=exc
                if attempt==4: raise
                delay=min(20,2**attempt*2)
                LOG.warning("SportBex network error on %s; retry %s/5 in %.1fs: %s",path,attempt+1,delay,exc)
                time.sleep(delay)
        raise last
def items(x):
    if isinstance(x,list): return x
    if isinstance(x,dict) and isinstance(x.get("data"),list): return x["data"]
    return []
def dbopen():
    DB.parent.mkdir(parents=True,exist_ok=True); d=sqlite3.connect(DB)
    d.execute("CREATE TABLE IF NOT EXISTS sportbex_state(event TEXT PRIMARY KEY, market TEXT, message INTEGER, sent REAL, a REAL, b REAL, closed INTEGER DEFAULT 0)")
    d.commit(); return d
class Bot:
    def __init__(self):
        self.token=os.environ["CRICKET_TELEGRAM_BOT_TOKEN"]; self.chat=os.environ["CRICKET_TELEGRAM_CHAT_ID"]
    def call(self,m,p):
        q=urllib.request.Request(f"https://api.telegram.org/bot{self.token}/{m}",data=json.dumps(p).encode(),headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(q,timeout=20) as r: x=json.loads(r.read())
        if not x.get("ok"): raise RuntimeError("Telegram: "+str(x.get("description")))
        return x["result"]
    def send(self,t): return self.call("sendMessage",{"chat_id":self.chat,"text":t,"parse_mode":"HTML"})["message_id"]
    def edit(self,i,t): self.call("editMessageText",{"chat_id":self.chat,"message_id":i,"text":t,"parse_mode":"HTML"})
class Worker:
    def __init__(self,match,db,bot): self.m=match; self.db=db; self.bot=bot; self.hit=None; self.last_discovery=0
    def discover(self):
        wanted={norm(self.m["team_a"]),norm(self.m["team_b"])}; found=[]
        for c in items(api("/betfair/competition-list/4",cache_ttl=300)):
            comp=c.get("competition") or {}; cid=str(comp.get("id") or "")
            if not cid: continue
            for er in items(api("/betfair/event-list/4/"+cid,cache_ttl=300)):
                ev=er.get("event") or {}; parts=re.split(r"\s+(?:v|vs\.?|versus)\s+",str(ev.get("name","")),maxsplit=1,flags=re.I)
                if len(parts)==2 and {norm(parts[0]),norm(parts[1])}==wanted: found.append((str(ev.get("id")),ev))
        if len(found)>1:
            live=[x for x in found if x[1].get("inplay") is True]
            if len(live)==1: found=live
            else: raise RuntimeError("More than one exact event found; refusing ambiguous match.")
        self.hit=found[0] if found else None; self.last_discovery=time.monotonic()
        LOG.info("SportBex event discovery: %s", "matched" if self.hit else "not found")
    def snapshot(self,eid):
        markets=items(api("/betfair/market-all-list/"+eid)); wanted={norm(self.m["team_a"]),norm(self.m["team_b"])}; valid=[]
        for mk in markets:
            rr=mk.get("runners") or []
            if norm(mk.get("marketName"))=="match odds" and len(rr)==2 and {norm(r.get("runnerName")) for r in rr}==wanted: valid.append(mk)
        if len(valid)!=1:
            if len(valid)>1: raise RuntimeError("Ambiguous Match Odds market.")
            return None
        mk=valid[0]; mid=str(mk.get("marketId") or "")
        data=api("/betfair/market-odds/"+eid+"/"+mid)
        if isinstance(data,dict) and isinstance(data.get("data"),dict): data=data["data"]
        if not isinstance(data,dict): return None
        if str(data.get("status","")).upper()!="OPEN": return {"closed":True}
        live={str(r.get("selectionId")):r for r in data.get("runners",[]) if isinstance(r,dict)}
        vals={}
        for r in mk["runners"]:
            got=live.get(str(r.get("selectionId")))
            if not got or got.get("totalMatched") is None: return None
            vals[norm(r.get("runnerName"))]=float(got["totalMatched"])
        a,b=vals.get(norm(self.m["team_a"])),vals.get(norm(self.m["team_b"]))
        if a is None or b is None or min(a,b)<0: return None
        return {"market":mid,"a":round(a,2),"b":round(b,2),"total":round(float(data.get("totalMatched",a+b)),2),
                "competition":(mk.get("competition") or {}).get("name","")}
    def message(self,s,prior):
        sym={"GBP":"£","AUD":"A$","USD":"$","EUR":"€","INR":"₹"}.get(CURRENCY,CURRENCY+" ")
        da=0 if prior is None else max(0,s["a"]-prior[0]); db=0 if prior is None else max(0,s["b"]-prior[1])
        stamp=datetime.now(timezone.utc).astimezone(IST).strftime("%d %b %Y, %I:%M:%S %p IST")
        return (f"Tournament: {html.escape(s['competition'] or 'Cricket')}\nTOTAL VOLUME = {sym}{s['total']:,.2f}\n\n"
                f"{html.escape(self.m['team_a'])}\n🔴 Matched: {sym}{s['a']:,.2f} (change: +{sym}{da:,.2f})\n\n"
                f"{html.escape(self.m['team_b'])}\n🔴 Matched: {sym}{s['b']:,.2f} (change: +{sym}{db:,.2f})\n\nLast update: {stamp}")
    async def cycle(self):
        if not self.hit: return
        eid,_=self.hit; s=await asyncio.to_thread(self.snapshot,eid)
        if s is None: return
        row=self.db.execute("SELECT market,message,sent,a,b,closed FROM sportbex_state WHERE event=?",(eid,)).fetchone()
        oldmarket,mid,last,a,b,closed=row or (None,None,None,None,None,0)
        if closed: return
        if s.get("closed"):
            if mid: await asyncio.to_thread(self.bot.edit,mid,f"{html.escape(self.m['team_a'])} v {html.escape(self.m['team_b'])}\nMarket closed.")
            self.db.execute("INSERT OR REPLACE INTO sportbex_state VALUES(?,?,?,?,?,?,1)",(eid,oldmarket,mid,time.time(),a,b)); self.db.commit(); return
        now=time.time()
        if mid and last and now-last<300: return
        prior=(a,b) if a is not None and b is not None and oldmarket==s["market"] else None
        msg=self.message(s,prior)
        if mid: await asyncio.to_thread(self.bot.edit,mid,msg)
        else: mid=await asyncio.to_thread(self.bot.send,msg)
        self.db.execute("INSERT OR REPLACE INTO sportbex_state VALUES(?,?,?,?,?,?,0)",(eid,s["market"],mid,now,s["a"],s["b"])); self.db.commit()
        LOG.info("Telegram alert updated: event=%s market=%s A=%.2f B=%.2f total=%.2f",eid,s["market"],s["a"],s["b"],s["total"])
    async def run(self):
        discovery_retry_at=0
        while True:
            start=time.monotonic()
            if not self.hit and start>=discovery_retry_at and (not self.last_discovery or start-self.last_discovery>=300):
                try:
                    await asyncio.to_thread(self.discover)
                    discovery_retry_at=0
                except Exception as exc:
                    # Provider throttling/outage must never terminate the whole monitor.
                    discovery_retry_at=time.monotonic()+300
                    self.last_discovery=time.monotonic()
                    LOG.exception("SportBex discovery failed for %s v %s; will retry in 5 minutes: %s",
                                  self.m["team_a"],self.m["team_b"],exc)
            elif self.hit and start-self.last_discovery>=600:
                try:
                    await asyncio.to_thread(self.discover)
                except Exception:
                    LOG.exception("SportBex rediscovery failed; keeping the last known event")
                    self.last_discovery=time.monotonic()
            try:
                await self.cycle()
            except Exception:
                LOG.exception("SportBex cricket cycle failed")
            await asyncio.sleep(max(0,5-(time.monotonic()-start)))
async def main():
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if not KEY: raise RuntimeError("Missing SportBex key.")
    for n in ("CRICKET_TELEGRAM_BOT_TOKEN","CRICKET_TELEGRAM_CHAT_ID"):
        if not os.getenv(n): raise RuntimeError("Missing "+n)
    data=json.loads(Path("config/selected_matches.json").read_text()); ms=data.get("matches") or []
    if not ms: raise RuntimeError("No explicitly selected cricket matches.")
    LOG.info("SportBex Betfair cricket worker starting; poll=5s; Telegram refresh=300s; matches=%s", " | ".join(m["team_a"]+" v "+m["team_b"] for m in ms))
    bot=Bot()
    await asyncio.gather(*(Worker(m,dbopen(),bot).run() for m in ms))
if __name__=="__main__": asyncio.run(main())
