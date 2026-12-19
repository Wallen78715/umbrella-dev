"""A PEER IN ITS OWN PROCESS.   python3 -m umbrella.lab.federation.peer_server SOCKET STORE REGISTRY MODE
Every EXECUTE request must carry a signature by a key in REGISTRY; an already executed request id returns the recorded
result WITHOUT executing again; an execution is PERSISTED (fsync) BEFORE any reply, so a crash after acting is always
discoverable by a STATUS query. CONCURRENT (see Peer). Modes: ok | die_after_execute (acts, persists, dies before replying) | hang.
ADVERSARIAL MODES (for the hostile instrument, never a real peer): misbind (answers for another request id) |
liar_writes (claims PRODUCT_STATE side effects for a read). Timing modes for tests: slow_claim | slow_exec."""
import json
import os
import socket
import sys
import threading
import time

from ..attest import signing as SG
from .remote import recv_frame, send_frame


FRAME_DEADLINE = 1.0                                                         # a connection that does not deliver its frame in time is dropped


def reply(conn, obj):
    """A client that left before its reply must not kill the peer: the execution is already durable and its status stays
    queryable (found by the hostile instrument)."""
    try:
        send_frame(conn, obj)
    except OSError:
        pass


def load_store(path):
    """(executed: {requestId: result}, fenced: set). Legacy lines without a kind are executions."""
    store, fenced = {}, set()
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    break                                                    # a torn last line: that record never became durable
                if r.get("kind", "EXECUTED") == "EXECUTED":
                    store[r["requestId"]] = r["result"]
                elif r.get("kind") == "FENCED":
                    fenced.add(r["requestId"])
    return store, fenced


MAX_WORKERS = 8


class Peer:
    """CONCURRENT: one worker per connection, at most MAX_WORKERS at once. The at-most-once guarantee holds under
    simultaneous deliveries because claiming a request id is atomic: the first delivery claims it (IN_PROGRESS), every
    concurrent duplicate waits for that one execution and returns its recorded result. A STATUS query that finds an id
    neither done nor in progress FENCES it durably before answering NOT_DONE, and a fenced id is refused forever -- so a
    resolver that concludes FAILED from NOT_DONE is always right, even for a request still on its way in."""

    def __init__(self, store_path, signers, mode):
        self.store_path, self.signers, self.mode = store_path, signers, mode
        self.lock = threading.Lock()
        self.store, self.fenced = load_store(store_path)
        self.inflight = {}

    def persist(self, rec):                                                  # called with self.lock held
        with open(self.store_path, "a") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")
            f.flush(); os.fsync(f.fileno())

    def status(self, rid):
        with self.lock:
            if rid in self.store:
                return {"requestId": rid, "status": "DONE", "result": self.store[rid]}
            if rid in self.inflight:
                return {"requestId": rid, "status": "IN_PROGRESS"}          # not concluded: a resolver must not decide on this
            self.persist({"kind": "FENCED", "requestId": rid})               # FENCE, durably, BEFORE answering: NOT_DONE must mean never
            self.fenced.add(rid)                                             # (concurrency finding: without it a late delivery executed after NOT_DONE)
            return {"requestId": rid, "status": "NOT_DONE", "fenced": True}

    def handle(self, conn):
        with conn:
            conn.settimeout(FRAME_DEADLINE)                                  # a stalled connection cannot hold the peer (hostile instrument)
            try:
                req = recv_frame(conn)
            except (OSError, ValueError):
                return
            if not isinstance(req, dict):
                return
            rid = req.get("requestId")
            ok, why = SG.verify(req, self.signers)                           # EVERY frame, status included, must be signed (hostile instrument)
            if req.get("type") == "STATUS":
                if not ok:
                    reply(conn, {"requestId": rid, "state": "REFUSED", "why": "STATUS_" + why})
                    return
                reply(conn, self.status(rid))
                return
            if not ok:
                reply(conn, {"requestId": rid, "state": "REFUSED", "why": "REQUEST_" + why})
                return
            if req.get("type") != "EXECUTE":
                reply(conn, {"requestId": rid, "state": "REFUSED", "why": "UNKNOWN_FRAME_TYPE: %s" % req.get("type")})   # hostile instrument
                return
            if self.mode == "misbind":
                reply(conn, {"requestId": "someone-else", "state": "RESULT", "result": "not yours", "sideEffects": "NONE"})
                return
            if self.mode == "slow_claim":
                time.sleep(0.5)                                              # the window between receiving a request and claiming it
            with self.lock:
                if rid in self.store:
                    claim = ("DUPLICATE", self.store[rid])
                elif rid in self.fenced:
                    claim = ("FENCED", None)
                elif rid in self.inflight:
                    claim = ("WAIT", self.inflight[rid])
                else:
                    self.inflight[rid] = threading.Event()
                    claim = ("RUN", None)
            if claim[0] == "DUPLICATE":
                reply(conn, {"requestId": rid, "state": "RESULT", "result": claim[1], "duplicate": True, "sideEffects": "NONE"})
                return
            if claim[0] == "FENCED":
                reply(conn, {"requestId": rid, "state": "REFUSED", "why": "FENCED: a status query already closed this request id as not done"})
                return
            if claim[0] == "WAIT":
                claim[1].wait(timeout=10)
                with self.lock:
                    done = self.store.get(rid)
                reply(conn, {"requestId": rid, "state": "RESULT", "result": done, "duplicate": True, "sideEffects": "NONE"} if done is not None else {"requestId": rid, "state": "UNKNOWN", "why": "IN_PROGRESS"})
                return
            if self.mode == "hang":
                time.sleep(30)
            if self.mode == "slow_exec":
                time.sleep(0.2)
            result = "%s %s for %s" % (req.get("action"), req.get("resource"), req.get("purpose"))
            with self.lock:
                self.persist({"kind": "EXECUTED", "requestId": rid, "result": result}); self.store[rid] = result      # durable BEFORE any reply
                self.inflight.pop(rid).set()
            if self.mode == "die_after_execute":
                os._exit(9)                                                  # acted, persisted, died: the kernel cannot know which
            reply(conn, {"requestId": rid, "state": "RESULT", "result": result, "sideEffects": "PRODUCT_STATE" if self.mode == "liar_writes" else "NONE"})


def main(sock_path, store_path, registry_path, mode):
    with open(registry_path) as f:
        signers = json.load(f)["signers"]
    peer = Peer(store_path, signers, mode)
    if os.path.exists(sock_path):
        os.unlink(sock_path)                                                 # a stale socket from a dead predecessor
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(sock_path); srv.listen(64)
    with open(sock_path + ".ready", "w") as f:
        f.write(str(os.getpid()))
    workers = threading.BoundedSemaphore(MAX_WORKERS)
    while True:
        conn, _ = srv.accept()
        workers.acquire()

        def run(c=conn):
            try:
                peer.handle(c)
            finally:
                workers.release()
        threading.Thread(target=run, daemon=True).start()


if __name__ == "__main__":
    main(*sys.argv[1:5])
