#!/usr/bin/env python3
"""docker-update-check web UI. Standard library only."""
import hmac
import json
import os
import subprocess
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STALE_MINUTES = float(os.environ.get("STALE_MINUTES", "60"))
PRUNE_PASSWORD = os.environ.get("PRUNE_PASSWORD", "")
# Setting a prune password also enables the button; ENABLE_PRUNE=true enables it without one.
ENABLE_PRUNE = bool(PRUNE_PASSWORD) or os.environ.get("ENABLE_PRUNE", "false").lower() == "true"
PORT = int(os.environ.get("PORT", "8390"))
VERSION = os.environ.get("APP_VERSION", "dev")  # set at build time from the GitHub release
SAVE_FILE = os.path.join(os.environ.get("DATA_DIR", "/data"), "last-check.json")
FIELDS = ["name", "image", "created", "age_days", "status", "version"]

state = {
    "containers": [],
    "last_checked": None,
    "duration": None,
    "running": False,
    "error": None,
    "reclaimable": None,
    "prune_enabled": ENABLE_PRUNE,
    "prune_password": bool(PRUNE_PASSWORD),
    "version": VERSION,
}
lock = threading.Lock()


def load_saved():
    try:
        with open(SAVE_FILE) as f:
            saved = json.load(f)
        state.update(containers=saved["containers"], last_checked=saved["last_checked"],
                     duration=saved.get("duration"))
    except Exception:
        pass


def save():
    try:
        tmp = SAVE_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump({k: state[k] for k in ("containers", "last_checked", "duration")}, f)
        os.replace(tmp, SAVE_FILE)
    except Exception:
        pass  # no volume mounted: keep working from memory


def reclaimable():
    try:
        out = subprocess.run(
            ["docker", "system", "df", "--format", "{{.Type}}\t{{.Reclaimable}}"],
            capture_output=True, text=True, timeout=60,
        ).stdout
        for line in out.splitlines():
            kind, _, value = line.partition("\t")
            if kind == "Images" and value:
                return value.split()[0]  # "71kB (0%)" -> "71kB"
    except Exception:
        pass
    return None


def run_check():
    with lock:
        if state["running"]:
            return
        state["running"] = True
    try:
        started = datetime.now(timezone.utc)
        p = subprocess.run(["/app/docker-update-check.sh"], capture_output=True, text=True, timeout=1800)
        rows = [dict(zip(FIELDS, l.split("\t"))) for l in p.stdout.splitlines()
                if len(l.split("\t")) == len(FIELDS)]
        err = p.stderr.strip() or "docker-update-check.sh failed" if p.returncode else None
        with lock:
            now = datetime.now(timezone.utc)
            state.update(containers=rows, error=err, last_checked=now.isoformat(),
                         duration=round((now - started).total_seconds(), 2))
            save()
    except Exception as e:
        with lock:
            state["error"] = str(e)
    finally:
        rec = reclaimable()
        with lock:
            state["running"] = False
            state["reclaimable"] = rec


def is_stale():
    with lock:
        last = state["last_checked"]
    if not last:
        return True
    age = datetime.now(timezone.utc) - datetime.fromisoformat(last)
    return age.total_seconds() > STALE_MINUTES * 60


