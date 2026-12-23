# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""The share window: a picture made for sharing, shown before it is saved, and full copies."""

from __future__ import annotations

import html

from usage_common.i18n import _t

_CONFIG_KEYS = (
    "share_file_saved",
    "share_file_failed",
    "share_saved",
    "share_save_failed",
    "share_copied",
    "share_copy_failed",
    "image_title",
    "image_quota",
    "image_quota_today",
    "image_quota_range",
    "image_projects",
    "mask_project",
    "quota_col_week",
    "quota_col_spent",
    "tokens",
)


def picture_config(lang: str) -> dict[str, str]:
    return {
        key: _t(lang, f"report_{key}", **({"n": "{n}"} if key == "mask_project" else {}))
        for key in _CONFIG_KEYS
    }


def render_share_dialog(lang: str) -> str:
    def text(key: str) -> str:
        return html.escape(_t(lang, f"report_share_{key}"))

    def copy_button(kind: str) -> str:
        return (
            f'<button class="share-action" type="button" data-share-file="{kind}">'
            f"<b>{text(f'{kind}_title')}</b><small>{text(f'{kind}_hint')}</small></button>"
        )

    return f"""<dialog class="share-dialog" data-share-dialog>
    <div class="share-modal">
      <button class="share-close" type="button" data-share-close aria-label="{text("close")}">×</button>
      <h2>{text("modal_title")}</h2>
      <div class="share-body">
        <div class="share-stage"><div data-share-preview></div></div>
        <div class="share-side">
          <label class="share-file-mask"><input type="checkbox" data-share-file-mask checked> {text("file_mask_toggle")}</label>
          <button class="share-primary" type="button" data-share-file="png">{text("save_image")}</button>
          <button class="share-secondary" type="button" data-share-file="copy">{text("copy_image")}</button>
          <p class="share-or">{text("full_data")}</p>
          {copy_button("html")}
          {copy_button("csv")}
          <div class="share-toast" data-share-toast role="status" aria-live="polite"></div>
        </div>
      </div>
    </div>
  </dialog>"""


