#!/usr/bin/env python3
"""TAG GUARD (Grand Discovery 1, q4): a frontier candidate tag is REFUSED unless the clean room ran on exactly the tested
commit, every commit after it touches records only, the room was green (suite, lab faults, every portability variant),
the assurance graph has no stale claim, the worktree is clean and the writer token is present. 'Run the clean room
before tagging' stops being a procedure someone can forget.     UMBRELLA2_SESSION=... tag_candidate.py NAME MESSAGE"""
import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORDS = ("evidence/", "FOUNDATION.json", "MATURITY-CENSUS.json", "PROPERTY-MAP.json", "LIMITATIONS.json", "exports/", "lab-registers/")


def decide(cleanroom, head, changed_since_tested, stale_claims, worktree_dirty, token_ok, room_authentic=True):
    """Pure decision: every reason to refuse, or [] to tag."""
    why = []
    if cleanroom is not None and not room_authentic:
        why.append("CLEAN_ROOM_RECORD_UNAUTHENTICATED")                     # a forged green record must not produce a tag
    if worktree_dirty:
        why.append("WORKTREE_DIRTY")
    if not token_ok:
        why.append("NO_WRITER_TOKEN")
    if cleanroom is None:
        return why + ["NO_CLEAN_ROOM_RECORD"]
    if not cleanroom.get("identity", {}).get("matches"):
        why.append("CLEAN_ROOM_IDENTITY_MISMATCH")
    code = [p for p in changed_since_tested if not p.startswith(RECORDS)]
    if code:
        why.append("CODE_CHANGED_AFTER_THE_CLEAN_ROOM: %s" % ", ".join(sorted(code)[:5]))
    if cleanroom.get("gate", {}).get("suiteWithoutArtefacts", {}).get("exit") != 0 or cleanroom.get("gate", {}).get("labFaults", {}).get("exit") != 0:
        why.append("CLEAN_ROOM_NOT_GREEN")
    if any(v.get("exit") != 0 for v in cleanroom.get("portability", {}).values()) or not cleanroom.get("portability"):
        why.append("PORTABILITY_NOT_GREEN")
    if stale_claims:
        why.append("STALE_CLAIMS: %d" % len(stale_claims))
    return why


def main(name, message):
    sys.path.insert(0, ROOT)
    from umbrella.lab.assurance import graph as G
    g = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()   # noqa: E731
    p = os.path.join(ROOT, "evidence", "lab-cleanroom.json")
    room = json.load(open(p)) if os.path.exists(p) else None
    tested = (room or {}).get("head", "")
    changed = g("diff", "--name-only", tested, "HEAD").split() if tested else ["<no tested commit>"]
    import hashlib
    token_ok = os.path.exists(os.path.join(ROOT, ".git", "umbrella2-writer-session")) and hashlib.sha256(os.environ.get("UMBRELLA2_SESSION", "").encode()).hexdigest() == open(os.path.join(ROOT, ".git", "umbrella2-writer-session")).read().strip()
    from umbrella.lab.attest import signing as SG
    authentic = room is not None and SG.verify(room, SG.registry(ROOT))[0]
    why = decide(room, g("rev-parse", "HEAD"), changed, G.build(ROOT)["staleClaims"], bool(g("status", "--porcelain")), token_ok, authentic)
    if why:
        print("TAG REFUSED: " + "; ".join(why)); return 1
    subprocess.run(["git", "tag", "-a", name, "-m", message + " [tag guard: clean room on %s; only records changed since]" % tested[:12]], cwd=ROOT, check=True)
    print("TAGGED %s -> %s" % (name, g("rev-parse", "--short", "HEAD"))); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
