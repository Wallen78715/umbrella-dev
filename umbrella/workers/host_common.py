"""The loop every worker host runs. Stdout carries protocol lines only; the frozen systems' own prints are diverted
to stderr so they can never be mistaken for a result."""
import json
import subprocess
import sys
import traceback

sys.path.insert(0, __file__.rsplit("/umbrella/", 1)[0])
from umbrella.canonical import digest  # noqa: E402

_OUT = sys.stdout
sys.stdout = sys.stderr          # anything the frozen code prints goes to stderr, never onto the wire


def send(obj):
    _OUT.write(json.dumps(obj) + "\n")
    _OUT.flush()


_cb = [0]


def callback(name, args):
    """Ask the orchestrator to do something while this call is in progress, and wait for the answer."""
    _cb[0] += 1
    cbid = _cb[0]
    send({"callback": name, "cbid": cbid, "args": args})
    line = sys.stdin.readline()
    if not line:
        raise RuntimeError("orchestrator went away during a callback")
    reply = json.loads(line)
    if reply.get("cbid") != cbid:
        raise RuntimeError("callback reply for another callback")
    if "error" in reply:
        raise RuntimeError(reply["error"])
    return reply["result"]


def git_identity(root):
    def g(*a):
        return subprocess.run(["git", *a], cwd=root, capture_output=True, text=True).stdout.strip()
    return {"commit": g("rev-parse", "HEAD"), "tree": g("rev-parse", "HEAD^{tree}"),
            "tracked_changes": len([ln for ln in g("status", "--porcelain", "--untracked-files=no").splitlines() if ln])}


def serve(ops):
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            req = json.loads(line)
            if not isinstance(req, dict) or not isinstance(req.get("id"), int):
                raise ValueError("not a request object")
        except ValueError:
            send({"id": None, "ok": False, "error": "MALFORMED_MESSAGE: refused, not executed"})
            continue                       # a malformed line is refused; it never takes the process down
        try:
            fn = ops.get(req.get("op"))
            if fn is None:
                raise KeyError("undeclared operation %r" % req.get("op"))
            result = fn(**req.get("args", {}))
            send({"id": req["id"], "ok": True, "result": result, "resultDigest": digest(result)})
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            send({"id": req["id"], "ok": False, "error": "%s: %s" % (type(e).__name__, e)})
