"""Build site/dashboard/index.html: self-contained Plotly dashboard, 5 tabs, same numbers as data/output (SQL).
A fallback that anyone can open without Power BI. Run: python src/build_dashboard.py
"""
from __future__ import annotations

import pandas as pd

from common import OUT, SUBTITLE, TITLE
from dash_kit import build
from key_numbers import compute

K = compute()


def rd(n: str) -> list[dict]:
    return pd.read_csv(OUT / f"{n}.csv").to_dict("records")


pct = lambda v, d=1: f"{v * 100:.{d}f} %"  # noqa: E731
S = '<span class="tag sim">SIMULATED</span>'
P = '<span class="tag pub">PUBLIC DATA</span>'
M = '<span class="tag mix">SIMULATED + PUBLIC DATA</span>'


def kpi(label, value, note, tag=S):
    return f'<div class="card"><h2>{label} {tag}</h2><div class="big">{value}</div><p>{note}</p></div>'


def chart(cid, title, note="", tag=S):
    return f'<div class="card"><h2>{title} {tag}</h2><div id="{cid}" class="plot"></div><p>{note}</p></div>'


t1 = f"""<div class="kpis">{kpi("SLA met (working days)", pct(K["sla"]), f"agreed rule; target {pct(K['sla_target'])}", M)}
{kpi("Legacy report", pct(K["sla_legacy"]), "calendar days, duplicates, cancellations, misread dates")}
{kpi("Gap to target", f"{K['sla_gap'] * 100:+.1f} pts", "weighted by request type")}
{kpi("Requests delivered", f"{K['delivered']:,}", "Jan 2025 to 27 Nov 2026")}</div>
<div class="grid">{chart("p_bridge", "From the old report to the agreed rule", "Each bar adds one fix to the previous one.")}
{chart("p_month", "SLA met by month: working days vs calendar days", "Calendar days count weekends and public holidays as time lost.", M)}
{chart("p_simpson", "Simpson's paradox: total up in 2026, every type down", f"Social posts and product copy: {pct(K['simple_share_25'], 0)} of deliveries in 2025, {pct(K['simple_share'], 0)} in 2026.")}
{chart("p_london", "London: gap between the two rules by month", f"Widest in Easter and Christmas months ({K['lon_gap_hol'] * 100:.0f} pts vs {K['lon_gap_other'] * 100:.0f}).", M)}</div>"""

t2 = f"""<div class="kpis">{kpi("Utilisation", pct(K["util"], 0), "standard hours of delivered work / available hours")}
{kpi("Barcelona Localisation, Q4 2025", pct(K["bcn_q4"], 0), "the only team above 115 % in any quarter")}
{kpi("Available hours", f"{K['available']:,.0f}", "(FTE x working days - leave) x 7.5 h")}</div>
<div class="grid">{chart("p_heat", "Utilisation by hub x team and quarter", "Groups of 5 people or more; never per person.")}
{chart("p_loc_util", "Localisation teams by quarter", "Barcelona handles 5 languages; demand for them rose in Q4 2025 with no extra FTE.")}
{chart("p_dec", "Late December: a false signal", f"Delivered {K['dec_delivered']:.0f}/week vs {K['nov_delivered']:.0f} in November, but intake fell to {K['dec_created']:.0f}: holidays and launch freeze.")}</div>"""

t3 = f"""<div class="kpis">{kpi("Delivered per week", f"{K['tput_4w']:.0f}", "last 4 weeks to 27 Nov 2026")}
{kpi("Cycle time", f"{K['cycle_median']:.0f} / {K['cycle_p85']:.0f} wd", "median / 85th percentile, working days")}
{kpi("Open requests", f"{K['wip']}", f"{K['wip_over60']} older than 60 working days")}
{kpi("Rework", pct(K["rework"], 0), "deliveries with 2 or more revision rounds")}</div>
<div class="grid">{chart("p_flow", "Requests logged and delivered by month")}
{chart("p_cycle", "Cycle time by month (working days)")}
{chart("p_backlog", "Open requests by age and hub", "Old items are mostly 'on hold': review them with each hub lead.")}</div>"""

t4 = f"""<div class="kpis">{kpi("Jobs delivered", f"{K['loc_delivered']:,}", f"{K['words'] / 1e6:.1f} million words")}
{kpi("On time", pct(K["loc_on_time"], 0), "delivered on or before the platform due date")}
{kpi("Barcelona languages, Q4 2025", pct(K["bcn_on_time_q4"], 0), f"other hubs {pct(K['other_on_time_q4'], 0)}")}</div>
<div class="grid">{chart("p_lang", "On time by target language (CLDR code)", "Language labels standardised with Unicode CLDR codes.", M)}
{chart("p_langq", "On time by quarter and handling hub")}
{chart("p_words", "Words by language", "", M)}</div>"""

