#!/usr/bin/env python3
"""OBSERVATORY 2.0 -- the Founder's portfolio cockpit (Order 02 §070-§072), DERIVED from docs/portfolio/*.json.
Counts, never slogans. Nothing on the page is typed in: regenerate it, never edit it."""
import html, json, math, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "docs", "portfolio")
FORBIDDEN = ("all systems", "fully secure", "100%", "guaranteed", "bulletproof", "production ready")


def load(name):
    with open(os.path.join(P, name)) as f:
        return json.load(f)


def model():
    reg = [load(os.path.join("registry", f)) for f in sorted(os.listdir(os.path.join(P, "registry"))) if f.endswith(".json")]
    projects = [m for m in reg if m["class"] != "AGENT"]
    here = [m for m in projects if m["source"]["class"] == "OBSERVED"]
    jobs = [load(os.path.join("jobs", f)) for f in sorted(os.listdir(os.path.join(P, "jobs"))) if f.startswith("JOB-")]
    return {"projects": projects, "here": here, "matrix": load("CONNECTION-MATRIX.json"), "queue": load("WORK-QUEUE.json"),
            "jobs": jobs, "experiments": load("EXPERIMENTS.json")["experiments"],
            "lions": [m for m in reg if "_LION_" in m["projectId"]]}


def canopy(m):
    """The one bold element: the umbrella arc, brains beneath it, every project on the rim."""
    brains = ["MIND", "WHITEBOXX", "CAPTAIN_MIND"]
    rim = [p for p in m["projects"] if p["projectId"] not in brains + ["UMBRELLA"]]
    W, H, cx, cy, r = 360, 250, 180, 205, 160
    out = ['<svg viewBox="0 0 %d %d" role="img" aria-labelledby="canopy-title"><title id="canopy-title">Umbrella and '
           'the portfolio beneath it: filled nodes are here and verified, hollow nodes are known but not here</title>' % (W, H),
           '<path d="M%d %d A%d %d 0 0 1 %d %d" class="arc"/>' % (cx - r, cy, r, r, cx + r, cy)]
    for i, p in enumerate(rim):
        a = math.pi * (0.06 + 0.88 * i / max(1, len(rim) - 1))
        x, y = cx - r * math.cos(a), cy - r * math.sin(a)
        out.append('<circle cx="%.1f" cy="%.1f" r="5" class="node %s"><title>%s</title></circle>' % (
            x, y, "here" if p["source"]["class"] == "OBSERVED" else "absent", html.escape(p["name"])))
    pos = {"MIND": (cx - 70, cy - 55), "WHITEBOXX": (cx + 70, cy - 55), "CAPTAIN_MIND": (cx, cy - 105)}
    links = [("MIND", "WHITEBOXX", "CONNECTED"), ("MIND", "CAPTAIN", "EXPERIMENTAL"), ("WHITEBOXX", "CAPTAIN", "EXPERIMENTAL")]
    for a, b, want in links:
        cell = m["matrix"].get(a, {}).get(b, {})
        if cell.get("state") == want and cell.get("evidence"):          # a ray only where a test stands behind it
            (x1, y1), (x2, y2) = pos[a], pos["CAPTAIN_MIND" if b == "CAPTAIN" else b]
            out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" class="ray %s"/>' % (x1, y1, x2, y2, want.lower()))
    for b, (x, y) in pos.items():
        out.append('<circle cx="%d" cy="%d" r="9" class="node brain"/><text x="%d" y="%d" class="lbl">%s</text>' % (
            x, y, x, y + 24, {"CAPTAIN_MIND": "Captain"}.get(b, b)))       # names as their owners write them
    out.append('<text x="%d" y="%d" class="lbl umb">Umbrella</text></svg>' % (cx, cy - r - 8))
    return "\n".join(out)


