# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""studio — the operable audit control panel (a local app over the noesi engine).

Unlike the static verdict ledger, this re-runs the **actual detectors** when you
move a lever: change materiality, the overbill tolerance, the duplicate window,
or the Benford band and the engine recomputes which records clash and re-seals
every receipt. Nothing is faked client-side except text search and the verdict
chips.

    python -m noesis.audit.studio          # serve on http://127.0.0.1:8765
    python -m noesis.audit.studio --port 9000 --no-open

Runs on your machine (stdlib only). It reads the engagements collect() finds —
the Apollo reconstruction always, plus the ACL corpus and the fs snapshot when
present.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from noesis.audit.disposition import (
    STATUSES,
    apply_dispositions,
    load as load_dispositions,
    save as save_dispositions,
    set_disposition,
    summary_of_differences,
)
from noesis.audit import trail
from noesis.audit.ledger import DEFAULT_PARAMS, _STATE, _STYLE, collect

_FLOAT = {"materiality", "overbill_tol", "benford_marginal"}
_INT = {"dup_window"}
_DISPO = _STATE / "dispositions.json"
_TRAIL = _STATE / "trail.jsonl"
_UPLOADS = _STATE / "uploads"
_GL_FILES: list[str] = []   # client GL/TB files supplied at launch (--gl)


def _store_upload(filename: str, payload: bytes) -> dict:
    """Store a browser upload locally and register it for the next audit run."""
    safe_name = Path(filename).name
    if not safe_name or Path(safe_name).suffix.lower() != ".csv":
        raise ValueError("only CSV ledger files are accepted")
    if not payload:
        raise ValueError("uploaded CSV is empty")
    if len(payload) > 100 * 1024 * 1024:
        raise ValueError("uploaded CSV exceeds the 100 MB local limit")
    digest = hashlib.sha256(payload).hexdigest()
    _UPLOADS.mkdir(parents=True, exist_ok=True)
    target = _UPLOADS / f"{Path(safe_name).stem}-{digest[:12]}.csv"
    if not target.exists():
        target.write_bytes(payload)
    target_s = str(target.resolve())
    if target_s not in _GL_FILES:
        _GL_FILES.append(target_s)
    return {"filename": safe_name, "sha256": digest, "stored_as": target.name}


def _params(query: dict) -> dict:
    out: dict = {}
    for k in DEFAULT_PARAMS:
        if k in query and query[k] and query[k][0] != "":
            try:
                out[k] = int(query[k][0]) if k in _INT else float(query[k][0])
            except ValueError:
                pass
    return out


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):  # keep the console quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        route = urlparse(self.path)
        if route.path in ("/", "/index.html"):
            self._send(200, _PAGE.encode("utf-8"), "text/html; charset=utf-8")
        elif route.path == "/api/run":
            params = _params(parse_qs(route.query))
            data = collect(params=params, gl_files=_GL_FILES or None)
            apply_dispositions(data["rows"], load_dispositions(_DISPO))
            data["sad"] = summary_of_differences(
                data["rows"], materiality=data["params"]["materiality"])
            data["statuses"] = list(STATUSES)
            payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:
        route = urlparse(self.path)
        if route.path == "/api/upload":
            try:
                length = int(self.headers.get("Content-Length", 0))
                filename = parse_qs(route.query).get("filename", [""])[0]
                result = _store_upload(filename, self.rfile.read(length))
                self._send(
                    200,
                    json.dumps({"ok": True, **result}).encode("utf-8"),
                    "application/json",
                )
            except ValueError as exc:
                self._send(
                    400,
                    json.dumps({"ok": False, "error": str(exc)}).encode(),
                    "application/json",
                )
            return
        if route.path != "/api/dispose":
            self._send(404, b"not found", "text/plain")
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
            disp = load_dispositions(_DISPO)
            set_disposition(disp, body["finding_id"], body["status"], body.get("note", ""))
            save_dispositions(_DISPO, disp)
            trail.append(_TRAIL, {"finding_id": body["finding_id"], "status": body["status"],
                                  "note": body.get("note", "")}, actor="studio")
            self._send(200, b'{"ok":true}', "application/json")
        except (ValueError, KeyError) as exc:
            self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode(), "application/json")


