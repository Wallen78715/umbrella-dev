#!/usr/bin/env python3
"""KEY CUSTODY TOOL. The custody root's private key never enters the repository: UMBRELLA2_CUSTODY_KEY names its file.
  custody.py migrate               version-1 registry -> version-2 custody chain (the existing keys become ADD events)
  custody.py add PUBHEX REASON | retire KEYID REASON | revoke KEYID REASON
  custody.py rotate-root NEWKEYFILE REASON   the current root (UMBRELLA2_CUSTODY_KEY) hands custody to the key in NEWKEYFILE
  custody.py show                  signers in force, the head, and the root key id to publish out of band"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.attest import custody as CU, signing as SG  # noqa: E402
P = os.path.join(ROOT, "evidence", "EVIDENCE-SIGNERS.json")


def root_key():
    k = SG.load_private(os.environ.get("UMBRELLA2_CUSTODY_KEY"))
    if k[0] is None:
        raise SystemExit("REFUSED: no custody root key (UMBRELLA2_CUSTODY_KEY)")
    return k


def main(cmd, *args):
    with open(P) as f:
        reg = json.load(f)
    if cmd == "migrate":
        if reg.get("version") == 2:
            raise SystemExit("REFUSED: already a custody chain")
        rk = root_key(); new = CU.new_registry(rk[1])
        for kid, s in sorted(reg.get("signers", {}).items(), key=lambda kv: kv[1].get("since", "")):
            CU.append(new, "ADD", kid, rk, public_key=s["publicKey"], at=s.get("since"), reason="migrated from the version-1 registry (%s)" % s.get("kind", ""))
        reg = new
    elif cmd == "rotate-root":
        CU.rotate_root(reg, root_key(), SG.load_private(args[0]), reason=args[1])
    elif cmd in ("add", "retire", "revoke"):
        rk = root_key()
        if cmd == "add":
            CU.append(reg, "ADD", SG.key_id(args[0]), rk, public_key=args[0], reason=args[1])
        else:
            CU.append(reg, cmd.upper(), args[0], rk, reason=args[1])
    signers, head = CU.state(reg)
    if cmd != "show":
        with open(P, "w") as f:
            json.dump(reg, f, indent=1)
    print("custody GENESIS root (the out-of-band anchor): %s | root in force: %s | head: %d events, %s" % (head["rootKeyId"], head["currentRootKeyId"], head["count"], head["head"][:16]))
    for kid, s in signers.items():
        print("  %s %s since %s" % (kid, s["status"], s.get("since")))


if __name__ == "__main__":
    main(*sys.argv[1:])
