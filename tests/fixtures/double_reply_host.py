"""TRANSPORT FIXTURE: answers every request with a stale reply AND the real reply in ONE write, the way a worker
waking from a stall answers a timed-out request and the next one together."""
import json
import sys

sys.path.insert(0, __file__.rsplit("/tests/", 1)[0])
from umbrella.canonical import digest  # noqa: E402

for line in sys.stdin:
    req = json.loads(line)
    real = {"answer": req["id"]}
    stale = {"id": req["id"] - 1, "ok": True, "result": {"stale": True}, "resultDigest": digest({"stale": True})}
    sys.stdout.write(json.dumps(stale) + "\n" + json.dumps({"id": req["id"], "ok": True, "result": real,
                                                             "resultDigest": digest(real)}) + "\n")
    sys.stdout.flush()