def serve(port: int = 8765, *, open_browser: bool = True) -> None:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"noesi audit studio -> {url}  (Ctrl-C to stop)")  # noqa: T201
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001 — headless is fine
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")  # noqa: T201
    finally:
        httpd.server_close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m noesis.audit.studio", description=__doc__)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true", help="don't open a browser")
    ap.add_argument("--gl", action="append", metavar="CSV", default=[],
                    help="a real client GL/TB CSV to audit as an engagement (repeatable)")
    args = ap.parse_args(argv)
    _GL_FILES.extend(args.gl)
    if _GL_FILES:
        print(f"client GL files: {_GL_FILES}")  # noqa: T201
    serve(args.port, open_browser=not args.no_open)
    return 0


_MARKUP = """<div class="wrap">
<header class="top">
  <div>
    <div class="eyebrow">noesi · audit studio</div>
    <h1>Audit Studio</h1>
    <p class="sub">Set the question. The engine re-runs and re-seals every verdict.</p>
  </div>
  <button class="themetog" id="themetog" type="button">◐ Theme</button>
</header>

<section class="levers">
  <div class="lever">
    <label for="materiality">Materiality floor</label>
    <input type="number" id="materiality" min="0" step="1000" value="0">
    <span class="hint">hide exceptions below this $ (advisory always shown)</span>
  </div>
  <div class="lever">
    <label for="overbill_tol">Overbill tolerance</label>
    <input type="number" id="overbill_tol" min="0" max="1" step="0.005" value="0.02">
    <span class="hint">voucher vs PO, fraction</span>
  </div>
  <div class="lever">
    <label for="dup_window">Duplicate window</label>
    <input type="number" id="dup_window" min="1" max="365" step="1" value="14">
    <span class="hint">days (amount/date review)</span>
  </div>
  <div class="lever">
    <label for="benford_marginal">Benford marginal band</label>
    <input type="number" id="benford_marginal" min="0.001" max="0.05" step="0.001" value="0.015">
    <span class="hint">MAD above = nonconformity</span>
  </div>
  <div class="lever uploadlever">
    <label for="glupload">Local GL/TB CSV</label>
    <input type="file" id="glupload" accept=".csv,text/csv" multiple>
    <span class="hint">stays on this machine</span>
  </div>
  <button class="run" id="upload" type="button">Upload + audit</button>
  <button class="run" id="run" type="button">Run engagement ▸</button>
  <span class="status" id="status"></span>
</section>

<section class="stats" id="stats"></section>

<section class="sad" id="sad"></section>

<section class="rankpanel" id="rankpanel"></section>

<div class="controls">
  <span><label for="eng">Engagement</label>
  <select id="eng"><option value="">All</option></select></span>
  <div class="chips" id="chips"></div>
  <input type="search" id="q" placeholder="Search reason, key, policy…" aria-label="Search verdicts">
</div>

<div class="layout">
  <main>
    <div class="sectlabel">
      <div class="eyebrow" style="color:var(--muted)">Verdicts</div>
      <div class="hint" id="ledgerhint"></div>
    </div>
    <div class="ledger" id="ledger"></div>
  </main>
  <aside class="refused">
    <div class="stamp">
      <div class="eyebrow">Coverage</div>
      <h2>Refused / Not Concluded</h2>
      <p>What the engine declined to decide, at these settings.</p>
      <span class="mark">Refused</span>
    </div>
    <div class="reflist" id="reflist"></div>
  </aside>
</div>

<footer id="footer"></footer>
</div>"""

