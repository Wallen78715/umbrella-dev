"""UMB-X LAB -- UI QA (experiment X-02, §101). Measures a rendered page; it never edits it.

Checks, per viewport and per colour scheme: horizontal overflow (anything wider than the viewport), WCAG 2.x text
contrast computed from the RENDERED colours (4.5:1 for normal text, 3:1 for large text), and basic accessibility
(html lang, every button has an accessible name). Needs a headless Chromium (playwright); without one it reports
UNAVAILABLE rather than passing.
"""
import os
import re

VIEWPORTS = ((320, 700), (390, 844), (768, 1024), (1280, 900))
SCHEMES = ("dark", "light")


def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(fg, bg):
    """WCAG 2.x contrast ratio between two sRGB colours, 1.0 .. 21.0."""
    a, b = luminance(fg), luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def parse_rgb(css):
    m = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)", css or "")
    if not m:
        return None, 0.0
    alpha = float(m.group(4)) if m.group(4) is not None else 1.0
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))), alpha


def blend(fg, alpha, bg):
    return tuple(round(alpha * f + (1 - alpha) * b) for f, b in zip(fg, bg))


PAGE_PROBE = """() => {
  const vw = document.documentElement.clientWidth, out = {overflow: [], texts: [], buttons: [], lang: document.documentElement.lang};
  if (document.documentElement.scrollWidth > vw + 1) out.overflow.push({el: 'document', width: document.documentElement.scrollWidth});
  const bgOf = (el) => { for (let e = el; e; e = e.parentElement) { const b = getComputedStyle(e).backgroundColor;
      if (b && b !== 'rgba(0, 0, 0, 0)' && b !== 'transparent') return b; } return getComputedStyle(document.body).backgroundColor; };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  while (walker.nextNode()) { const t = walker.currentNode; const el = t.parentElement;
    if (!el || !t.textContent.trim() || seen.has(el)) continue; seen.add(el);
    const cs = getComputedStyle(el); const r = el.getBoundingClientRect();
    if (r.width === 0 || cs.visibility === 'hidden' || cs.display === 'none') continue;
    if (r.right > vw + 1) out.overflow.push({el: el.tagName, text: t.textContent.trim().slice(0, 40), right: r.right});
    let op = 1; for (let e = el; e; e = e.parentElement) op *= parseFloat(getComputedStyle(e).opacity || 1);
    out.texts.push({text: t.textContent.trim().slice(0, 40), color: cs.fill && el.namespaceURI.includes('svg') ? cs.fill : cs.color,
                    opacity: op, bg: bgOf(el.closest('svg') || el), size: parseFloat(cs.fontSize), weight: parseInt(cs.fontWeight)}); }
  document.querySelectorAll('button').forEach(b => out.buttons.push((b.innerText || b.getAttribute('aria-label') || '').trim().length > 0));
  return out; }"""


def audit(html_path):
    """Run every check; returns {'state': PASS|FAIL|UNAVAILABLE, 'problems': [...], 'measured': n}."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"state": "UNAVAILABLE", "problems": ["no headless browser available"], "measured": 0}
    problems, measured = [], 0
    with sync_playwright() as p:
        b = p.chromium.launch()
        for scheme in SCHEMES:
            for w, h in VIEWPORTS:
                pg = b.new_page(viewport={"width": w, "height": h}, color_scheme=scheme)
                pg.goto("file://" + os.path.abspath(html_path))       # a relative path is not a URL
                pg.wait_for_timeout(250)
                r = pg.evaluate(PAGE_PROBE)
                measured += 1
                where = "%s %dpx" % (scheme, w)
                for o in r["overflow"]:
                    problems.append({"kind": "OVERFLOW", "where": where, "detail": o})
                if r["lang"] != "en":
                    problems.append({"kind": "LANG", "where": where, "detail": r["lang"]})
                if not all(r["buttons"]):
                    problems.append({"kind": "UNNAMED_BUTTON", "where": where, "detail": r["buttons"]})
                for t in r["texts"]:
                    fg, fa = parse_rgb(t["color"])
                    bg, _ = parse_rgb(t["bg"])
                    if fg is None or bg is None:
                        continue
                    ratio = contrast(blend(fg, fa * t["opacity"], bg), bg)
                    large = t["size"] >= 24 or (t["size"] >= 18.66 and t["weight"] >= 700)
                    need = 3.0 if large else 4.5
                    if ratio < need:
                        problems.append({"kind": "CONTRAST", "where": where, "detail": {
                            "text": t["text"], "ratio": round(ratio, 2), "needed": need, "size": t["size"]}})
                pg.close()
        b.close()
    return {"state": "PASS" if not problems else "FAIL", "problems": problems, "measured": measured}
