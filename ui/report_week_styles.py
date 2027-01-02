"""Layout for the report header, weekly quotas, activity and details."""

REPORT_WEEK_CSS = """
.week-header{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:0 16px;margin-bottom:0}
.week-brand{grid-area:1/1;display:flex;align-items:center;gap:14px;min-width:0}
.week-logo{height:44px;width:auto;flex:none;color:var(--text)}
.week-brand b{display:block;font-size:1.22rem;font-weight:680;letter-spacing:-.02em;line-height:1.15}
.week-stamp{margin:3px 0 0;display:flex;flex-wrap:wrap;gap:0 10px;color:var(--muted);font-size:.88rem;line-height:1.35;font-variant-numeric:tabular-nums}
[data-week-lead]>h1:first-child{margin-top:52px}
.week-board{display:block;max-width:100%;height:auto;margin-top:44px}
.week-board-slim{display:none}
.week-board-off{fill:color-mix(in srgb,var(--text) 8%,var(--bg))}
.week-board-warn{fill:var(--warn)}
.week-board-ok{fill:var(--ok)}
.week-board-plain{fill:var(--text-soft)}
.week-board-quiet{fill:var(--muted)}
.week-board-lit{animation:week-board-on .9s linear both}
@keyframes week-board-on{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0)}}
.week-header .header-buttons{grid-area:1/2;align-self:start}
.week-header .share-trigger,.week-header .share-trigger:hover{border-radius:0;box-shadow:none;transform:none}
.week-header [data-week-lead]{grid-area:2/1/3/-1;min-width:0}
.week-header h1{font-size:clamp(2.2rem,4.7vw,3.75rem);font-weight:650;letter-spacing:-.035em;line-height:1.1;margin:26px 0 0;white-space:normal;overflow-wrap:anywhere}
.week-header .week-warn{color:var(--warn);font-weight:inherit;white-space:nowrap}
.week-ok{color:var(--ok)}
.week-tip{font-size:1.15rem;color:var(--text-soft);margin:14px 0 0;max-width:36em;text-wrap:balance}
.week-section{margin-top:104px;min-width:0}
.week-section[hidden],.week-section [hidden]{display:none!important}
.week-section :is(h2,h3,p){margin:0}
.week-section h2,.week-details .chapter h2{font-size:2.05rem;font-weight:620;letter-spacing:-.022em;line-height:1.2;overflow-wrap:anywhere}
.week-hd{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:8px 24px}
.week-hd p,.week-section .week-sub{color:var(--muted)}
.week-section .week-sub{margin-top:4px}
.week-section button{border:0;border-radius:0;background:none;color:inherit;font:inherit;padding:0;cursor:pointer}
.week-section button:disabled{cursor:default}
.week-section button:focus-visible,.week-more summary:focus-visible,.week-details summary:focus-visible{outline:2px solid var(--brand);outline-offset:3px;z-index:2}
.week-section .week-link,.week-more summary{color:var(--muted);text-decoration:underline;text-underline-offset:4px}
.week-race{margin-top:96px;font-variant-numeric:tabular-nums;--week-label:29%;--week-number:128px}
.week-axis-row,.week-race .week-quota-row{display:grid;grid-template-columns:minmax(0,var(--week-label)) var(--week-number) minmax(0,1fr);column-gap:18px;padding-inline:20px;margin-inline:-20px}
.week-axis-row{margin-top:34px;padding-bottom:7px;color:var(--muted);font-size:.86rem}
.week-lane{grid-column:3;display:grid;grid-template-columns:repeat(var(--slots),minmax(0,1fr));align-items:stretch;min-width:0}
.week-axis>span{white-space:nowrap;min-width:0;padding-left:3px}
.week-axis-today:first-child{font-size:.8rem}
.week-race .week-quota-row{width:calc(100% + 40px);text-align:left;border-top:1px solid var(--line);min-height:96px;align-content:center;position:relative;--ink:color-mix(in srgb,var(--text) 72%,var(--card-bg))}
.week-race .week-quota-row.is-warn,.week-battery.is-warn{--ink:var(--warn)}
.week-race .week-quota-row.is-ok,.week-battery.is-ok{--ink:var(--ok)}
.week-race button.week-quota-row:hover{background:var(--faint)}
.week-race .week-quota-row.is-chosen{background:color-mix(in srgb,var(--text) 6%,var(--bg))}
.week-quota-name{grid-area:1/1;font-size:1.16rem;font-weight:600;overflow-wrap:anywhere}
.week-quota-left{grid-area:1/2/4/3;align-self:center;text-align:right;color:var(--ink)}
.week-quota-left b{font-size:2.18rem;font-weight:600;letter-spacing:-.035em;line-height:1;white-space:nowrap}
.week-state,.week-reset{grid-area:2/1;font-size:.89rem;color:var(--muted);overflow-wrap:anywhere}
.week-quota-row.is-warn .week-state{color:var(--warn)}
.week-track{grid-row:1/4;align-self:center;height:38px;position:relative;isolation:isolate}
.week-slot{height:100%;position:relative;grid-row:1;margin-inline:3px 0}
.week-slot-start{margin-left:4px}
.week-slot-start::before{position:absolute;content:"";inset:-29px auto -29px -4px;width:1px;background:var(--line);z-index:-1}
.week-slot.can{background:var(--ink)}
.week-slot.maybe{border:1px solid color-mix(in srgb,var(--ink) 75%,var(--card-bg))}
.week-slot.wait::after{position:absolute;content:"";width:5px;height:5px;background:var(--ink);top:50%;left:50%;transform:translate(-50%,-50%)}
.week-reset-inline{display:flex;align-items:center;gap:12px;grid-row:1;z-index:1;margin-left:3px;padding:0 9px;min-width:0;background:color-mix(in srgb,var(--text) 7%,var(--bg));white-space:nowrap;font-size:.89rem}
.week-reset-inline b{font-weight:600}
.week-reset-inline em{font-style:normal;color:var(--muted)}
.is-chosen .week-reset-inline{background:color-mix(in srgb,var(--text) 13%,var(--bg))}
.week-reset{display:none;grid-area:3/1;color:var(--text-soft)}
.reset-no-note .week-reset-inline em,.reset-below .week-reset-inline>*{display:none}
.reset-below .week-reset-inline{padding:0}
.reset-below .week-reset{display:block}
.week-battery{--ink:var(--text)}
.week-battery .week-gist{margin-top:6px;color:var(--text-soft);font-size:1.17rem;min-height:1.75em}
.week-gist-bit{white-space:normal;display:inline-block;margin-left:12px}
.week-gist-bit i{display:inline-block;width:10px;height:10px;margin-right:5px}
.week-case{display:grid;grid-template-columns:repeat(100,minmax(0,1fr));height:181px;position:relative;margin:40px 0 0 14px;background:var(--card-bg);padding:13px 16px;--gap:2px}
.week-case::before{content:"";position:absolute;top:30%;height:40%;right:calc(100% + 3px);width:9px;background:color-mix(in srgb,var(--text) 22%,var(--bg))}
@property --week-side{syntax:"<percentage>";inherits:false;initial-value:86%}
.week-column{
  --week-side:86%;
  background:color-mix(in srgb,var(--ink) 88%,var(--card-bg));margin-inline:calc(var(--gap) / 2);min-width:0;
  mask:linear-gradient(#000 0 0) center / var(--week-side) 100% no-repeat,
    linear-gradient(transparent 0 calc((100% - var(--week-side)) / 2),#000 0 calc((100% + var(--week-side)) / 2),transparent 0)
    center top / 100% calc(100% / 13) repeat-y;
  mask-composite:intersect
}
.week-column.is-used{--week-side:36%;background:color-mix(in srgb,var(--text) 46%,var(--card-bg))}
.week-column.is-block{--week-side:100%;mask:none;margin-inline:0;background:var(--quota-other)}
.week-column-break{margin-left:calc(var(--gap) * 1.65)}
.week-column.hot{--week-side:86%;background:var(--project-ink);opacity:1}
.week-column.dim,.week-day.dim,.week-project-row.dim{opacity:.48}
.week-case.is-discharging .week-column.is-used:not(.hot){animation:week-discharge .55s var(--delay) both}
@keyframes week-discharge{from{--week-side:86%;background:color-mix(in srgb,var(--ink) 88%,var(--card-bg))}}
.week-tags{display:grid;gap:4px;align-items:start;margin-top:11px;text-align:center;padding-inline:12px 0}
.week-day{display:grid;line-height:1.3;justify-items:center;min-width:0;align-content:start;overflow-wrap:anywhere}
.week-day span{font-size:.9rem;color:var(--muted);white-space:nowrap}
.week-day b{font-size:1.2rem;font-weight:600;white-space:nowrap}
.week-day[aria-pressed=true] b{text-decoration:underline;text-underline-offset:3px}
.week-remainder :is(span,b){color:var(--ink)}
.week-remainder b{font-size:2rem;white-space:nowrap}
.week-remainder span{white-space:nowrap}
.week-remainder.is-tight{justify-items:end}
.week-under,.week-key{display:flex;flex-wrap:wrap;align-items:baseline;gap:5px 20px;font-size:.93rem;color:var(--muted)}
.week-under{justify-content:space-between;margin-top:10px}
.week-key{align-items:center}
.week-key span{display:inline-flex;align-items:center;gap:7px}
.week-key i{width:12px;height:12px;flex:none}
.week-key .week-used-key{width:5px;height:5px;background:color-mix(in srgb,var(--text) 46%,var(--card-bg))}
.week-left-key{background:var(--ink)}
.week-section .week-foot{margin-top:16px;color:var(--muted);font-size:.93rem}
.week-foot p{display:inline}
.week-foot p::after{content:" "}
.week-projects{margin-top:72px}
.week-project-list{margin-top:17px}
.week-projects .week-project-row{width:100%;display:grid;grid-template-columns:minmax(0,150px) minmax(0,1fr) 84px;gap:24px;align-items:center;text-align:left;padding:7px 0}
.week-project-name,.week-job-name{overflow-wrap:anywhere}
.week-project-row b{text-align:right;font-weight:600}
.week-project-bar{height:22px;background:var(--trough);mask:
 repeating-linear-gradient(90deg,#000 0 max(1px,calc(1% - 2px)),transparent 0 1%),
 repeating-linear-gradient(#000 0 6px,transparent 6px 8px);mask-composite:intersect}
.week-project-bar i{display:block;height:100%}
.week-jobs .week-hd{margin-bottom:14px}
.week-job{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,39%) minmax(0,250px);gap:6px 28px;align-items:center;padding:13px 0;border-bottom:1px solid var(--line)}
.week-job-name b{display:block;font-weight:600}
.week-job small{display:block;color:var(--muted);font-size:.91rem}
.week-job-name small{display:flex;flex-wrap:wrap;gap:0 12px}
.week-job-name small span{min-width:0}
.week-job-bar{display:flex;flex-wrap:wrap;gap:3px}
.week-job-bar i{width:14px;height:14px}
.week-compare-bar{display:grid;grid-template-columns:repeat(var(--squares),minmax(0,14px));gap:3px}
.week-job-amount{color:var(--text-soft);overflow-wrap:anywhere}
.week-job-amount b{font-size:1.2rem;color:var(--text);margin-right:4px}
.week-more{margin-top:12px}
.week-more summary{cursor:pointer;width:fit-content;list-style:none}
.week-more summary::-webkit-details-marker{display:none}
.week-compare{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:10px 20px;align-items:center;margin:20px 0 12px}
.week-compare b{text-align:right}
.week-compare-bar i{height:20px}
.week-recent h3{margin:56px 0 14px;font-size:1.2rem}
.week-heat{display:grid;grid-template-columns:auto repeat(24,minmax(0,1fr));gap:3px;align-items:center;margin-top:18px}
.week-heat .week-heat-cell,.week-heat .week-heat-future{width:100%;height:26px;position:relative;display:block}
.week-heat .week-heat-cell:hover{outline:1px solid var(--text);z-index:2}
.week-heat .is-peak::after{content:"";position:absolute;z-index:1;inset:-2px auto -2px -2px;width:calc(300% + 10px);border:2px solid var(--brand);pointer-events:none}
.week-heat-day{padding-right:14px;color:var(--text-soft);white-space:nowrap}
.week-heat-day em{font-style:normal;color:var(--muted)}
.week-heat-axis{font-size:.85rem;color:var(--muted)}
.week-heat-key{justify-content:space-between;margin-top:10px}
.week-heat-key .week-heat-read{flex-wrap:wrap}
.week-details{margin-top:44px}
.week-details>summary{padding:13px 24px;width:fit-content;cursor:pointer;background:var(--card-bg);font-weight:600;list-style:none}
.week-details>summary::-webkit-details-marker{display:none}
.week-details:not([open])>summary span:last-child,.week-details[open]>summary span:first-child{display:none}
.week-details .chapter{margin-top:52px}
.week-details .filter-scope>.section{border-width:1px 0 0;border-radius:0;background:none;padding-inline:0;box-shadow:none}
.week-details .summary-band{border-radius:0;border-width:1px 0;background:none;padding-inline:0}
.week-details .card,.week-details button,.week-details input,.week-details .session-fold,.week-details .report-appendix{border-radius:0;box-shadow:none}
.week-details .card{border-width:0;border-left:0;background:none}
.week-details .filter-scope>.section>.prompt{font-size:1.18rem}
.week-details .filter-scope>.section>.prompt>span:first-child,.week-details .filter-scope>.section>.rule{display:none}
.week-details .hchart .hlane,.week-details .share-bar{container-type:inline-size;border-radius:0;background:repeating-linear-gradient(90deg,var(--trough) 0 max(1px,calc(2% - 2px)),transparent 0 2%)}
.week-details .hchart .hbar,.week-details .share-bar>span{border-radius:0;mask:repeating-linear-gradient(90deg,#000 0 max(1px,calc(2cqw - 2px)),transparent 0 2cqw)}
.week-details .hchart .htail{position:absolute;left:100%;top:50%;transform:translateY(-50%);margin:0;padding-left:8px;width:var(--reserve);display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center}
.week-details .hchart .htail:has(small)>.pct,.week-details .hchart .htail:has(small)>small{position:static;margin:0;padding:0;background:none;width:auto}
@media(max-width:700px){
  .week-details .hchart .htail{display:block}
  .week-details .hchart .htail:has(small)>small{position:absolute;top:calc(100% + 5px);left:auto;right:0;width:250px;text-align:right}
}
.week-details :is(.daily-legend-item i,.composition-stack,.composition-item i,.pricing-bar,.pricing-bar i,.weekly-column){border-radius:0}
.week-details .session-section .share-bar{background:var(--trough)}
.week-details .session-section .share-bar>span{mask:none}
.week-details .pricing-bar i{background:var(--color-other)!important}
.week-details .pricing-bar i:first-child{background:var(--text-soft)!important}
.week-details .session-section .session-title{white-space:normal;overflow-wrap:anywhere;max-width:none}
.week-details .date-filter{margin-top:16px}
.week-details :is(.session-fold,.report-appendix){border-width:1px 0 0;background:none;padding-inline:0}

@media(max-width:1100px){
  .week-axis-day,.week-axis-today{visibility:hidden}
  .week-axis-day{display:none}
  .week-race{--week-label:27%;--week-number:112px}
  .week-projects .week-project-row{grid-template-columns:minmax(0,25%) minmax(0,1fr) 60px}
}
@media(max-width:760px){
  .wrap{padding:44px 12px}
  .week-header{display:block}
  .week-board-wide{display:none}
  .week-board-slim{display:block;margin-top:26px}
  .week-header h1{margin-top:24px;font-size:clamp(2.3rem,10.8vw,2.75rem)}
  .week-header h1 b{display:block}
  .week-tip{max-width:none;text-wrap:pretty}
  .week-header .header-buttons{justify-content:flex-start;margin-top:18px}
  .week-section{margin-top:68px}
  .week-section h2,.week-details .chapter h2{font-size:1.55rem}
  .week-race{margin-top:56px}
  .week-race .week-quota-row,.week-axis-row{grid-template-columns:minmax(0,1fr) minmax(0,auto);gap:5px 12px;padding-inline:12px;margin-inline:-12px}
  .week-axis-row{margin-top:14px;padding-bottom:2px}
  .week-axis{grid-column:1/-1}
  .week-axis-today{visibility:hidden}
  .week-race .week-quota-row{width:calc(100% + 24px);padding-block:14px 13px;min-height:0}
  .week-quota-name{font-size:1.06rem;align-self:center}
  .week-quota-left{grid-area:1/2}
  .week-quota-left b{font-size:1.88rem}
  .week-track{grid-area:2/1/3/-1;height:22px;margin-block:6px 2px}
  .week-slot{margin-inline:1.5px 0}
  .week-slot-start{margin-left:2px}
  .week-slot-start::before{inset:-4px auto -4px -2px}
  .week-slot.wait::after{width:3px;height:3px}
  .week-state{grid-area:3/1;font-size:.94rem}
  .week-reset{grid-area:3/2;display:block;align-self:center;text-align:right;font-size:.91rem;white-space:nowrap}
  .week-reset-inline{padding:0}
  .week-reset-inline>*{display:none}
  .week-battery .week-gist{font-size:1.05rem;min-height:3.2em}
  .week-case{height:110px;margin:18px 0 0 8px;padding:6px;--gap:.6px}
  .week-case::before{width:6px}
  .week-column.is-used{--week-side:47%}
  .week-column.is-block{--week-side:100%}
  .week-column.hot{--week-side:86%}
  .week-tags{padding-inline:0;gap:2px;grid-template-columns:none!important;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr)}
  .week-day span{font-size:clamp(.65rem,3.1vw,.83rem)}
  .week-day b{font-size:clamp(.77rem,3.6vw,1rem);letter-spacing:-.025em}
  .week-remainder b{font-size:1.2rem}
  .week-projects .week-project-row{grid-template-columns:minmax(0,27%) minmax(0,1fr) 60px;gap:12px}
  .week-project-bar{mask:repeating-linear-gradient(90deg,#000 0 max(1px,calc(2% - 1px)),transparent 0 2%),repeating-linear-gradient(#000 0 6px,transparent 6px 8px);mask-composite:intersect}
  .week-job{grid-template-columns:minmax(0,1fr);gap:5px}
  .week-job-bar i{width:11px;height:11px}
  .week-job-amount small{display:inline;margin-left:6px}
  .week-compare{gap:8px 10px}
  .week-compare-bar{gap:1px}
  .week-compare-bar i{height:14px}
  .week-heat{gap:2px}
  .week-heat .week-heat-cell,.week-heat .week-heat-future{height:20px}
  .week-heat-day{font-size:.82rem;padding-right:3px}
  .week-heat-day em{display:none}
  .week-heat .is-peak::after{width:calc(300% + 8px)}
}
@media(prefers-reduced-motion:reduce){.week-case.is-discharging .week-column,.week-board-lit{animation:none!important}}
@media print{
  .week-section,.week-details,.year-card,.report-footer{print-color-adjust:exact}
  .week-reset-inline{padding:0}
  .week-reset-inline>*{display:none!important}
  .week-reset{display:block}
  .week-case.is-discharging .week-column,.week-board-lit{animation:none!important}
  .week-details>summary,[data-week-hint]{display:none!important}
  .week-details::details-content{content-visibility:visible!important}
  .week-case,.week-quota-row,.week-job,.week-heat{break-inside:avoid}
}
"""