t5 = f"""<div class="kpis">{kpi("Issues logged and fixed", str(K["issues"]), "see the table below")}
{kpi("Duplicates removed", f"{K['dupes']:,}", "form + tracker, matched on the normalised title")}
{kpi("Rows removed", f"{K['rows_removed']:,}", "with a stated reason (Checks page)")}
{kpi("Automated tests", f"{K['tests_passed']}/{K['tests']}", "keys, quality, 8 planted events")}</div>
<div class="grid">{chart("p_rows", "Rows read per source and what happened to them")}
<div class="card"><h2>Data issues log {S}</h2><div class="scroll" id="issues"></div></div>
<div class="card"><h2>Leakage excluded: NYC late_flag {S}</h2><div id="leak"></div>
<p>The flag equals the outcome for every delivered request and is empty for every open one: it is written after delivery.
A "risk of delay" indicator built on it would look perfect and predict nothing. The column is not loaded.</p></div>
<div class="card"><h2>Automated tests {S}</h2><div class="scroll" id="tests"></div></div></div>"""

data = {k: rd(k) for k in ["sla_bridge", "kpi_monthly", "kpi_type_year", "london_months", "capacity_quarter", "december_check",
                           "loc_language", "loc_language_quarter", "backlog_hub", "data_issues", "checks", "leakage_check", "tests", "intake_monthly"]}
