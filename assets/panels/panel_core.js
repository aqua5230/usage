    // Count, then the unit in its own span so a narrow panel can shrink only the unit.
    function fillTokens(el, data, fallback) {
      if (!data.tokensCount) {
        el.textContent = data.tokensText || fallback;
        return;
      }
      const unit = document.createElement("span");
      unit.className = "proj-unit";
      unit.textContent = ` ${data.tokensUnit || ""}`;
      el.replaceChildren(data.tokensCount, unit);
    }

    const defaultPanelHooks = {
      accentFallback(cardEl, computedAccent) {
        return computedAccent;
      },
      // Color of the percent text below the danger threshold.
      percentColor(accent) {
        return accent;
      },
      applyFillVisual(fillEl, { available, percent, color }) {
        fillEl.style.width = available ? `${Math.max(0, Math.min(100, percent))}%` : "0%";
        fillEl.style.setProperty("--fill-color", color);
      },
      projectRankLabels: ["1", "2", "3"],
      renderProjectRow(p, index, ranks) {
        const row = document.createElement("div");
        row.className = "proj-row";
        const rank = document.createElement("span");
        rank.className = "proj-rank";
        rank.textContent = ranks[index];
        const name = document.createElement("span");
        name.className = "proj-name";
        name.textContent = p.name || "";
        const tok = document.createElement("span");
        tok.className = "proj-tokens";
        fillTokens(tok, p, "");
        const cost = document.createElement("span");
        cost.className = "proj-cost";
        cost.textContent = p.costText || "";
        const bar = document.createElement("div");
        bar.className = "proj-bar";
        const fill = document.createElement("div");
        fill.className = "proj-bar-fill";
        fill.style.width = `${p.sharePercent}%`;
        bar.append(fill);
        row.append(rank, name, tok, cost, bar);
        return row;
      },
      switchButtonStrategy(state) {
        // The switch button lives in the Claude card header; when that card is
        // hidden, move it to the next visible home so the menu stays reachable.
        const button = document.querySelector('[data-action="switch"]');
        if (!button) return;
        let host = document.querySelector('[data-card="claude"] .brand');
        let className = "switch";
        if (state.hideClaude && !state.hideCodex) {
          host = document.querySelector('[data-card="codex"] .brand');
        } else if (state.hideClaude && state.hideCodex && !state.hideAgy) {
          host = document.querySelector('[data-card="agy"] .brand');
        } else if (state.hideClaude && state.hideCodex && state.hideAgy && !state.hideGrok) {
          host = document.querySelector('[data-card="grok"] .brand');
        } else if (state.hideClaude && state.hideCodex && state.hideAgy && state.hideGrok && !state.hideMuse) {
          host = document.querySelector('[data-card="muse"] .brand');
        }
        if (!host || (state.hideClaude && state.hideCodex && state.hideAgy && state.hideGrok && state.hideMuse)) {
          host = document.querySelector(".footer .actions");
          className = "action";
        }
        if (!host) return;
        button.className = className;
        if (button.parentElement !== host) host.appendChild(button);
      },
      pointerdownExcludeSelector: "button, a, .codex-stale-info",
    };

    if (!window.PanelHooks || typeof window.PanelHooks !== "object") {
      window.PanelHooks = {};
    }
    Object.entries(defaultPanelHooks).forEach(([name, defaultValue]) => {
      if (window.PanelHooks[name] === undefined) {
        window.PanelHooks[name] = defaultValue;
      }
    });

    const I18N = {{I18N_BUNDLE}};
    const FALLBACK_LANGUAGE = "en";
    const root = document.documentElement;
    const timeMarkStyle = document.createElement("style");
    timeMarkStyle.textContent = `
      :where(.track) { position: relative; }
      .track > .time-mark {
        position: absolute;
        inset-block: -2px;
        left: clamp(0px, calc(var(--time-percent) - 1px), calc(100% - 2px));
        width: 2px;
        border-radius: 1px;
        background: linear-gradient(90deg, #17191c 50%, #f9fafb 50%);
        z-index: 4;
        pointer-events: none;
      }
    `;
    document.head.appendChild(timeMarkStyle);

    const activityStyle = document.createElement("style");
    activityStyle.textContent = `
      @keyframes usage-busy-breathe {
        0%, 100% { opacity: 1 }
        50% { opacity: .45 }
      }
      .card[data-activity="busy"] .fill {
        animation: usage-busy-breathe 1.1s ease-in-out infinite;
      }
      html.usage-idle .card[data-activity="busy"] .fill {
        animation-play-state: running !important;
      }
      @media (prefers-reduced-motion: reduce) {
        .card[data-activity="busy"] .fill { animation: none; }
      }
    `;
    document.head.appendChild(activityStyle);

    window.usageSetActivity = function usageSetActivity(map) {
      for (const provider of ["claude", "codex", "agy"]) {
        for (const card of document.querySelectorAll(`.card[data-card="${provider}"]`)) {
          if (map[provider]) {
            card.setAttribute("data-activity", "busy");
          } else {
            card.removeAttribute("data-activity");
          }
        }
      }
    };
    const switchHostStyle = document.createElement("style");
    switchHostStyle.textContent = `
      .usage-switch-host > h1,
      .usage-switch-host > .header-copy {
        flex: 0 0 auto !important;
        min-width: max-content !important;
        overflow: visible !important;
      }
      [data-card="codex"] .usage-switch-host > [data-codex-stale] {
        flex: 1 1 0 !important;
        min-width: 0 !important;
        overflow: hidden !important;
      }
      [data-card="codex"] .usage-switch-host [data-codex-stale-age] {
        display: block;
        min-width: 0;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      /* Next to the settings button, a warning keeps only its icons; the age moves
         into the tooltip so the button stays inside the card. */
      .usage-switch-host > :is([data-agy-stale], [data-grok-stale], [data-muse-stale]) {
        flex: none !important;
        margin-left: auto;
      }
      .usage-switch-host :is([data-agy-stale-age], [data-grok-stale-age], [data-muse-stale-age]) {
        display: none !important;
      }
      /* The host's title no longer stretches, so push the button to the right edge
         as it sits in the Claude header; a visible warning takes that role instead. */
      .usage-switch-host > [data-action="switch"] {
        margin-left: auto;
      }
      .usage-switch-host > :is([data-agy-stale], [data-grok-stale], [data-muse-stale]):not([hidden]) ~ [data-action="switch"] {
        margin-left: 0;
      }
      /* Antigravity also carries the quota-group button, so its title has to give way too. */
      [data-card="agy"] .usage-switch-host > :is(h1, .header-copy) {
        flex: 0 1 auto !important;
        min-width: 0 !important;
        overflow: hidden !important;
        text-overflow: ellipsis;
        white-space: nowrap;
      }
      [data-card="grok"], [data-card="muse"] { cursor: grab; }
      /* showNote() opens a copy of the note above the cards instead. */
      .codex-stale-info .codex-stale-tooltip,
      .stale-info .stale-tooltip {
        display: none !important;
      }
    `;
    document.head.appendChild(switchHostStyle);
    const compactCardsStyle = document.createElement("style");
    compactCardsStyle.textContent = `
      .title-note {
        margin-left: 0.4em;
      }
      .row-title[data-note-warning="true"] .title-note {
        color: var(--warning, #ff9500);
      }
      .reset-clock {
        margin-left: 0.5em;
      }
      html.compact-cards .reset-clock {
        margin-left: 0.3em;
      }
      html.compact-cards .card:is([data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]) {
        padding: 9px 13px 10px;
        min-height: 0;
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        column-gap: 12px;
      }
      html.compact-cards .card:is([data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]) > :not(.row) {
        grid-column: 1 / -1;
      }
      html.compact-cards .card:is([data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]) > :is(.brand, .header) {
        height: 26px;
        min-height: 0;
        gap: 8px;
        margin-bottom: 7px;
        padding-top: 0;
        padding-bottom: 0;
      }
      html.compact-cards .card:is([data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]) :is(.brand, .header) :is(img, .brand-icon) {
        width: 24px;
        height: 24px;
        flex-basis: 24px;
        font-size: 16px;
        border-radius: 6px;
      }
      html.compact-cards .card:is([data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]) :is(.brand, .header) h1 {
        font-size: 15px;
        line-height: 1.1;
      }
      /* The projects card keeps its layout; only its icon and title shrink to match the
         compact quota cards. Its header also holds the Today / Report tabs, so its height stays. */
      html.compact-cards .card[data-card="projects"] :is(.brand, .header) :is(img, .brand-icon) {
        width: 24px;
        height: 24px;
        flex-basis: 24px;
        font-size: 16px;
        border-radius: 6px;
      }
      html.compact-cards .card[data-card="projects"] :is(.brand, .header) h1 {
        font-size: 15px;
        line-height: 1.1;
      }
      html.compact-cards .card:is([data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]) > .row {
        min-width: 0;
        padding-top: 0;
        margin-top: 0;
        border-top: none;
      }
      html.compact-cards .card:is([data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]) .row-head {
        gap: 6px;
        margin-bottom: 4px;
      }
      html.compact-cards .card:is([data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]) :is(.row-title, .percent) {
        font-size: 12px;
        line-height: 15px;
        white-space: nowrap;
      }
      html.compact-cards .card:is([data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]) .reset {
        font-size: 11px;
        line-height: 14px;
        margin-top: 3px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      html .card .row .reset:has(.reset-note) {
        display: flex;
        flex-wrap: wrap;
        justify-content: flex-end;
        align-items: baseline;
        width: 100%;
        justify-self: stretch;
        white-space: normal;
        overflow: visible;
        text-align: right;
      }
      html .card .row .reset:has(.reset-note) .reset-note {
        margin-right: auto;
        padding-right: 0.6em;
        white-space: nowrap;
        text-align: left;
      }
      html .card .row .reset:has(.reset-note) .reset-clock {
        white-space: nowrap;
      }
      html.compact-cards .card[data-compact-single="true"]:is([data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]) > .row {
        grid-column: 1 / -1;
      }
      /* The compact "display: grid" above outranks each theme's .hide-* rule,
         so a hidden card must be hidden again here. */
      html.compact-cards.hide-claude .card[data-card="claude"],
      html.compact-cards.hide-codex .card[data-card="codex"],
      html.compact-cards.hide-agy .card[data-card="agy"],
      html.compact-cards.hide-grok .card[data-card="grok"],
      html.compact-cards.hide-muse .card[data-card="muse"] {
        display: none;
      }
    `;
    document.head.appendChild(compactCardsStyle);
    // The footer total reuses the project rows' number styles; drop their column sizing.
    const periodTotalStyle = document.createElement("style");
    periodTotalStyle.textContent = `
      [data-footer="today"] :is(.proj-tokens, .proj-cost) {
        min-width: 0;
        margin-left: 6px;
        text-align: left;
      }
      /* A small, quiet unit keeps the full count readable and leaves room for the project name. */
      .proj-unit {
        font-size: 0.72em;
        font-weight: 400;
        opacity: 0.7;
      }
    `;
    document.head.appendChild(periodTotalStyle);
    let currentLanguage = "en";
    let projectRange = "1d";
    let latestState = null;

    function languageTable(language) {
      return I18N[language] || I18N[FALLBACK_LANGUAGE] || {};
    }

    function t(key, params = {}) {
      const template = languageTable(currentLanguage)[key] || languageTable(FALLBACK_LANGUAGE)[key] || key;
      return template.replace(/\{(\w+)\}/g, (_, name) => `${params[name] ?? ""}`);
    }

    const cardSharing = (() => {
      const targets = [["threads", "#111", "@"], ["x", "#111", "X"], null,
        ["copy", "#8e8e93", "⧉"], ["save", "#3a8ef0", "↓"], null, ["more", "#c7c3be", "⋯"]];
      const bridge = () => window.webkit?.messageHandlers?.usage;
      // The Windows shim identifies itself before pywebview is ready.
      const canShare = () => window.usageHost !== "windows" && !window.pywebview
        && typeof bridge()?.postMessage === "function";
      const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
      let nextShareRequest = 0;
      const shareReplies = new EventTarget();
      window.usageShareCardResult = (result) => {
        shareReplies.dispatchEvent(new CustomEvent(String(result.requestId), { detail: result.success }));
      };
      window.usageTodayShareAssetsResult = (result) => {
        shareReplies.dispatchEvent(new CustomEvent(String(result.requestId), { detail: result.assets }));
      };
      function requestShare(message) {
        return new Promise((resolve, reject) => {
          const requestId = ++nextShareRequest, event = String(requestId);
          const cleanup = () => {
            clearTimeout(timer);
            shareReplies.removeEventListener(event, reply);
          };
          const reply = ({ detail }) => {
            cleanup();
            resolve(detail);
          };
          const timer = setTimeout(() => {
            cleanup();
            reject(new Error("No reply from the share handler"));
          }, 10000);
          shareReplies.addEventListener(event, reply);
          try {
            bridge().postMessage(JSON.stringify({ ...message, requestId }));
          } catch (error) {
            cleanup();
            reject(error);
          }
        });
      }

      const SHARE_LINK = "github.com/aqua5230/usage";
      const todayPalImages = /* Felt card art */ {};
      const todayPalPool = ["bear", "elephant", "penguin", "piglet", "puppy", "raccoon",
        "redpanda", "cockatoo", "crab", "pufferfish", "snail"];
      const huninnLanguages = ["zh-TW", "en", "ja"]; // Checked against the subset cmap.
      const board = { left: .12, top: .105, right: .89, bottom: .37 };
      // Use Felt's service colors in every copy of its card.
      const serviceColors = { claude: "#e8734a", codex: "#2fa7b8", agy: "#5b7fe0", grok: "#6c6470", muse: "#2f7de0" };

      function node(tag, className = "", text = "") {
        const element = document.createElement(tag);
        element.className = className;
        element.textContent = text;
        return element;
      }

      function icon() {
        const ns = "http://www.w3.org/2000/svg";
        const svg = document.createElementNS(ns, "svg");
        const attributes = { viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": "2.2",
          "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" };
        for (const [name, value] of Object.entries(attributes)) svg.setAttribute(name, value);
        for (const d of ["M12 15V3M7 8l5-5 5 5", "M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"]) {
          const path = document.createElementNS(ns, "path");
          path.setAttribute("d", d);
          svg.append(path);
        }
        return svg;
      }

      // Use an opaque 4:5 sheet for social sites, with at least 80px around the card.
      function feltSheetPng(w, h, draw) {
        const W = 1080, H = 1350, scale = Math.min(6, (W - 160) / w, (H - 160) / h);
        const canvas = Object.assign(document.createElement("canvas"), { width: W, height: H });
        const g = canvas.getContext("2d", { alpha: false });
        const font = (weight, px) => `${weight} ${px}px ui-rounded,-apple-system,"PingFang TC",sans-serif`;
        const box = (x, y, width, height, radius) => {
          const r = Math.min(radius, width / 2, height / 2);
          g.beginPath();
          g.moveTo(x + r, y);
          g.arcTo(x + width, y, x + width, y + height, r);
          g.arcTo(x + width, y + height, x, y + height, r);
          g.arcTo(x, y + height, x, y, r);
          g.arcTo(x, y, x + width, y, r);
          g.closePath();
        };
        g.fillStyle = "#f3e6d0";
        g.fillRect(0, 0, W, H);
        g.translate((W - w * scale) / 2, (H - h * scale) / 2);
        g.scale(scale, scale);
        g.textBaseline = "middle";
        g.shadowColor = "rgba(50,28,8,.4)";
        g.shadowBlur = 60;
        g.shadowOffsetY = 40;
        box(0, 0, w, h, 12);
        g.fillStyle = "#d9a93a";
        g.fill();
        g.shadowColor = "transparent";
        const face = g.createLinearGradient(w * 0.59, 0, w * 0.41, h);
        face.addColorStop(0, "#fffaf0");
        face.addColorStop(1, "#f1dfbd");
        box(3, 3, w - 6, h - 6, 9);
        g.fillStyle = face;
        g.fill();
        box(4, 4, w - 8, h - 8, 8);
        g.strokeStyle = "#fff4d6";
        g.lineWidth = 2;
        g.stroke();
        draw(g, box, font);
        return canvas.toDataURL("image/png").split(",")[1];
      }

      const loadImg = async (url) => {
        const img = new Image();
        img.src = url;
        await img.decode();
        return img;
      };
      // A tag pill ending at x = right, like .pal-card .tag.
      const drawTag = (g, box, text, right) => {
        const w = g.measureText(text).width + 12;
        box(right - w, 11, w, 13, 6.5);
        g.fillStyle = "#d9a93a";
        g.fill();
        g.fillStyle = "#fffaf0";
        g.textAlign = "center";
        g.fillText(text, right - w / 2, 17.5);
      };

      // The frame stays in root CSS pixels and centers the card's zoomed layout box.
      function hold(card, { name, png, text, inDex = false, keepText = t("panel_card_close"), still }) {
        return new Promise((resolve) => {
          const z = Number(getComputedStyle(root).zoom) || 1;
          const viewH = innerHeight / z, viewW = innerWidth / z;
          const initial = card.getBoundingClientRect(), h = initial.height / z;
          const zoom = Math.min(1.8, Math.max(1, viewH - 120) / h, Math.max(1, viewW - 24) / (initial.width / z));
          const layer = inDex ? " over-dex" : "";
          const dim = node("div", `pal-dim${layer}`);
          const frame = node("div", "usage-card-hold");
          frame.style.zIndex = getComputedStyle(card).zIndex;
          const controls = node("div", `pal-share${layer}`);
          const go = node("button", "go"), keep = node("button", "keep", keepText);
          go.type = keep.type = "button";
          const status = node("span", "", t("panel_card_share"));
          go.append(icon(), status);
          if (canShare()) controls.append(go);
          controls.append(keep);
          document.body.append(dim, frame);
          frame.append(card);
          card.style.zoom = String(zoom);
          queueTitleFit();
          card.classList.add("hold");
          // Only the motion between layouts uses a transform. The resting card has no transform.
          const animateFrom = (from, effectiveZoom) => {
            const to = card.getBoundingClientRect();
            const dx = (from.left + from.width / 2 - to.left - to.width / 2) / effectiveZoom;
            const dy = (from.top + from.height / 2 - to.top - to.height / 2) / effectiveZoom;
            return card.animate([
              { transform: `translate(${dx}px, ${dy}px) scale(${from.width / to.width})` },
              { transform: "none" },
            ], { duration: 350, easing: "cubic-bezier(.3,1.3,.5,1)" });
          };
          const motion = still ? null : animateFrom(initial, z * zoom);
          requestAnimationFrame(() => dim.classList.add("on"));

          let menu, rowTimer, closing = false;
          const closeMenu = () => {
            menu?.remove();
            menu = null;
          };
          const finish = async (ms = 0) => {
            if (closing) return;
            closing = true;
            clearTimeout(rowTimer);
            closeMenu();
            await wait(ms);
            controls.remove();
            dim.classList.remove("on");
            const current = card.getBoundingClientRect();
            motion?.cancel();
            frame.replaceWith(card);
            card.classList.remove("hold");
            card.style.zoom = "";
            queueTitleFit();
            setTimeout(() => dim.remove(), 300);
            if (!still) await animateFrom(current, z).finished;
            resolve();
          };
          keep.addEventListener("click", () => finish());
          dim.addEventListener("click", () => finish());
          const share = async (target) => {
            closeMenu();
            go.disabled = true;
            try {
              const a = go.getBoundingClientRect();
              const image = await png();
              if (closing || !canShare()) return;
              const success = await requestShare({ action: "share_pal_card", target, name, png: image, text,
                anchor: { x: a.left, y: a.top, w: a.width, h: a.height } });
              if (closing) return;
              if (success !== true) throw new Error("The native share action failed");
              if (target === "more") return;
              go.classList.add("done");
              status.textContent = t(`panel_card_shared_${target}`);
              keep.remove();
              finish(1600);
            } catch (error) {
              console.error("Could not share the usage card", error);
              if (!closing) status.textContent = t(target === "save" ? "panel_card_save_error" : "panel_card_share_error");
            } finally {
              go.disabled = closing;
            }
          };
          go.addEventListener("click", () => {
            if (menu) return closeMenu();
            menu = node("div", "pal-share-menu");
            for (const option of targets) {
              if (!option) {
                menu.append(node("hr"));
                continue;
              }
              const [target, color, glyph] = option;
              const item = node("button");
              item.type = "button";
              const mark = node("i", "", glyph);
              mark.style.background = color;
              item.append(mark, t(`panel_card_share_${target}`));
              item.addEventListener("click", () => share(target));
              menu.append(item);
            }
            document.body.append(menu);
            const b = go.getBoundingClientRect();
            const below = b.bottom / z + 6 + menu.offsetHeight <= viewH;
            menu.style.left = `${Math.max(0, Math.min(b.left / z, viewW - menu.offsetWidth))}px`;
            menu.style.top = `${Math.max(0, below ? b.bottom / z + 6 : b.top / z - 6 - menu.offsetHeight)}px`;
          });
          rowTimer = setTimeout(() => {
            document.body.append(controls);
            const r = card.getBoundingClientRect();
            controls.style.left = `${(r.left + r.width / 2) / z}px`;
            controls.style.top = `${r.bottom / z + 12}px`;
            requestAnimationFrame(() => controls.classList.add("on"));
          }, still ? 0 : 380);
        });
      }

      function todayData(state) {
        const today = state.footer.today, language = currentLanguage;
        const services = (today.byService || []).filter(({ card, tokens }) =>
          QUOTA_CARD_IDS.includes(card) && Number.isFinite(tokens) && tokens > 0);
        const total = services.reduce((sum, row) => sum + row.tokens, 0);
        const percent = new Intl.NumberFormat(language, { style: "percent", maximumFractionDigits: 1 });
        const rows = services.map(({ card, tokens, tokensText }) => ({
          name: t(`${card}_name`),
          tokensText,
          ratio: tokens / total,
          percentText: percent.format(tokens / total),
          color: serviceColors[card],
        }));
        const day = new Date(today.day + "T00:00:00");
        const english = language === "en";
        const date = day.toLocaleDateString(language, { month: english ? "short" : "numeric", day: "numeric" });
        const weekday = day.toLocaleDateString(language, { weekday: "short" });
        const dateLabel = english ? `${date} (${weekday})` : `${date}（${weekday}）`;
        return {
          language,
          title: t("panel_today_title"),
          tokens: today.shareTokensCount,
          date: `${dateLabel}${english ? " " : ""}· ${t("panel_today_tokens")}`,
          rows,
        };
      }

      function buildDayCard(d, png) {
        const card = node("div", "pal-card day");
        const img = node("img");
        img.src = `data:image/png;base64,${png}`;
        img.alt = [d.title, d.date, d.tokens,
          ...d.rows.map((row) => `${row.name} ${row.tokensText} ${row.percentText}`), SHARE_LINK].join("\n");
        card.append(img);
        return card;
      }

      function drawDayBoard(g, d, W, H, shift, textFont) {
        // Canvas roundRect needs Safari 16; macOS 12 can still run Safari 15.
        const box = (x, y, w, h, radius) => {
          const r = Math.min(radius, w / 2, h / 2);
          g.beginPath();
          g.moveTo(x + r, y);
          g.arcTo(x + w, y, x + w, y + h, r);
          g.arcTo(x + w, y + h, x, y + h, r);
          g.arcTo(x, y + h, x, y, r);
          g.arcTo(x, y, x + w, y, r);
          g.closePath();
        };
        const center = W * (board.left + board.right) / 2;
        const middle = H * (board.top + board.bottom) / 2 - shift;
        const width = W * (board.right - board.left) - 40;
        g.textAlign = "center";
        g.textBaseline = "middle";
        g.font = "600 122px UsageShareFredoka";
        g.letterSpacing = "1px";
        const numberSize = Math.min(122, Math.floor(122 * width / g.measureText(d.tokens).width));
        const numberHeight = numberSize * 1.05;
        const y = middle - (52 + 14 + 26 + numberHeight) / 2;
        g.font = `34px ${textFont}`;
        g.letterSpacing = "4.08px";
        const tagWidth = Math.min(width, g.measureText(d.title).width + 56);
        const x = center - tagWidth / 2;

        g.save();
        g.shadowColor = "rgba(90,40,10,.25)";
        g.shadowBlur = 10;
        g.shadowOffsetY = 6;
        box(x, y + 3, tagWidth, 52, 14);
        g.fillStyle = "#b8482c";
        g.fill();
        g.restore();
        box(x, y, tagWidth, 52, 14);
        g.fillStyle = "#e0603f";
        g.fill();
        box(x + 7, y + 7, tagWidth - 14, 38, 7);
        g.setLineDash([6, 4]);
        g.strokeStyle = "rgba(255,246,230,.9)";
        g.lineWidth = 2.5;
        g.stroke();
        g.setLineDash([]);
        g.fillStyle = "#fff8ec";
        g.fillText(d.title, center, y + 29, tagWidth - 56);

        g.font = `26px ${textFont}`;
        g.letterSpacing = "1.56px";
        g.fillStyle = "rgba(90,52,16,.7)";
        g.fillText(d.date, center, y + 82, width);
        g.font = `600 ${numberSize}px UsageShareFredoka`;
        g.letterSpacing = "1px";
        g.fillStyle = "#5a3410";
        // Canvas's middle baseline sits above the center of Fredoka's CSS line box.
        g.fillText(d.tokens, center, y + 92 + numberHeight / 2 + numberSize * .066, width);
        g.letterSpacing = "0px";
      }

      function drawDayServices(g, rows, W, H, textFont) {
        const compact = rows.length > 2;
        const width = compact ? 740 : 760;
        const [top, side, bottom] = compact ? [22, 36, 14] : [26, 40, 18];
        const size = compact ? 29 : 36, lineHeight = size * (compact ? 1.22 : 1.45);
        const barHeight = rows.length ? 26 : 0;
        const creditHeight = 30;
        const height = 10 + top + barHeight + lineHeight * rows.length + 6 + creditHeight + bottom;
        const x = (W - width) / 2, y = H * .974 - height;
        const left = x + 5 + side, right = x + width - 5 - side;
        // Canvas roundRect needs Safari 16; macOS 12 can still run Safari 15.
        const box = (x, y, w, h, radius) => {
          const r = Math.min(radius, w / 2, h / 2);
          g.beginPath();
          g.moveTo(x + r, y);
          g.arcTo(x + w, y, x + w, y + h, r);
          g.arcTo(x + w, y + h, x, y + h, r);
          g.arcTo(x, y + h, x, y, r);
          g.arcTo(x, y, x + w, y, r);
          g.closePath();
        };

        g.save();
        box(x, y, width, height, 24);
        g.shadowColor = "rgba(50,28,8,.3)";
        g.shadowBlur = 24;
        g.shadowOffsetY = 10;
        g.fillStyle = "#d9a93a";
        g.fill();
        g.restore();
        box(x + 5, y + 5, width - 10, height - 10, 19);
        g.fillStyle = "#fff4d6";
        g.fill();
        box(x + 8, y + 8, width - 16, height - 16, 16);
        // CSS 160deg points down and right, with endpoints projected from the corners.
        const dx = Math.sin(Math.PI / 9), dy = Math.cos(Math.PI / 9);
        const span = (width * dx + height * dy) / 2;
        const cy = y + height / 2;
        const gradient = g.createLinearGradient(W / 2 - span * dx, cy - span * dy,
          W / 2 + span * dx, cy + span * dy);
        gradient.addColorStop(0, "#fffaf0");
        gradient.addColorStop(1, "#f1dfbd");
        g.fillStyle = gradient;
        g.fill();

        const topContent = y + 5 + top;
        if (rows.length) {
          g.save();
          box(left, topContent, right - left, 16, 8);
          g.clip();
          let start = left, share = 0;
          rows.forEach((row, index) => {
            share += row.ratio;
            const end = index === rows.length - 1 ? right : Math.round(left + share * (right - left));
            g.fillStyle = row.color;
            g.fillRect(start, topContent, end - start, 16);
            start = end;
          });
          g.restore();
        }

        const numericFont = `600 ${size}px UsageShareFredoka`;
        g.font = numericFont;
        const tokensWidth = Math.max(0, ...rows.map((row) => g.measureText(row.tokensText).width));
        const tokensRight = right - 118 - 14, nameLeft = left + 18 + 14;
        const nameWidth = tokensRight - tokensWidth - 14 - nameLeft;
        rows.forEach((row, index) => {
          const center = topContent + barHeight + (index + .5) * lineHeight;
          box(left, center - 8, 16, 16, 8);
          g.fillStyle = row.color;
          g.fill();

          g.fillStyle = "#4a2a04";
          g.textAlign = "left";
          g.font = `${size}px ${textFont}`;
          const nameSize = Math.min(size, Math.floor(size * nameWidth / g.measureText(row.name).width));
          g.font = `${Math.max(1, nameSize)}px ${textFont}`;
          g.fillText(row.name, nameLeft, center + size * .1, nameWidth);
          g.textAlign = "right";
          g.font = numericFont;
          g.fillText(row.tokensText, tokensRight, center + size * .05);
          g.fillText(row.percentText, right, center + size * .05, 118);
        });
        g.textAlign = "center";
        g.font = "500 25px UsageShareFredoka";
        g.fillStyle = "rgba(74,42,4,.72)";
        g.fillText(SHARE_LINK, W / 2, topContent + barHeight + rows.length * lineHeight + 7 + creditHeight / 2);
      }

      async function dayPng(d, pal) {
        const assets = await requestShare({ action: "today_share_assets", pal });
        if (!assets) throw new Error("The today share assets could not be loaded");
        const huninn = new FontFace("UsageShareHuninn", `url(${assets.huninn})`);
        const fredoka = new FontFace("UsageShareFredoka", `url(${assets.fredoka})`, { weight: "300 700" });
        const [img] = await Promise.all([loadImg(assets.scene), huninn.load(), fredoka.load()]);
        document.fonts.add(huninn);
        document.fonts.add(fredoka);
        try {
          const W = 1080, H = 1350, shift = d.rows.length <= 2 ? 60 : 112;
          const canvas = Object.assign(document.createElement("canvas"), { width: W, height: H });
          const g = canvas.getContext("2d", { alpha: false });
          const strip = shift + 20;
          g.save();
          g.translate(0, H);
          g.scale(1, -1);
          g.drawImage(img, 0, H - strip, W, strip, 0, 0, W, strip);
          g.restore();
          g.drawImage(img, 0, -shift, W, H);
          const font = huninnLanguages.includes(d.language) ? "UsageShareHuninn, system-ui"
            : d.language === "ko" ? '"Apple SD Gothic Neo", system-ui' : '"PingFang SC", system-ui';
          drawDayBoard(g, d, W, H, shift, font);
          drawDayServices(g, d.rows, W, H, font);
          return canvas.toDataURL("image/png").split(",")[1];
        } finally {
          document.fonts.delete(huninn);
          document.fonts.delete(fredoka);
        }
      }

      async function feltTodayPreview(d, pal, still) {
        const image = await dayPng(d, pal);
        const card = buildDayCard(d, image);
        await card.firstElementChild.decode();
        const enter = async () => {
          if (!still) {
            await card.animate([{ transform: "translateY(40px) scale(.6)", opacity: 0 }, { transform: "none", opacity: 1 }],
              { duration: 380, easing: "cubic-bezier(.2,1.3,.4,1)" }).finished;
          }
        };
        return { card, enter, png: () => image, still };
      }

      return { canShare, node, icon, hold, feltSheetPng, drawTag, loadImg, SHARE_LINK,
        todayData, todayPalImages, todayPalPool, feltTodayPreview };
    })();

    const todayShareStyle = document.createElement("style");
    todayShareStyle.textContent = `
      [data-footer="today"].has-today-share { padding-right: 32px; }
      .usage-today-share {
        position: absolute; z-index: 2; display: grid; place-items: center;
        box-sizing: border-box; width: 26px; height: 26px; padding: 0;
        border: 1px solid var(--today-share-border); border-radius: 50%;
        color: var(--today-share-text); background: var(--today-share-background); cursor: pointer;
      }
      .usage-today-share:hover { border-color: currentColor; }
      .usage-today-share svg { width: 13px; height: 13px; }
      .usage-card-hold {
        position: fixed; inset: 0; box-sizing: border-box; padding-bottom: 56px;
        display: grid; place-items: center; pointer-events: none;
      }
      .usage-card-hold > .pal-card.hold { position: relative; inset: auto; margin: 0; }
      .pal-card{position:fixed;left:50%;bottom:150px;width:136px;height:190px;margin-left:-68px;perspective:800px;pointer-events:none;z-index:48}
      .pal-card .top{display:flex;justify-content:space-between;align-items:center;width:100%;font-size:9px;font-weight:800;letter-spacing:.08em !important;color:#8a5a10}
      .pal-card .tag{padding:1px 6px;border-radius:99px;background:#d9a93a;color:#fffaf0;letter-spacing:.04em !important}
      .pal-card.day{width:168px;height:210px;margin-left:-84px;perspective:none}
      .pal-card.day>img{display:block;width:100%;height:100%;border-radius:8px}
      /* The panel's global font rules also match the share overlay. */
      :is(.pal-share,.pal-share-menu) *{font-family:inherit !important;letter-spacing:inherit !important}
      .pal-share,.pal-share-menu{letter-spacing:normal !important;color-scheme:light;
        text-rendering:auto;-webkit-font-smoothing:antialiased}
      .pal-share{font-family:ui-rounded,-apple-system,"PingFang TC",sans-serif !important}
      .usage-today-share-error{position:fixed;z-index:54;bottom:16px;left:50%;translate:-50% 0;
        width:max-content;max-width:calc(100% - 32px);padding:8px 12px;border-radius:8px;
        background:#fbf3e4;color:#4a2a04;font:700 13px/1.3 system-ui;text-align:center}
      .pal-dim{position:fixed;inset:0;z-index:47;background:rgba(40,26,14,.42);opacity:0;transition:opacity .3s}
      .pal-dim.on{opacity:1}
      .pal-dim.over-dex{z-index:51}
      .pal-share{position:fixed;display:flex;gap:8px;width:max-content;max-width:calc(100% - 16px);z-index:49;opacity:0;translate:-50% 6px;transition:opacity .25s,translate .25s}
      .pal-share.on{opacity:1;translate:-50% 0}
      .pal-share.over-dex{z-index:53}
      .pal-share>button{display:flex;align-items:center;gap:5px;padding:7px 15px;border:0;border-radius:99px;cursor:pointer;white-space:nowrap;
        font:800 12.5px/16px ui-rounded,-apple-system,"PingFang TC",sans-serif;box-shadow:inset 0 1px 0 rgba(255,255,255,.45),0 3px 8px rgba(40,25,10,.3)}
      .pal-share .go{color:#fffaf0;background:#d9a93a}
      .pal-share .go span{white-space:normal}
      .pal-share .go svg{flex-shrink:0}
      .pal-share .go.done{background:#5b9a5b}
      .pal-share .keep{color:#4a2a04;background:#fbf3e4}
      .pal-share svg{width:13px;height:13px}
      .pal-share-menu{position:fixed;z-index:70;min-width:180px;padding:5px;border-radius:10px;background:rgba(246,244,242,.97);
        box-shadow:0 0 0 .5px rgba(0,0,0,.25),0 10px 30px rgba(0,0,0,.28);font-size:13px;line-height:1;
        font-family:-apple-system,"PingFang TC",sans-serif !important;color:#1d1d1f}
      .pal-share-menu button{display:flex;align-items:center;gap:9px;width:100%;padding:6px 9px;border:0;border-radius:6px;background:none;color:inherit;font:inherit;text-align:left}
      .pal-share-menu button:hover{background:#0a63d8;color:#fff}
      .pal-share-menu i{display:grid;place-items:center;width:20px;height:20px;border-radius:5px;font-style:normal;font-size:11px;font-weight:700;color:#fff}
      .pal-share-menu hr{height:1px;margin:4px 6px;border:0;background:rgba(0,0,0,.12)}
      @media (prefers-reduced-motion: reduce) {
        .pal-dim, .pal-share { transition: none; }
      }
    `;
    document.head.appendChild(todayShareStyle);

    function updateShareButtonColors(button, today, footer) {
      const line = getComputedStyle(today), panel = getComputedStyle(footer), body = getComputedStyle(document.body);
      const transparent = "rgba(0, 0, 0, 0)";
      const firstColor = /#[0-9a-f]+|(?:rgba?|color)\([^()]+\)/i;
      const background = body.backgroundColor !== transparent ? body.backgroundColor
        : body.backgroundImage.match(firstColor)?.[0] || getComputedStyle(root).backgroundColor;
      const surface = panel.backgroundColor !== transparent ? panel.backgroundColor
        : panel.backgroundImage.match(firstColor)?.[0] || background;
      const border = [line, panel].find((style) => parseFloat(style.borderTopWidth) > 0)?.borderTopColor
        || `color-mix(in srgb, ${line.color} 35%, transparent)`;
      button.style.setProperty("--today-share-text", line.color);
      button.style.setProperty("--today-share-border", border);
      button.style.setProperty("--today-share-background", surface);
    }

    function mountTodayShare() {
      const today = document.querySelector('[data-footer="today"]');
      const footer = today?.closest(".footer");
      if (!footer || !cardSharing.canShare()) return null;

      const selectTodayPalImage = window.PanelHooks.selectTodayPalImage;
      const button = cardSharing.node("button", selectTodayPalImage ? "pal-day-share" : "usage-today-share");
      button.type = "button";
      button.append(cardSharing.icon());
      // The text row may clip its contents. Anchor the button outside its clipping box
      // and reserve horizontal space only, leaving its measured height alone.
      today.classList.add("has-today-share");
      footer.append(button);
      const position = () => {
        const row = today.getBoundingClientRect(), parent = button.offsetParent;
        if (!parent) return;
        const bounds = parent.getBoundingClientRect();
        const zoom = Number(getComputedStyle(root).zoom) || 1;
        button.style.top = `${(row.top + row.height / 2 - bounds.top) / zoom - parent.clientTop - 13}px`;
        if (!selectTodayPalImage) {
          button.style.left = `${(row.right - bounds.left) / zoom - parent.clientLeft - 26}px`;
        }
      };
      const size = new ResizeObserver(position);
      size.observe(footer);
      size.observe(today);
      let midnightTimer;
      const shareReady = () => {
        const data = latestState?.footer;
        const now = new Date();
        const day = [now.getFullYear(), now.getMonth() + 1, now.getDate()]
          .map((part) => String(part).padStart(2, "0")).join("-");
        return data?.totalsReady === true && data.today?.day === day
          && typeof data.today.shareTokensCount === "string";
      };
      const updateAvailability = () => {
        clearTimeout(midnightTimer);
        button.disabled = !shareReady();
        if (!button.disabled) {
          const midnight = new Date();
          midnight.setHours(24, 0, 0, 0);
          midnightTimer = setTimeout(updateAvailability, midnight - Date.now());
        }
      };
      const update = () => {
        updateAvailability();
        button.title = t("panel_today_share");
        button.setAttribute("aria-label", button.title);
        if (!selectTodayPalImage) updateShareButtonColors(button, today, footer);
        position();
      };
      let open = false, errorNotice;
      button.addEventListener("click", async () => {
        if (open || !cardSharing.canShare() || !shareReady()) return;
        open = true;
        errorNotice?.remove();
        let card;
        try {
          const data = cardSharing.todayData(latestState);
          const pool = cardSharing.todayPalPool;
          const selected = selectTodayPalImage?.();
          const pal = pool.find((name) => selected && cardSharing.todayPalImages[name] === selected)
            || pool[Math.floor(Math.random() * pool.length)];
          const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
          const preview = await cardSharing.feltTodayPreview(data, pal, still);
          card = preview.card;
          document.body.append(card);
          await preview.enter();
          await cardSharing.hold(card, { ...preview, name: "today", text: t("panel_today_share_text", data) });
        } catch (error) {
          console.error("Could not share the usage card", error);
          const notice = cardSharing.node("div", "usage-today-share-error", t("panel_card_share_error"));
          notice.setAttribute("role", "alert");
          document.body.append(notice);
          errorNotice = notice;
          setTimeout(() => notice.remove(), 4000);
        } finally {
          card?.remove();
          open = false;
        }
      });
      update();
      return update;
    }

    function labels() {
      return {
        session: t("session_label"),
        weekly: t("weekly_label"),
      };
    }

    function projectRangeLabel(range) {
      return `${projectRangeName(range)} ⇄`;
    }

    function projectRangeName(range) {
      if (range === "yesterday") return t("project_range_yesterday");
      if (range === "7d") return t("project_range_7d");
      if (range === "30d") return t("project_range_30d");
      if (range === "all") return t("project_range_all");
      return t("project_range_1d");
    }

    function applyStaticText() {
      document.documentElement.lang = currentLanguage === "zh-TW" ? "zh-Hant" : currentLanguage;
      document.querySelectorAll("[data-i18n]").forEach((node) => {
        const key = node.dataset.i18n;
        if (key) node.textContent = t(key);
      });
      const rangeButton = document.querySelector('[data-action="toggle-project-range"]');
      if (rangeButton) rangeButton.textContent = projectRangeLabel(projectRange);
    }

    window.usageFillTokens = fillTokens;

    window.usageSetLanguage = function usageSetLanguage(language) {
      currentLanguage = I18N[language] ? language : FALLBACK_LANGUAGE;
      applyStaticText();
      if (latestState) {
        window.usageApplyState({ ...latestState, language: currentLanguage });
      }
    };

    function cssVar(name) {
      return getComputedStyle(root).getPropertyValue(name).trim();
    }

    // Panels may draw a critical halo past this; colorFor's 80% only turns text red.
    const CRITICAL_PERCENT = 90;

    // Quiet until the quota is nearly gone: no in-between warning color.
    function colorFor(percent, fallback) {
      if (typeof percent !== "number") return fallback;
      return percent >= 80 ? cssVar("--danger") : fallback;
    }

    const titleNotes = new Map();
    const titleFitWidths = new WeakMap();
    let titleFitFrame = null;

    // The note stands apart by its gap and color; the row's own name never changes.
    function setRowTitle(title, base, note = "") {
      const text = note ? `${base} ${note}` : base;
      if (title.textContent === text) return;
      if (!note) {
        title.textContent = base;
        return;
      }
      const el = document.createElement("span");
      el.className = "title-note";
      el.textContent = note;
      title.replaceChildren(`${base} `, el);
    }

    function titleOverflows(title, percent, head) {
      if (title.scrollWidth > title.clientWidth + 1) return true;
      const percentBox = percent.getBoundingClientRect();
      // Measured against the row: a head can grow past it, or have no box at all.
      const row = head?.parentElement;
      if (row && percentBox.right > row.getBoundingClientRect().right + 1) return true;
      const range = document.createRange();
      range.selectNodeContents(title);
      const textRects = Array.from(range.getClientRects());
      return textRects.some((rect) =>
        Math.abs(rect.top - textRects[0].top) > 1
        || (rect.left < percentBox.right && rect.right > percentBox.left
          && rect.top < percentBox.bottom && rect.bottom > percentBox.top)
      );
    }

    // Next to the quota-group button there is not always room for both the name and the
    // age. The name stays whole; the age is in the note behind the warning icons too.
    function fitAgyName() {
      const name = document.querySelector('[data-card="agy"] h1');
      const age = document.querySelector("[data-agy-stale-age]");
      if (!name || !age) return;
      age.hidden = false;
      age.hidden = name.scrollWidth > name.clientWidth;
    }

    function fitTitleNotes() {
      for (const [title, note] of titleNotes) {
        const { base, long, short, percent, head } = note;
        setRowTitle(title, base, long);
        if (long !== short && titleOverflows(title, percent, head)) {
          setRowTitle(title, base, short);
        }
      }
    }

    // "13:40" today, "12/25 05:00" on another day: the same form as the status line.
    function resetClockText(resetsAt) {
      const at = new Date(resetsAt * 1000);
      const two = (value) => String(value).padStart(2, "0");
      const time = `${two(at.getHours())}:${two(at.getMinutes())}`;
      return at.toDateString() === new Date().toDateString()
        ? time
        : `${at.getMonth() + 1}/${at.getDate()} ${time}`;
    }

    // Clocks show on every row or on none, so one narrow row never looks different.
    // A row with a reset note is longer anyway, so it only decides for itself.
    function fitResetClocks() {
      const clocks = [...document.querySelectorAll(".reset-clock")]
        .filter((clock) => clock.closest(".row")?.getClientRects().length);
      const height = (clock) => clock.parentElement.getBoundingClientRect().height;
      for (const clock of clocks) clock.hidden = true;
      const before = clocks.map(height);
      for (const clock of clocks) clock.hidden = false;
      const fits = clocks.map((clock, index) => {
        const row = clock.closest(".row").getBoundingClientRect();
        const text = document.createRange();
        text.selectNodeContents(clock.parentElement);
        const box = text.getBoundingClientRect();
        // Compact rows end in "…" as soon as the text is any wider than its line.
        const line = clock.parentElement.getBoundingClientRect();
        const note = clock.parentElement.querySelector(".reset-note");
        const sameLine = !(
          note
          && typeof note.getBoundingClientRect === "function"
          && typeof clock.getBoundingClientRect === "function"
          && clock.getBoundingClientRect().top >= note.getBoundingClientRect().bottom - 2
        );
        return sameLine
          && box.left >= row.left - 1 && box.right <= row.right + 1
          && height(clock) <= before[index] + 1
          && (!root.classList.contains("compact-cards") || box.width <= line.width + 0.01);
      });
      const noted = clocks.map((clock) => Boolean(clock.parentElement.querySelector(".reset-note")));
      const shared = fits.every((fit, index) => fit || noted[index]);
      clocks.forEach((clock, index) => { clock.hidden = !shared || !fits[index]; });
    }

    // A pace warning too long for its row drops "at this pace" and keeps both times.
    const paceWarnings = new Map();

    function trackPaceWarning(reset, warning) {
      const node = reset.lastChild;
      const leadOf = (key) => t(key, { empty: "\n" }).split("\n")[0];
      const lead = leadOf("burn_warning");
      if (warning && node.data.includes(lead)) {
        const short = node.data.replace(lead, leadOf("burn_warning_short"));
        paceWarnings.set(reset, { node, long: node.data, short });
      } else {
        paceWarnings.delete(reset);
      }
    }

    function fitPaceWarnings() {
      for (const [reset, { node, long, short }] of paceWarnings) {
        node.data = long;
        const row = reset.closest(".row").getBoundingClientRect();
        const text = document.createRange();
        text.selectNodeContents(reset);
        const box = text.getBoundingClientRect();
        if (box.left < row.left - 1 || box.right > row.right + 1) node.data = short;
      }
    }

    function queueTitleFit() {
      if (titleFitFrame !== null) return;
      titleFitFrame = requestAnimationFrame(() => {
        titleFitFrame = null;
        fitAgyName();
        fitTitleNotes();
        fitPaceWarnings();
        fitResetClocks();
      });
    }

    const titleFitResize = new ResizeObserver((entries) => {
      for (const { target, contentRect } of entries) {
        if (titleFitWidths.get(target) !== contentRect.width) {
          titleFitWidths.set(target, contentRect.width);
          queueTitleFit();
        }
      }
    });
    for (const card of document.querySelectorAll("[data-card]")) {
      titleFitResize.observe(card);
    }
    let titleFitZoom = root.style.zoom;
    new MutationObserver(() => {
      if (root.style.zoom === titleFitZoom) return;
      titleFitZoom = root.style.zoom;
      queueTitleFit();
    }).observe(root, { attributes: true, attributeFilter: ["style"] });
    window.addEventListener("resize", queueTitleFit);
    window.visualViewport?.addEventListener("resize", queueTitleFit);
    document.fonts?.ready.then(queueTitleFit);

    function renderRow(card, key, row) {
      const el = document.querySelector(`[data-card="${card}"] [data-row="${key}"]`);
      if (!el) return;
      el.hidden = card === "codex" && !row;
      if (el.hidden) {
        titleNotes.delete(el.querySelector(".row-title"));
        return;
      }
      const cardEl = el.closest(".card");
      if (!cardEl) return;
      const data = row || {
        percent: null,
        percentText: "--",
        resetText: t("reset_placeholder"),
        warning: false,
        available: false,
      };
      const available = data.available === true && typeof data.percent === "number";
      const accent = window.PanelHooks.accentFallback(
        cardEl,
        getComputedStyle(cardEl).getPropertyValue("--accent").trim()
      );
      const color = colorFor(data.percent, accent);
      el.dataset.available = available ? "true" : "false";
      el.dataset.percent = data.percentText || ""; // panel_idle.js watches this
      if (el.dataset.rowReady !== "true") {
        el.innerHTML = `
          <div class="row-head">
            <div class="row-title"></div>
            <div class="percent"></div>
          </div>
          <div class="track"><div class="fill"></div><span class="time-mark" aria-hidden="true" hidden></span></div>
          <div class="reset"></div>
        `;
        el.dataset.rowReady = "true";
      }
      const title = el.querySelector(".row-title");
      const percent = el.querySelector(".percent");
      const reset = el.querySelector(".reset");
      const fill = el.querySelector(".fill");
      const timeMark = el.querySelector(".time-mark");
      if (!title || !percent || !reset || !fill || !timeMark) return;
      const base = data.title != null ? data.title : labels()[key];
      if (data.titleNote) {
        titleNotes.set(title, {
          base, long: data.titleNote, short: data.titleNoteCompact || data.titleNote,
          percent, head: el.querySelector(".row-head"),
        });
      } else {
        titleNotes.delete(title);
        setRowTitle(title, base);
      }
      if (data.titleNote && data.titleNoteWarning === true) {
        title.dataset.noteWarning = "true";
      } else {
        delete title.dataset.noteWarning;
      }
      const compact = root.classList.contains("compact-cards");
      percent.textContent = data.percentText || "--";
      const resetText = (compact ? data.resetTextCompact : data.resetText)
        || data.resetText || t("reset_placeholder");
      if (data.resetNote) {
        const note = document.createElement("span");
        note.className = "reset-note";
        note.textContent = compact ? data.resetNoteCompact || data.resetNote : data.resetNote;
        note.style.color = window.PanelHooks.percentColor(accent);
        reset.replaceChildren(note, resetText);
      } else {
        reset.textContent = resetText;
      }
      trackPaceWarning(reset, data.warning === true);
      if (available && data.warning !== true && data.resetsAt * 1000 > Date.now()
        && data.resetText !== t("agy_quota_full")) {
        const clock = document.createElement("span");
        clock.className = "reset-clock";
        clock.textContent = ` ${resetClockText(data.resetsAt)}`;
        reset.append(clock);
      }
      reset.dataset.warning = data.warning === true ? "true" : "false";
      percent.style.color = available
        ? colorFor(data.percent, window.PanelHooks.percentColor(accent))
        : "";
      const timePercent = available && Number.isFinite(data.timePercent)
        && data.timePercent >= 0 && data.timePercent <= 100 ? data.timePercent : null;
      timeMark.hidden = timePercent === null;
      if (timePercent !== null) timeMark.style.setProperty("--time-percent", `${timePercent}%`);
      window.PanelHooks.applyFillVisual(fill, { available, percent: data.percent, color, timePercent });
      if (compact) percent.textContent = (available ? data.percentTextCompact : data.percentText) || "--";
    }

    function isCriticalRow(row) {
      return Boolean(row)
        && row.available === true
        && typeof row.percent === "number"
        && row.percent >= CRITICAL_PERCENT;
    }

    function applyCard(name, rows) {
      renderRow(name, "session", rows && rows.session);
      renderRow(name, "weekly", rows && rows.weekly);
      const cardEl = document.querySelector(`.card[data-card="${name}"]`);
      if (!cardEl) return;
      const critical = isCriticalRow(rows && rows.session)
        || isCriticalRow(rows && rows.weekly);
      cardEl.dataset.critical = critical ? "true" : "false";
    }

    // A note opened inside its card gets covered by the rows and clipped at the card's
    // edge, so a copy opens on top of the whole panel and stays within it.
    const noteLayer = document.createElement("div");
    noteLayer.setAttribute("aria-hidden", "true");
    noteLayer.style.cssText = "position:fixed;inset:0;z-index:2147483647;pointer-events:none";
    let noteIcon = null;

    function showNote(icon) {
      noteIcon = icon;
      noteLayer.remove();
      const source = icon?.querySelector(".codex-stale-tooltip, .stale-tooltip");
      if (!source || !source.textContent) return;
      const note = document.createElement("div");
      note.textContent = source.textContent;
      const look = getComputedStyle(source);
      for (const name of look) {
        if (/^(background|border|box-shadow|color$|font|letter|line-height|max-width|padding|text|white-space|width)/.test(name)) {
          note.style.setProperty(name, look.getPropertyValue(name));
        }
      }
      note.style.boxSizing = "border-box";
      note.style.position = "absolute";
      note.style.left = note.style.top = "0";
      noteLayer.replaceChildren(note);
      document.body.append(noteLayer);
      const panel = noteLayer.getBoundingClientRect();
      const at = icon.getBoundingClientRect();
      const box = note.getBoundingClientRect();
      // Rects may or may not include the panel's zoom, so measure what one CSS pixel comes to.
      note.style.left = "100px";
      const unit = (note.getBoundingClientRect().left - box.left) / 100 || 1;
      const margin = 10 * unit;
      const gap = 6 * unit;
      const left = Math.max(panel.left + margin,
        Math.min(at.right - box.width, panel.right - margin - box.width));
      const below = at.bottom + gap;
      const top = below + box.height <= panel.bottom - margin ? below
        : Math.max(panel.top + margin, at.top - gap - box.height);
      note.style.left = `${(left - box.left) / unit}px`;
      note.style.top = `${(top - box.top) / unit}px`;
    }

    document.addEventListener("pointerover", (event) => {
      const icon = event.target.closest?.(".codex-stale-info, .stale-info") || null;
      if (icon !== noteIcon) showNote(icon);
    });
    root.addEventListener("pointerleave", () => showNote(null));

    function renderCodexStale(stale) {
      const staleEl = document.querySelector("[data-codex-stale]");
      const ageEl = document.querySelector("[data-codex-stale-age]");
      const tooltipEl = document.querySelector("[data-codex-stale-tooltip]");
      if (!staleEl || !ageEl || !tooltipEl) return;
      if (stale && stale.ageText) {
        ageEl.textContent = stale.ageText;
        tooltipEl.textContent = t("codex_stale_tooltip");
        staleEl.hidden = false;
        return;
      }
      ageEl.textContent = "";
      tooltipEl.textContent = "";
      staleEl.hidden = true;
    }

    function renderCodexCredits(credits) {
      const card = document.querySelector('[data-card="codex"]');
      if (!card) return;
      const existing = card.querySelector('[data-codex-credits]');
      if (!credits) {
        if (existing) existing.remove();
        return;
      }
      const el = existing || document.createElement("div");
      if (!existing) {
        el.className = "codex-credits";
        el.dataset.codexCredits = "";
        card.appendChild(el);
      }
      el.textContent = credits.unlimited
        ? t("codex_credits_unlimited")
        : t("codex_credits", { balance: credits.balance || "--" });
    }

    // In compact mode a card with one quota row lets that row span the card.
    function markSingleRowCards() {
      const compact = root.classList.contains("compact-cards");
      QUOTA_CARD_IDS.forEach((id) => {
        const card = document.querySelector(`.card[data-card="${id}"]`);
        if (!card) return;
        const rows = card.querySelectorAll("[data-row]:not([hidden])").length;
        card.dataset.compactSingle = compact && rows === 1 ? "true" : "false";
      });
    }

    function renderAgy(agy) {
      applyCard("agy", agy);
      const agySession = document.querySelector('[data-card="agy"] [data-row="session"]');
      if (agySession && agy && agy.weeklyOnly && root.classList.contains("compact-cards")) {
        agySession.hidden = true;
      }
      const groupButton = document.querySelector('[data-action="set_agy_quota_group"]');
      if (groupButton) {
        const groupName = (agy && agy.groupName) || "";
        const current = /argon/i.test(groupName) ? "argon"
          : /claude/i.test(groupName) ? "claude_gpt" : "gemini";
        groupButton.textContent = t("agy_group_" + current);
        const available = (agy && agy.availableGroups) || [];
        groupButton.hidden = !(agy && agy.groupSwitchable && available.length > 1);
        groupButton.dataset.group = available[(available.indexOf(current) + 1) % available.length] || current;
        groupButton.title = t("agy_group_switch_tooltip");
        groupButton.setAttribute("aria-label", t("agy_group_switch_tooltip"));
      }
      const staleEl = document.querySelector("[data-agy-stale]");
      const ageEl = document.querySelector("[data-agy-stale-age]");
      const tooltipEl = document.querySelector("[data-agy-stale-tooltip]");
      if (!staleEl || !ageEl || !tooltipEl) return;
      if (agy && agy.stale && agy.stale.ageText) {
        ageEl.textContent = agy.stale.ageText;
        tooltipEl.textContent = `${agy.stale.ageText} · ${agy.stale.tooltip || t("agy_stale_tooltip")}`;
        staleEl.hidden = false;
        return;
      }
      ageEl.textContent = "";
      tooltipEl.textContent = "";
      staleEl.hidden = true;
    }

    function renderGrok(grok) {
      applyCard("grok", grok);
      const staleEl = document.querySelector("[data-grok-stale]");
      const ageEl = document.querySelector("[data-grok-stale-age]");
      const tooltipEl = document.querySelector("[data-grok-stale-tooltip]");
      if (!staleEl || !ageEl || !tooltipEl) return;
      if (grok && grok.stale && grok.stale.ageText) {
        ageEl.textContent = grok.stale.ageText;
        tooltipEl.textContent = `${grok.stale.ageText} · ${t("grok_stale_tooltip")}`;
        staleEl.hidden = false;
        return;
      }
      ageEl.textContent = "";
      tooltipEl.textContent = "";
      staleEl.hidden = true;
    }

    function renderMuse(muse) {
      applyCard("muse", muse);
      const staleEl = document.querySelector("[data-muse-stale]");
      const ageEl = document.querySelector("[data-muse-stale-age]");
      const tooltipEl = document.querySelector("[data-muse-stale-tooltip]");
      if (!staleEl || !ageEl || !tooltipEl) return;
      if (muse && muse.stale && muse.stale.ageText) {
        ageEl.textContent = muse.stale.ageText;
        tooltipEl.textContent = `${muse.stale.ageText} · ${t("muse_stale_tooltip")}`;
        staleEl.hidden = false;
        return;
      }
      ageEl.textContent = "";
      tooltipEl.textContent = "";
      staleEl.hidden = true;
    }

    function renderHistoryLoadError(err) {
      const el = document.querySelector("[data-history-error]");
      const textEl = document.querySelector("[data-history-error-text]");
      const tooltipEl = document.querySelector("[data-history-error-tooltip]");
      if (!el || !textEl || !tooltipEl) return;
      if (err && err.reasonText) {
        textEl.textContent = err.reasonText;
        tooltipEl.textContent = t("history_load_error_tooltip");
        el.hidden = false;
        return;
      }
      textEl.textContent = "";
      tooltipEl.textContent = "";
      el.hidden = true;
    }

    function renderProjects(projects) {
      const list = document.querySelector('[data-project-list]');
      if (!list) return;
      const ranks = window.PanelHooks.projectRankLabels;
      const rows = (projects || []).slice(0, 3);
      const totalTokens = rows.reduce((s, p) => s + Math.max(0, Number(p.tokens) || 0), 0);
      list.replaceChildren();
      if (rows.length === 0) {
        const empty = document.createElement("div");
        empty.style.cssText = "color:var(--muted);font-size:13px;padding:8px 0";
        empty.textContent = t("projects_empty");
        list.append(empty);
        return;
      }
      rows.forEach((p, i) => {
        const tokens = Math.max(0, Number(p.tokens) || 0);
        const width = totalTokens > 0 ? Math.max(0, Math.min(100, (tokens / totalTokens) * 100)) : 0;
        const row = window.PanelHooks.renderProjectRow({ ...p, sharePercent: width }, i, ranks);
        if (row) list.append(row);
      });
    }

    // Same look as a project row: tokens in the projects card's accent, cost muted.
    function renderPeriodTotal(state) {
      const total = document.querySelector('[data-footer="today"]');
      if (!total) return;
      const yesterday = projectRange === "yesterday";
      const data = (yesterday ? state.footer.yesterday : state.footer.today) || {};
      const projectsCard = document.querySelector('.card[data-card="projects"]');
      if (projectsCard) {
        total.style.setProperty("--accent", getComputedStyle(projectsCard).getPropertyValue("--accent").trim());
      }
      const label = document.createElement("span");
      label.textContent = t(yesterday ? "yesterday_label" : "today_label");
      const tokens = document.createElement("span");
      tokens.className = "proj-tokens";
      fillTokens(tokens, data, "0");
      if (label.textContent.endsWith("：")) tokens.style.marginLeft = "0";
      const cost = document.createElement("span");
      cost.className = "proj-cost";
      cost.textContent = data.costText || "$0.00";
      total.replaceChildren(label, tokens, cost);
    }





    function relocateSwitchButton(state) {
      document.querySelectorAll(".usage-switch-host").forEach((host) => {
        host.classList.remove("usage-switch-host");
      });
      window.PanelHooks.switchButtonStrategy(state);
      const button = document.querySelector('[data-action="switch"]');
      const host = button && button.parentElement;
      // When a card with a stale notice hosts the button, the notice shrinks instead
      // of pushing the button out of the header.
      if (host && host.closest('[data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]')) {
        host.classList.add("usage-switch-host");
      }
    }

    const QUOTA_CARD_IDS = ["claude", "codex", "agy", "grok", "muse"];

    function applyCardOrder(order) {
      if (cardDrag && cardDrag.dragging) return;
      if (!Array.isArray(order) || order.length !== QUOTA_CARD_IDS.length || new Set(order).size !== QUOTA_CARD_IDS.length || !order.every((id) => QUOTA_CARD_IDS.includes(id))) return;
      const wrap = document.querySelector("main.wrap");
      const projects = document.querySelector('[data-card="projects"]');
      if (!wrap || !projects) return;
      const currentOrder = [...wrap.querySelectorAll(':scope > [data-card]')]
        .filter((card) => QUOTA_CARD_IDS.includes(card.dataset.card))
        .map((card) => card.dataset.card);
      if (order.every((id, index) => currentOrder[index] === id)) return;
      order.forEach((id) => {
        const card = document.querySelector(`[data-card="${id}"]`);
        if (card) wrap.insertBefore(card, projects);
      });
    }

    window.usageApplyState = function usageApplyState(state) {
      if (typeof state.system_accent_color === "string" && state.system_accent_color) {
        root.style.setProperty("--usage-system-accent", state.system_accent_color);
      } else {
        root.style.removeProperty("--usage-system-accent");
      }
      document.documentElement.classList.toggle('hide-codex', !!state.hideCodex);
      document.documentElement.classList.toggle('hide-claude', !!state.hideClaude);
      document.documentElement.classList.toggle('hide-agy', !!state.hideAgy);
      document.documentElement.classList.toggle('hide-grok', !!state.hideGrok);
      document.documentElement.classList.toggle('hide-muse', !!state.hideMuse);
      const visibleQuotaCards = QUOTA_CARD_IDS.filter((id) =>
        !state[`hide${id[0].toUpperCase()}${id.slice(1)}`]
        && document.querySelector(`.card[data-card="${id}"]`)
      ).length;
      root.classList.toggle("compact-cards", visibleQuotaCards >= 4);
      applyCardOrder(state.cardOrder);
      relocateSwitchButton(state);
      currentLanguage = I18N[state.language] ? state.language : currentLanguage;
      applyStaticText();
      applyCard("claude", state.claude);
      applyCard("codex", state.codex);
      renderCodexStale(state.codex && state.codex.stale);
      renderCodexCredits(state.codex && state.codex.credits);
      renderAgy(state.agy);
      renderGrok(state.grok);
      renderMuse(state.muse);
      markSingleRowCards();
      fitAgyName();
      fitTitleNotes();
      fitPaceWarnings();
      fitResetClocks();
      renderHistoryLoadError(state.historyError);
      if (noteIcon && !noteIcon.getClientRects().length) showNote(null);
      latestState = state;
      renderProjects(
        projectRange === "1d" ? state.projects
        : projectRange === "yesterday" ? state.projectsYesterday
        : projectRange === "7d" ? state.projects7d
        : projectRange === "30d" ? state.projects30d
        : projectRange === "all" ? state.projectsAll
        : state.projects
      );
      const rate = document.querySelector('[data-footer="rate"]');
      const status = document.querySelector('[data-footer="status"]');
      const serviceAlerts = document.querySelector('[data-footer="service-alerts"]');
      const install = document.querySelector('[data-action="install"]');
      if (rate) rate.textContent = state.footer.rate || t("rate_text", { value: "--" });
      if (status) status.textContent = state.footer.status || t("status_text", { value: "--" });
      renderPeriodTotal(state);
      if (install) install.dataset.visible = state.footer.showInstall === true ? "true" : "false";
      if (serviceAlerts) {
        const alerts = state.footer.serviceAlerts || [];
        serviceAlerts.replaceChildren(...alerts.slice(0, 2).map((alert) => {
          const item = document.createElement("div");
          item.className = "service-alert";
          item.textContent = alert;
          return item;
        }));
        serviceAlerts.hidden = alerts.length === 0;
      }
      updateTodayShare?.();
    };

    document.addEventListener("click", (event) => {
      const button = event.target.closest("[data-action]");
      if (!button) return;
      if (button.dataset.action === "open_sponsor") {
        event.preventDefault();
        window.webkit?.messageHandlers?.usage?.postMessage(JSON.stringify({ action: "open_sponsor" }));
        return;
      }
      if (button.dataset.action === "toggle-project-range") {
        projectRange = projectRange === "1d" ? "yesterday" : projectRange === "yesterday" ? "7d" : projectRange === "7d" ? "30d" : projectRange === "30d" ? "all" : "1d";
        button.textContent = projectRangeLabel(projectRange);
        if (latestState) {
          renderProjects(
            projectRange === "1d" ? latestState.projects
            : projectRange === "yesterday" ? latestState.projectsYesterday
            : projectRange === "7d" ? latestState.projects7d
            : projectRange === "30d" ? latestState.projects30d
            : projectRange === "all" ? latestState.projectsAll
            : latestState.projects
          );
          renderPeriodTotal(latestState);
          updateTodayShare?.();
          if (typeof window.usageRequestContentHeight === "function") {
            window.usageRequestContentHeight();
          }
        }
        return;
      }
      const bridge = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.usage;
      if (bridge && typeof bridge.postMessage === "function") {
        bridge.postMessage(button.dataset.action === "set_agy_quota_group"
          ? JSON.stringify({ action: button.dataset.action, group: button.dataset.group })
          : button.dataset.action);
      }
    });

    let cardDrag = null;

    document.addEventListener("pointerdown", (event) => {
      const card = event.target.closest('[data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]');
      if (!card || event.button !== 0 || event.target.closest(window.PanelHooks.pointerdownExcludeSelector)) return;
      cardDrag = { card, pointerId: event.pointerId, startY: event.clientY, dragging: false };
      card.setPointerCapture(event.pointerId);
    });

    document.addEventListener("pointermove", (event) => {
      if (!cardDrag || event.pointerId !== cardDrag.pointerId) return;
      if (!cardDrag.dragging) {
        if (Math.abs(event.clientY - cardDrag.startY) <= 4) return;
        cardDrag.dragging = true;
        cardDrag.card.classList.add("is-dragging");
        document.documentElement.classList.add("is-card-dragging");
      }
      event.preventDefault();
      const cards = [...document.querySelectorAll('[data-card="claude"], [data-card="codex"], [data-card="agy"], [data-card="grok"], [data-card="muse"]')]
        .filter((card) => card.offsetParent !== null);
      const target = cards.find((card) => card !== cardDrag.card && event.clientY < card.getBoundingClientRect().top + card.getBoundingClientRect().height / 2);
      if (target) target.parentElement.insertBefore(cardDrag.card, target);
      else {
        const projects = document.querySelector('[data-card="projects"]');
        if (projects) projects.parentElement.insertBefore(cardDrag.card, projects);
      }
    });

    function finishCardDrag(event) {
      if (!cardDrag || event.pointerId !== cardDrag.pointerId) return;
      const { card, dragging } = cardDrag;
      if (card.hasPointerCapture(event.pointerId)) card.releasePointerCapture(event.pointerId);
      card.classList.remove("is-dragging");
      document.documentElement.classList.remove("is-card-dragging");
      cardDrag = null;
      if (!dragging) return;
      const order = [...document.querySelectorAll('main.wrap > [data-card]')]
        .filter((item) => QUOTA_CARD_IDS.includes(item.dataset.card))
        .map((item) => item.dataset.card);
      const bridge = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.usage;
      if (bridge && typeof bridge.postMessage === "function") {
        bridge.postMessage(JSON.stringify({ action: "set_card_order", order }));
      }
    }

    document.addEventListener("pointerup", finishCardDrag);
    document.addEventListener("pointercancel", finishCardDrag);

    const updateTodayShare = mountTodayShare();

    window.usageApplyState({
      language: "en",
      claude: { session: {}, weekly: {} },
      codex: { session: {}, weekly: {} },
      agy: { session: {}, weekly: {}, groupName: "" },
      grok: { weekly: {} },
      muse: { session: {}, weekly: {} },
      cardOrder: ["claude", "codex", "agy", "grok", "muse"],
      hideAgy: true,
      hideGrok: true,
      hideMuse: true,
      projects: [],
      projectsYesterday: [],
      projects7d: [],
      projects30d: [],
      projectsAll: [],
      footer: { rate: "Rate: --", status: "Status: Loading", totalsReady: false, today: { tokensText: "0", costText: "$0.00" }, yesterday: { tokensText: "0", costText: "$0.00" }, serviceAlerts: [], showInstall: false }
    });
