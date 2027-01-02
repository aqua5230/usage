"""Display units shared by the report and its interactive charts."""

import json

TOKEN_UNITS = {
    "zh-TW": ((10**8, "億"), (10**4, "萬")),
    "zh-CN": ((10**8, "亿"), (10**4, "万")),
    "ja": ((10**8, "億"), (10**4, "万")),
    "ko": ((10**8, "억"), (10**4, "만")),
    "en": ((10**9, "B"), (10**6, "M"), (10**3, "K")),
}

TOKEN_COUNT_JS = r"""
  function reportTokenCount(value, lang) {
    const number = Math.max(0, Math.round(Number(value) || 0));
    const table = /* TOKEN UNITS */;
    const units = table[lang] || table.en;
    const separator = lang === 'zh-TW' || lang === 'zh-CN' ? ' ' : '';
    let larger = null;
    for (const [scale, unit] of units) {
      if (number >= scale) {
        const scaled = number / scale;
        const digits = scaled >= 100 ? 0 : 1;
        const pretty = scaled.toLocaleString('en-US', {maximumFractionDigits: digits});
        if (larger && Number(pretty.replaceAll(',', '')) * scale >= larger[0]) {
          return `1${separator}${larger[1]}`;
        }
        return pretty + separator + unit;
      }
      larger = [scale, unit];
    }
    return number.toLocaleString('en-US');
  }
""".replace("/* TOKEN UNITS */", json.dumps(TOKEN_UNITS, ensure_ascii=False))