js = r"""
const pc = v => v*100;
const B = D.sla_bridge;
P('p_bridge', [{type:'bar', x:['Legacy','+ AMS dates','+ no duplicates','+ no cancelled','+ working days'], y:B.map(r=>pc(r.sla_met_pct)),
  marker:{color:[C.grey,C.a,C.a,C.a,C.ok]}, text:B.map(r=>fmt(pc(r.sla_met_pct),1)+' %'), textposition:'outside'}], {yaxis:{title:'SLA met (%)', range:[0,100]}});
const A = D.kpi_monthly.filter(r=>r.hub==='All');
P('p_month', [{type:'scatter', x:A.map(r=>r.month), y:A.map(r=>pc(r.sla_met_pct)), name:'Working days (agreed)', line:{color:C.a}},
  {type:'scatter', x:A.map(r=>r.month), y:A.map(r=>pc(r.sla_cal_pct)), name:'Calendar days (former)', line:{color:C.grey, dash:'dot'}}], {yaxis:{title:'%', range:[0,100]}});
const T = D.kpi_type_year; const types = ['Social post','Product copy','Banner set','Email','Video edit','Campaign kit','All types'];
P('p_simpson', [2025,2026].map((y,i)=>({type:'bar', name:String(y), x:types, y:types.map(t=>{const r=T.find(r=>r.request_type===t&&r.year===y); return r?pc(r.sla_met_pct):null;}),
  marker:{color:i?C.a:C.grey}})), {yaxis:{title:'SLA met (%)', range:[50,100]}});
const L = D.london_months;
P('p_london', [{type:'bar', x:L.map(r=>r.month), y:L.map(r=>pc(r.gap)), marker:{color:L.map(r=>/-(04|12)-/.test(r.month)?C.org:C.grey)}}], {yaxis:{title:'pts (working - calendar)'}});
const CQ = D.capacity_quarter; const qs = [...new Set(CQ.map(r=>r.quarter))]; const rows = [...new Set(CQ.map(r=>r.hub+' '+r.team))];
P('p_heat', [{type:'heatmap', x:qs, y:rows, z:rows.map(k=>qs.map(q=>{const r=CQ.find(r=>r.hub+' '+r.team===k&&r.quarter===q); return r?Math.round(pc(r.utilisation)):null;})),
  colorscale:[[0,'#E3EEFB'],[0.55,'#2A78D6'],[0.75,'#EDA100'],[1,'#D03B3B']], zmin:40, zmax:140, texttemplate:'%{z}', textfont:{size:9}}], {margin:{l:110,r:10,t:10,b:40}, height:520});
document.getElementById('p_heat').style.height='540px'; document.getElementById('p_rows').style.height='380px';
P('p_loc_util', ['AMS','LON','BCN','NYC'].map(h=>({type:'scatter', name:h, x:qs, y:qs.map(q=>{const r=CQ.find(r=>r.hub===h&&r.team==='Localisation'&&r.quarter===q); return r?pc(r.utilisation):null;}),
  line:{color:h==='BCN'?C.bad:C.grey, width:h==='BCN'?3:1.5}})), {yaxis:{title:'utilisation (%)'}, shapes:[{type:'line', xref:'paper', x0:0, x1:1, y0:115, y1:115, line:{color:C.bad, dash:'dot', width:1}}]});
const DC = D.december_check;
P('p_dec', [{type:'bar', name:'logged', x:DC.map(r=>r.week), y:DC.map(r=>r.created), marker:{color:C.grey}},
  {type:'bar', name:'delivered', x:DC.map(r=>r.week), y:DC.map(r=>r.delivered), marker:{color:C.a}},
  {type:'scatter', name:'production utilisation (%)', x:DC.map(r=>r.week), y:DC.map(r=>pc(r.utilisation_production)), yaxis:'y2', line:{color:css('--ink')}}],
  {yaxis:{title:'requests / week'}, yaxis2:{overlaying:'y', side:'right', range:[0,160], title:'%'}});
const IM = D.intake_monthly;
P('p_flow', [{type:'bar', name:'logged', x:IM.map(r=>r.month), y:IM.map(r=>r.created), marker:{color:C.grey}},
  {type:'bar', name:'delivered', x:A.map(r=>r.month), y:A.map(r=>r.delivered), marker:{color:C.a}}], {yaxis:{title:'requests'}});
P('p_cycle', [{type:'scatter', name:'median', x:A.map(r=>r.month), y:A.map(r=>r.cycle_median_wd), line:{color:C.a}},
  {type:'scatter', name:'85th percentile', x:A.map(r=>r.month), y:A.map(r=>r.cycle_p85_wd), line:{color:C.org}}], {yaxis:{title:'working days'}});
const BL = D.backlog_hub; const ages = [['age_0_5','0-5 wd'],['age_6_20','6-20'],['age_21_60','21-60'],['age_over_60','> 60']];
P('p_backlog', ages.map(([k,n],i)=>({type:'bar', name:n, x:BL.map(r=>r.hub), y:BL.map(r=>r[k]), marker:{color:[C.a,'#86B6EF',C.yel,C.bad][i]}})), {barmode:'stack', yaxis:{title:'open requests'}});
const LG = D.loc_language.filter(r=>r.locale!=='und').sort((a,b)=>a.on_time_pct-b.on_time_pct);
P('p_lang', [{type:'bar', orientation:'h', y:LG.map(r=>r.locale+' ('+r.hub+')'), x:LG.map(r=>pc(r.on_time_pct)), marker:{color:LG.map(r=>r.hub==='BCN'?C.bad:C.a)}}],
  {margin:{l:90,r:10,t:10,b:40}, xaxis:{title:'on time (%)', range:[50,100]}});
const LQ = D.loc_language_quarter; const lqs = [...new Set(LQ.map(r=>r.quarter))].sort();
P('p_langq', ['AMS','LON','BCN','NYC'].map(h=>({type:'scatter', name:h, x:lqs, y:lqs.map(q=>{const rs=LQ.filter(r=>r.hub===h&&r.quarter===q); return rs.length?pc(rs.reduce((s,r)=>s+r.on_time_pct*r.jobs,0)/rs.reduce((s,r)=>s+r.jobs,0)):null;}),
  line:{color:h==='BCN'?C.bad:C.grey, width:h==='BCN'?3:1.5}})), {yaxis:{title:'on time (%)', range:[0,100]}});
const LW = D.loc_language.filter(r=>r.locale!=='und').sort((a,b)=>b.words-a.words);
P('p_words', [{type:'bar', x:LW.map(r=>r.locale), y:LW.map(r=>r.words/1e6), marker:{color:C.a}}], {yaxis:{title:'million words'}});
const CK = D.checks; const srcs = [...new Set(CK.map(r=>r.Source))]; const kinds = [...new Set(CK.map(r=>r.RowCheck))];
P('p_rows', kinds.map(k=>({type:'bar', orientation:'h', name:k, y:srcs, x:srcs.map(s=>{const r=CK.find(r=>r.Source===s&&r.RowCheck===k); return r?r.Rows:0;}),
  marker:{color:k==='OK'?C.a:(k.startsWith('Kept')?C.yel:C.bad)}})), {barmode:'stack', margin:{l:150,r:10,t:10,b:40}, xaxis:{type:'log', title:'rows (log scale)'}, legend:{orientation:'h', y:-0.25, font:{size:10}}, height:360});
const tbl = (rows, cols) => '<table><tr>'+cols.map(c=>'<th>'+c[1]+'</th>').join('')+'</tr>'+rows.map(r=>'<tr>'+cols.map(c=>'<td>'+(typeof r[c[0]]==='number'?fmt(r[c[0]]):(r[c[0]]??''))+'</td>').join('')+'</tr>').join('')+'</table>';
document.getElementById('issues').innerHTML = tbl(D.data_issues, [['id','Id'],['source','Source'],['issue','Issue'],['rows_affected','Rows'],['fix','Fix']]);
document.getElementById('leak').innerHTML = tbl(D.leakage_check, [['state','Request'],['late_flag','late_flag'],['actual_sla','SLA (from dates)'],['rows','Rows']]);
document.getElementById('tests').innerHTML = tbl(D.tests.map(r=>({...r, passed: r.passed?'pass':'FAIL'})), [['test','Test'],['passed','Result']]);
"""
tabs = [("Service levels", t1), ("Capacity", t2), ("Flow", t3), ("Localisation", t4), ("Data quality", t5)]
build(TITLE, SUBTITLE + " · SIMULATED team data (fictional company) · PUBLIC DATA calendars and language codes · data to 27 Nov 2026",
      tabs, data, js, footer_extra="Same numbers as the PDF and the SQL reference values (data/output)")