_STUDIO_STYLE = """<style>
.levers{display:flex;gap:14px;align-items:flex-end;flex-wrap:wrap;background:var(--surface);
  border:1px solid var(--hair);border-radius:12px;padding:14px 16px;margin-bottom:16px;box-shadow:var(--shadow)}
.lever{display:flex;flex-direction:column;gap:4px}
.lever label{font-size:11px;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}
.lever input{font:inherit;font-size:14px;font-family:var(--mono);color:var(--ink);background:var(--surface-2);
  border:1px solid var(--hair);border-radius:8px;padding:7px 9px;width:130px}
.lever input:focus{outline:2px solid var(--brass);outline-offset:1px}
.uploadlever input{width:240px;font-family:inherit;font-size:12px}
.lever .hint{font-size:10.5px;color:var(--faint)}
.run{font:inherit;font-weight:700;font-size:14px;color:#fff;background:var(--brass);border:0;
  border-radius:9px;padding:10px 16px;cursor:pointer;letter-spacing:.01em}
.run:hover{filter:brightness(1.06)}
.run:active{transform:translateY(1px)}
.status{font-size:12.5px;color:var(--muted);font-family:var(--mono)}

.sad{background:var(--surface);border:1px solid var(--hair);border-radius:12px;box-shadow:var(--shadow);
  margin-bottom:16px;overflow:hidden}
.sad .sadhead{display:flex;justify-content:space-between;align-items:baseline;gap:14px;flex-wrap:wrap;
  padding:14px 16px 10px;border-bottom:1px solid var(--hair)}
.sad h2{font-size:16px;margin:0;letter-spacing:-.01em}
.sad .thresh{display:flex;gap:16px;font-size:12px;color:var(--muted);font-family:var(--mono);flex-wrap:wrap}
.sad .thresh b{color:var(--ink)}
.sad .sadbody{padding:6px 16px 14px}
.sadtable{width:100%;border-collapse:collapse;font-size:13px}
.sadtable th{text-align:left;font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--faint);
  font-weight:600;padding:6px 8px;border-bottom:1px solid var(--hair)}
.sadtable td{padding:6px 8px;border-bottom:1px solid var(--hair);vertical-align:top}
.sadtable td.amt{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
.sadtable tr:last-child td{border-bottom:0}
.sad .totalrow td{font-weight:700;border-top:2px solid var(--hair)}
.sad .concl{margin:12px 16px 14px;border-radius:9px;padding:11px 13px;font-size:13.5px;font-weight:600;
  display:flex;align-items:center;gap:9px}
.sad .concl.ok{background:var(--agree-bg);color:var(--agree)}
.sad .concl.bad{background:var(--clash-bg);color:var(--clash)}
.sad .concl.pending{background:var(--surface-2);color:var(--muted)}
.sad .prog{font-size:12px;color:var(--faint);padding:0 16px 12px}
.sad .empty{margin:12px 16px;padding:16px;color:var(--faint)}
.disp{display:flex;align-items:center;gap:8px;margin-bottom:10px}
.disp label{font-size:11px;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}
.disp select{font:inherit;font-size:13px;color:var(--ink);background:var(--surface);
  border:1px solid var(--hair);border-radius:7px;padding:5px 8px}
.dbadge{font-size:10px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;border-radius:5px;
  padding:2px 6px;border:1px solid currentColor}
.d-unadjusted{color:var(--clash)} .d-adjusted{color:var(--orphan)} .d-cleared{color:var(--agree)}
.d-waived{color:var(--ambig)} .d-follow_up{color:var(--tension)}
.rankpanel{background:var(--surface);border:1px solid var(--hair);border-radius:12px;box-shadow:var(--shadow);
  margin-bottom:16px;overflow:hidden}
.rankpanel .rankhdr{padding:14px 16px 5px}
.rankpanel h2{font-size:16px;margin:0;letter-spacing:-.01em}
.rankpanel .rhint{margin:3px 0 0;font-size:11.5px;color:var(--faint)}
.ranktable{width:100%;border-collapse:collapse;font-size:13px}
.ranktable th{text-align:left;font-size:10.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--faint);
  font-weight:600;padding:8px 16px;border-bottom:1px solid var(--hair)}
.ranktable th.amt{text-align:right}
.ranktable td{padding:7px 16px;border-bottom:1px solid var(--hair)}
.ranktable td.amt{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
.ranktable td.risk{font-weight:700;color:var(--ink)}
.ranktable td.rk{color:var(--muted);font-family:var(--mono);width:1%}
.ranktable td.ent{font-family:var(--mono);font-size:12px}
.ranktable .bs{color:var(--faint);font-size:10px}
.ranktable tr:last-child td{border-bottom:0}
.matbadge{font-size:10px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;border-radius:5px;
  padding:2px 6px;border:1px solid currentColor}
.matbadge.mat{color:var(--clash)} .matbadge.immat{color:var(--muted)}
.rankagg{padding:10px 16px;font-size:12.5px;color:var(--muted);border-top:1px solid var(--hair)}
.rankagg b{color:var(--ink);font-family:var(--mono)}
</style>"""

