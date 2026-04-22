import os, json, requests
from datetime import datetime

NOTION_TOKEN = os.environ["NOTION_TOKEN"]
DB_ID = "12b624f918e18349810381a6aa761a3a"  # TRADES DB
MISSED_DB_ID = "cdf624f918e18381bf7301d595311589"  # MISSED TRADES DB

HEADERS = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Notion-Version": "2022-06-28",
    "Content-Type": "application/json"
}

def fetch_all_pages(db_id):
    pages, cursor = [], None
    while True:
        body = {"page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        r = requests.post(f"https://api.notion.com/v1/databases/{db_id}/query", headers=HEADERS, json=body)
        data = r.json()
        pages.extend(data.get("results", []))
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
    return pages

def parse_trade(page):
    p = page.get("properties", {})
    def sel(key):
        s = p.get(key, {}).get("select")
        return s["name"] if s else ""
    def num(key):
        return p.get(key, {}).get("number")
    def chk(key):
        return p.get(key, {}).get("checkbox", False)
    def msel(key):
        return [o["name"] for o in p.get(key, {}).get("multi_select", [])]
    def date(key):
        d = p.get(key, {}).get("date")
        return d["start"] if d else ""
    def title():
        t = p.get("Name", {}).get("title", [])
        return t[0]["plain_text"] if t else ""

    sl = num("SL") or 0
    tp = num("TP") or 0
    rr = round(tp / sl, 2) if sl else None
    pnl = num("Profit/Loss")
    win = (pnl > 0) if pnl is not None else None

    return {
        "name": title(),
        "date": date("Date"),
        "pair": sel("Pairs"),
        "dir": sel("Direction"),
        "session": sel("Session"),
        "model": sel("Model"),
        "sl": sl,
        "tp": tp,
        "rr": rr,
        "pnl": pnl,
        "rating": num("Rating(1-5)"),
        "rules": chk("Followed rules"),
        "ptags": msel("Positive tags"),
        "ntags": msel("Negative tags"),
        "win": win,
        "url": page.get("url", "")
    }

def build_stats(trades):
    valid = [t for t in trades if t["win"] is not None]
    wins = [t for t in valid if t["win"]]
    losses = [t for t in valid if not t["win"]]
    total = len(valid)
    wr = round(wins.__len__() / total * 100, 1) if total else 0
    pnl = sum(t["pnl"] or 0 for t in trades)
    gross_win = sum(t["pnl"] or 0 for t in wins)
    gross_loss = abs(sum(t["pnl"] or 0 for t in losses))
    pf = round(gross_win / gross_loss, 2) if gross_loss else None
    rules_pct = round(sum(1 for t in trades if t["rules"]) / len(trades) * 100) if trades else 0
    rrs = [t["rr"] for t in trades if t["rr"]]
    avg_rr = round(sum(rrs)/len(rrs), 2) if rrs else None
    return {"wr": wr, "pnl": pnl, "pf": pf, "rules_pct": rules_pct, "avg_rr": avg_rr, "total": len(trades), "wins": len(wins), "losses": len(losses)}

print("Fetching trades from Notion...")
raw = fetch_all_pages(DB_ID)
trades = [parse_trade(p) for p in raw]
trades = [t for t in trades if t["date"]]  # skip empty rows
trades.sort(key=lambda t: t["date"])
stats = build_stats(trades)
print(f"Fetched {len(trades)} trades. Win rate: {stats['wr']}%, P&L: {stats['pnl']}")

trades_json = json.dumps(trades, ensure_ascii=False)
stats_json = json.dumps(stats, ensure_ascii=False)
updated = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>MOHA Trade Journal Analytics</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.js"></script>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#fff;color:#111;font-size:14px;line-height:1.5}}
a{{color:inherit;text-decoration:none}}
.header{{display:flex;align-items:center;gap:10px;padding:16px 32px 8px}}
.title{{font-size:28px;font-weight:700;letter-spacing:-.5px;padding:0 32px 12px}}
.updated{{font-size:11px;color:#aaa;padding:0 32px 12px}}
.nav-bar{{display:flex;border-bottom:1px solid #e8e8e8;padding:0 32px;margin-bottom:24px}}
.nav-item{{display:flex;align-items:center;gap:6px;padding:8px 20px;font-size:13px;color:#555;cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap}}
.nav-item.active{{color:#111;border-bottom-color:#1a7a4a}}
.main{{display:grid;grid-template-columns:320px 1fr;gap:20px;padding:0 32px 40px}}
.quick-actions{{background:#f9f9f9;border:1px solid #ebebeb;border-radius:10px;padding:18px 20px;margin-bottom:16px}}
.qa-title{{font-size:13px;font-weight:600;margin-bottom:12px}}
.qa-item{{display:flex;align-items:center;gap:6px;font-size:13px;color:#1a7a4a;padding:6px 0;cursor:pointer;font-weight:500}}
.card{{background:#fff;border:1px solid #ebebeb;border-radius:10px;padding:18px 20px;margin-bottom:16px}}
.card-title{{font-size:12px;font-weight:600;color:#444;text-align:center;margin-bottom:8px}}
.chart-wrap{{position:relative}}
.stats-row{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:18px}}
.stat-box{{border:1px solid #ebebeb;border-radius:10px;padding:16px 18px;display:flex;align-items:flex-start;justify-content:space-between}}
.stat-label{{font-size:12px;color:#888;margin-bottom:4px}}
.stat-val{{font-size:22px;font-weight:700}}
.stat-icon{{font-size:16px;color:#ccc;margin-top:2px}}
.green{{color:#1a7a4a}}.red{{color:#dc2626}}
.cal-card{{border:1px solid #ebebeb;border-radius:10px;padding:18px 20px}}
.cal-hdr{{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}}
.cal-nav{{display:flex;align-items:center;gap:8px}}
.cal-month{{font-size:14px;font-weight:600}}
.cal-arrow{{background:none;border:none;cursor:pointer;font-size:18px;color:#555;padding:0 4px;border-radius:4px;line-height:1}}
.cal-arrow:hover{{background:#f0f0f0}}
.cal-meta{{font-size:12px;color:#888}}
.cal-meta span{{font-weight:600;color:#1a7a4a}}
.cal-days{{display:grid;grid-template-columns:repeat(6,1fr) 88px;gap:1px;margin-bottom:2px}}
.cal-day-name{{font-size:11px;color:#aaa;text-align:center;padding:4px 0;font-weight:500}}
.cal-grid{{display:grid;grid-template-columns:repeat(6,1fr) 88px;gap:1px;background:#f0f0f0;border:1px solid #e8e8e8;border-radius:8px;overflow:hidden}}
.cal-cell{{background:#fff;min-height:68px;padding:7px;font-size:11px}}
.cal-cell.other{{background:#fafafa}}
.cal-cell.win{{background:#f0f9f4}}
.cal-cell.loss{{background:#fff5f5}}
.cal-cell.mixed{{background:#fffbeb}}
.cal-num{{font-size:12px;color:#bbb;margin-bottom:3px}}
.cal-count{{font-size:13px;font-weight:700}}
.cal-pnl{{font-size:12px;font-weight:600}}
.cal-sum{{background:#fff;min-height:68px;padding:7px;font-size:11px;border-left:1px solid #ebebeb}}
.cal-sum-label{{color:#bbb;margin-bottom:2px;font-size:10px}}
.cal-sum-val{{font-size:12px;font-weight:600}}
.trades-table{{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:8px}}
.trades-table th{{padding:8px 12px;text-align:left;font-size:10px;font-weight:600;color:#aaa;text-transform:uppercase;letter-spacing:.05em;border-bottom:1px solid #ebebeb;background:#fafafa}}
.trades-table td{{padding:9px 12px;border-bottom:1px solid #f5f5f5;color:#111}}
.trades-table tr:hover td{{background:#fafafa}}
.badge{{display:inline-flex;align-items:center;padding:2px 7px;border-radius:4px;font-size:10.5px;font-weight:500}}
.bwin{{background:#dcfce7;color:#15803d}}.bloss{{background:#fee2e2;color:#b91c1c}}
.bbuy{{background:#eff6ff;color:#1d4ed8}}.bsell{{background:#fdf4ff;color:#7e22ce}}
.btag{{background:#f3f4f6;color:#555;font-size:10px;margin-right:3px;padding:1px 5px;border-radius:3px}}
.stars{{color:#f59e0b}}
.section-title{{font-size:13px;font-weight:600;color:#111;margin:20px 0 10px}}
.empty{{text-align:center;padding:32px;color:#bbb;font-size:13px}}
.tab-bar{{display:flex;gap:6px;margin-bottom:16px}}
.tab{{padding:5px 14px;border-radius:20px;font-size:12px;cursor:pointer;border:1px solid #e0e0e0;color:#555;background:#fff}}
.tab.on{{background:#1a7a4a;color:#fff;border-color:#1a7a4a}}
.pg{{display:none}}.pg.on{{display:block}}
</style>
</head>
<body>

<div class="header">
  <svg width="32" height="32" viewBox="0 0 32 32"><rect width="32" height="32" rx="5" fill="#f0f9f4"/><path d="M6 24V10l11-3 8 2.5V24l-8 1.5L6 24z" fill="#1a7a4a" opacity=".12"/><polyline points="6,22 6,10 17,7 17,25" stroke="#1a7a4a" stroke-width="2" fill="none" stroke-linejoin="round"/><rect x="17" y="7" width="8" height="18" rx="1" fill="#1a7a4a" opacity=".18" stroke="#1a7a4a" stroke-width="1.5"/></svg>
</div>
<div class="title">TRADE JOURNAL+ANALYTICS</div>
<div class="updated">Last synced: {updated} · {len(trades)} trades</div>

<div class="nav-bar">
  <div class="nav-item active">◎ ANALYTICS</div>
  <div class="nav-item">📋 REVIEW</div>
  <div class="nav-item">📗 TRADES DB</div>
  <div class="nav-item">📗 MISSED TRADES DB</div>
  <div class="nav-item">📊 MILESTONES</div>
</div>

<div class="main">
  <!-- LEFT -->
  <div>
    <div class="quick-actions">
      <div class="qa-title">Quick Actions</div>
      <div class="qa-item">+ TRADE ENTRY</div>
      <div class="qa-item">+ DAILY REVIEW</div>
    </div>
    <div class="card">
      <div class="card-title">Performance Profile</div>
      <div class="chart-wrap" style="height:200px"><canvas id="radar" role="img" aria-label="Performance radar">Radar chart.</canvas></div>
    </div>
    <div class="card">
      <div class="card-title">Daily Performance</div>
      <div class="chart-wrap" style="height:170px"><canvas id="barDaily" role="img" aria-label="Daily P&L">Daily bar chart.</canvas></div>
      <div style="display:flex;gap:14px;justify-content:center;margin-top:8px">
        <span style="display:flex;align-items:center;gap:5px;font-size:11px;color:#555"><span style="width:10px;height:3px;background:#1a7a4a;display:inline-block;border-radius:2px"></span>P&L</span>
        <span style="display:flex;align-items:center;gap:5px;font-size:11px;color:#555"><span style="width:10px;height:3px;background:#a8d5bc;display:inline-block;border-radius:2px"></span>Trades</span>
      </div>
    </div>
  </div>

  <!-- RIGHT -->
  <div>
    <div class="stats-row">
      <div class="stat-box"><div><div class="stat-label">Win Rate</div><div class="stat-val" id="s-wr" style="color:#1a7a4a">—</div></div><div class="stat-icon">◎</div></div>
      <div class="stat-box"><div><div class="stat-label">Total P&L</div><div class="stat-val" id="s-pnl">—</div></div><div class="stat-icon">$</div></div>
      <div class="stat-box"><div><div class="stat-label">Avg RR</div><div class="stat-val" id="s-rr">—</div></div><div class="stat-icon">↕</div></div>
      <div class="stat-box"><div><div class="stat-label">Profit Factor</div><div class="stat-val" id="s-pf">—</div></div><div class="stat-icon">✓</div></div>
    </div>

    <div class="cal-card">
      <div class="cal-hdr">
        <div class="cal-nav">
          <button class="cal-arrow" onclick="prevMonth()">‹</button>
          <div class="cal-month" id="cal-label">—</div>
          <button class="cal-arrow" onclick="nextMonth()">›</button>
        </div>
        <div class="cal-meta">P/L: <span id="cal-pnl">—</span> &nbsp; Trades: <span id="cal-count">—</span></div>
      </div>
      <div class="cal-days" id="cal-days"></div>
      <div class="cal-grid" id="cal-grid"></div>
    </div>

    <div class="section-title">All Trades</div>
    <div class="tab-bar">
      <div class="tab on" onclick="filterTrades('',this)">All</div>
      <div class="tab" onclick="filterTrades('WIN',this)">WIN</div>
      <div class="tab" onclick="filterTrades('LOSS',this)">LOSS</div>
      <div class="tab" onclick="filterTrades('EURUSD',this)">EURUSD</div>
      <div class="tab" onclick="filterTrades('XAUUSD',this)">XAUUSD</div>
      <div class="tab" onclick="filterTrades('NAS100',this)">NAS100</div>
    </div>
    <div style="border:1px solid #ebebeb;border-radius:10px;overflow:hidden">
      <table class="trades-table">
        <thead><tr><th>Date</th><th>Name</th><th>Pair</th><th>Dir</th><th>Session</th><th>SL</th><th>TP</th><th>RR</th><th>P&L</th><th>Rating</th><th>Tags</th><th>Rules</th><th>Outcome</th></tr></thead>
        <tbody id="trades-tbody"></tbody>
      </table>
    </div>
  </div>
</div>

<script>
const TRADES = {trades_json};
const STATS = {stats_json};

// Stats
document.getElementById('s-wr').textContent = STATS.wr + '%';
document.getElementById('s-wr').className = 'stat-val ' + (STATS.wr >= 50 ? 'green' : 'red');
document.getElementById('s-pnl').textContent = '$' + (STATS.pnl >= 0 ? '' : '-') + Math.abs(STATS.pnl).toFixed(0);
document.getElementById('s-pnl').className = 'stat-val ' + (STATS.pnl >= 0 ? 'green' : 'red');
document.getElementById('s-rr').textContent = STATS.avg_rr ?? '—';
document.getElementById('s-pf').textContent = STATS.pf ?? '—';
document.getElementById('s-pf').className = 'stat-val ' + (STATS.pf >= 1 ? 'green' : 'red');

// Radar
const wins = TRADES.filter(t=>t.win===true).length;
const total = TRADES.length;
const wr = total ? wins/total*100 : 0;
const rulesPct = total ? TRADES.filter(t=>t.rules).length/total*100 : 0;
const avgRating = (()=>{{const r=TRADES.filter(t=>t.rating);return r.length?r.reduce((a,t)=>a+t.rating,0)/r.length*20:0;}})();
const grossWin = TRADES.filter(t=>t.win).reduce((a,t)=>a+(t.pnl||0),0);
const grossLoss = Math.abs(TRADES.filter(t=>t.win===false).reduce((a,t)=>a+(t.pnl||0),0))||1;
const pfScore = Math.min(100, grossWin/grossLoss*20);
new Chart(document.getElementById('radar'),{{
  type:'radar',
  data:{{labels:['Win Rate','Recovery Factor','Profit Factor','Consistency Score','Plan Adherence'],
    datasets:[{{data:[wr,Math.min(100,STATS.pnl>0?65:20),pfScore,avgRating,rulesPct],
      backgroundColor:'rgba(26,122,74,0.15)',borderColor:'#1a7a4a',borderWidth:2,pointBackgroundColor:'#1a7a4a',pointRadius:3}}]}}}},
  options:{{responsive:true,maintainAspectRatio:false,plugins:{{legend:{{display:false}}}},
    scales:{{r:{{min:0,max:100,ticks:{{stepSize:20,font:{{size:9}},color:'#aaa',backdropColor:'transparent'}},
      grid:{{color:'#eee'}},angleLines:{{color:'#eee'}},pointLabels:{{font:{{size:10}},color:'#777'}}}}}}}}
}});

// Daily bar
const dayMap={{}};
TRADES.forEach(t=>{{if(!t.date)return;const d=t.date.slice(0,10);if(!dayMap[d])dayMap[d]={{pnl:0,count:0}};dayMap[d].pnl+=(t.pnl||0);dayMap[d].count++;}});
const days=Object.keys(dayMap).sort();
new Chart(document.getElementById('barDaily'),{{
  type:'bar',
  data:{{labels:days.map(d=>d.slice(5)),datasets:[
    {{label:'P&L',data:days.map(d=>dayMap[d].pnl),backgroundColor:days.map(d=>dayMap[d].pnl>=0?'#1a7a4a':'#dc2626'),borderRadius:3,borderSkipped:false,yAxisID:'y'}},
    {{label:'Trades',data:days.map(d=>dayMap[d].count),backgroundColor:'#a8d5bc',borderRadius:3,yAxisID:'y1'}}
  ]}}}},
  options:{{responsive:true,maintainAspectRatio:false,plugins:{{legend:{{display:false}}}},
    scales:{{y:{{ticks:{{callback:v=>'$'+v,font:{{size:10}}}},grid:{{color:'#f5f5f5'}}}},
      y1:{{position:'right',ticks:{{font:{{size:10}}}},grid:{{drawOnChartArea:false}}}},
      x:{{ticks:{{font:{{size:10}},maxRotation:0}},grid:{{display:false}}}}}}}}
}});

// Calendar
let calY=2026, calM=0;
const monthNames=['January','February','March','April','May','June','July','August','September','October','November','December'];
function buildCal(){{
  const byDay={{}};
  TRADES.forEach(t=>{{
    const d=new Date(t.date);
    if(d.getFullYear()===calY&&d.getMonth()===calM){{
      const k=d.getDate();if(!byDay[k])byDay[k]=[];byDay[k].push(t);
    }}
  }});
  document.getElementById('cal-label').textContent=monthNames[calM]+'-'+calY;
  let mPnl=0,mTrades=0;
  Object.values(byDay).forEach(arr=>arr.forEach(t=>{{mPnl+=(t.pnl||0);mTrades++;}}));
  const cp=document.getElementById('cal-pnl');
  cp.textContent=(mPnl>=0?'':'-')+Math.abs(mPnl).toFixed(0);
  cp.style.color=mPnl>=0?'#1a7a4a':'#dc2626';
  document.getElementById('cal-count').textContent=mTrades;

  document.getElementById('cal-days').innerHTML=['Mon','Tue','Wed','Thu','Fri','Sat/Sun','Summary'].map(d=>`<div class="cal-day-name">${{d}}</div>`).join('');
  const grid=document.getElementById('cal-grid');grid.innerHTML='';
  const first=new Date(calY,calM,1);
  let start=new Date(first);
  const dow=first.getDay();
  start.setDate(first.getDate()+(dow===0?-6:1-dow));
  const last=new Date(calY,calM+1,0);
  let cur=new Date(start),weeks=0;
  while(cur<=last||cur.getMonth()===calM){{
    let wPnl=0,wTrades=0;
    for(let i=0;i<6;i++){{
      const d=new Date(cur);
      const inM=d.getMonth()===calM;
      const dn=d.getDate();
      const dt=inM?(byDay[dn]||[]):[];
      const dp=dt.reduce((a,t)=>a+(t.pnl||0),0);
      wPnl+=dp;wTrades+=dt.length;
      const isWe=i===5;
      let cls='cal-cell'+(inM?'':' other');
      if(inM&&dt.length>0){{const w=dt.filter(t=>t.win===true).length,l=dt.filter(t=>t.win===false).length;cls+=w&&!l?' win':l&&!w?' loss':' mixed';}}
      const cell=document.createElement('div');cell.className=cls;
      if(isWe){{cell.innerHTML=`<div class="cal-num" style="color:#ddd">${{dn}}</div>`;}}
      else{{cell.innerHTML=`<div class="cal-num">${{dn}}</div>`+(dt.length>0?`<div class="cal-count ${{dp>=0?'green':'red'}}">${{dt.length}}</div><div class="cal-pnl ${{dp>=0?'green':'red'}}">${{dp>=0?'':'-'}}${{Math.abs(dp).toFixed(0)}}</div>`:'');}}
      grid.appendChild(cell);
      cur.setDate(cur.getDate()+1);
    }}
    const sum=document.createElement('div');sum.className='cal-sum';
    sum.innerHTML=wTrades>0?`<div class="cal-sum-label">${{wTrades}} trades</div><div class="cal-sum-val ${{wPnl>=0?'green':'red'}}">${{wPnl>=0?'':'-'}}${{Math.abs(wPnl).toFixed(0)}}</div>`:'';
    grid.appendChild(sum);
    weeks++;if(weeks>6)break;
    if(cur>last&&cur.getMonth()!==calM)break;
  }}
}}
function prevMonth(){{calM--;if(calM<0){{calM=11;calY--;}}buildCal();}}
function nextMonth(){{calM++;if(calM>11){{calM=0;calY++;}}buildCal();}}
buildCal();

// Trades table
function filterTrades(f,el){{
  document.querySelectorAll('.tab').forEach(t=>t.classList.remove('on'));
  el.classList.add('on');
  const filtered=TRADES.filter(t=>{{
    if(!f)return true;
    if(f==='WIN')return t.win===true;
    if(f==='LOSS')return t.win===false;
    return t.pair===f;
  }});
  renderRows(filtered);
}}
function renderRows(list){{
  const sorted=[...list].sort((a,b)=>b.date.localeCompare(a.date));
  document.getElementById('trades-tbody').innerHTML=sorted.map(t=>`
    <tr>
      <td style="font-size:11px;color:#aaa">${{t.date||'—'}}</td>
      <td style="font-weight:500"><a href="${{t.url}}" target="_blank">${{t.name||'—'}}</a></td>
      <td><span class="badge" style="background:#f3f4f6;color:#555">${{t.pair||'—'}}</span></td>
      <td><span class="badge ${{t.dir==='BUY'?'bbuy':'bsell'}}">${{t.dir||'—'}}</span></td>
      <td style="font-size:11px;color:#888">${{t.session||'—'}}</td>
      <td style="font-size:11px">${{t.sl||'—'}}</td>
      <td style="font-size:11px">${{t.tp||'—'}}</td>
      <td style="font-weight:600;font-size:11px">${{t.rr!=null?t.rr.toFixed(2):'—'}}</td>
      <td style="font-weight:600;color:${{(t.pnl||0)>=0?'#1a7a4a':'#dc2626'}}">${{t.pnl!=null?((t.pnl>=0?'+':'')+t.pnl.toFixed(0)):'—'}}</td>
      <td style="color:#f59e0b;font-size:12px">${{t.rating?'★'.repeat(Math.round(t.rating)):'—'}}</td>
      <td>${{[...t.ptags.map(g=>`<span class="btag" style="color:#15803d">${{g}}</span>`),...t.ntags.map(g=>`<span class="btag" style="color:#b91c1c">${{g}}</span>`)].join('')||'—'}}</td>
      <td>${{t.rules?'<span style="color:#1a7a4a">✓</span>':'<span style="color:#dc2626">✗</span>'}}</td>
      <td>${{t.win===true?'<span class="badge bwin">WIN</span>':t.win===false?'<span class="badge bloss">LOSS</span>':'<span style="color:#bbb;font-size:11px">—</span>'}}</td>
    </tr>`).join('');
}}
renderRows(TRADES);
</script>
</body>
</html>"""

with open("moha-trade-dashboard.html", "w", encoding="utf-8") as f:
    f.write(html)
print("Dashboard built successfully.")
