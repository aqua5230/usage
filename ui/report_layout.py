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
h1:lang(zh),h1:lang(ja),h1:lang(ko),.share-picture h2:lang(zh),.share-picture h2:lang(ja),.share-picture h2:lang(ko){letter-spacing:-.01em}
.wrap:lang(ko){word-break:keep-all}
.date-filter{margin:0 0 12px}
:where(html[data-theme="light"]) .date-filter input{color-scheme:light}
@media (prefers-color-scheme:light){:where(html:not([data-theme])) .date-filter input{color-scheme:light}}

/* One box per topic, all with the same edge, corner and padding. */
.summary-band,.wrap .section,.wrap>.contribution-section,.wrap>.wrapped-section,.session-fold,.report-appendix{margin:0 0 var(--box-gap);padding:28px var(--box-pad);border:1px solid var(--box-line);border-radius:14px;background:var(--card-bg)}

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
.section>.prompt>span:first-child:not(.prompt-title),.report-appendix>summary>span:first-child,.report-source,.report-pricing,.fixed-range-tag{display:none}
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

.work-table>div,.work-table>details>div{display:grid;grid-template-columns:minmax(0,1fr) 128px 80px 182px 168px 54px;column-gap:16px;align-items:baseline;padding:11px 0;border-top:1px solid var(--line);color:var(--muted);font-size:var(--fs-2)}
.work-table.has-dates>div,.work-table.has-dates>details>div{grid-template-columns:minmax(0,1fr) 106px 50px 80px 182px 168px 50px;column-gap:14px}
.work-title{display:flex;align-items:baseline;min-width:0;color:var(--text);font-size:var(--fs-3);font-weight:500}
.work-title i{flex:none;align-self:center;width:9px;height:9px;margin-right:12px;border-radius:2px;print-color-adjust:exact}
.work-title>span,.work-project,.work-also,.work-main{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.work-also{white-space:normal}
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

.detail-head,.fixed-group-note{margin:40px 0 14px;color:var(--muted);font-family:inherit;font-size:var(--fs-2);letter-spacing:0}
.summary-band+.detail-head{margin-top:28px}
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

.contribution-section .rule{margin:0}
.contribution-wrap{margin-top:18px}
.contribution-stats{gap:12px var(--col-gap)}
.contribution-stat{padding:0;border:0}
.contribution-stat span,.wrapped-metric span{margin:0;font-size:var(--fs-2);letter-spacing:0;text-transform:none}
.contribution-stat b,.wrapped-metric b{font-size:var(--fs-3);font-weight:600}
.persona-card{padding:0}
.persona-hours{height:140px;padding-top:18px}
.persona-hour span{border-radius:3px 3px 0 0;background:color-mix(in srgb,var(--heat) 42%,var(--card-bg))}
.persona-hour.is-peak span{background:var(--heat)}
.persona-peak{text-align:left}

/* The year closes the page on the same ruler: emblem, title and total, then three facts. */
.wrapped-card{grid-template-columns:var(--label-col) minmax(0,1fr) minmax(0,320px);gap:0;align-items:center;margin-top:20px;padding:0}
.wrapped-card.no-art{grid-template-columns:minmax(0,1fr) minmax(0,320px)}
.no-art .wrapped-total{margin-top:0}
.wrapped-art{place-items:center start}
.wrapped-art img{width:164px}
.wrapped-copy h3{margin:0;color:var(--text);font-size:var(--fs-7);letter-spacing:-.01em}
.wrapped-beast-line{margin:4px 0 0;color:var(--muted);font-size:var(--fs-3)}
.wrapped-total{margin-top:22px;font-size:var(--fs-7);letter-spacing:-.02em}
.wrapped-total-label{margin:2px 0 0;letter-spacing:0;text-transform:none}
.wrapped-hint{margin:2px 0 0;color:var(--muted);font-size:var(--fs-2);line-height:1.5}
.wrapped-metrics{grid-column:auto;display:block;margin-left:32px;padding:0;border:0}
.wrapped-metric{display:grid;grid-template-columns:minmax(0,1fr) fit-content(65%);gap:2px 16px;align-items:baseline;padding:13px 0;border:0}
.wrapped-metric+.wrapped-metric{border-top:1px solid var(--line)}
.wrapped-metric:first-child b{color:var(--text)}
.wrapped-metric b{text-align:right}
.wrapped-metric small{grid-column:1/-1;color:var(--muted);font-size:var(--fs-1)}

/* Share window: the preview is the picture itself, scaled down. */
.share-dialog{width:min(1000px,calc(100vw - 32px));max-height:calc(100dvh - 32px);background:var(--card-bg)}
.share-modal{padding:24px 28px 28px}
.share-body{display:grid;grid-template-columns:minmax(0,1fr) 260px;gap:28px;align-items:start}
.share-stage{max-height:calc(100dvh - 150px);overflow:auto;border:1px solid var(--card-border);border-radius:10px}
.share-stage>div{overflow:hidden}
.share-side{display:grid;gap:10px}
.share-file-mask{margin-bottom:8px;color:var(--text)}
.share-primary,.share-secondary{min-height:44px;border:1px solid var(--card-border);border-radius:9px;background:none;color:var(--text);font:inherit;font-size:var(--fs-3);font-weight:600;cursor:pointer}
.share-primary{border-color:var(--brand);background:var(--brand);color:var(--on-brand)}
.share-primary:hover{filter:brightness(1.08)}
.share-secondary:hover{border-color:var(--text-soft)}
.share-primary:focus-visible,.share-secondary:focus-visible{outline:2px solid var(--cost);outline-offset:2px}
.share-or{margin:14px 0 0;color:var(--muted);font-size:var(--fs-2)}
.share-action{display:grid;justify-content:start;justify-items:start;gap:2px;padding:10px 14px;background:none;font:inherit;text-align:left;white-space:normal}
.share-action b{font-size:var(--fs-2);font-weight:600}
.share-action small{color:var(--muted);font-size:var(--fs-1)}

.share-picture{width:1080px;padding:60px 64px 48px;background:var(--bg);color:var(--text);line-height:1.4;font-variant-numeric:tabular-nums;transform-origin:0 0}
.picture-command{color:var(--muted);font-family:var(--font-mono);font-size:24px}
.picture-command em{color:var(--cost);font-style:normal}
.share-picture h2{margin:10px 0 0;font-size:68px;line-height:1.2;font-weight:700;letter-spacing:-.02em}
.picture-lead{margin:14px 0 0;font-size:32px}
.picture-stats{display:flex;gap:72px;margin-top:36px}
.picture-stats span,.picture-stats small{display:block;color:var(--muted);font-size:24px}
.picture-stats b{display:block;font-size:46px;line-height:1.3;font-weight:600;letter-spacing:-.02em}
.share-picture h3{display:flex;justify-content:space-between;align-items:baseline;margin:46px 0 0;padding-bottom:14px;border-bottom:1px solid var(--line);font-size:30px;font-weight:600}
.share-picture h3 small{color:var(--muted);font-size:24px;font-weight:400}
.picture-quota{display:grid;grid-template-columns:306px minmax(0,1fr) 156px;align-items:start;padding:18px 0 14px;border-bottom:1px solid var(--line)}
.picture-quota>b{padding-right:14px;overflow:hidden;font-size:26px;font-weight:600;line-height:1.2;text-overflow:ellipsis;white-space:nowrap}
.picture-total{text-align:right}
.picture-total strong{display:block;font-size:38px;line-height:1;font-weight:600}
.picture-total small{display:block;margin-top:10px;color:var(--muted);font-size:22px;line-height:1.3}
.share-picture .quota-bar{gap:2px;height:22px;margin-top:2px;border-radius:5px}
.share-picture .quota-legend{gap:4px 16px;margin-top:10px;font-size:23px}
.share-picture .quota-legend i{width:12px;height:12px;border-radius:3px}
.picture-work{display:grid;grid-template-columns:28px minmax(0,1fr) 180px 250px 84px;align-items:center;height:66px;border-bottom:1px solid var(--line);color:var(--muted);font-size:24px}
.picture-work i{width:13px;height:13px;border-radius:3px}
.picture-work span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.picture-work .title{padding-right:16px;color:var(--text);font-size:26px;font-weight:600}
.picture-work b{color:var(--text);font-size:26px}
.share-picture>:nth-last-child(2){border-bottom:0}
.picture-foot{display:flex;justify-content:space-between;margin-top:40px;color:var(--muted);font-size:24px}

@media (max-width:940px){
  header{display:block}
  .header-actions{flex-flow:row wrap;align-items:center;justify-content:space-between;justify-self:stretch;margin-top:18px}
  .meta{margin:0;text-align:left}
  .work-sent,.work-also,.head-sent,.head-also{display:none}
  .work-table>div,.work-table>details>div{grid-template-columns:minmax(0,1fr) 128px 168px 54px}
  .work-table.has-dates>div,.work-table.has-dates>details>div{grid-template-columns:minmax(0,1fr) 106px 50px 168px 50px}
  .summary-band{grid-template-columns:minmax(0,1fr);gap:16px}
  .card{text-align:left}
  .wrapped-card{grid-template-columns:var(--label-col) minmax(0,1fr)}
  .wrapped-card.no-art{grid-template-columns:minmax(0,1fr)}
  .wrapped-metrics{grid-column:1/-1;margin:24px 0 0}
}
@media (max-width:760px){
  :root{--box-pad:18px;--box-gap:12px}
  .wrap{padding:20px 12px 40px}
  .summary-band,.wrap .section,.wrap>.contribution-section,.wrap>.wrapped-section{padding-block:22px}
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
  .share-stage{max-height:52dvh}
}
@media (max-width:560px){
  .hchart .hlabel,.tools-section .hchart .tool-head,.hchart .htail:has(small)>small{padding-left:0;left:0}
  .wrapped-card{grid-template-columns:104px minmax(0,1fr);align-items:start}
  .wrapped-art img{width:88px}
  .wrapped-total{font-size:1.35rem}
  .wrapped-hint{text-wrap:pretty}
}
@media print{:root{--bg:#fff;--card-bg:#fff}.wrapped-art img{filter:invert(1) opacity(.8)}.quota-table>div,.work-table>div{break-inside:avoid}}
"""