_SCRIPT = """<script>
(function(){
  const VMETA={CLASH:{c:'--clash',b:'--clash-bg'},TENSION:{c:'--tension',b:'--tension-bg'},
    ORPHAN:{c:'--orphan',b:'--orphan-bg'},AGREE:{c:'--agree',b:'--agree-bg'},
    AMBIGUOUS:{c:'--ambig',b:'--ambig-bg'},ERROR:{c:'--error',b:'--ambig-bg'}};
  const $=s=>document.querySelector(s);
  const el=(t,c,txt)=>{const e=document.createElement(t);if(c)e.className=c;if(txt!=null)e.textContent=txt;return e;};
  const fmt=n=>(typeof n==='number')?n.toLocaleString(undefined,{maximumFractionDigits:4}):n;
  const SEAL='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" '+
    'stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>';
  let DATA=null; const active=new Set(); let chipsBuilt=false;

  const LEVERS=['materiality','overbill_tol','dup_window','benford_marginal'];
  function query(){return LEVERS.map(k=>k+'='+encodeURIComponent($('#'+k).value)).join('&');}

  async function run(){
    $('#status').textContent='running engine…';
    const t0=performance.now();
    const res=await fetch('/api/run?'+query());
    DATA=await res.json();
    const ms=Math.round(performance.now()-t0);
    const s=DATA.summary;
    $('#status').textContent=s.total+' verdicts · '+s.refusals+' refused · '+
      (s.trivial_excluded||0)+' clearly trivial · re-sealed in '+ms+' ms';
    buildEngAndChips(); renderRefusals(); render(); renderSAD(); renderRanking();
  }

  async function upload(){
    const files=Array.from($('#glupload').files||[]);
    if(!files.length){$('#status').textContent='choose one or more CSV files';return;}
    $('#status').textContent='uploading locally???';
    try{
      for(const file of files){
        const res=await fetch('/api/upload?filename='+encodeURIComponent(file.name),{
          method:'POST',headers:{'Content-Type':'text/csv'},body:file});
        const out=await res.json();
        if(!res.ok)throw new Error(out.error||'upload failed');
      }
      $('#glupload').value='';
      await run();
    }catch(err){$('#status').textContent=String(err.message||err);}
  }

  function postDispose(r){
    fetch('/api/dispose',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({finding_id:r.engagement+'|'+r.domain+'|'+r.key,status:r.disposition||'undisposed'})})
      .catch(()=>{});
  }
  const money=n=>'$'+Math.round(n).toLocaleString();
  const money2=n=>'$'+n.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});

  function renderRanking(){
    const box=$('#rankpanel');box.innerHTML='';
    const rk=DATA.research_ranking;
    if(!rk||!rk.ranked||!rk.ranked.length){box.style.display='none';return;}
    box.style.display='';
    const head=el('div','rankhdr');
    head.appendChild(el('h2',null,'Research queue — ranked by believed dollars at risk'));
    head.appendChild(el('p','rhint','Exposure (Σ amounts, additive quantale) × structural belief'+
      (rk.engagement?(' · '+rk.engagement):'')+'. Re-ranked under the current materiality lever; '+
      'order is materiality-independent, the Materiality column flags exposure ≥ materiality.'));
    box.appendChild(head);
    const t=el('table','ranktable');
    t.innerHTML='<thead><tr><th>#</th><th>Vendor</th><th class="amt">Findings</th>'+
      '<th class="amt">Exposure $</th><th class="amt">Belief</th><th class="amt">Risk $</th>'+
      '<th>Materiality</th></tr></thead>';
    const tb=el('tbody');
    rk.ranked.forEach((r,i)=>{
      const tr=el('tr');
      tr.appendChild(el('td','rk',String(i+1)));
      tr.appendChild(el('td','ent',r.entity.replace('vendor:','').replace('account:','')));
      tr.appendChild(el('td','amt',String(r.n_findings)));
      tr.appendChild(el('td','amt',money2(r.exposure)));
      const bc=el('td','amt',r.belief.toFixed(3));
      if(r.belief_source==='single_detector_proxy')bc.appendChild(el('span','bs',' ·proxy'));
      tr.appendChild(bc);
      tr.appendChild(el('td','amt risk',money2(r.risk_score)));
      const mc=el('td','matcell');
      if(r.individually_material===true)mc.appendChild(el('span','matbadge mat','material'));
      else if(r.individually_material===false)mc.appendChild(el('span','matbadge immat','immaterial alone'));
      tr.appendChild(mc);tb.appendChild(tr);
    });
    t.appendChild(tb);box.appendChild(t);
    const st=rk.stats||{};
    const agg=el('div','rankagg');
    agg.innerHTML='Aggregate exposure <b>'+money2(st.aggregate_exposure||0)+'</b> across '+
      (st.entities||0)+' vendors'+(st.materiality?(' · <b>'+st.individually_material+
      '</b> individually material · immaterial-in-isolation aggregate <b>'+
      money2(st.immaterial_in_isolation_aggregate||0)+'</b> → flows to the SAD'):'');
    box.appendChild(agg);
  }

  function computeSAD(){
    const M=parseFloat($('#materiality').value)||0;
    const byId={};   // one candidate misstatement per finding id; rows sharing an id sum
    DATA.rows.forEach(r=>{
      if(!((r.verdict==='CLASH'||r.verdict==='ORPHAN')&&typeof r.score==='number'))return;
      const id=r.engagement+'|'+r.domain+'|'+r.key;
      const g=byId[id]||(byId[id]={disp:r.disposition||'undisposed',amount:0,reason:r.reason,eng:r.engagement});
      g.amount+=Math.abs(r.score);
    });
    const cands=Object.values(byId);
    const unadj=cands.filter(g=>g.disp==='unadjusted')
      .map(g=>({reason:g.reason,eng:g.eng,amount:g.amount})).sort((a,b)=>b.amount-a.amount);
    const tot=unadj.reduce((s,x)=>s+x.amount,0);
    const disposed=cands.filter(g=>g.disp!=='undisposed').length;
    return {M,perf:M?M*0.75:null,triv:M?M*0.05:0,unadj,adjCount:cands.filter(g=>g.disp==='adjusted').length,
      tot,cand:cands.length,disposed,undisposed:cands.length-disposed,concl:M?(tot<M?'immaterial':'material'):null};
  }

  function renderSAD(){
    const s=computeSAD(),box=$('#sad');box.innerHTML='';
    const head=el('div','sadhead');
    const h=el('div');h.appendChild(el('h2',null,'Summary of Audit Differences'));head.appendChild(h);
    const th=el('div','thresh');
    th.innerHTML=s.M?('Overall materiality <b>'+money(s.M)+'</b> · Performance <b>'+money(s.perf)+
      '</b> · Clearly trivial <b>'+money(s.triv)+'</b>'):'Set a materiality above to conclude.';
    head.appendChild(th);box.appendChild(head);
    const bodyEl=el('div','sadbody');
    if(!s.unadj.length){bodyEl.appendChild(el('div','empty',
      'No unadjusted misstatements yet. Expand a finding and set its disposition to “unadjusted” to accumulate it here.'));}
    else{
      const t=el('table','sadtable');
      t.innerHTML='<thead><tr><th>Unadjusted misstatement</th><th>Engagement</th><th style="text-align:right">Amount</th></tr></thead>';
      const tb=el('tbody');
      s.unadj.forEach(x=>{const tr=el('tr');tr.appendChild(el('td',null,x.reason));
        tr.appendChild(el('td',null,x.eng));tr.appendChild(el('td','amt',money(x.amount)));tb.appendChild(tr);});
      const tr=el('tr','totalrow');tr.appendChild(el('td',null,'Aggregate unadjusted'));
      tr.appendChild(el('td',null,''));tr.appendChild(el('td','amt',money(s.tot)));tb.appendChild(tr);
      t.appendChild(tb);bodyEl.appendChild(t);
    }
    box.appendChild(bodyEl);
    const c=el('div','concl '+(s.concl==='immaterial'?'ok':s.concl==='material'?'bad':'pending'));
    c.textContent=!s.concl?'Set overall materiality to reach a conclusion.'
      :s.concl==='immaterial'?'Aggregate unadjusted '+money(s.tot)+' is below materiality '+money(s.M)+
        ' — unadjusted differences are immaterial, individually and in aggregate.'
      :'Aggregate unadjusted '+money(s.tot)+' meets or exceeds materiality '+money(s.M)+
        ' — propose adjustment or qualify the opinion.';
    box.appendChild(c);
    const p=el('div','prog');p.textContent=s.cand+' candidate misstatements · '+s.disposed+' disposed · '+
      s.undisposed+' undisposed'+(s.adjCount?' · '+s.adjCount+' to be adjusted by client':'');
    box.appendChild(p);
  }

  function buildEngAndChips(){
    const engSel=$('#eng'); const cur=engSel.value;
    engSel.innerHTML='<option value="">All</option>';
    DATA.engagements.forEach(e=>{const o=el('option',null,e.name);o.value=e.name;engSel.appendChild(o);});
    engSel.value=cur;
    if(chipsBuilt) return;
    const present=Object.keys(DATA.summary.by_verdict);
    ['CLASH','TENSION','ORPHAN','AGREE','AMBIGUOUS','ERROR'].filter(v=>present.includes(v)||true).forEach(()=>{});
    const box=$('#chips'); box.innerHTML='';
    ['CLASH','TENSION','ORPHAN','AGREE','AMBIGUOUS'].forEach(v=>{
      const m=VMETA[v]; active.add(v);
      const c=el('button','chip');c.type='button';c.setAttribute('aria-pressed','true');
      c.style.setProperty('--cv','var('+m.c+')');c.style.setProperty('--cvb','var('+m.b+')');
      c.appendChild(el('span','dot'));const lab=el('span',null,v);c.appendChild(lab);
      c.dataset.v=v;
      c.onclick=()=>{active.has(v)?active.delete(v):active.add(v);c.setAttribute('aria-pressed',active.has(v));render();};
      box.appendChild(c);
    });
    chipsBuilt=true;
  }

  function filtered(){
    const eng=$('#eng').value,q=$('#q').value.trim().toLowerCase();
    return DATA.rows.filter(r=>{
      if(eng&&r.engagement!==eng)return false;
      if(!active.has(r.verdict))return false;
      if(q){const hay=(r.reason+' '+r.key+' '+r.policy+' '+r.domain).toLowerCase();if(!hay.includes(q))return false;}
      return true;
    });
  }

  function rowEl(r){
    const m=VMETA[r.verdict]||{c:'--muted',b:'--ambig-bg'};
    const row=el('div','row');row.tabIndex=0;
    row.style.setProperty('--sv','var('+m.c+')');row.style.setProperty('--svb','var('+m.b+')');
    const head=el('div','head');head.appendChild(el('div','pill',r.verdict));
    const mid=el('div','mid');mid.appendChild(el('div','reason',r.reason));
    const meta=el('div','meta');
    meta.appendChild(el('span','tag',r.engagement));
    meta.appendChild(el('span','tag mono',r.policy));
    const badge=el('span','dbadge');
    const updateBadge=()=>{const d=r.disposition||'undisposed';badge.className='dbadge d-'+d;
      badge.textContent=(d!=='undisposed')?d.replace('_',' '):'';badge.style.display=(d!=='undisposed')?'':'none';};
    updateBadge();meta.appendChild(badge);
    mid.appendChild(meta);head.appendChild(mid);
    const amt=el('div','amt');amt.appendChild(el('div','s',r.score==null?'—':fmt(r.score)));
    const seal=el('div','seal');seal.innerHTML=SEAL+'<span>'+r.receipt.slice(0,8)+'</span>';amt.appendChild(seal);
    head.appendChild(amt);row.appendChild(head);
    const body=el('div','body');
    const candidate=(r.verdict==='CLASH'||r.verdict==='ORPHAN')&&typeof r.score==='number';
    const disp=el('div','disp');disp.appendChild(el('label',null,'Disposition'));
    const sel=document.createElement('select');
    (DATA.statuses||['undisposed']).forEach(st=>{const o=el('option',null,st.replace('_',' '));o.value=st;
      if(st===(r.disposition||'undisposed'))o.selected=true;sel.appendChild(o);});
    sel.onclick=e=>e.stopPropagation();
    sel.onchange=e=>{e.stopPropagation();r.disposition=sel.value;updateBadge();postDispose(r);renderSAD();};
    disp.appendChild(sel);
    if(!candidate){const n=el('span',null,'not a candidate misstatement (advisory / agree)');
      n.style.fontSize='11px';n.style.color='var(--faint)';disp.appendChild(n);}
    body.appendChild(disp);
    const kv=el('dl','kv');
    [['verdict',r.verdict],['domain',r.domain],['policy',r.policy],
     ['sources',(r.sources||[]).join('  ⇄  ')],['score',r.score==null?'—':fmt(r.score)]]
      .forEach(([a,b])=>{kv.appendChild(el('dt',null,a));kv.appendChild(el('dd',null,String(b)));});
    body.appendChild(kv);
    const ev=Object.entries(r.evidence||{}).filter(([k])=>k!=='parameters');
    if(ev.length){const g=el('div','evgrid');g.appendChild(el('h4',null,'Evidence'));
      const t=el('table','evtable');const tb=el('tbody');
      ev.forEach(([a,b])=>{const tr=el('tr');tr.appendChild(el('td',null,a));
        tr.appendChild(el('td',null,b==null?'—':(typeof b==='object'?JSON.stringify(b):String(b))));tb.appendChild(tr);});
      t.appendChild(tb);g.appendChild(t);body.appendChild(g);}
    const params=(r.evidence||{}).parameters;
    if(params){const p=el('div','params');p.appendChild(el('div','paramh','Procedure parameters'));
      p.appendChild(el('div',null,Object.entries(params).map(([k,v])=>k+'='+v).join('   ')));body.appendChild(p);}
    const rc=el('div','receipt');rc.innerHTML='<b>receipt</b> '+r.receipt;body.appendChild(rc);
    row.appendChild(body);
    const toggle=()=>row.classList.toggle('open');
    head.onclick=toggle;row.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();toggle();}};
    return row;
  }

  function render(){
    const rows=filtered();const box=$('#ledger');box.innerHTML='';
    const hidden=DATA.rows.length-rows.length;
    $('#ledgerhint').textContent=rows.length+' shown'+(hidden>0?'  ·  '+hidden+' filtered out':'');
    if(!rows.length)box.appendChild(el('div','empty','No verdicts match these filters.'));
    else rows.forEach(r=>box.appendChild(rowEl(r)));
    renderStats(rows);
  }

  function renderStats(rows){
    const box=$('#stats');box.innerHTML='';
    const counts={};rows.forEach(r=>counts[r.verdict]=(counts[r.verdict]||0)+1);
    const tiles=[['Verdicts shown',rows.length,null]];
    ['CLASH','TENSION','ORPHAN','AGREE'].forEach(v=>tiles.push([v,counts[v]||0,VMETA[v]]));
    tiles.push(['Below materiality',DATA.summary.below_materiality||0,{c:'--muted'}]);
    tiles.push(['Not concluded',DATA.summary.refusals,{c:'--brass'}]);
    tiles.forEach(([label,n,m])=>{const s=el('div','stat'+(m?' v':''));
      if(m)s.style.setProperty('--sv','var('+m.c+')');
      s.appendChild(el('div','n',String(n)));s.appendChild(el('div','l',label));box.appendChild(s);});
  }

  function renderRefusals(){
    const rl=$('#reflist');rl.innerHTML='';
    DATA.refusals.forEach(f=>{const d=el('div','ref');
      const it=el('div','item');it.textContent=f.item;it.appendChild(el('span','scope',f.scope));d.appendChild(it);
      d.appendChild(el('div','why',f.reason));d.appendChild(el('div','eng',f.engagement));rl.appendChild(d);});
    $('#footer').innerHTML='Every row is a canonical <b>noesis-seam-verdict-v1</b> receipt, re-sealed under the '+
      'current levers. Real data on a publisher tutorial corpus, a reconstructed benchmark, and live SEC filings — '+
      '<b>no fraud labels</b>, so no precision/recall is claimed. Receipts are reproducible and tamper-evident, '+
      'not signed or independently witnessed.';
  }

  $('#upload').onclick=upload;
  $('#run').onclick=run;
  $('#eng').onchange=render;$('#q').oninput=render;
  document.querySelectorAll('.lever input').forEach(i=>i.addEventListener('keydown',e=>{if(e.key==='Enter')run();}));
  const root=document.documentElement;
  $('#themetog').onclick=()=>{const cur=root.getAttribute('data-theme')||
    (matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light');
    root.setAttribute('data-theme',cur==='dark'?'light':'dark');};
  run();
})();
</script>"""

_PAGE = (
    "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
    "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
    "<title>Audit Studio — noesi</title>\n" + _STYLE + "\n" + _STUDIO_STYLE +
    "\n</head>\n<body>\n" + _MARKUP + "\n" + _SCRIPT + "\n</body>\n</html>\n"
)


if __name__ == "__main__":
    raise SystemExit(main())
