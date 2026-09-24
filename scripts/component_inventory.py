#!/usr/bin/env python3
"""COMPONENT INVENTORY (§079-§080), mechanical: for every system present here, the modules its code imports that are
neither in Python's standard library nor part of the system itself. Nothing is listed by hand."""
import ast, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def third_party(tree_root, own_prefixes):
    found = {}
    for d, _, files in os.walk(tree_root):
        if "/.git" in d:
            continue
        for f in files:
            if not f.endswith(".py"):
                continue
            p = os.path.join(d, f)
            try:
                t = ast.parse(open(p, encoding="utf-8").read())
            except (SyntaxError, UnicodeDecodeError):
                continue
            for n in ast.walk(t):
                names = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                        ([n.module] if isinstance(n, ast.ImportFrom) and n.module and n.level == 0 else [])
                for name in names:
                    top = name.split(".")[0]
                    local = os.path.exists(os.path.join(tree_root, top)) or os.path.exists(os.path.join(tree_root, top + ".py"))
                    if top in sys.stdlib_module_names or top in own_prefixes or local:
                        continue
                    found.setdefault(top, set()).add(os.path.relpath(p, tree_root))
    return {k: sorted(v)[:5] + (["... %d more" % (len(v) - 5)] if len(v) > 5 else []) for k, v in sorted(found.items())}


def main(roots):
    out = {name: third_party(path, {"umbrella", "harness", "mutation", "reachability", "sitecustomize"})
           for name, path in roots.items()}
    with open(os.path.join(ROOT, "docs", "portfolio", "COMPONENTS.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    print(json.dumps({k: sorted(v) for k, v in out.items()}))


if __name__ == "__main__":
    main({"UMBRELLA": ROOT, "MIND": os.environ.get("UMBRELLA_MIND_ROOT", "/home/claude/frozen-systems/mind"),
          "WHITEBOXX": os.environ.get("UMBRELLA_WBX_ROOT", "/home/claude/frozen-systems/whiteboxx"),
          "CAPTAIN_MIND": os.environ.get("UMBRELLA_CAPTAIN_ROOT", "/home/claude/frozen-systems/captain_mind")})
