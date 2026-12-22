"""CSS for the HTML usage report. Extracted verbatim from html_report."""

from .report_colors import DARK_COLORS, LIGHT_COLORS


def _light_rules(rules: str) -> str:
    """Emit both theme paths from flat rules, preserving cascade specificity/order."""

    def scoped(scope: str) -> str:
        result = []
        for rule in rules.strip().split("}"):
            if not rule.strip():
                continue
            selectors, declarations = rule.split("{", 1)
            prefixed = []
            for selector in selectors.split(","):
                selector = selector.strip()
                prefixed.append(
                    f":root:where({scope})"
                    if selector == ":root"
                    else f":where(html{scope}) {selector}"
                )
            result.append(",".join(prefixed) + "{" + declarations + "}")
        return "\n".join(result)

    return (
        "@media (prefers-color-scheme: light){\n"
        + scoped(":not([data-theme])")
        + "\n}\n"
        + scoped('[data-theme="light"]')
    )


REPORT_CSS = (
    """/* Hallmark · macrostructure: Stat-led report · brand: usage (preserved)
 * pre-emit critique: P5 H4 E4 S5 R5 V4 */
:root{
  --font-mono:ui-monospace,SFMono-Regular,"SF Mono","JetBrains Mono",Menlo,Consolas,monospace;
  --bg:#100f0f;
  --bg-gradient-1:rgba(224,154,88,.055);
  --bg-gradient-2:rgba(90,191,160,.12);
  --panel:#1c1b1a;
  --card-bg:#1c1b1a;
  --card-border:#343331;
  --card-shadow:rgba(0,0,0,.4);
  --control-hover:rgba(255,255,255,.12);
  --hover-glow:rgba(255,255,255,.07);
  --disabled-bg:rgba(255,255,255,.03);
  --soft:rgba(34,28,20,.45);
  --text:#e6e4d9;
  --text-soft:#cecdc3;
  --muted:#9f9d96;
  --faint:rgba(255,255,255,.06);
  --token:#e6e4d9;
  --cost:#879a39;
  --warn:#da702c;
  --accent-purple:#8f86c9;
  --noise-img:url("data:image/svg+xml;base64,PHN2ZyB2aWV3Qm94PSIwIDAgMjAwIDIwMCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KICA8ZmlsdGVyIGlkPSJub2lzZSI+CiAgICA8ZmVUdXJidWxlbmNlIHR5cGU9ImZyYWN0YWxOb2lzZSIgYmFzZUZyZXF1ZW5jeT0iMC44NSIgbnVtT2N0YXZlcz0iNCIgc3RpdGNoVGlsZXM9InN0aXRjaCIvPgogIDwvZmlsdGVyPgogIDxyZWN0IHdpZHRoPSIxMDAlIiBoZWlnaHQ9IjEwMCUiIGZpbHRlcj0idXJsKCNub2lzZSkiIG9wYWNpdHk9IjAuMDQiLz4KPC9zdmc+");
  --glass-blur:12px;
}

"""
    + _light_rules("""
  :root{
    --bg:#f4f4f5;
    --bg-gradient-1:rgba(176,90,43,.035);
    --bg-gradient-2:rgba(46,125,104,.08);
    --panel:#ffffff;
    --card-bg:#ffffff;
    --card-border:rgba(0,0,0,.11);
    --card-shadow:rgba(31,41,55,.06);
    --control-hover:rgba(67,57,42,.1);
    --hover-glow:rgba(31,41,55,.08);
    --disabled-bg:rgba(107,97,81,.08);
    --soft:rgba(240,234,220,.7);
    --text:#18181b;
    --text-soft:#3f3f46;
    --muted:#71717a;
    --faint:rgba(0,0,0,.06);
    --token:#18181b;
    --cost:#66800b;
    --warn:#bc5215;
    --accent-purple:#68609b;
    --noise-img:url("data:image/svg+xml;base64,PHN2ZyB2aWV3Qm94PSIwIDAgMjAwIDIwMCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KICA8ZmlsdGVyIGlkPSJub2lzZSI+CiAgICA8ZmVUdXJidWxlbmNlIHR5cGU9ImZyYWN0YWxOb2lzZSIgYmFzZUZyZXF1ZW5jeT0iMC44NSIgbnVtT2N0YXZlcz0iNCIgc3RpdGNoVGlsZXM9InN0aXRjaCIvPgogIDwvZmlsdGVyPgogIDxyZWN0IHdpZHRoPSIxMDAlIiBoZWlnaHQ9IjEwMCUiIGZpbHRlcj0idXJsKCNub2lzZSkiIG9wYWNpdHk9IjAuMDE4Ii8+Cjwvc3ZnPg==");
    --glass-blur:16px;
  }
""")
    + """

html{font-size:17.5px}
/* One type scale; the three clamp() sizes are for the title, cards and yearly recap. */
:root{--fs-0:.64rem;--fs-1:.7rem;--fs-2:.8rem;--fs-3:.9rem;--fs-4:1rem;--fs-5:1.2rem}
html,body{overflow-x:clip}
*{box-sizing:border-box}
body{
  margin:0;
  background-color:var(--bg);
  color:var(--text);
  font-family:"Styrene A","Styrene B","Helvetica Neue","PingFang TC","Noto Sans TC",system-ui,sans-serif;
  line-height:1.55;
  -webkit-font-smoothing:antialiased;
  -moz-osx-font-smoothing:grayscale;
}
.wrap{max-width:1140px;margin:0 auto;padding:36px 24px}
header{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:28px;align-items:start;margin-bottom:32px}
/* 整份報告只用兩種字：內文無襯線，等寬字留給 [usage]> 前綴與最上面那行指令。
   標題原本是襯線、數字是等寬，三種字混在一頁會像好幾份文件拼起來。 */
.eyebrow,.prompt>span:first-child{font-family:var(--font-mono)}
h1{
  margin:0 0 12px;
  font-size:clamp(2rem,4.4vw,2.9rem);
  line-height:1.05;
  font-weight:700;
  letter-spacing:-.04em;
  white-space:nowrap;
  color:var(--text);
}
.meta,.empty,footer,.share-trigger,.share-close,.share-action,.tokens,.cost,.pct,.trend-row .week,.trend-row em,.delta,.sub-plan,.sub-since,.ai-update-version,.ai-update-period,th,td,.wrapped-kicker,.wrapped-total-label,.contribution-months,.contribution-days,.contribution-legend{
  font-variant-numeric:tabular-nums;
}
.eyebrow,.meta,.empty,footer{color:var(--muted)}
.prompt>span:first-child{color:var(--muted);font-weight:400}
.cursor{display:none}
.eyebrow span,.prompt span{color:var(--cost)}
.cursor{color:var(--token)}
.cursor{display:inline-block;animation:blink 1.2s steps(2,start) infinite}
.nowrap{white-space:nowrap}
.narrative{max-width:none;margin:18px 0 0;color:var(--text-soft);font-size:var(--fs-4);line-height:1.6}
/* 吸在視窗頂端：報表很長，捲到一半想換區間不該再捲回最上面。 */
.date-filter{position:sticky;top:0;z-index:20;display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;margin:0 0 16px;padding:12px 0;background:var(--bg)}
.date-shortcuts,.date-inputs{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.date-filter button,.date-filter input{border:1px solid var(--card-border);border-radius:7px;background:var(--panel);color:var(--text);font:inherit;font-size:var(--fs-2);line-height:1.3}
.date-filter button{padding:6px 10px;cursor:pointer}
.date-filter button[aria-pressed="true"]{border-color:var(--brand);color:var(--on-brand);background:var(--brand)}
.date-inputs label{display:flex;align-items:center;gap:6px;color:var(--muted);font-size:var(--fs-2)}
.date-filter input{padding:5px 8px;color-scheme:dark}
.date-filter button:focus-visible,.date-filter input:focus-visible{outline:2px solid var(--cost);outline-offset:2px}
.meta{font-size:var(--fs-2);text-align:right;white-space:nowrap;line-height:1.4}
.header-actions{display:flex;flex-direction:column;align-items:flex-end;justify-self:end;gap:12px;min-width:max-content}
.header-buttons{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px}
.share-trigger{
  display:inline-flex;align-items:center;gap:8px;background:var(--panel);border:1px solid var(--card-border);color:var(--text);padding:6px 14px;border-radius:8px;cursor:pointer;font-size:var(--fs-2);font-weight:500;line-height:1.3;text-decoration:none;transition:background-color .2s ease,border-color .2s ease,color .2s ease,transform .2s ease,box-shadow .2s ease,opacity .2s ease
}
.share-trigger:hover{border-color:rgba(255,255,255,.24);color:var(--text);background:var(--control-hover);transform:translateY(-2px);box-shadow:0 4px 12px var(--hover-glow)}
"""
    + _light_rules("""
  .share-trigger:hover{border-color:var(--text-soft)}
""")
    + """
.share-trigger:focus-visible,.share-close:focus-visible,.share-action:focus-visible,.rank-line[tabindex]:focus-visible{outline:2px solid var(--cost);outline-offset:2px}
.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin:0 0 16px;padding:0;border:0;background:transparent}
/* 三列固定為「標題／大數字／小字」，業界 KPI 卡的標準排法：大數字只放一個值，
   漲跌幅之類放小字。沒有小字的卡片靠 ::after 佔住第三列，四張的數字才會落在同一條線上。 */
.card{padding:20px 22px;min-width:0;display:grid;grid-template-rows:auto minmax(2.4em,auto) minmax(32px,auto);row-gap:0;align-content:start;border:1px solid var(--card-border);border-radius:16px;background:var(--card-bg)}
.card span{grid-row:1}
.card>b{grid-row:2;align-self:end}
.card>i{grid-row:3}
.card::after{content:"";grid-row:3}
.card+.card{border-left:1px solid var(--card-border)}
.card span{display:block;color:var(--muted);font-size:var(--fs-2);font-weight:600;line-height:1.4;text-transform:uppercase;letter-spacing:.04em;padding-bottom:12px}
.card b{display:block;min-width:0;font-size:clamp(1.4rem,2.4vw,1.9rem);color:var(--text);overflow-wrap:anywhere;line-height:1.25;font-weight:650;letter-spacing:-.03em;font-variant-numeric:tabular-nums}
.card i{display:block;font-style:normal;color:var(--text-soft);font-size:var(--fs-3);line-height:1.5;padding-top:8px;overflow-wrap:anywhere;white-space:pre-line}
.cards:not(:has(.card:nth-child(4))){grid-template-columns:repeat(auto-fit,minmax(0,1fr))}
/* Keep every numeric column on the same inset; vary surfaces and vertical rhythm. */
/* 每個區塊一張同規格卡片：報表很長，統一外框比一路細線更好辨認段落邊界。 */
.section{background:var(--card-bg);border:1px solid var(--card-border);border-radius:16px;margin-top:16px;padding:24px 28px;box-shadow:none}
.wrap>.section,.filter-scope>.section{margin-top:16px}
.prompt{font-size:var(--fs-4);color:var(--text);margin-bottom:6px;font-weight:600;display:flex;flex-wrap:wrap;align-items:baseline;gap:8px;min-width:0;overflow-wrap:anywhere}
.prompt span{font-size:var(--fs-1);font-weight:400}
.prompt .prompt-title{font:inherit;color:inherit}
.fixed-range-tag{padding:1px 6px;border:1px solid var(--card-border);border-radius:999px;color:var(--muted);font-size:var(--fs-0);font-weight:500;letter-spacing:.03em;white-space:nowrap}
.rule{display:none;font-size:0;height:1px;background:var(--card-border);margin-bottom:12px;border:none}
.section .rule{background:transparent}
.wrapped-section .rule{height:0;margin-bottom:16px}
.wrap>.section>.prompt,.filter-scope>.section>.prompt{font-size:var(--fs-5)}
.wrap>.wrapped-section>.prompt{font-size:var(--fs-4)}
.composition-section{padding-top:24px}
.composition-section .prompt{font-size:var(--fs-3)}
.composition-section .rule{background:var(--faint);margin-bottom:12px}
.contribution-section{margin-top:16px;border-top-color:transparent;padding-top:24px}
.session-section{border-top-color:transparent}
.wrap>.contribution-section{margin-top:56px;padding-top:24px}
.fixed-group-note{display:block;margin:0 0 12px;color:var(--muted);font-family:var(--font-mono);font-size:var(--fs-1);letter-spacing:.04em}
.contribution-section .fixed-range-tag,.persona-section .fixed-range-tag{display:none}
.contribution-section .rule{height:0;margin-bottom:24px}
.trend-section .prompt,.tools-section .prompt,.project-section .prompt,.session-section .prompt,.contribution-section .prompt{font-size:var(--fs-5)}
.persona-section{border-block-color:var(--card-border)}
.session-section{margin-top:56px}
.rank-list{display:grid;gap:4px}
.project-model-detail+.project-model-detail .scope-tag{visibility:hidden}
.composition-section .rank-head{margin-top:40px}
.composition-hint{margin:0;color:var(--text-soft)}
.rank-head,.rank-line{display:grid;grid-template-columns:20px minmax(0,1fr) 110px 110px;gap:16px;align-items:center}
.rank-head{padding:0 12px 8px;color:var(--muted);font-size:var(--fs-1);font-weight:600;line-height:1.4;text-transform:uppercase;letter-spacing:.08em;margin-bottom:4px;white-space:nowrap}
.rank-head>span:nth-child(n+3){text-align:right}
.rank-line{position:relative;overflow:hidden;padding:12px;color:var(--text-soft);border:none;border-radius:6px;margin-bottom:4px;box-shadow:none;background:rgba(255,255,255,.015);transition:background-color .15s ease}
.rank-line:hover{background:rgba(255,255,255,.04)}
.rank-line:last-child{border-bottom:none}
.rank-line[data-project-index],.tool-row.model-group{cursor:pointer;transition:background-color .15s ease}
.tool-row.model-group:hover,.rank-line[data-project-index]:hover{background:rgba(255,255,255,.04)}
.tool-row.model-group:focus-visible,.rank-line[data-project-index]:focus-visible{outline:2px solid var(--cost);outline-offset:-2px}
/* .rank-line 用 class 指定 display:grid，權重高過瀏覽器預設的 [hidden]{display:none}，
   沒有這一條收合只會改到 DOM、畫面照舊全開。 */
.rank-line[hidden]{display:none}
.composition-section[hidden]{display:none}
/* 展開子列以淡底、左側縱線與縮排標示歸屬，比例仍以整列淡色填充。 */
.rank-line.model-child{
  background:rgba(255,255,255,.01);box-shadow:inset 3px 0 0 var(--warn)}
.rank-line.model-child .name,.rank-line.model-child .model-name{display:flex;align-items:center;gap:7px;min-width:0;padding-left:34px}
.rank-line.model-child .share-bar span{opacity:.12}
.rank-line.model-child>.left-tick{display:none}
.rank-line.model-child>.gauge-rail,.project-section .rank-line>.gauge-rail{top:0;bottom:0;left:0;height:100%;opacity:.12;border-radius:6px 0 0 6px;z-index:0}
.arrow{color:var(--warn);opacity:.3;font-size:.8em}
/* 可點開的列：箭頭是唯一的可展開提示，用跟裝飾性箭頭一樣的淡度會看不出來。 */
.tool-row.model-group .arrow,.rank-line[data-project-index] .arrow{opacity:1;font-size:var(--fs-3);color:var(--muted)}
.tool-row.model-group[aria-expanded="true"] .arrow,.rank-line[data-project-index][aria-expanded="true"] .arrow{color:var(--text)}
.rank-line>*,.tool-row>*{position:relative;z-index:1}
/* The bar is absolute against the whole row, so .name must stay static — this
   rule has to follow the one above to win. (.tool-head does the same further down.) */
.name,.model-name{position:static;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text-soft);font-size:.9em;font-weight:normal}
.share-bar{position:absolute;top:0;left:0;width:100%;height:100%;margin:0;overflow:hidden;border-radius:0;background:transparent;z-index:0;pointer-events:none}
.rank-line .share-bar,.tool-row .share-bar{top:0;bottom:0;left:0;height:100%;border-radius:6px;z-index:0;pointer-events:none}
.tool-row .tokens,.rank-line .tokens,.trend-row em,td.tokens-cell{color:var(--text)}
.rank-line>.left-tick{display:none}
.share-bar span{display:block;height:100%;border-radius:0;background:var(--cost);opacity:.15}
.rank-line .share-bar span,.tool-row .share-bar span{height:100%;opacity:.12;border-radius:6px 0 0 6px}
.rank-line>.left-tick,.rank-line>.gauge-rail{position:absolute;z-index:0;pointer-events:none}
.left-tick{display:none;left:0;top:8px;bottom:8px;width:3px;border-radius:0 2px 2px 0;background:var(--cost);opacity:.6}
.gauge-rail{left:0;bottom:0;height:3px;border-radius:0 2px 0 0;background:var(--cost);opacity:.9;transition:height .15s ease,opacity .15s ease}
.rank-line:hover>.gauge-rail{height:100%;opacity:.18}
.child-gauge{margin-left:auto;display:inline-flex;align-items:center;gap:7px;flex-shrink:0;padding-right:6px}
.child-track{width:48px;height:5px;background:var(--faint);border-radius:3px;overflow:hidden;box-shadow:inset 0 1px 2px rgba(0,0,0,.2)}
.child-fill{height:100%;background:var(--warn);border-radius:3px;opacity:.9}
.child-pct{font-family:var(--font-mono);font-size:var(--fs-2);color:var(--muted);min-width:38px;text-align:right;font-variant-numeric:tabular-nums}
.child-model-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0;color:var(--text);font-size:var(--fs-3);font-weight:600}
.scope-tag{display:inline-block;font-family:var(--font-mono);font-size:var(--fs-0);font-weight:700;letter-spacing:.02em;padding:1px 5px;border-radius:3px;background:rgba(224,136,90,.16);color:var(--warn);border:1px solid rgba(224,136,90,.22);white-space:nowrap;line-height:1.2}
.pct{color:var(--muted)}
.tokens,.tokens-cell{color:var(--token)}
.cost{color:var(--text-soft)}
.tokens,.cost{font-size:var(--fs-5);font-weight:700;font-variant-numeric:tabular-nums}
.tokens,.cost,.pct{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.trend{display:grid;gap:4px}
.trend-row{position:relative;isolation:isolate;display:grid;grid-template-columns:minmax(56px,1fr) 100px 100px;gap:16px;align-items:center;padding:12px;border-bottom:none;border-radius:6px;margin-bottom:4px;background:rgba(255,255,255,.015);transition:background-color .15s ease}
.trend-row:hover{background:rgba(255,255,255,.04)}
.trend-row:last-of-type{border-bottom:none}
.trend-row .week{color:var(--muted);font-size:var(--fs-2);line-height:1.4}
/* Match the rounded, faint whole-row fill of .share-bar; retain its ratio. */
.trend-bar{position:absolute;top:0;right:0;bottom:0;left:0;height:100%;border-radius:6px;z-index:0;overflow:hidden;pointer-events:none}
.trend-bar div{height:100%;background:var(--cost);opacity:.12;border-radius:6px 0 0 6px}
.trend-row em{font-style:normal;text-align:right;color:var(--token);font-size:var(--fs-2);font-variant-numeric:tabular-nums}
.delta{color:var(--muted);white-space:nowrap;text-align:right;justify-self:end;font-size:var(--fs-2);font-weight:600;font-variant-numeric:tabular-nums}
.delta.surge{color:var(--warn)}
.delta.flat{color:var(--muted)}
.trend-summary{color:var(--text-soft);margin-top:8px;padding-top:6px;border-top:none;font-size:var(--fs-2);line-height:1.6}
.daily-chart-wrap{min-width:0;margin:0 0 24px;padding:14px 0 8px;border-bottom:none}
.daily-chart-toggle{display:inline-flex;gap:6px;margin-left:auto;font-family:var(--font-mono);font-size:var(--fs-2)}
.daily-chart-toggle button{border:1px solid var(--card-border);border-radius:7px;background:var(--panel);color:var(--text);padding:5px 9px;font:inherit;font-size:var(--fs-1);line-height:1.3;cursor:pointer}
.daily-chart-toggle button[aria-pressed="true"]{border-color:var(--brand);color:var(--on-brand);background:var(--brand)}
.daily-chart-toggle button:focus-visible,.daily-bar:focus-visible{outline:2px solid var(--cost);outline-offset:2px}
.daily-chart-canvas{position:relative;min-width:0;height:260px}
.daily-chart-svg{display:block;width:100%;height:260px;overflow:visible}
.daily-grid{stroke:var(--faint);stroke-width:1;stroke-dasharray:3 4}
.daily-avg-line{stroke:var(--text-soft);stroke-width:1.5;stroke-dasharray:5 4;opacity:.85;pointer-events:none}
/* 9px 在一般螢幕上讀不到，軸標籤與峰值標籤一起提到 12px。 */
.daily-chart-label{position:absolute;z-index:1;font-family:var(--font-mono);font-size:var(--fs-1);line-height:1;pointer-events:none;white-space:nowrap}
.daily-y-label{color:var(--muted);transform:translate(-100%,-50%)}.daily-x-label{color:var(--muted);transform:translate(-50%,-50%)}
.daily-peak-label{color:var(--text);font-size:var(--fs-1);font-weight:700;transform:translate(-50%,-50%)}
.trend-section:has(.weekly-chart) .daily-chart-toggle{display:none}
.daily-bar{cursor:crosshair;outline:none;transition:opacity 120ms ease}
.daily-bar.is-context,.daily-segment.is-context{opacity:.28}
.daily-chart-svg.is-hovering .daily-bar{opacity:.4}.daily-chart-svg.is-hovering .daily-bar.is-context{opacity:.2}.daily-chart-svg.is-hovering .daily-bar:hover,.daily-chart-svg.is-hovering .daily-bar:focus{opacity:1}
.daily-tooltip{position:absolute;z-index:3;top:10px;min-width:170px;max-width:min(250px,calc(100% - 12px));padding:10px 11px;border:1px solid var(--card-border);border-radius:8px;background:var(--card-bg);box-shadow:0 8px 24px var(--card-shadow);font-family:var(--font-mono);font-size:var(--fs-1);line-height:1.45;pointer-events:none;transform:translateX(-50%)}
.daily-tooltip.is-left{transform:none}.daily-tooltip.is-right{transform:translateX(-100%)}.daily-tooltip-date{display:block;margin-bottom:6px;color:var(--text)}
.daily-tooltip-line{display:grid;grid-template-columns:8px minmax(0,1fr) auto;gap:7px;align-items:center;color:var(--text-soft)}
.daily-tooltip-line i,.daily-legend-item i{width:7px;height:7px;border-radius:2px}.daily-tooltip-line b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:500}.daily-tooltip-line em{color:var(--token);font-style:normal}.daily-tooltip-total{display:block;margin-top:7px;padding-top:6px;border-top:1px solid var(--faint);color:var(--text);font-weight:700}
.daily-chart-legend{display:flex;flex-wrap:wrap;gap:8px 18px;margin-top:12px;color:var(--muted);font-family:var(--font-mono);font-size:var(--fs-2)}
.daily-legend-item{display:inline-flex;align-items:center;gap:6px;min-width:0}.daily-legend-item b{color:var(--text-soft);font-weight:600}
.pricing-section{margin-top:0;padding-top:24px}.pricing-section .prompt{font-size:var(--fs-3)}.pricing-section .rule{background:var(--faint);margin-bottom:12px}
.report-appendix{margin-top:16px;padding-top:0;border:1px solid var(--card-border);border-radius:16px;background:var(--card-bg);overflow:hidden}
.report-appendix .section{margin:0;border:0;border-top:1px solid var(--faint);border-radius:0;background:transparent}
.report-appendix>summary{display:flex;align-items:center;gap:8px;padding:18px 20px;cursor:pointer;color:var(--text);font-family:var(--font-mono);font-size:var(--fs-3);list-style:none;transition:background-color .15s ease}
.report-appendix>summary:hover{background:var(--hover-glow)}
.report-appendix>summary:focus-visible{outline:2px solid var(--cost);outline-offset:-2px}
.report-appendix>summary::-webkit-details-marker{display:none}
.appendix-desc{order:2;margin-left:auto;color:var(--muted);font-size:var(--fs-2)}
.appendix-caret{order:3;margin-left:14px;font-size:var(--fs-4);color:var(--muted);font-style:normal;transition:transform .2s ease}
.report-appendix[open] .appendix-caret{transform:rotate(90deg)}
.report-appendix>summary>span:first-child{font-size:var(--fs-1);color:var(--cost)}
.report-appendix[open]>summary{border-bottom:1px solid var(--faint)}
.report-appendix>.section{margin-top:0;padding:24px 20px}
.report-appendix>.section+.section{border-top:1px solid var(--faint)}
.report-appendix .composition-section,.report-appendix .pricing-section{font-size:.92em}
.wrap>.wrapped-section{margin-top:16px}
.pricing-bar{display:flex;height:10px;overflow:hidden;border-radius:5px;background:rgba(255,255,255,.06)}.pricing-bar i{display:block;min-width:0;height:100%;border-radius:2px;opacity:.8}
.pricing-list{margin-top:10px}.pricing-line{grid-template-columns:20px minmax(0,1fr) 70px 100px}.pricing-line .tokens{font-size:var(--fs-3)}.pricing-models{display:inline;margin-left:8px;color:var(--muted);font-family:var(--font-mono);font-size:var(--fs-1);font-weight:400}.pricing-hint{margin:12px 0 0;color:var(--muted);font-size:var(--fs-2);line-height:1.55}.pricing-all{padding:8px 0;color:var(--text-soft);font-family:var(--font-mono);font-size:var(--fs-2)}
"""
    + _light_rules("""
  .pricing-bar{background:rgba(0,0,0,.06)}
  .scope-tag,.session-tag{background:rgba(176,90,43,.14);border-color:rgba(176,90,43,.22)}
""")
    + """
/* No frame left to inset from, so only the vertical padding still earns its
   keep — the horizontal one just pushed this section 18px right of every other. */
.persona-card{border:none;border-radius:12px;box-shadow:none;background:transparent;padding:18px 0;min-width:0}
.persona-card+.persona-card{margin-top:16px}
.persona-card h3{margin:0 0 14px;color:var(--text);font-size:var(--fs-3);font-weight:700}
/* .share-bar 是 position:absolute，這一格沒有定位錨點的話，五條長條會全部
   跑到頁面左上角疊成一塊。 */
.tokens-cell{position:relative}
td.tokens-cell .share-bar{top:4px;bottom:4px;left:6px;height:calc(100% - 8px);max-width:none;width:calc(100% - 12px);border-radius:4px}
td.tokens-cell .share-bar span{height:100%;opacity:.12;border-radius:4px}
.persona-peak{margin-top:10px;text-align:right;color:var(--muted);font-size:var(--fs-2);font-variant-numeric:tabular-nums}
.persona-hours{display:grid;grid-template-columns:repeat(24,minmax(8px,1fr));gap:4px;align-items:end;height:176px;padding-top:8px}
.persona-hour{display:grid;grid-template-rows:1fr auto;gap:7px;align-items:end;min-width:0;height:100%}
.persona-hour span{display:block;width:100%;min-height:1.5px;border-radius:4px 4px 1px 1px;background:var(--chart-main)}
.persona-hour.is-peak span{background:var(--chart-accent)}
.persona-hour em{font-style:normal;color:var(--muted);font-size:var(--fs-1);text-align:center;overflow:hidden}
.one-pass-list{display:grid;gap:12px}
.one-pass-row{display:grid;grid-template-columns:minmax(0,1fr) 128px 64px;gap:16px;align-items:center;color:var(--text-soft);font-size:var(--fs-2)}
.one-pass-row .name{min-width:0;overflow-wrap:anywhere;color:var(--text)}
.one-pass-row .turns,.one-pass-row strong{text-align:right;font-variant-numeric:tabular-nums}
.one-pass-row .turns{color:var(--muted);font-weight:500}
.one-pass-row strong{color:var(--text);font-size:var(--fs-3)}
.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:separate;border-spacing:0 4px;min-width:760px}
th,td{padding:8px 16px;text-align:left;font-size:var(--fs-3)}
th{color:var(--muted);font-weight:600;font-size:var(--fs-1);text-transform:uppercase;letter-spacing:.04em;border-bottom:none;padding:8px 16px 4px}
.ledger-table th,.ledger-table .ledger-date{white-space:nowrap}
td{color:var(--text-soft);border-bottom:none;background:rgba(255,255,255,.02);padding:10px 16px}
tbody tr td:first-child{border-radius:6px 0 0 6px}
tbody tr td:last-child{border-radius:0 6px 6px 0}
tbody tr:hover td{background:rgba(255,255,255,.05)}
"""
    + _light_rules("""
  td{background:rgba(0,0,0,.02)}
  tbody tr:hover td{background:rgba(0,0,0,.04)}
""")
    + """
td:first-child{color:var(--muted)}
.session-section th:not(:nth-child(2)),.session-section td:not(.session-main){white-space:nowrap}
.session-main{width:100%;max-width:0}
.session-title{display:inline-block;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;vertical-align:middle;font-weight:600;color:var(--text);font-size:var(--fs-3)}
.session-title:has(+ .session-tag){max-width:calc(100% - 82px)}
.session-title .name{font:inherit;color:inherit;font-weight:inherit}
.session-tag{display:inline-block;vertical-align:middle;margin-left:6px;padding:1px 6px;border:1px solid rgba(224,136,90,.28);border-radius:4px;background:rgba(224,136,90,.14);color:var(--warn);font-family:var(--font-mono);font-size:var(--fs-0);font-weight:600;line-height:1.3;white-space:nowrap}
.session-meta{display:block;margin-top:3px;color:var(--muted);font-size:var(--fs-2);line-height:1.4;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.session-meta .name{font:inherit;color:inherit}
.share-dialog{
  width:min(760px,calc(100vw - 28px));max-height:min(92vh,860px);border:1px solid var(--card-border);border-radius:12px;background:var(--panel);color:var(--text);padding:0;box-shadow:0 24px 70px rgba(0,0,0,.6);overflow:auto;backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px)
}
.share-dialog::backdrop{background:rgba(5,7,10,.72);backdrop-filter:blur(4px);-webkit-backdrop-filter:blur(4px)}
"""
    + _light_rules("""
  .share-dialog::backdrop{background:rgba(243,244,246,.72)}
""")
    + """
.share-modal{position:relative;padding:24px;display:grid;gap:18px;align-content:start}
.share-modal h2{margin:0 40px 0 0;font-size:var(--fs-5);line-height:1.35;letter-spacing:0;font-weight:700}
.share-close{
  position:absolute;top:16px;right:16px;width:32px;height:32px;display:grid;place-items:center;border:1px solid var(--card-border);border-radius:8px;background:rgba(255,255,255,.06);color:var(--text);cursor:pointer;font-size:var(--fs-5);line-height:1;transition:background-color .2s ease,border-color .2s ease,color .2s ease,transform .2s ease,box-shadow .2s ease,opacity .2s ease
}
.share-close:hover{border-color:var(--cost);color:var(--cost);background:var(--control-hover)}
.share-section{border:1px solid var(--card-border);border-radius:10px;background:var(--soft);padding:16px;display:grid;gap:14px}
.share-section h3{margin:0;color:var(--text);font-size:var(--fs-4);line-height:1.35;letter-spacing:0;font-weight:700}
.share-file-mask{display:inline-flex;align-items:center;gap:9px;color:var(--text-soft);font-size:var(--fs-3);cursor:pointer;user-select:none}
.share-file-mask input{width:16px;height:16px;accent-color:var(--cost)}
.share-action{
  display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:38px;border:1px solid var(--card-border);border-radius:8px;background:rgba(255,255,255,.06);color:var(--text);cursor:pointer;font-size:var(--fs-2);line-height:1.2;white-space:nowrap;transition:background-color .2s ease,border-color .2s ease,color .2s ease,transform .2s ease,box-shadow .2s ease,opacity .2s ease
}
.share-action:hover{border-color:var(--cost);color:var(--cost);background:var(--control-hover);transform:translateY(-1px)}
.share-trigger:active,.share-close:active,.share-action:active{transform:translateY(0);background:var(--control-hover);box-shadow:inset 0 1px 3px var(--card-shadow)}
.share-trigger:disabled,.share-close:disabled,.share-action:disabled{opacity:.55;cursor:not-allowed;transform:none;background:var(--disabled-bg);border-style:dashed;box-shadow:none;color:var(--muted)}
.share-trigger:disabled:hover,.share-close:disabled:hover,.share-action:disabled:hover{border-color:var(--card-border);background:var(--disabled-bg);color:var(--muted);transform:none;box-shadow:none}
.share-icon{color:var(--cost);display:inline-flex}
.share-icon svg{width:18px;height:18px;display:block;stroke-width:1.8}
.share-file-actions{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.share-file-hint{margin:0;color:var(--muted);font-size:var(--fs-2);line-height:1.5}
.share-toast{min-height:20px;color:var(--cost);font-size:var(--fs-2);opacity:0;transition:opacity .2s ease}
.share-toast.show{opacity:1}
.sponsor{display:flex;justify-content:center;align-items:center;gap:18px;flex-wrap:wrap;padding:32px 16px 24px;color:var(--muted);font-size:var(--fs-3)}
.sponsor a{opacity:.8;transition:opacity .2s ease,transform .2s ease;display:inline-flex;align-items:center;min-height:24px;text-decoration:none}
.sponsor a:hover{opacity:1;transform:scale(1.08)}
.sponsor img{vertical-align:middle;display:block}
.tagline{font-size:var(--fs-4);color:var(--text-soft);letter-spacing:.01em;animation:sponsorWobble 2.6s ease-in-out infinite;display:inline-block;transform-origin:center center}
.sponsor-link{text-align:center;padding:0 16px 32px;font-size:var(--fs-2)}
.sponsor-link a{display:inline-flex;align-items:center;min-height:24px;color:var(--muted);text-decoration:none;opacity:.7;transition:color .2s ease,opacity .2s ease}
.sponsor-link a:hover{opacity:1;color:var(--cost)}
.sponsor a:focus-visible,.sponsor-link a:focus-visible{outline:2px solid var(--cost);outline-offset:4px;border-radius:4px}
.tools{display:grid;gap:4px;border:none;box-shadow:none;background:transparent}
.project-section .rank-head,.project-section .rank-line{grid-template-columns:20px minmax(0,1fr) 72px 100px 100px}
.project-section .project-model-detail .model-name{grid-column:2/4}
.tools-head,.tool-row{display:grid;grid-template-columns:20px minmax(0,1fr) 72px 100px 100px;gap:16px;align-items:center}
.tools-head{padding:0 16px;color:var(--muted);font-size:var(--fs-1);text-transform:uppercase;letter-spacing:.05em;margin-bottom:-2px}
.tools-head>span:nth-child(n+2),.rank-head>span:nth-child(n+3){text-align:right}
.tool-row{position:relative;overflow:hidden;padding:12px;border:none;border-radius:6px;margin-bottom:4px;background:rgba(255,255,255,.015);box-shadow:none;transition:background-color .15s ease}
.tool-row:hover{background:rgba(255,255,255,.04)}
.tool-row:last-child{border-bottom:none}
.tool-head{position:static;display:flex;align-items:center;gap:14px;flex-wrap:wrap;min-width:0;color:var(--text-soft);font-size:.9em;font-weight:normal}
.sub-agent{font-weight:700;color:var(--text)}
.sub-plan{color:var(--text-soft);background:transparent;padding:3px 11px;border-radius:999px;font-size:var(--fs-2);font-weight:600;border:1px solid var(--card-border)}
"""
    + _light_rules("""
  .sub-plan{background:rgba(255,255,255,.28);border-color:rgba(0,0,0,.12)}
  .tool-row,.rank-line,.trend-row{background:rgba(0,0,0,.02)}
  .tool-row:hover,.rank-line:hover,.trend-row:hover,.tool-row.model-group:hover,.rank-line[data-project-index]:hover{background:rgba(0,0,0,.05)}
""")
    + """
.sub-since{color:var(--muted);font-size:var(--fs-2)}
.tool-row .pct,.tool-row .tokens,.tool-row .cost{white-space:nowrap;text-align:right}
.tool-row .pct{color:var(--muted);font-weight:600}
.tool-row .tokens{color:var(--token)}
.tool-row .cost{color:var(--text-soft);font-weight:600}
.ai-updates-grid{display:grid;gap:16px}
.ai-update-card{padding:18px;border:1px solid var(--card-border);border-radius:12px;background:var(--soft)}
.ai-update-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
.ai-update-head h3{margin:0;color:var(--text);font-size:var(--fs-4);line-height:1.35;font-weight:700}
.ai-update-version{color:var(--text-soft);font-size:var(--fs-2);font-weight:600;white-space:nowrap}
.ai-update-period{margin:8px 0 0;color:var(--muted);font-size:var(--fs-2)}
.ai-update-items{list-style:none;display:grid;gap:14px;margin:16px 0 0;padding:0;counter-reset:ai-updates}
.ai-update-item{position:relative;counter-increment:ai-updates;padding:16px 16px 14px 48px;border:1px solid var(--card-border);border-radius:10px;background:rgba(0,0,0,.2);box-shadow:inset 0 1px 0 rgba(255,255,255,.03)}
"""
    + _light_rules("""
  .ai-update-item{background:rgba(255,255,255,.4);box-shadow:inset 0 1px 0 rgba(255,255,255,.5)}
""")
    + """
.ai-update-item:nth-child(even){background:rgba(0,0,0,.1)}
"""
    + _light_rules("""
  .ai-update-item:nth-child(even){background:rgba(255,255,255,.2)}
""")
    + """
.ai-update-item::before{content:counter(ai-updates,decimal-leading-zero);position:absolute;top:16px;left:16px;color:var(--muted);font-size:var(--fs-1);font-weight:700;letter-spacing:.08em;line-height:1}
.ai-update-item-title{margin:0;color:var(--text);font-size:var(--fs-3);font-weight:700;line-height:1.5}
.ai-update-item-body{margin:6px 0 0;color:var(--text-soft);font-size:var(--fs-3);line-height:1.65}
.ai-update-original,.ai-update-history{margin-top:10px;border:1px solid var(--card-border);border-radius:8px;background:rgba(0,0,0,.15)}
"""
    + _light_rules("""
  .ai-update-original,.ai-update-history{background:rgba(255,255,255,.35)}
""")
    + """
.ai-update-original summary,.ai-update-history summary{cursor:pointer;list-style:none;padding:8px 12px;color:var(--text-soft);font-size:var(--fs-2);font-weight:600;user-select:none;display:flex;align-items:center;gap:6px}
.ai-update-original summary::before,.ai-update-history summary::before{content:"▶";font-size:var(--fs-0);transition:transform .25s ease;display:inline-block}
.ai-update-original[open] summary::before,.ai-update-history[open] summary::before{transform:rotate(90deg)}
.ai-update-original summary::-webkit-details-marker,.ai-update-history summary::-webkit-details-marker{display:none}
.ai-update-original[open] summary,.ai-update-history[open] summary{border-bottom:1px solid var(--card-border)}
.ai-update-original div{padding:12px;color:var(--muted);font-size:var(--fs-2);line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere}
.ai-update-history>div{padding:12px;display:grid;gap:12px}
.ai-update-history-period{padding-left:12px;border-left:2px solid var(--card-border)}
.ai-update-history-period .ai-update-period{margin:0;color:var(--muted);font-size:var(--fs-2)}
.ai-update-history-items{list-style:none;display:grid;gap:10px;margin:8px 0 0;padding:0}
.ai-update-history-item{padding:0}
.ai-update-history-item .ai-update-item-title{font-size:var(--fs-3)}
.ai-update-history-item .ai-update-item-body{font-size:var(--fs-2);color:var(--text-soft)}
.wrapped-section{margin-top:16px;background:var(--card-bg);border:1px solid var(--card-border);border-radius:16px;padding:24px 28px 28px}
.wrapped-card{display:grid;grid-template-columns:minmax(0,1fr) 188px;gap:32px;align-items:center}
.wrapped-copy,.wrapped-metrics{min-width:0}
.wrapped-kicker{color:var(--muted);font-size:var(--fs-2);letter-spacing:.06em;text-transform:uppercase}
.wrapped-copy h3{margin:12px 0 8px;font-size:clamp(1.6rem,3vw,2.4rem);line-height:1.15;letter-spacing:-.03em;font-weight:700;color:var(--number-1);overflow-wrap:anywhere}
.wrapped-beast-line{margin:0;color:var(--warn);font-size:var(--fs-3);line-height:1.5}
.wrapped-total{margin-top:20px;font-size:clamp(1.6rem,3vw,2.4rem);line-height:1.2;font-weight:700;letter-spacing:-.04em;color:var(--token);overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.wrapped-total-label{margin:8px 0 0;color:var(--muted);font-size:var(--fs-2);text-transform:uppercase;letter-spacing:.06em}
.wrapped-analogy{display:none;margin:10px 0 0;color:var(--text-soft);font-size:var(--fs-3);line-height:1.55}
.wrapped-art{display:grid;place-items:center;min-width:0}
.wrapped-art img{display:block;width:188px;max-width:100%;height:auto}
"""
    + _light_rules("""
  .wrapped-art img{filter:invert(1) opacity(.8)}
""")
    + """
.wrapped-metrics{grid-column:1/-1;display:grid;grid-template-columns:minmax(0,1fr) repeat(2,minmax(0,1.3fr));gap:16px;border-top:1px solid var(--card-border);padding-top:20px}
.wrapped-metric{min-width:0}
.wrapped-metric span{display:block;color:var(--muted);font-size:var(--fs-1);text-transform:uppercase;letter-spacing:.06em;margin-bottom:8px}
.wrapped-metric b{display:block;color:var(--text);font-size:var(--fs-4);line-height:1.35;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.wrapped-metric:first-child b{color:var(--text-soft)}
.contribution-wrap{display:grid;gap:16px;align-items:start}
.contribution-heatmap{min-width:0}
.contribution-months{display:grid;grid-template-columns:repeat(var(--weeks),minmax(0,18px));justify-content:start;gap:3px;padding-left:30px;margin-bottom:8px;color:var(--muted);font-size:var(--fs-1);letter-spacing:.01em}
.contribution-months span{min-height:1em;white-space:nowrap;overflow:visible}
.contribution-board{display:grid;grid-template-columns:24px minmax(0,1fr);gap:6px;align-items:stretch}
.contribution-days{display:grid;grid-template-rows:repeat(7,1fr);gap:3px;color:var(--muted);font-size:var(--fs-1);line-height:1;padding-top:0}
.contribution-grid{display:grid;grid-template-columns:repeat(var(--weeks),minmax(0,18px));grid-template-rows:repeat(7,auto);grid-auto-flow:column;gap:3px;justify-content:start}
.contribution-cell{display:block;width:100%;aspect-ratio:1;border-radius:2px;background:var(--contrib-0);border:1px solid transparent}
.contribution-cell.level-1{background:var(--contrib-1)}
.contribution-cell.level-2{background:var(--contrib-2)}
.contribution-cell.level-3{background:var(--contrib-3)}
.contribution-cell.level-4{background:var(--contrib-4)}
.contribution-cell.snake-body{background:var(--cost);border-color:var(--cost)}
.contribution-cell.snake-head{background:#fff;border-color:#fff;box-shadow:0 0 14px 4px var(--cost);transform:scale(1.35);position:relative;z-index:1}
.contribution-section .prompt{cursor:pointer;user-select:none;transition:color .2s}
.contribution-section .prompt,.contribution-section .prompt-title{color:var(--text)}
.contribution-section .prompt:hover{color:var(--cost)}
.contribution-legend{display:flex;justify-content:flex-end;align-items:center;gap:6px;margin-top:12px;color:var(--muted);font-size:var(--fs-1)}
.contribution-legend .contribution-cell{width:12px;min-width:12px;height:12px;aspect-ratio:auto}
.contribution-stats{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:12px}
.contribution-stat{padding:16px 0;border-top:1px solid var(--faint)}
.contribution-stat span{display:block;color:var(--muted);font-size:var(--fs-1);text-transform:uppercase;letter-spacing:.06em;margin-bottom:8px}
.contribution-stat b{display:block;color:var(--text);font-size:var(--fs-4);line-height:1.35;overflow-wrap:anywhere}
@keyframes blink{0%,45%{opacity:1}46%,100%{opacity:0}}
@keyframes sponsorWobble{0%,100%{transform:translate(0,0) rotate(0)}25%{transform:translate(-1px,-2px) rotate(-.8deg)}50%{transform:translate(0,-2.5px) rotate(0)}75%{transform:translate(1px,-2px) rotate(.8deg)}}
@media (prefers-reduced-motion:reduce){
  .cursor,.tagline{animation:none}
  .share-trigger,.share-close,.share-action,.card,.tool-row,.daily-bar{transition:none}
}
@media (min-width:781px){
  .rank-head,.rank-line{display:grid;grid-template-columns:20px minmax(0,1fr) 110px 110px;gap:16px;align-items:center}
  .project-section .rank-head,.project-section .rank-line{grid-template-columns:20px minmax(0,1fr) 72px 100px 100px}
  .tools-head,.tool-row{display:grid;grid-template-columns:20px minmax(0,1fr) 72px 100px 100px;gap:16px;align-items:center}
  .tools-head>:nth-child(1),.tool-row>:nth-child(1){grid-column:2}
  /* 箭頭佔第一欄，工具名才會跟下面專案熱區的名字對齊。 */
  .tool-row>.tool-head{grid-column:1/3}
  .tool-head>.arrow{flex:0 0 20px;margin-right:2px}
  :not(.rank-head)+.rank-list>.rank-line:first-child{margin-top:28px}
  :not(.rank-head)+.rank-list>.rank-line:first-child>.pct::before,:not(.rank-head)+.rank-list>.rank-line:first-child>.tokens::before,:not(.rank-head)+.rank-list>.rank-line:first-child>.cost::before{content:attr(data-label);position:absolute;bottom:100%;right:0;margin-bottom:12px;font-size:var(--fs-1);color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.08em;pointer-events:none;white-space:nowrap}
}
.ledger-quota{margin:20px 0 8px;color:var(--text);font-size:var(--fs-4);font-weight:700}
.rank-list.ledger-list>.rank-line{grid-template-columns:minmax(0,1fr) auto}
.rank-list.ledger-list>.rank-line:first-child{margin-top:0}
.rank-list.ledger-list>.rank-line{padding:8px 0 16px;border-radius:0;background:transparent}
.rank-list.ledger-list>.rank-line>.trend-bar{top:auto;bottom:4px;height:6px;border-radius:3px;background:var(--faint)}
.rank-list.ledger-list .trend-bar div{opacity:1;border-radius:3px}
.ledger-rest>summary{display:flex;font-size:var(--fs-3);justify-content:space-between;gap:16px;padding:8px 0;cursor:pointer;list-style:none;color:var(--text-soft)}
.ledger-rest>summary::-webkit-details-marker{display:none}
.ledger-rest>summary>span:first-child::before{content:"▸";display:inline-block;margin-right:8px;color:var(--muted)}
.ledger-rest[open]>summary>span:first-child::before{transform:rotate(90deg)}
.ledger-rest>summary:hover{color:var(--text)}
.ledger-rest>summary:focus-visible{outline:2px solid var(--cost);outline-offset:2px}
.ledger-rest .pct{white-space:nowrap;color:var(--text)}
.ledger-list .rank-line>.name{position:relative;min-width:0;overflow-wrap:anywhere;color:var(--text)}
.ledger-list .rank-line>.pct{white-space:nowrap;color:var(--text)}
.ledger-meta{color:var(--muted)}
.quota-split{margin-top:18px}
.quota-split-head{display:flex;justify-content:space-between;gap:12px;font-size:var(--fs-3)}
.quota-split-head>span{color:var(--text-soft);white-space:nowrap}
.quota-split-bar{display:flex;gap:2px;height:14px;margin:8px 0;overflow:hidden;border-radius:3px;background:var(--faint);print-color-adjust:exact}
.quota-split-bar i{display:block;flex:none}
.quota-split-legend{display:flex;flex-wrap:wrap;gap:4px 18px;color:var(--text-soft);font-size:var(--fs-2)}
.quota-split-legend>span{overflow-wrap:anywhere}
.quota-split-legend i{display:inline-block;width:8px;height:8px;margin-right:6px;border-radius:2px;print-color-adjust:exact}
.quota-split-legend b{color:var(--text);font-weight:600}
@media (min-width:641px){
  header>div:first-child{grid-column:1/-1;grid-row:1}
  header>.header-actions{grid-column:2;grid-row:1;align-self:start}
}
@media (max-width:780px){
  .wrap{padding:32px 16px}
  header{display:block}
  .meta{text-align:left;margin-top:16px}
  .header-actions{align-items:flex-start;justify-self:start;min-width:0;margin-top:16px}
  .date-filter{align-items:flex-start}
  .date-inputs{width:100%}
  .rank-head,.tools-head{display:none}
  .rank-list{display:grid;gap:4px}
  .rank-line{display:grid;grid-template-columns:1fr;gap:8px;padding:12px}
  .rank-line .arrow{display:none}
  .tool-row.model-group .arrow,.rank-line[data-project-index] .arrow{display:inline}
  .rank-line .name,.rank-line .model-name{white-space:normal;font-weight:700;color:var(--text)}
  .rank-line.model-child .name,.rank-line.model-child .model-name{flex-wrap:wrap}
  .rank-line .pct,.rank-line .tokens,.rank-line .cost,.tool-row .pct,.tool-row .tokens,.tool-row .cost{display:flex;justify-content:space-between;gap:14px;text-align:left}
  .rank-line .pct::before,.rank-line .tokens::before,.rank-line .cost::before,.tool-row .pct::before,.tool-row .tokens::before,.tool-row .cost::before{content:attr(data-label);color:var(--muted);font-weight:500}
  .child-gauge{margin-left:0;margin-top:4px;padding-right:0;flex-wrap:wrap}
  .cards,.cards:not(:has(.card:nth-child(4))){grid-template-columns:repeat(2,minmax(0,1fr))}
  .cards:not(:has(.card:nth-child(4))) .card:nth-child(3){grid-column:1/-1}
  .card:nth-child(3){border-left:0}
  .card:nth-child(n+3){border-top:1px solid var(--card-border)}
  .trend-row{grid-template-columns:minmax(0,1fr) 72px 80px;gap:12px;padding:12px}
  .one-pass-row{grid-template-columns:minmax(0,1fr) 104px 56px;gap:10px}
  .tool-row{grid-template-columns:1fr;gap:8px}
  .tool-row .pct:empty,.tool-row .tokens:empty,.tool-row .cost:empty{display:none}
  .wrapped-card{grid-template-columns:minmax(0,1fr) 140px;gap:20px}
  .wrapped-art img{width:140px}
  .wrapped-metrics{grid-template-columns:minmax(0,1fr);gap:0;padding-top:8px}
  .wrapped-metric{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;padding:12px 0;border-bottom:1px solid var(--faint)}
  .wrapped-metric:last-child{border-bottom:0}
  .wrapped-metric span{margin:0}
  .wrapped-metric b{text-align:right}
  .contribution-months{padding-left:30px}
  /* 手指點的按鈕至少 44px 高（蘋果建議值）；桌面維持原本尺寸。 */
  .date-filter button,.date-filter input,.share-trigger,.daily-chart-toggle button,.sponsor a,.sponsor-link a{min-height:44px}
  .sponsor a,.sponsor-link a{display:inline-flex;align-items:center}
}
@media (max-width:480px){
  .wrap{padding:24px 16px 32px}
  h1{white-space:normal}
  .cards{grid-template-columns:minmax(0,1fr);gap:0}
  .cards:not(:has(.card:nth-child(4))){grid-template-columns:minmax(0,1fr)}
  .cards:not(:has(.card:nth-child(4))) .card:nth-child(3){grid-column:auto}
  .card{padding:16px;grid-template-columns:minmax(0,1fr) auto;grid-template-rows:auto auto;gap:4px 12px;align-items:baseline}
  .card+.card{border-left:0;border-top:1px solid var(--card-border)}
  .card span{padding:0;letter-spacing:0}
  .card b{text-align:right;font-size:var(--fs-5)}
  .card i{grid-column:1/-1;padding-top:4px}
  .wrapped-card{grid-template-columns:minmax(0,1fr)}
  .wrapped-art{justify-items:start}
  .persona-hours{gap:2px;grid-template-columns:repeat(24,minmax(0,1fr))}
  /* 24 個標籤擠在手機寬會疊成一串，只留 00、03、06…。 */
  .persona-hour:not(:nth-child(3n+1)) em{visibility:hidden}
  .persona-hour em{overflow:visible}
  .share-dialog{width:100%;max-width:none;height:100dvh;max-height:none;margin:0;border:0;border-radius:0}
  .share-modal{min-height:100dvh;padding:20px 16px}
  .share-section{padding:14px}
  .share-action{min-height:42px;font-size:var(--fs-1);gap:6px;white-space:normal}
  .share-file-actions{grid-template-columns:1fr}
  .section{padding:20px 16px}
  .persona-section{padding:20px 16px}
  .trend-row{grid-template-columns:minmax(0,1fr) 64px 72px;gap:8px;padding:12px 8px}
  .trend-row .week,.trend-row em,.delta{font-size:var(--fs-1)}
  .trend-summary{font-size:var(--fs-2)}
  .daily-chart-wrap{margin-bottom:18px}.daily-chart-canvas,.daily-chart-svg{height:200px}.daily-chart-canvas{margin-left:40px}.daily-tooltip{font-size:var(--fs-1)}
  .wrapped-metrics,.contribution-stats{grid-template-columns:1fr;grid-auto-flow:row}
  /* 52 欄塞進手機寬會縮成點、月份疊字：改固定格寬、框內橫捲。
     rtl 讓捲動起點落在最右邊（最近幾週），內層再轉回 ltr。 */
  .contribution-heatmap{overflow-x:auto;direction:rtl;padding-bottom:6px}
  .contribution-heatmap>*{direction:ltr;width:max-content}
  .contribution-months,.contribution-grid{grid-template-columns:repeat(var(--weeks),11px);gap:2px}
  .contribution-months{font-size:var(--fs-0);padding-left:26px}
  .contribution-board{grid-template-columns:22px max-content}
  .contribution-days{position:sticky;left:0;z-index:2;gap:2px;font-size:var(--fs-0);background:var(--bg)}
}
@media (max-width:640px){
  .wrap>.section,.filter-scope>.section{margin-top:48px}
  .wrap>.contribution-section,.report-appendix{margin-top:64px}
  .report-appendix>summary{flex-wrap:wrap}
  .appendix-desc{order:4;flex-basis:100%;margin:6px 0 0}
  .appendix-caret{margin-left:auto}
  .report-appendix>.section{padding:20px 16px}
  .cards,.cards:not(:has(.card:nth-child(4))){grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
  .cards:not(:has(.card:nth-child(4))) .card:nth-child(3){grid-column:1/-1}
  .card{min-height:124px;padding:15px;display:block;align-items:start}
  .card+.card{border-left:1px solid var(--card-border)}
  .card span{padding:0 0 8px;letter-spacing:.04em}
  .card b{text-align:left;font-size:var(--fs-5)}
  .card i{padding-top:6px}
  .project-section .rank-line{grid-template-columns:14px minmax(0,1fr) auto auto auto;gap:4px 12px;align-items:baseline;padding:12px 4px}
  .project-section .rank-line .arrow{display:inline}
  .project-section .rank-line .name{font-weight:600}
  .project-section .rank-line .tokens,.project-section .rank-line .cost{display:block;text-align:right;font-size:var(--fs-3)}
  .project-section .rank-line .pct::before,.project-section .rank-line .tokens::before,.project-section .rank-line .cost::before{content:none}
  .session-section table,.session-section tbody{display:block;min-width:0}
  .session-section thead{display:none}
  .session-section tr{display:grid;grid-template-columns:32px minmax(0,1fr) auto;gap:4px 10px;align-items:baseline;padding:12px 4px;border-bottom:1px solid var(--faint)}
  .session-section tbody tr td{padding:0;border:0;background:transparent;font-size:var(--fs-2);white-space:nowrap;min-width:0}
  .session-section td:nth-child(1){grid-column:1;grid-row:1}
  .session-section td:nth-child(2){grid-column:2;grid-row:1/3;width:auto;max-width:none;white-space:normal}
  .session-section td:nth-child(3){grid-column:3;grid-row:1;text-align:right;padding:2px 8px}
  .session-section td:nth-child(4):not(:last-child){grid-column:2;grid-row:3;color:var(--muted);font-size:var(--fs-2);white-space:normal;overflow-wrap:anywhere}
  .session-section td:last-child{grid-column:3;grid-row:3;text-align:right}
  .session-section .session-meta{white-space:normal;overflow-wrap:anywhere}
  .tools-section .tool-row{grid-template-columns:minmax(0,1fr) auto auto auto;gap:6px 14px;align-items:baseline;padding:12px 4px}
  .tools-section .tool-row>.tool-head{grid-column:1/-1}
  .tools-section .tool-row>.pct{grid-column:2}
  .tools-section .tool-row>.pct,.tools-section .tool-row>.tokens,.tools-section .tool-row>.cost{display:block;text-align:right;font-size:var(--fs-3)}
  .tools-section .tool-row>.pct::before,.tools-section .tool-row>.tokens::before,.tools-section .tool-row>.cost::before{content:none}
}
@media print{
  :root{--bg:#fff;--panel:#fff;--card-bg:#fff;--soft:#fff;--text:#1f2318;--text-soft:#34382b;--muted:#555b49;--token:#6b5318;--cost:#256b59;--warn:#8c4624;--accent-purple:#514a7a}
  body{background:#fff!important;color:#1f2318!important}
  .section,.card,.wrapped,.wrapped-section,.wrapped-card,.trend-row,.rank-line{break-inside:avoid}
  .share-trigger,.share-dialog,.date-filter{display:none!important}
  .card,.rank-line,.trend-row,.tool-row,.share-trigger,.share-close,.share-action,.sponsor a{box-shadow:none!important;transform:none!important}
}"""
)