# Runs after the quota and date scripts, inside the same <script> as REPORT_JS_TEMPLATE.
REPORT_SHARE_JS = r"""(() => {
  // On a phone the year scrolls sideways; hide a month name once its start is cut off.
  const heatmap = document.querySelector('.contribution-heatmap');
  function trimMonths() {
    const edge = heatmap.getBoundingClientRect().left + 20;
    heatmap.querySelectorAll('.contribution-months span').forEach((month) => {
      month.style.visibility = month.getBoundingClientRect().left < edge ? 'hidden' : '';
    });
  }
  if (heatmap) {
    heatmap.addEventListener('scroll', trimMonths, {passive: true});
    window.addEventListener('resize', trimMonths);
    trimMonths();
  }

  const preview = document.querySelector('[data-share-preview]');
  if (!preview) return;
  const text = shareConfig.sharePicture || {};
  const WIDTH = 1080;
  const LISTED_WORK = 5;
  const LISTED_PROJECTS = 5;
  let picture = null;

  function el(tag, className, ...children) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    item.append(...children);
    return item;
  }

  // Hidden names become numbers, the same number everywhere in the picture.
  function namer(hide) {
    const numbers = new Map();
    return (name) => {
      if (!hide) return name;
      if (!numbers.has(name)) numbers.set(name, numbers.size + 1);
      return String(text.mask_project).replace('{n}', String(numbers.get(name)));
    };
  }

  function sentence(show) {
    const node = document.querySelector('.filter-scope .narrative') || document.querySelector('.narrative');
    if (!node) return '';
    const copy = node.cloneNode(true);
    copy.querySelectorAll('[data-mask]').forEach((item) => { item.textContent = show(item.textContent.trim()); });
    return copy.textContent.trim();
  }

  function stats() {
    return Array.from(document.querySelectorAll('.cards .card')).slice(0, 3).map((card) => {
      const note = card.querySelector('i');
      return el('div', '', el('span', '', card.querySelector('span').textContent),
        el('b', '', card.querySelector('b').textContent),
        el('small', '', note ? note.textContent.trim().split('\n')[0] : ''));
    });
  }

  function heading(title, note) { return el('h3', '', title, el('small', '', note)); }

  function quotaRows(quota, show) {
    const {current} = quota;
    const {range} = current;
    const split = range.hasUse && !range.wholeWeek;
    const title = !split ? text.image_quota
      : range.column === shareConfig.quota.quota_col_today ? text.image_quota_today : text.image_quota_range;
    const label = (project) => show(quota.projectName(project));
    return [heading(title, text.quota_col_week), ...current.quotas.map((item) => (
      el('div', 'picture-quota', el('b', '', item.name),
        el('div', '', quota.quotaBar(item), quota.quotaLegend(item, label)),
        el('div', 'picture-total', el('strong', '', `${Math.round(item.used_pct)}%`),
          ...(split ? [el('small', '', `${range.column} ${quota.spentText(item)}`)] : [])))))];
  }

  function workRows(quota, show) {
    const {conversations, range} = quota.current;
    if (!conversations.length) return [];
    const title = String(shareConfig.quota.quota_conv_section).replace('{when}', range.when);
    return [heading(title, text.quota_col_spent), ...conversations.slice(0, LISTED_WORK).map((item) => {
      const [[main, spent]] = quota.sorted(item.shares);
      const name = quota.projectName(item.project_idx);
      const project = name === null ? shareConfig.quota.unattributed_projects : show(name);
      return el('div', 'picture-work', quota.dot(quota.projectColor(item.project_idx)),
        el('span', 'title', item.title || project), el('span', '', project),
        el('span', 'num', current(quota, main)), el('b', 'num', quota.percent(spent)));
    })];
  }

  function current(quota, index) { return quota.current.quotas[index].name; }

  // Without quota data the picture shows where the tokens went instead.
  function projectRows(show) {
    const rows = Array.from(document.querySelectorAll('.project-section .rank-line[data-project-index]'))
      .slice(0, LISTED_PROJECTS);
    if (!rows.length) return [];
    return [heading(text.image_projects, text.tokens), ...rows.map((row) => {
      const bar = el('i');
      const source = row.querySelector('.hbar');
      bar.style.width = source.style.width;
      bar.style.background = source.style.background;
      return el('div', 'picture-quota', el('b', '', show(row.querySelector('.name').textContent.trim())),
        el('div', '', el('div', 'quota-bar', bar)), el('div', 'picture-total', el('strong', '', row.querySelector('.tokens').textContent)));
    })];
  }

  function draw(hide) {
    const show = namer(hide);
    const period = document.querySelector('.eyebrow .nowrap');
    const quota = window.usageReportQuota && window.usageReportQuota.current ? window.usageReportQuota : null;
    return el('article', 'share-picture',
      el('div', 'picture-command', el('em', '', '$ usage report'), ' --period ',
        el('em', '', period ? period.textContent : '')),
      el('h2', '', text.image_title),
      el('p', 'picture-lead', sentence(show)),
      el('div', 'picture-stats', ...stats()),
      ...(quota ? quotaRows(quota, show) : projectRows(show)),
      // A list of hidden titles says nothing, so it only appears with names.
      ...(quota && !hide ? workRows(quota, show) : []),
      el('div', 'picture-foot', el('span', '', 'No cloud. No tracking. Just yours.'), el('span', '', 'getusage.app')));
  }

  function refresh() {
    picture = draw(Boolean(shareFileMask && shareFileMask.checked));
    preview.replaceChildren(picture);
    const scale = preview.clientWidth / WIDTH;
    picture.style.transform = `scale(${scale})`;
    preview.style.height = `${picture.offsetHeight * scale}px`;
  }

  async function toBlob() {
    if (!picture || !window.htmlToImage?.toBlob) throw new Error('html-to-image unavailable');
    const blob = await window.htmlToImage.toBlob(picture, {
      cacheBust: false, pixelRatio: 2, width: WIDTH, height: picture.offsetHeight, style: {transform: 'none'},
    });
    if (!blob) throw new Error('PNG export returned an empty blob');
    return blob;
  }

  async function save() {
    try {
      downloadBlob(await toBlob(), buildShareFilename('png'));
      showShareToast(text.share_saved);
    } catch (error) {
      console.error(error);
      showShareToast(text.share_save_failed);
    }
  }

  async function copy() {
    try {
      // Safari only allows this when the clipboard gets the pending picture right away.
      await navigator.clipboard.write([new ClipboardItem({'image/png': toBlob()})]);
      showShareToast(text.share_copied);
    } catch (error) {
      console.error(error);
      showShareToast(text.share_copy_failed);
    }
  }

  if (shareFileMask) shareFileMask.addEventListener('change', refresh);
  window.addEventListener('resize', () => { if (shareDialog && shareDialog.open) refresh(); });
  window.usageReportShare = {refresh, save, copy, draw};
})();
"""