def prune():
    p = subprocess.run(["docker", "image", "prune", "-a", "-f"],
                       capture_output=True, text=True, timeout=600)
    lines = (p.stdout + p.stderr).strip().splitlines()
    summary = next((l for l in reversed(lines) if "reclaimed" in l.lower()),
                   lines[-1] if lines else "Done.")
    rec = reclaimable()
    with lock:
        state["reclaimable"] = rec
    return {"ok": p.returncode == 0, "summary": summary}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            if is_stale():
                threading.Thread(target=run_check, daemon=True).start()
            self.reply(200, PAGE, "text/html")
        elif self.path == "/api/status":
            with lock:
                self.reply(200, json.dumps(state))
        else:
            self.reply(404, '{"error":"not found"}')

    def do_POST(self):
        # Custom header blocks other websites from triggering actions via your browser.
        if self.headers.get("X-Update-Check") != "1":
            return self.reply(403, '{"error":"forbidden"}')
        if self.path == "/api/check":
            threading.Thread(target=run_check, daemon=True).start()
            self.reply(202, '{"ok":true}')
        elif self.path == "/api/prune":
            if not ENABLE_PRUNE:
                return self.reply(403, '{"error":"Prune is disabled"}')
            if PRUNE_PASSWORD:
                try:
                    length = min(int(self.headers.get("Content-Length", 0)), 4096)
                    given = json.loads(self.rfile.read(length) or b"{}").get("password", "")
                except Exception:
                    given = ""
                if not hmac.compare_digest(given.encode(), PRUNE_PASSWORD.encode()):
                    time.sleep(1)  # slow down guessing
                    return self.reply(401, '{"error":"Wrong password"}')
            self.reply(200, json.dumps(prune()))
        else:
            self.reply(404, '{"error":"not found"}')


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>docker-update-check</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--fg:#1c1f24;--muted:#6b7280;--line:#e5e7eb;
--green:#15803d;--greenbg:#dcfce7;--amber:#b45309;--amberbg:#fef3c7;--red:#b91c1c;--redbg:#fee2e2;--grey:#4b5563;--greybg:#e5e7eb;--accent:#2563eb}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--card:#171a21;--fg:#e6e8eb;--muted:#9aa1ab;--line:#262b35;
--green:#4ade80;--greenbg:#12301d;--amber:#fbbf24;--amberbg:#3a2a0a;--red:#f87171;--redbg:#3b1414;--grey:#b0b6bf;--greybg:#262b35;--accent:#60a5fa}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif}
main{max-width:1400px;margin:0 auto;padding:24px 16px}
header{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;margin-bottom:16px}
h1{font-size:22px;margin:0}.muted{color:var(--muted);font-size:13px}
button{font:inherit;border:1px solid var(--line);background:var(--card);color:var(--fg);padding:7px 14px;border-radius:8px;cursor:pointer}
button:hover{border-color:var(--accent)}button:disabled{opacity:.5;cursor:default}
.summary{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin-bottom:16px;font-weight:600}
.wrap{background:var(--card);border:1px solid var(--line);border-radius:10px;overflow-x:auto}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:10px 14px;border-bottom:1px solid var(--line);white-space:nowrap}
th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);cursor:pointer}tr:last-child td{border-bottom:0}
td.img{font-family:ui-monospace,monospace;font-size:13px}
td.img,td.ver{white-space:normal;overflow-wrap:anywhere}
td.empty{color:var(--muted);text-align:center;padding:24px}
.badge{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600}
.uptodate{color:var(--green);background:var(--greenbg)}.update{color:var(--amber);background:var(--amberbg)}
.unreachable{color:var(--red);background:var(--redbg)}.local{color:var(--grey);background:var(--greybg)}
.prune{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin-top:16px}
.err{color:var(--red);margin-top:12px;white-space:pre-wrap}
.tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:12px}
.chip{padding:4px 12px;border-radius:999px;font-size:13px;font-weight:600;border:1px solid transparent}
.chip.all{background:var(--card);border-color:var(--line)}.chip span{opacity:.75;margin-left:4px}
.chip.on{box-shadow:0 0 0 2px var(--accent)}
#q{font:inherit;font-size:14px;margin-left:auto;width:240px;padding:6px 10px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--fg)}
@media (max-width:700px){
#q{width:100%;margin-left:0}
.wrap thead{display:none}table,tbody{display:block}
tr{display:grid;grid-template-columns:auto auto 1fr auto;grid-template-areas:"name name name st" "img img img img" "created age ver ver";
column-gap:12px;padding:12px 14px;border-bottom:1px solid var(--line)}tr:last-child{border-bottom:0}
td{padding:0;border:0;white-space:normal}td.name{grid-area:name;font-weight:600}td.st{grid-area:st;align-self:center}
td.img{grid-area:img;margin:2px 0 4px}td.created{grid-area:created}td.age{grid-area:age}td.ver{grid-area:ver}
td.created,td.age,td.ver{font-size:13px;color:var(--muted)}td.empty{grid-column:1/-1}
}
footer{text-align:center;color:var(--muted);font-size:13px;margin-top:32px}
footer a{color:var(--muted);text-decoration:none}footer a:hover{color:var(--fg);text-decoration:underline}
dialog{background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:12px;padding:20px;max-width:380px;width:calc(100% - 32px)}
dialog::backdrop{background:rgba(0,0,0,.5)}dialog p{margin:0 0 14px}
dialog input{font:inherit;width:100%;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg);margin-bottom:6px}
.actions{display:flex;justify-content:flex-end;gap:8px;margin-top:12px}#pmsg{color:var(--red);font-size:13px;min-height:1.2em}
</style></head><body><main>
<header><div><h1>docker-update-check</h1><div class="muted" id="when">Loading…</div></div>
<button id="check">Refresh</button></header>
<div class="summary" id="summary">…</div>
<div class="tools" id="tools" hidden><span id="chips" style="display:contents"></span><input type="search" id="q" placeholder="Search containers…" autocomplete="off"></div>
<div class="wrap"><table><thead><tr>
<th data-k="name">Container</th><th data-k="image">Image</th><th data-k="created">Created</th>
<th data-k="age_days">Age</th><th data-k="status">Status</th><th data-k="version">Version</th>
</tr></thead><tbody id="rows"></tbody></table></div>
<div class="prune" id="prunebox" hidden><button id="prune">Prune unused images</button>
<span class="muted" id="reclaim"></span></div>
<div class="err" id="err"></div>
<footer><span id="ver">docker-update-check</span> · <a href="https://github.com/slowm0e/docker-update-check" target="_blank" rel="noopener">GitHub</a> · <a href="https://github.com/slowm0e/docker-update-check/issues" target="_blank" rel="noopener">Report an issue</a></footer>
<dialog id="pdlg"><form id="pform" method="dialog">
<p>Remove every image not used by any container</p>
<input type="password" id="ppass" placeholder="Prune password" autocomplete="current-password">
<div id="pmsg"></div>
<div class="actions"><button type="button" id="pcancel">Cancel</button><button type="submit" id="pgo">Prune</button></div>
</form></dialog>
</main><script>
const LABEL={uptodate:"Up to date",update:"Update available",unreachable:"Registry unreachable",local:"Locally built"};
const ORDER={update:0,unreachable:1,local:2,uptodate:3};
let data=null,sortKey="status",timer=null,filter="all",query="";
const CHIPS=[["all","All"],["update","Needs update"],["unreachable","Could not check"],["local","Locally built"],["uptodate","Up to date"]];
const $=id=>document.getElementById(id);
const post=p=>fetch(p,{method:"POST",headers:{"X-Update-Check":"1"}});
function cell(tr,text,cls){const td=document.createElement("td");if(cls)td.className=cls;td.textContent=text;tr.appendChild(td);return td}
function render(){
  const s=data, all=[...s.containers];
  all.sort((a,b)=>sortKey==="status"?(ORDER[a.status]-ORDER[b.status])||a.name.localeCompare(b.name)
    :sortKey==="age_days"?b.age_days-a.age_days:String(a[sortKey]).localeCompare(String(b[sortKey])));
  // filter chips (only statuses that exist) and search
  if(filter!=="all"&&!all.some(r=>r.status===filter))filter="all";
  const chips=$("chips");chips.replaceChildren();
  for(const [k,label] of CHIPS){
    const n=k==="all"?all.length:all.filter(r=>r.status===k).length;
    if(k!=="all"&&!n)continue;
    const b=document.createElement("button");b.className="chip "+k+(filter===k?" on":"");
    b.textContent=label;const c=document.createElement("span");c.textContent=n;b.appendChild(c);
    b.onclick=()=>{filter=(filter===k)?"all":k;render()};chips.appendChild(b)}
  $("tools").hidden=!all.length;
  const q=query.trim().toLowerCase();
  const rows=all.filter(r=>(filter==="all"||r.status===filter)&&(!q||r.name.toLowerCase().includes(q)||r.image.toLowerCase().includes(q)));
  const tb=$("rows");tb.replaceChildren();
  for(const r of rows){const tr=document.createElement("tr");
    cell(tr,r.name,"name");cell(tr,r.image,"img");cell(tr,r.created,"created");cell(tr,r.age_days+"d","age");
    const td=cell(tr,"","st");const b=document.createElement("span");b.className="badge "+r.status;b.textContent=LABEL[r.status]||r.status;td.appendChild(b);
    cell(tr,r.version,"ver");tb.appendChild(tr)}
  if(all.length&&!rows.length){const tr=document.createElement("tr");const td=cell(tr,"No matching containers","empty");td.colSpan=6;tb.appendChild(tr)}
  const out=all.filter(r=>r.status==="update"),bad=all.filter(r=>r.status==="unreachable");
  $("summary").textContent=s.running&&!s.last_checked?"Running first check…":
    !all.length?"No containers found.":
    (out.length?`${out.length} container(s) need updating: ${out.map(r=>r.name).join(", ")}`:"Everything is up to date.")
    + (bad.length?`  ·  Could not check: ${bad.map(r=>r.name).join(", ")}`:"");
  $("when").textContent=(s.running?"Checking… ":"")+(s.last_checked?"Last checked "+new Date(s.last_checked).toLocaleString("sv-SE",{dateStyle:"short",timeStyle:"short"})+(s.duration!=null&&!s.running?` (took ${s.duration<60?s.duration.toFixed(2)+"s":Math.floor(s.duration/60)+"m "+(s.duration%60).toFixed(2).padStart(5,"0")+"s"})`:""):"Not checked yet");
  $("check").disabled=s.running;
  $("prunebox").hidden=!s.prune_enabled;
  $("reclaim").textContent=s.reclaimable?`${s.reclaimable} can be pruned`:"";
  $("err").textContent=s.error||"";
  $("ver").textContent="docker-update-check "+(s.version==="dev"?"dev":"v"+s.version);
}
async function load(){
  try{data=await (await fetch("/api/status")).json();render()}catch(e){$("when").textContent="Cannot reach server"}
  clearTimeout(timer);timer=setTimeout(load,data&&data.running?3000:60000);
}
$("q").oninput=e=>{query=e.target.value;render()};
$("check").onclick=async()=>{await post("/api/check");setTimeout(load,500)};
$("prune").onclick=()=>{
  $("ppass").hidden=!data.prune_password;$("ppass").value="";$("pmsg").textContent="";
  $("pdlg").showModal();if(data.prune_password)$("ppass").focus();
};
$("pcancel").onclick=()=>$("pdlg").close();
$("pform").onsubmit=async e=>{
  e.preventDefault();$("pgo").disabled=true;$("pmsg").textContent="Pruning…";
  try{
    const res=await fetch("/api/prune",{method:"POST",headers:{"X-Update-Check":"1","Content-Type":"application/json"},
      body:JSON.stringify({password:$("ppass").value})});
    const r=await res.json();
    if(!res.ok){$("pmsg").textContent=r.error;$("ppass").select();return}
    $("pdlg").close();load();
  }catch(err){$("pmsg").textContent="Cannot reach server"}finally{$("pgo").disabled=false}
};
document.querySelectorAll("th").forEach(th=>th.onclick=()=>{sortKey=th.dataset.k;render()});
load();
</script></body></html>"""


if __name__ == "__main__":
    load_saved()
    # Check once on startup; after that only when Refresh is clicked.
    threading.Thread(target=run_check, daemon=True).start()
    print(f"Listening on :{PORT}, checking on startup, prune {'enabled' if ENABLE_PRUNE else 'disabled'}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