def page(m):
    n, here = len(m["projects"]), len(m["here"])
    decisions = m["queue"]["founder_decision"]
    connected = sorted({tuple(sorted((a, b))) for a, row in m["matrix"].items() for b, c in row.items()
                        if c["state"] == "CONNECTED" and a in ("MIND", "WHITEBOXX") and b in ("MIND", "WHITEBOXX")})
    blocked = [p["name"] for p in m["projects"] if any(b.startswith("ARTIFACT_MISSING") for b in p["blockers"])]
    esc = html.escape
    li = lambda items: "".join("<li>%s</li>" % esc(x) for x in items)
    jobs = "".join('<li><span class="job">%s</span> %s <span class="st">%s</span></li>' % (esc(j["jobId"]), esc(j["objective"][:90]),
                   esc(j["status"].replace("_", " ").lower())) for j in m["jobs"])
    exps = "".join('<li><span class="job">%s</span> %s <span class="st">%s</span></li>' % (esc(e["id"]), esc(e["name"][:90]),
                   esc(e["maturity"].replace("_", " ").lower())) for e in m["experiments"])
    body = """<main>
<header><h1>Umbrella portfolio</h1>
<p class="lede" data-count-here="{here}" data-count-projects="{n}">{here} of {n} projects are here and verified.
{blocked} are known but their files have not arrived. {dec} decisions are waiting on you.</p></header>
<figure class="canopy">{svg}<figcaption>Filled: here and verified. Hollow: known, not here. Lines: connections a test proves.</figcaption></figure>
<section><h2>Waiting on you</h2><ul class="list" data-count-decisions="{dec}">{decisions}</ul></section>
<section><h2>Connected, with proof</h2><p>{conn}</p></section>
<section><h2>Blocked until their files arrive</h2><p data-count-blocked="{blocked}">{blocked_names}</p></section>
<section><h2>Lions</h2><p data-count-lions="{lions}">{lions} lion roles recovered from Captain Mind's code. None is running yet, so none can take work.</p></section>
<section><h2>Jobs</h2><ul class="list">{jobs}</ul></section>
<section><h2>Experiments</h2><ul class="list">{exps}</ul></section>
<section><h2>Assurance</h2><p>Independent review has not started. Everything here is tested by its builder, which is not independent assurance.</p></section>
<footer>Derived from the portfolio registry. Numbers are counts of recorded evidence, not judgments. Regenerate; never edit.</footer>
</main>""".format(here=here, n=n, blocked=len(blocked), dec=len(decisions), svg=canopy(m),
                  decisions=li(d["item"] for d in decisions), conn=esc(", ".join("%s and %s" % c for c in connected) or "none"),
                  blocked_names=esc(", ".join(blocked)), lions=len(m["lions"]), jobs=jobs, exps=exps)
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><title>Umbrella portfolio</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Instrument+Serif&family=Inter:wght@400;600&display=swap" rel="stylesheet">
<style>
:root{--bg:#EEF2F6;--ink:#13233A;--muted:#51647A;--line:#C9D3DE;--gold:#B7862A;--gold-text:#7A5810;--coral-text:#B0342A;--violet:#6B4FD8;--panel:#E3E9F0;
--serif:"Instrument Serif",Georgia,"Times New Roman",serif;--sans:Inter,system-ui,-apple-system,"Segoe UI",sans-serif;
box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0E1A2B;--ink:#E8EEF5;--muted:#A9B8C8;--line:#2A3D57;--gold:#E0B25C;--gold-text:#E0B25C;--coral-text:#FF8A7A;--violet:#B69CFF;--panel:#1A2E49}}
:root[data-theme="dark"]{--bg:#0E1A2B;--ink:#E8EEF5;--muted:#A9B8C8;--line:#2A3D57;--gold:#E0B25C;--gold-text:#E0B25C;--coral-text:#FF8A7A;--violet:#B69CFF;--panel:#1A2E49}
html{scroll-padding-top:env(safe-area-inset-top,0px)}*,*::before,*::after{box-sizing:inherit}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 var(--sans)}
main{max-width:44rem;margin:0 auto;padding:1.5rem 1.1rem 3rem}
h1{font:400 2.6rem/1.05 var(--serif);margin:.2rem 0 .6rem}h2{font:400 1.55rem/1.2 var(--serif);margin:2.2rem 0 .6rem}
.lede{font-size:1.1rem;max-width:36rem}figure{margin:1.6rem 0 0}svg{width:100%;height:auto;max-width:100%}
.arc{fill:none;stroke:var(--gold);stroke-width:2.5}.node.here{fill:var(--ink)}.node.absent{fill:none;stroke:var(--muted);stroke-width:1.5}
.node.brain{fill:var(--gold);stroke:var(--ink);stroke-width:1.5}.ray{stroke-width:2}.ray.connected{stroke:var(--ink)}.ray.experimental{stroke:var(--violet);stroke-dasharray:4 4}
.lbl{fill:var(--ink);font:600 12px var(--sans);text-anchor:middle}.umb{font:400 18px var(--serif)}
figcaption{color:var(--muted);font-size:.9rem;margin-top:.4rem}
.list{list-style:none;padding:0;margin:0}.list li{padding:.55rem 0;border-top:1px solid var(--line);overflow-wrap:anywhere}
.job{font-weight:600;margin-right:.35rem}.st{color:var(--gold-text);margin-left:.35rem;white-space:nowrap}
footer{margin-top:2.5rem;color:var(--muted);font-size:.9rem;border-top:1px solid var(--line);padding-top:1rem}
</style></head><body>""" + body + "</body></html>\n"


def visible_text(doc):
    """What a person (or a screen reader) is told: no CSS, no markup."""
    import re
    doc = re.sub(r"<style.*?</style>", " ", doc, flags=re.S)
    return re.sub(r"<[^>]+>", " ", doc)


def claim_law(doc):
    """§072: the page may state counts of recorded evidence, never an unsupported absolute."""
    low = visible_text(doc).lower()
    return [w for w in FORBIDDEN if w in low]


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "observatory", "portfolio.html")
    doc = page(model())
    bad = claim_law(doc)
    if bad:
        raise SystemExit("REFUSED: the page would make unsupported claims: %s" % bad)
    with open(out, "w") as f:
        f.write(doc)
    print("written", os.path.relpath(out, ROOT), len(doc), "bytes")