REPORT_CSS += """
/* Shared axes and lanes for tools, projects and cache hit rates. */
:root{--chart-main:color-mix(in srgb,var(--project-1) 50%,var(--card-bg));--chart-accent:var(--project-1);--chart-neutral:rgba(255,255,255,.18);--chart-grid:rgba(255,255,255,.08);--chart-zero:rgba(255,255,255,.28)}
.hchart,.haxis{--label:200px;--reserve:230px;--hgap:14px}
.hchart{position:relative;display:grid;gap:0;padding-right:var(--reserve);min-width:0}
.hchart .rank-line,.hchart .tool-row,.project-section .hchart .rank-line,.tools-section .hchart .tool-row{display:grid;grid-template-columns:var(--label) minmax(0,1fr);gap:var(--hgap);align-items:center;position:relative;overflow:visible;min-height:36px;padding:9px 0;margin:0;border:0;background:transparent;box-shadow:none;border-radius:0}
.hchart .rank-line:hover,.hchart .tool-row:hover{background:transparent}
.hchart .rank-line[hidden]{display:none}
.hchart .hlabel,.tools-section .hchart .tool-head{grid-column:1;display:block;min-width:0;text-align:right;line-height:1.4;position:relative;font-size:var(--fs-2);white-space:normal}
.hchart .name,.hchart .model-name,.hchart .sub-agent{white-space:normal;overflow-wrap:normal;word-break:normal;font-weight:500;font-size:inherit;color:var(--text-soft)}
.hchart .arrow{margin-right:5px}
.hchart .tool-plan{display:block;color:var(--muted);font-size:var(--fs-0);line-height:1.6}
.hchart .sub-plan,.hchart .sub-since{font:inherit;color:inherit;border:0;border-radius:0;padding:0;background:none}
.hchart .sub-since{display:inline-block;white-space:nowrap}
.hchart .sub-since:not(:first-child){margin-left:5px}
.hchart .hlane{position:relative;min-width:0;height:18px}
.hchart::before{content:"";position:absolute;top:0;bottom:0;left:calc(var(--label) + var(--hgap));right:var(--reserve);border-left:1px solid var(--chart-zero);background:linear-gradient(to right,transparent calc(100% - 1px),var(--chart-grid) 0);background-size:25% 100%;pointer-events:none}
.hchart .hbar{position:relative;height:18px;border-radius:3px;background:var(--chart-main)}
.hchart .htail{position:absolute;left:var(--value);top:0;margin-left:8px;line-height:18px;white-space:nowrap;font-size:var(--fs-2);color:var(--text);font-weight:700}
.hchart .htail .pct{display:inline;color:var(--text);font:inherit;white-space:nowrap}
.hchart .htail small{margin-left:7px;font-size:var(--fs-1);color:var(--muted);font-weight:400}
.hchart .htail .tokens,.hchart .htail .cost{display:inline;color:inherit;font:inherit;white-space:nowrap}
.hchart .htail .pct::before,.hchart .htail .tokens::before,.hchart .htail .cost::before{content:none}
.hchart .rank-line.model-child{box-shadow:none;background:transparent;min-height:44px}
.hchart .model-child .hlabel{padding-left:20px}
.hchart .model-child .name,.hchart .model-child .model-name{display:inline;padding:0;font-weight:400}
.hchart .model-child .hlane,.hchart .model-child .hbar{height:10px}
.hchart .model-child .hbar{opacity:.45}
.hchart .model-child .htail{top:-4px;font-size:var(--fs-1)}
.haxis{height:26px;position:relative;margin-left:calc(var(--label) + var(--hgap));margin-right:var(--reserve);color:var(--muted);font-size:var(--fs-0)}
.haxis span{position:absolute;bottom:0;transform:translateX(-50%)}
.haxis span:first-child{transform:none}.haxis span:last-child{transform:translateX(-100%)}
.composition-section{--stack-dark:color-mix(in srgb,var(--text) 12%,#606060);--stack-light:color-mix(in srgb,var(--text) 8%,#ededed)}
.composition-stack{display:flex;width:100%;height:36px;border-radius:6px;overflow:hidden;margin:24px 0 16px;print-color-adjust:exact}
.stack-segment{min-width:0;display:flex;align-items:center;justify-content:center;white-space:nowrap;font-size:var(--fs-2);font-weight:700}
.stack-0{background:var(--stack-dark);color:#fff}
.stack-1{background:color-mix(in srgb,var(--stack-dark) 78%,var(--stack-light));color:#fff}
.stack-2{background:color-mix(in srgb,var(--stack-dark) 35%,var(--stack-light));color:#161616}
.stack-3{background:var(--stack-light);color:#161616}
.rank-list.composition-legend{display:flex;flex-wrap:wrap;gap:10px 20px;margin-bottom:16px}
.composition-item{display:inline-flex;align-items:center;gap:6px;color:var(--text-soft);font-size:var(--fs-1);white-space:nowrap}
.composition-item i{width:8px;height:8px;border-radius:50%;flex-shrink:0;print-color-adjust:exact}
.composition-item .name,.composition-item .tokens,.composition-item .pct{font:inherit;color:inherit;white-space:normal}
.cache-heading{margin:32px 0 6px;font-weight:600;font-size:var(--fs-2)}
.cache-chart{margin-top:14px}
.ledger-list .trend-bar{print-color-adjust:exact}
.report-subtitle{font-size:var(--fs-2);color:var(--text-soft);margin:8px 0 20px}
.report-source,.report-pricing{font-size:var(--fs-1);color:var(--muted);margin:20px 0 0}
.report-pricing{margin-top:4px}
.weekly-chart{position:relative;height:280px;margin:38px 0 0;padding:0 1.05% 30px 6.32%;min-width:0}
.weekly-ygrid{position:absolute;left:6.32%;right:1.05%;top:0;bottom:30px;pointer-events:none}
.weekly-grid{position:absolute;left:0;right:0;border-top:1px solid var(--chart-grid)}
.weekly-grid.zero{border-color:var(--chart-zero)}
.weekly-grid span{position:absolute;right:calc(100% + 8px);top:-6px;color:var(--muted);font:var(--fs-1)/1 var(--font-mono);white-space:nowrap}
.weekly-columns,.weekly-xlabels{display:grid;grid-template-columns:repeat(var(--weeks),minmax(0,1fr));gap:12px}
.weekly-columns{position:relative;height:100%;align-items:end}
.weekly-columns .weekly-column{position:relative;display:block;padding:0;margin:0;min-width:0;border:0;border-radius:3px 3px 0 0;background:var(--chart-main)}
.weekly-columns .weekly-column.peak{background:var(--chart-accent)}
.weekly-columns .weekly-column.partial{background:var(--chart-neutral)}
.weekly-column .week,.weekly-column em,.weekly-column .delta{display:none}
.weekly-column strong{position:absolute;bottom:calc(100% + 7px);left:50%;transform:translateX(-50%);font-size:var(--fs-1);color:var(--text);white-space:nowrap}
.weekly-column:focus-visible{outline:2px solid var(--chart-accent);outline-offset:3px}
.weekly-xlabels{position:absolute;bottom:0;left:6.32%;right:1.05%;color:var(--muted);font:var(--fs-1)/1 var(--font-mono)}
.weekly-xlabels span{display:flex;justify-content:center;min-width:0;white-space:nowrap}
.weekly-note::first-letter{color:var(--chart-neutral)}
.weekly-note{color:var(--muted);font-size:var(--fs-0);text-align:right;margin-top:10px}
@media(max-width:700px){
  .hchart,.haxis{--label:88px;--reserve:64px;--hgap:10px}
  .hchart .rank-line,.hchart .tool-row,.project-section .hchart .rank-line,.tools-section .hchart .tool-row{min-height:36px;align-items:center;padding:9px 0}
  .hchart .rank-line:has(.htail small),.hchart .tool-row:has(.htail small){padding-bottom:36px}
  .hchart .htail small{position:absolute;top:24px;left:0;margin:0;white-space:normal;width:130px;max-width:calc(100% + 130px)}
  .hchart .hlane{align-self:start;margin-top:3px}
  .hchart .htail{font-size:var(--fs-1);margin-left:5px}
  .hchart .htail:has(small){position:static}
  .hchart .htail:has(small)>.pct{position:absolute;left:var(--value);top:0;margin-left:5px}
  .hchart .htail:has(small)>small{left:0;width:calc(100% + var(--reserve));max-width:none;overflow-wrap:anywhere}
  .hchart .htail small .tokens,.hchart .htail small .cost{white-space:normal}
  .hchart .model-child .hlabel{padding-left:12px}
  .hchart .model-child .htail:has(small)>.pct{top:-4px}
  .weekly-columns,.weekly-xlabels{gap:5px}
  .weekly-chart{height:240px;padding-left:38px;padding-right:0}
  .weekly-ygrid,.weekly-xlabels{left:38px;right:0}
  .weekly-grid span{font-size:var(--fs-0)}
  .weekly-column strong{font-size:var(--fs-0);writing-mode:vertical-rl;bottom:calc(100% + 5px)}
  .weekly-xlabels{font-size:var(--fs-0)}
}
@media(max-width:560px){
  .hchart,.haxis{--label:0px;--hgap:0px;--reserve:64px}
  .hchart .rank-line,.hchart .tool-row,.project-section .hchart .rank-line,.tools-section .hchart .tool-row{grid-template-columns:minmax(0,1fr);gap:6px;min-height:0;padding:9px 0}
  .hchart .hlabel,.tools-section .hchart .tool-head{grid-column:1;width:calc(100% + var(--reserve));text-align:left}
  .hchart .name,.hchart .model-name,.hchart .sub-agent{overflow-wrap:normal;word-break:normal;white-space:normal}
  .hchart .hlane{grid-column:1;margin-top:0;width:100%}
  .hchart::before{left:0;background-size:50% 100%}
  .haxis{margin-left:0}
  .haxis span:nth-child(2),.haxis span:nth-child(4){display:none}
  .hchart .hlabel,.tools-section .hchart .tool-head{padding-left:10px}
  .hchart .htail:has(small)>small{left:10px}
  .hchart .model-child .hlabel{padding-left:22px}
}
/* Rows that open and rows that do not share one height and one label edge. */
.hchart .arrow{line-height:1}
.hchart .rank-line:not([data-project-index]) .arrow{display:none}
.hchart .hlabel,.hchart .tool-head{font-feature-settings:"halt"}
.rank-list.hchart>.rank-line:first-child{margin-top:0}
/* The share stays by its bar; amounts line up in columns outside the grid lines. */
@media(min-width:701px){
  .hchart .rank-line,.hchart .tool-row,.project-section .hchart .rank-line,.tools-section .hchart .tool-row{min-height:41px}
  .hchart .htail:has(small){position:static;margin:0}
  .hchart .htail:has(small)>.pct{position:absolute;left:var(--value);top:0;margin-left:4px;padding:0 4px;background:var(--card-bg)}
  .hchart .htail:has(small)>small{position:absolute;left:100%;top:0;width:var(--reserve);margin:0;display:grid;grid-template-columns:minmax(0,1fr) 92px;text-align:right;font-size:var(--fs-1);font-variant-numeric:tabular-nums}
  .hchart .htail small>span:not(.tokens):not(.cost){display:none}
  .hchart .htail small>.tokens,.hchart .htail small>.cost{display:block;text-align:right}
  .session-section table{min-width:0}
  .hchart .model-child .htail:has(small)>.pct,.hchart .model-child .htail:has(small)>small{top:-4px}
  .session-section th:nth-child(n+3),.session-section td:nth-child(n+3){text-align:right;font-variant-numeric:tabular-nums}
  .session-section th:nth-child(3),.session-section td:nth-child(3){min-width:130px}
}
/* A thin bar under the number, so its edge never cuts through the digits. */
.session-section td.tokens-cell .share-bar{top:auto;bottom:12px;left:16px;width:calc(100% - 32px);height:3px;border-radius:2px}
.session-section td.tokens-cell .share-bar span{opacity:.7;border-radius:2px;margin-left:auto}
@media(max-width:700px){
  .session-section tbody tr td.tokens-cell{padding-right:0}
  .session-section td.tokens-cell .share-bar{bottom:-3px;left:0;width:100%}
}

"""
REPORT_CSS += f"""
:root{{{DARK_COLORS};
--color-other:color-mix(in srgb,var(--muted) 62%,var(--card-bg));--color-rest:color-mix(in srgb,var(--muted) 45%,var(--card-bg));
--contrib-0:var(--faint);--contrib-1:color-mix(in srgb,var(--heat) 28%,var(--card-bg));--contrib-2:color-mix(in srgb,var(--heat) 52%,var(--card-bg));--contrib-3:var(--heat);--contrib-4:var(--heat-max)}}
"""
REPORT_CSS += """
.card[data-card="tokens"] b{color:var(--number-1)}
.card[data-card="cost"] b{color:var(--number-2)}
.card[data-card="active"] b{color:var(--number-3)}
.card[data-card="quota"] b{color:var(--number-4)}
.daily-segment{stroke:var(--card-bg);stroke-width:.6}
"""
REPORT_CSS += _light_rules(f":root{{{LIGHT_COLORS}}}")
REPORT_CSS += f"@media print{{:root{{{LIGHT_COLORS}}}}}\n"
REPORT_CSS += _light_rules("""
:root{--chart-main:color-mix(in srgb,var(--project-1) 50%,var(--card-bg));--chart-accent:var(--project-1);--chart-neutral:rgba(0,0,0,.15);--chart-grid:rgba(0,0,0,.08);--chart-zero:rgba(0,0,0,.3)}
""")
