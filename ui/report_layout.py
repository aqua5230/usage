# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Page layout of the HTML report. Follows the shared rules in report_styles, so it wins ties.

Every chart hangs on one ruler: a label column, a 0-100% lane, then the numbers.
"""

REPORT_LAYOUT_CSS = """
/* Type: seven sizes under the title, three weights the system fonts really have. */
:root{--fs-0:.76rem;--fs-1:.8rem;--fs-2:.9rem;--fs-3:1rem;--fs-4:1.06rem;--fs-5:1.25rem;--fs-6:1.5rem;--fs-7:2rem;--label-col:228px;--col-gap:24px;--num-col:96px;--num-cols:228px;--box-pad:32px;--box-gap:16px;--card-bg:#1b1a19;--bg:#111010}
@media (prefers-color-scheme:light){:root:where(:not([data-theme])){--card-bg:#fff;--bg:#f5f4f1}}
:root:where([data-theme="light"]){--card-bg:#fff;--bg:#f5f4f1}
.wrap{max-width:1136px;padding:40px 28px 56px}
/* Tight tracking suits Latin capitals; it makes Chinese, Japanese and Korean collide. */
h1:lang(zh),h1:lang(ja),h1:lang(ko){letter-spacing:-.01em}
.wrap:lang(ko){word-break:keep-all}
.date-filter{margin:0 0 12px}
:where(html[data-theme="light"]) .date-filter input{color-scheme:light}
@media (prefers-color-scheme:light){:where(html:not([data-theme])) .date-filter input{color-scheme:light}}

/* One box per topic, all with the same edge, corner and padding. */
.summary-band,.wrap .section,.session-fold,.report-appendix{margin:0 0 var(--box-gap);padding:28px var(--box-pad);border:1px solid var(--box-line);border-radius:14px;background:var(--card-bg)}

/* The first box: the sentence on the left, its numbers on the right edge. */
.summary-band{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:20px 56px;align-items:center}
.summary-band .narrative{margin:0;color:var(--text);font-size:var(--fs-6);line-height:1.4;font-weight:600;text-wrap:balance}
.cards{display:flex}
.card{text-align:right}
.card+.card{margin-left:32px;padding-left:32px;border-left:1px solid var(--line)}
.card span,.card i{display:block;color:var(--muted);font-size:var(--fs-2);font-style:normal;line-height:1.5;white-space:pre-line}
.card b{display:block;font-size:var(--fs-6);line-height:1.3;font-weight:600;letter-spacing:-.01em;white-space:nowrap;font-variant-numeric:tabular-nums}

.wrap .section>.prompt{margin:0;font-size:var(--fs-5);font-weight:600;line-height:1.4}
.prompt>.prompt-title:first-child{color:inherit;font:inherit}
.section>.prompt>span:first-child:not(.prompt-title),.report-appendix>summary>span:first-child,.report-source,.report-pricing{display:none}
.section .rule{display:none}
.report-subtitle{margin:2px 0 0;color:var(--muted)}
.prompt .prompt-aside{display:inline-flex;align-items:center;gap:6px;margin-left:auto;color:var(--muted);font-size:var(--fs-2)}
.prompt-aside i{width:9px;height:9px;border-radius:2px}
.prompt-aside i.is-range{margin-left:10px;background:linear-gradient(90deg,var(--project-1) 50%,var(--project-2) 50%)}
.num{text-align:right;font-variant-numeric:tabular-nums}
.table-head{color:var(--muted);font-size:var(--fs-2)}
.table-note{margin:14px 0 0;color:var(--muted);font-size:var(--fs-2)}

.quota-table,.work-table{margin-top:18px}
.quota-table>div{display:grid;grid-template-columns:var(--label-col) minmax(0,1fr) calc(var(--num-cols) - var(--num-col)) var(--num-col);align-items:baseline;padding:14px 0 15px;border-top:1px solid var(--line)}
.quota-table.is-week>div{grid-template-columns:var(--label-col) minmax(0,1fr) var(--num-cols)}
.quota-table>.table-head,.work-table>.table-head{padding:0 0 8px;border:0}
.quota-lane{align-self:start;margin-top:9px}
.quota-name{padding-right:var(--col-gap)}
.quota-name b{display:block;font-size:var(--fs-3);font-weight:600;line-height:1.3}
.quota-name small{display:block;margin-top:5px;color:var(--muted);font-size:var(--fs-2);line-height:1.4;font-variant-numeric:tabular-nums}
.quota-bar{display:flex;gap:1px;height:14px;overflow:hidden;border-radius:3px;background:var(--trough);print-color-adjust:exact}
.quota-bar i{flex:none;height:100%}
.quota-legend{display:flex;flex-wrap:wrap;gap:3px 18px;margin-top:8px;color:var(--muted);font-size:var(--fs-2);line-height:1.4}
.quota-legend>span{overflow-wrap:anywhere}
.quota-legend i{display:inline-block;width:8px;height:8px;margin-right:6px;border-radius:2px;print-color-adjust:exact}
.quota-legend b{color:var(--text);font-weight:600;font-variant-numeric:tabular-nums}
.quota-spent{font-size:var(--fs-3);line-height:1.3}
.quota-used{font-size:var(--fs-6);line-height:1.2;font-weight:600;letter-spacing:-.01em}

.work-table>div,.work-table>details>div{display:grid;grid-template-columns:minmax(0,1fr) 150px 80px 160px 168px 54px;column-gap:16px;align-items:baseline;padding:11px 0;border-top:1px solid var(--line);color:var(--muted);font-size:var(--fs-2)}
.work-table.has-dates>div,.work-table.has-dates>details>div{grid-template-columns:minmax(0,1fr) 140px 50px 80px 158px 168px 50px;column-gap:14px}
.work-title{display:flex;align-items:baseline;min-width:0;color:var(--text);font-size:var(--fs-3);font-weight:500}
.work-untitled{color:var(--muted)}
.work-title i{flex:none;align-self:center;width:9px;height:9px;margin-right:12px;border-radius:2px;print-color-adjust:exact}
.work-title>span,.work-project,.work-also,.work-main{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.work-also{white-space:normal;overflow-wrap:anywhere}
.work-main{color:var(--text)}
.work-spent{color:var(--text);font-size:var(--fs-3);font-weight:600}

/* Everything that opens looks the same. */
.show-more>summary,.session-fold>summary,.report-appendix>summary{display:flex;align-items:center;gap:10px;min-height:46px;padding:0;cursor:pointer;list-style:none}
.show-more>summary{color:var(--muted);font-size:var(--fs-2)}
.show-more>summary:hover,.session-fold>summary:hover,.report-appendix>summary:hover{background:none;color:var(--text)}
.show-more>summary::-webkit-details-marker,.session-fold>summary::-webkit-details-marker{display:none}
.show-more>summary::after,.session-fold>summary::after,.report-appendix>summary::after{content:"";flex:none;order:4;width:6px;height:6px;margin:-3px 3px 0 0;border:solid var(--muted);border-width:0 1.5px 1.5px 0;transform:rotate(45deg)}
.show-more[open]>summary::after,.session-fold[open]>summary::after,.report-appendix[open]>summary::after{margin-top:3px;transform:rotate(-135deg)}
.show-more>summary:focus-visible,.session-fold>summary:focus-visible{outline:2px solid var(--cost);outline-offset:2px}
.work-table>.show-more>summary{border-top:1px solid var(--line)}
.session-fold,.report-appendix{padding-block:0}
.session-fold>summary,.report-appendix>summary{min-height:60px;color:var(--text);font-family:inherit;font-size:var(--fs-3);font-weight:500}
.session-fold>summary::after{margin-left:auto}
.wrap .session-fold>.section,.wrap .report-appendix>.section{margin:0;padding:0 0 24px;border:0;border-radius:0;background:none}
.session-fold .section>.prompt,.appendix-caret{display:none}
.report-appendix[open]>summary{border-bottom:0}
.appendix-desc{font-weight:400}
@media (max-width:640px){
  .report-appendix>summary{padding:10px 0}
  .report-appendix>summary::after{order:3;margin-left:auto}
}
.report-appendix .composition-section,.report-appendix .pricing-section{font-size:inherit}
.composition-hint,.pricing-hint,.pricing-all{color:var(--muted);font-family:inherit;font-size:var(--fs-2);line-height:1.5}
.stack-segment{font-weight:600}
.cache-chart .hbar{background:var(--tool-antigravity)}
.session-title{font-weight:500}
@media (min-width:701px){
  table{border-spacing:0}
  th,tbody tr td{padding:10px 16px 10px 0;background:none}
  tbody tr:hover td{background:none}
  tbody tr td,tbody tr td:first-child,tbody tr td:last-child{border-top:1px solid var(--line);border-radius:0}
  th{font-size:var(--fs-2);font-weight:400;letter-spacing:0;text-transform:none}
  th:last-child,tbody tr td:last-child{padding-right:0}
  .session-section td.tokens-cell .share-bar{right:16px;left:auto;width:calc(100% - 16px);bottom:8px}
}

/* The banner doubles as a sentence in print and exported copies. */
.year-banner{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:28px;margin:0 0 20px;padding:22px var(--box-pad);border:1px solid var(--box-line);border-radius:14px;background:var(--card-bg)}
.year-banner:has(.year-thumbs){grid-template-columns:minmax(0,1fr) auto auto}
.year-banner p{margin:0;font-size:var(--fs-6);font-weight:600;line-height:1.35;text-wrap:balance}
.year-banner p b{color:var(--heat);font-weight:600;white-space:nowrap}
.year-thumbs{display:flex}
.year-thumbs img{display:block;width:62px;height:auto;border-radius:5px;border:2px solid var(--card-bg);box-shadow:0 1px 5px #0006}
.year-thumbs img+img{margin-left:-14px}
.year-thumb-side:first-child{transform:rotate(-5deg)}
.year-thumb-side:last-child{transform:rotate(5deg)}
.year-thumb-current{z-index:1}
.year-cta{padding:12px 20px;border:0;border-radius:9px;background:var(--brand);color:var(--on-brand);font:inherit;font-weight:600;cursor:pointer}
.year-banner p:only-child{grid-column:1/-1}
.year-cta:focus-visible{outline:2px solid var(--cost);outline-offset:2px}
.year-banner .year-heatmap{grid-column:1/-1;min-width:0}
.year-banner:has(.year-heatmap) p{cursor:pointer;user-select:none}
.chapter{margin:56px 0 16px}
.chapter h2{margin:0;font-size:var(--fs-7);font-weight:600;line-height:1.25;letter-spacing:-.01em}
.chapter p{margin:4px 0 0;color:var(--muted);font-size:var(--fs-2)}
.summary-band+.chapter{margin-top:48px}
.hchart{margin-top:16px}
.hchart::before,.haxis{display:none}
.hchart .hlabel,.tools-section .hchart .tool-head{text-align:left}
.hchart .hlane{border-radius:3px;background:var(--trough)}
.hchart .arrow{display:inline-block;width:10px}
.project-section .hchart .rank-line:not([data-project-index],.model-child) .arrow{display:inline-block;visibility:hidden}
.hchart .tool-plan{padding-left:15px;font-size:var(--fs-1)}
.hchart .hlabel,.tools-section .hchart .tool-head{line-height:1.5}
.hchart .htail{font-weight:600}
.hchart .sub-since{display:none}
.composition-section .hchart .hlabel{padding-left:0}
@media (min-width:701px){
  .hchart{--label:calc(var(--label-col) - var(--col-gap));--hgap:var(--col-gap);--reserve:var(--num-cols)}
  .hchart .rank-line,.hchart .tool-row,.project-section .hchart .rank-line,.tools-section .hchart .tool-row{min-height:36px;padding:8px 0}
  .hchart .hlane,.hchart .hbar{height:14px}
  .hchart .htail{line-height:14px}
  .hchart .htail:has(small)>.pct{background:none}
  .hchart .htail:has(small)>small{grid-template-columns:minmax(0,1fr) var(--num-col);font-size:var(--fs-2)}
  .hchart .model-child .hlane,.hchart .model-child .hbar{height:8px}
  .hchart .model-child .htail:has(small)>.pct,.hchart .model-child .htail:has(small)>small{top:-3px}
}
.daily-chart-toggle,.daily-chart-label,.daily-chart-legend,.daily-tooltip,.weekly-grid span,.weekly-xlabels{font-family:inherit;font-variant-numeric:tabular-nums}
.daily-chart-toggle button{padding:6px 10px;font-size:var(--fs-2);font-weight:400}
/* Its own background keeps the dashed average line from crossing the number. */
.daily-peak-label{padding:0 4px;background:var(--card-bg);font-weight:600;transform:translate(-50%,-72%)}
.daily-chart-wrap{margin:0;padding:24px 0 0}
.daily-tooltip{background:var(--panel)}
.weekly-columns .weekly-column{background:var(--tool-antigravity)}
.weekly-columns .weekly-column.peak{background:var(--tool-claude)}

/* Dividers only appear between groups with content. */
.year-heatmap .prompt{margin:0 0 18px;font-size:var(--fs-5);font-weight:600;line-height:1.4;color:var(--text);cursor:pointer;user-select:none}
.year-heatmap .prompt:hover{color:var(--cost)}
.year-row{display:grid;grid-template-columns:minmax(0,1fr);gap:48px;align-items:end}
.year-row:has(.year-hero+.year-hours){grid-template-columns:repeat(2,minmax(0,1fr))}
.year-card>div+div{margin-top:26px;padding-top:26px;border-top:1px solid var(--line)}
.year-hero{display:grid;grid-template-columns:minmax(0,1fr);gap:22px;align-items:center;align-self:center}
.year-hero:has(.year-art){grid-template-columns:auto minmax(0,1fr)}
.year-art{display:block;width:124px;height:auto}
:root:where([data-theme="light"]) .year-art{filter:invert(1) opacity(.8)}
@media(prefers-color-scheme:light){:root:where(:not([data-theme])) .year-art{filter:invert(1) opacity(.8)}}
.wrapped-copy h3{margin:0;color:var(--text);font-size:var(--fs-6);letter-spacing:-.01em;overflow-wrap:anywhere}
.wrapped-beast-line{margin:4px 0 0;color:var(--muted);font-size:var(--fs-3)}
.wrapped-copy h3~.wrapped-total{margin-top:14px}
.wrapped-total{font-size:var(--fs-7);line-height:1.2;font-weight:700;letter-spacing:-.02em;color:var(--token);overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.wrapped-total-label,.wrapped-hint{margin:2px 0 0;color:var(--muted);font-size:var(--fs-2)}
.year-hours h3{margin:0;font-size:var(--fs-3);font-weight:600}
.persona-hours{display:grid;grid-template-columns:repeat(24,minmax(0,1fr));gap:4px;align-items:end;height:112px;padding-top:18px}
.persona-hour{display:grid;grid-template:minmax(0,1fr) auto/minmax(0,1fr);gap:7px;align-items:end;min-width:0;height:100%}
.persona-hour span{display:block;width:100%;min-height:1.5px;border-radius:3px 3px 0 0;background:color-mix(in srgb,var(--heat) 42%,var(--card-bg))}
.persona-hour.is-peak span{background:var(--heat)}
.persona-hour em{font-style:normal;color:var(--muted);font-size:var(--fs-0)}
/* Give the hour labels enough room on narrow charts. */
.persona-hour:not(:nth-child(3n+1)) em{visibility:hidden}
.year-facts{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:16px 24px}
.year-fact span,.year-fact small{display:block;color:var(--muted);font-size:var(--fs-2)}
.year-fact small{font-size:var(--fs-1)}
.year-fact b{display:block;font-size:var(--fs-4);font-weight:600;line-height:1.5}
.year-fact,.wrapped-beast-line,.year-hours h3{overflow-wrap:anywhere}

/* Share window: the preview is the picture itself, scaled down. */
.share-dialog{width:min(1000px,calc(100vw - 32px));max-height:calc(100dvh - 32px);background:var(--card-bg)}
.share-modal{padding:24px 28px 28px}
.share-body{display:grid;grid-template-columns:minmax(0,1fr) 260px;gap:28px;align-items:start}
.share-stage{position:relative;justify-self:center;width:min(100%,calc((100dvh - 145px)*.8));overflow:hidden;border:1px solid var(--card-border);border-radius:10px}
.share-stage>div{overflow:hidden}
.share-side{display:grid;gap:10px;min-width:0}
.share-pick-title{margin:4px 0 0;font-size:var(--fs-2);color:var(--text-soft)}
.share-picker{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;max-height:clamp(100px,calc(100dvh - 495px),262px);overflow:auto;padding:3px}
.share-picker label{position:relative;display:block;min-width:0;cursor:pointer}
.share-picker input{position:absolute;inset:0;opacity:0;margin:0;width:100%;height:100%;cursor:pointer}
.share-picker img{display:block;width:100%;aspect-ratio:4/5;border-radius:5px}
.share-picker input:checked+img{outline:2px solid var(--cost);outline-offset:1px}
.share-picker input:focus-visible+img{outline:2px solid var(--text);outline-offset:2px;box-shadow:inset 0 0 0 3px var(--cost)}
.share-image-export{position:absolute;left:-2000px;top:0;pointer-events:none}
.share-file-mask{margin-bottom:8px;color:var(--text)}
.share-primary,.share-secondary{min-height:44px;border:1px solid var(--card-border);border-radius:9px;background:none;color:var(--text);font:inherit;font-size:var(--fs-3);font-weight:600;cursor:pointer}
.share-primary{border-color:var(--brand);background:var(--brand);color:var(--on-brand)}
.share-primary:hover{filter:brightness(1.08)}
.share-secondary:hover{border-color:var(--text-soft)}
.share-primary:focus-visible,.share-secondary:focus-visible{outline:2px solid var(--cost);outline-offset:2px}
.share-or{margin:14px 0 0;color:var(--muted);font-size:var(--fs-2)}
.share-action{display:grid;justify-content:start;justify-items:start;gap:2px;padding:10px 14px;background:none;font:inherit;text-align:left;white-space:normal}
.share-action b{font-size:var(--fs-2);font-weight:600}
.share-side:has([data-share-file-mask]:checked) [data-html-full-hint],.share-side:not(:has([data-share-file-mask]:checked)) [data-html-masked-hint]{display:none}
.share-action small{color:var(--muted);font-size:var(--fs-1)}

.share-picture{width:1080px;height:1350px;padding:56px 60px 52px;display:flex;flex-direction:column;justify-content:space-between;background:#111010;color:#e6e4d9;font-family:"Helvetica Neue","PingFang TC","Noto Sans TC",sans-serif;line-height:1.2;transform-origin:0 0}
.share-picture p,.share-picture h2,.share-picture h3{margin:0;color:inherit}
.share-picture .picture-lead{font-size:60px;font-weight:600}
.share-picture .picture-hero{display:flex;align-items:baseline;gap:60px;margin:34px 0 0;color:#92bfdb;font-weight:700;line-height:.8;white-space:nowrap}
.picture-hero>*{flex:none}
.picture-hero b{font-size:482px;letter-spacing:-.02em;margin-left:-8px}
.picture-hero span{font-size:190px}
.picture-line{overflow-wrap:anywhere;text-wrap:balance}
.picture-line>span{white-space:nowrap}
.picture-activity{font-size:76px;font-weight:600;letter-spacing:-.01em}
.picture-activity b{color:inherit}
.picture-grid{display:grid;grid-auto-flow:column;grid-template-rows:repeat(7,minmax(0,1fr));grid-auto-columns:1fr;gap:4px;height:185px;margin-top:34px}
.picture-grid i,.picture-bar i{border-radius:4px}
.picture-level-0{background:rgba(255,255,255,.06)}
.picture-level-1{background:rgb(35.68,66.04,62.52)}
.picture-level-2{background:rgb(43.12,100.36,94.68)}
.picture-level-3{background:#3aa99f}
.picture-level-4{background:#a2dece}
.picture-bar{display:flex;gap:4px;height:72px}
.picture-bar i{flex-basis:0}
.picture-legend{display:flex;justify-content:space-between;margin-top:26px;font-size:42px}
.picture-legend>div{white-space:nowrap}
.picture-legend b{display:block;margin-top:4px;font-size:64px;line-height:1.1}
.picture-legend i{display:inline-block;width:6px;height:1em;margin-right:14px;border-radius:2px;vertical-align:-.12em}
.picture-foot{display:flex;align-items:baseline;justify-content:space-between;color:#92bfdb;font-size:64px;font-weight:700;line-height:1;letter-spacing:-.01em}

@media (max-width:940px){
  header{display:block}
  .header-actions{flex-flow:row wrap;align-items:center;justify-content:space-between;justify-self:stretch;margin-top:18px}
  .meta{margin:0;text-align:left}
  .work-sent,.work-also,.head-sent,.head-also{display:none}
  .work-table>div,.work-table>details>div{grid-template-columns:minmax(0,1fr) 128px 168px 54px}
  .work-table.has-dates>div,.work-table.has-dates>details>div{grid-template-columns:minmax(0,1fr) 106px 50px 168px 50px}
  .summary-band{grid-template-columns:minmax(0,1fr);gap:16px}
  .card{text-align:left}
}
@media (max-width:820px){
  .year-banner,.year-banner:has(.year-thumbs){grid-template-columns:minmax(0,1fr) auto;gap:16px}
  .year-cta,.year-banner:not(:has(.year-thumbs)) p{grid-column:1/-1}
  .year-row:has(.year-hero+.year-hours){grid-template-columns:minmax(0,1fr);gap:26px}
  .year-facts{grid-auto-flow:row;grid-template-columns:repeat(2,minmax(0,1fr))}
  .year-fact:only-child{grid-column:1/-1}
  .chapter,.summary-band+.chapter{margin-top:40px}
}
@media (max-width:760px){
  :root{--box-pad:18px;--box-gap:12px}
  .wrap{padding:20px 12px 40px}
  .summary-band,.wrap .section{padding-block:22px}
  .contribution-days{background:var(--card-bg)}
  .summary-band .narrative,.card b{font-size:1.3rem}
  .cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
  .card+.card{margin:0;padding:0;border:0}
  .prompt .prompt-aside{width:100%;margin:4px 0 0}
  .work-table>.table-head,.quota-table>.table-head>span:nth-child(2){display:none}
  .quota-table>div{grid-template-columns:minmax(0,1fr) 64px 84px}
  .quota-table.is-week>div{grid-template-columns:minmax(0,1fr) 84px}
  .quota-lane{grid-column:1/-1;grid-row:2;margin-top:10px}
  .quota-spent,.quota-used{align-self:center}
  .work-table>div,.work-table>details>div,.work-table.has-dates>div,.work-table.has-dates>details>div{grid-template-columns:minmax(0,1fr) auto;gap:2px 14px;padding:9px 0}
  .work-date{display:none}
  .work-title{grid-area:1/1}
  .work-spent{grid-area:1/2}
  .work-project{grid-area:2/1;padding-left:21px}
  .work-main{grid-area:2/2}
  .share-dialog{width:100%;max-height:none}
  .share-body{grid-template-columns:minmax(0,1fr);gap:16px}
  .share-stage{width:min(100%,41.6dvh)}
  .share-picker{grid-template-columns:none;grid-auto-flow:column;grid-auto-columns:64px;max-height:none;overflow-x:auto}
}
@media (max-width:560px){
  .wrapped-total{font-size:1.35rem}
  .persona-hours{gap:2px}
}
@media (max-width:480px){
  .year-thumbs .year-thumb-side{display:none}
  .year-thumbs img+img{margin-left:0}
  .year-art{width:88px}
}
@media print{:root{--bg:#fff;--card-bg:#fff}.year-art{filter:invert(1) opacity(.8)}.year-banner{display:block}.year-thumbs,.year-cta{display:none}.quota-table>div,.work-table>div{break-inside:avoid}}
"""
