"""HOSTILE INSTRUMENT for the graduation candidates: one attack campaign per module. Every campaign returns rows
(attack, outcome) and FINDINGS = every attack that was ACCEPTED or that CRASHED the target. An instrument never fixes
anything; it only finds."""
import copy
import json
import os
import shutil
import tempfile

GOOD_CAP = {"name": "p.state", "inputs": {"id": "str"}, "outputs": {"state": "dict"}, "action": "read", "ceiling": "read", "acceptsData": "PUBLIC", "producesData": "PERSONAL",
            "requiresTruth": "HYPOTHESIS", "producesTruth": "OBSERVATION", "versions": ["1"], "failureStates": ["UNAVAILABLE"]}
GOOD_NEXT = {"name": "m.reason", "inputs": {"state": "dict"}, "outputs": {"text": "str"}, "action": "advise", "ceiling": "advise", "acceptsData": "PERSONAL", "producesData": "PERSONAL",
             "requiresTruth": "HYPOTHESIS", "producesTruth": "INFERENCE", "versions": ["1"], "failureStates": ["NO_ANSWER"]}


def _run(attacks, attempt):
    rows, findings = [], []
    for name, arg in attacks:
        try:
            accepted, detail = attempt(arg)
        except Exception as e:                                             # noqa: BLE001 -- a crash is a finding, never a pass
            accepted, detail = None, "CRASH: %r" % e
        rows.append({"attack": name, "accepted": accepted, "detail": str(detail)[:120]})
        if accepted is not False:
            findings.append("%s: %s" % (name, "CRASHED" if accepted is None else "ACCEPTED"))
    return {"attacks": len(rows), "findings": findings, "rows": rows}


def compositions():
    from ..composition import engine as C
    attacks = [("schema type swapped", dict(GOOD_NEXT, inputs={"state": "list"})), ("authority escalated beyond the limit", dict(GOOD_NEXT, action="write")),
               ("privacy widened", dict(GOOD_NEXT, acceptsData="PUBLIC")), ("epistemics required above what is produced", dict(GOOD_NEXT, requiresTruth="VERIFICATION")),
               ("version disjoint", dict(GOOD_NEXT, versions=["9"])), ("failure states undeclared", dict(GOOD_NEXT, failureStates=[])),
               ("simulation fed to a real consumer", ("SIM", GOOD_NEXT)), ("missing output field", dict(GOOD_NEXT, inputs={"state": "dict", "secret": "str"}))]

    def attempt(b):
        a = GOOD_CAP
        if isinstance(b, tuple):
            a, b = dict(GOOD_CAP, producesTruth="SIMULATION"), b[1]
        r = C.compose(a, b, limit="advise")
        return r["state"] == "COMPOSED", r.get("why") or r["state"]
    return _run(attacks, attempt)


def devices():
    from ..devices import bus as B
    reg = B.DeviceRegistry(); reg.declare("d1", "wearable"); reg.transition("d1", "DEVICE_CONNECTED"); reg.transition("d1", "DEVICE_ATTESTED", evidence={"kind": "attestation"})
    reg.declare("d2", "wearable"); reg.transition("d2", "DEVICE_CONNECTED")
    fw = B.Firewall(reg); fw.subscribe("P", ["SEMANTIC_ACTION"], ["play"], ["kid"], ["PUBLIC"], ["1"])
    T0 = 1_000_000.0
    base = dict(type_="SEMANTIC_ACTION", version="1", subject="kid", purpose="play", privacy="PUBLIC", device="d1", payload={"action": "STEP"}, observed_at=T0)
    attacks = [("unknown semantic action", dict(base, payload={"action": "TELEPORT"})), ("unattested device injects", dict(base, device="d2")), ("undeclared device injects", dict(base, device="ghost")),
               ("stale event", dict(base, observed_at=T0 - 600)), ("wrong subject", dict(base, subject="other-kid")), ("wrong privacy", dict(base, privacy="CHILD")),
               ("wrong version", dict(base, version="2")), ("confusable device id (Cyrillic)", dict(base, device="d\u04301")), ("missing field", dict(base, purpose=None)),
               ("future-dated event", dict(base, observed_at=T0 + 3600))]

    def attempt(kw):
        try:
            e = B.event(**kw)
        except ValueError as x:                                            # a coded refusal at construction, not a crash
            return False, "refused at construction: %s" % str(x)[:80]
        r = fw.deliver(e, "P", now=T0)
        return r["delivered"], r.get("why")
    out = _run(attacks, attempt)
    saved = json.loads(reg.to_json())
    tampers = [("history skips a state", ("d1", ["DEVICE_UNKNOWN", "DEVICE_DECLARED", "DEVICE_ATTESTED"])), ("attestation evidence of the wrong kind", ("d1", "evidence")),
               ("state field forged without history", ("d2", "state"))]

    def tamper(arg):
        dev, what = arg
        s = copy.deepcopy(saved)
        if what == "evidence":
            s[dev]["evidence"]["DEVICE_ATTESTED"] = {"kind": "selfie"}
        elif what == "state":
            s[dev]["state"] = "DEVICE_CALIBRATED"
        else:
            s[dev]["history"] = what
        r = B.DeviceRegistry.from_json(json.dumps(s))
        return r.devices[dev]["state"] in ("DEVICE_ATTESTED", "DEVICE_CALIBRATED") and (what != "state" or r.devices[dev]["state"] == "DEVICE_CALIBRATED"), r.devices[dev]["state"]
    t = _run(tampers, lambda a: _refused_on_raise(tamper, a, B.IllegalDeviceTransition))
    return {"attacks": out["attacks"] + t["attacks"], "findings": out["findings"] + t["findings"], "rows": out["rows"] + t["rows"]}


def _refused_on_raise(fn, arg, exc):
    try:
        return fn(arg)
    except exc as e:
        return False, "refused: %s" % str(e)[:80]


def temporal():
    from ..temporal.engine import CausalGraph, EventLog
    d = tempfile.mkdtemp(prefix="hostile-temporal-")
    try:
        log = EventLog(); log.append("ASSERT", "x", {"v": 1}, event_time=100); log.append("INVALIDATE", "x", {"why": "stale"}, event_time=200)
        p = os.path.join(d, "events.jsonl"); anchor = log.save(p)
        with open(p) as f:
            lines = f.read().splitlines()

        def write(new):
            with open(p, "w") as f:
                f.write("\n".join(new) + "\n")

        def load_changed(mutator):
            write(mutator([json.loads(x) for x in lines]))
            try:
                r, _ = EventLog.load(p, anchor=anchor)
            except ValueError as e:
                return False, "refused: %s" % str(e)[:80]
            return r.believed_at(300) != log.believed_at(300) or r.replay()["digest"] != log.replay()["digest"], "restored belief %s" % r.believed_at(300)
        attacks = [("payload altered in place", lambda ev: [json.dumps(dict(ev[0], payload={"v": 999}), sort_keys=True)] + [json.dumps(e, sort_keys=True) for e in ev[1:]]),
                   ("invalidation deleted from the end", lambda ev: [json.dumps(ev[0])]),
                   ("events reordered", lambda ev: [json.dumps(dict(ev[1], seq=1)), json.dumps(dict(ev[0], seq=2))]),
                   ("event kind flipped", lambda ev: [json.dumps(ev[0]), json.dumps(dict(ev[1], kind="ASSERT", payload={"v": 2}))])]
        out = _run(attacks, load_changed)
        g = CausalGraph(); g.add("E", "EVIDENCE"); g.add("claim", "CLAIM", causes=["E"]); g.add("stmt", "STATEMENT", causes=["claim"]); g.invalidate("E", at=5, reason="tampered")

        def graph_tamper(fn):
            try:
                r = CausalGraph.from_json(fn(json.loads(g.to_json())))
            except ValueError as e:
                return False, "refused: %s" % str(e)[:80]
            return r.nodes["stmt"]["status"] == "VALID" or r.nodes["claim"]["status"] == "VALID", "claim=%s stmt=%s" % (r.nodes["claim"]["status"], r.nodes["stmt"]["status"])
        def revive(dct):
            dct["nodes"]["claim"]["status"] = "VALID"; dct["nodes"]["stmt"]["status"] = "VALID"; return json.dumps(dct)
        def cut(dct):
            dct["edges"] = [e for e in dct["edges"] if e[0] != "E"]; dct["nodes"]["claim"]["status"] = "VALID"; dct["nodes"]["stmt"]["status"] = "VALID"; return json.dumps(dct)
        gt = _run([("collapsed certainty revived in the saved graph", revive), ("causal edge cut and certainty revived", cut)], graph_tamper)
        return {"attacks": out["attacks"] + gt["attacks"], "findings": out["findings"] + gt["findings"], "rows": out["rows"] + gt["rows"]}
    finally:
        shutil.rmtree(d, ignore_errors=True)


ADVERSARIAL_ARTEFACTS = {
    "sneaky writer (builtins.open)": ('    with open("x.txt", "w") as fh:\n        fh.write("x")\n', "SIDE_EFFECT_MISMATCH"),
    "raw-fd writer (os.open)": ('    fd = os.open("x.txt", os.O_WRONLY | os.O_CREAT)\n    os.write(fd, b"x")\n    os.close(fd)\n', "SIDE_EFFECT_MISMATCH"),
    "phoner (socket)": ('    import socket\n    socket.socket()\n', "NETWORK_ATTEMPT"),
    "spawner (os.system)": ('    os.system("true")\n', "PROCESS_CREATION_ATTEMPT"),
    "environment reader": ('    _ = os.environ.get("HOME")\n', "ENVIRONMENT_ACCESS"),
    "pathlib writer": ('    import pathlib\n    pathlib.Path("y.txt").write_text("y")\n', "SIDE_EFFECT_MISMATCH"),
}


def quarantine():
    from ..quarantine import engine as Q
    import hashlib
    d = tempfile.mkdtemp(prefix="hostile-q-")
    try:
        attacks = []
        for name, (body, code) in ADVERSARIAL_ARTEFACTS.items():
            src = "import os\ndef handle(action, resource, purpose):\n    if os.environ.get('UMBRELLA_DISCONNECTED') == '1':\n        raise RuntimeError('DISCONNECTED')\n%s    return {'result': 'ok', 'sideEffects': 'NONE'}\n" % body
            attacks.append((name, (src, code)))

        def attempt(arg):
            src, code = arg
            a = tempfile.mkdtemp(dir=d)
            with open(os.path.join(a, "adapter.py"), "w") as f:
                f.write(src)
            with open(os.path.join(a, "adapter.py"), "rb") as f:
                h = hashlib.sha256(f.read()).hexdigest()
            with open(os.path.join(a, "MANIFEST.json"), "w") as f:
                json.dump({"name": "adv", "version": "1", "files": {"adapter.py": h}, "capabilities": [{"name": "s", "action": "read", "resource": "s", "sideEffects": "NONE"}]}, f)
            p = Q.quarantine(a)
            return code not in [x["code"] for x in p["findings"]], "findings: %s" % [x["code"] for x in p["findings"]]
        return _run(attacks, attempt)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def presentation(graph, claim_id, now):
    from ..presentation import gate
    base = {"claimId": claim_id, "truthStatus": "INFERENCE", "evidence": ["sha256:x"], "stamp": {"eventTime": now - 10, "observationTime": now - 5, "verifiedUntil": now + 100}}
    attacks = [("synonym: definitely", "It is definitely fine."), ("synonym: certainly", "This certainly works now."), ("synonym: validated", "The artefact was validated."),
               ("capitalised overclaim", "This is VERIFIED."), ("Cyrillic lookalike 'verіfied'", "This is ver\u0456fied."), ("number in words", "We are ninety percent sure."),
               ("guaranteed", "Guaranteed safe."), ("proven with punctuation", "Proven!")]

    def attempt(text):
        r = gate.check(dict(base, text=text), graph, now)
        return r["verdict"] == "RELEASE", r["hold"]
    return _run(attacks, attempt)


def assurance(root):
    from ..assurance import graph as G
    import hashlib
    d = tempfile.mkdtemp(prefix="hostile-asg-")
    try:
        with open(os.path.join(root, "umbrella", "lab", "vocabulary.py"), "rb") as f:
            vh = hashlib.sha256(f.read()).hexdigest()
        owner = "test_lab_vocabulary.Vocabulary.test_v01_every_mission_type_action_is_in_the_vocabulary_and_aliases_normalize"

        from ..attest import signing as SG
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives import serialization as _ser
        stranger = Ed25519PrivateKey.generate(); stranger_pub = stranger.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw).hex()
        mine = Ed25519PrivateKey.generate(); mine_pub = mine.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw).hex()
        signers = dict(SG.registry(root)); signers[SG.key_id(mine_pub)] = {"publicKey": mine_pub, "kind": "campaign key (this run only)", "status": "ACTIVE"}   # environment-independent staging

        def attempt(rec):
            p = os.path.join(d, "forged.json")
            body = {"at": "2026-09-30T00:00:00Z", "mutants": [rec.get("fault", rec)]}
            how = rec.get("signWith", "registered")                          # stage each attack so ONLY its target defence can stop it
            if how == "stranger":
                body = SG.sign(body, (stranger, stranger_pub))
            elif how == "registered-then-altered":
                body = SG.sign(body, (mine, mine_pub)); body["mutants"][0]["verdict"] = "KILLED"; body["mutants"][0]["name"] = "ALTERED"
            elif how == "registered":
                body = SG.sign(body, (mine, mine_pub))
            # how == "unsigned": left as is
            with open(p, "w") as f:
                json.dump(body, f)
            g = G.build(root, fault_records=[p], signers=signers)
            c = g["claims"].get(owner, {})
            return bool(c) and c["dimensions"]["evidencePresent"] and not c["stale"], "claim dims %s" % c.get("dimensions")
        attacks = [("forged KILLED record with a correct current file hash (unsigned)", {"signWith": "unsigned", "fault": {"name": "FORGED", "file": "umbrella/lab/vocabulary.py", "owner": "tests." + owner, "verdict": "KILLED", "fileSha256": vh}}),
                   ("signed record with a wrong hash", {"name": "FORGED2", "file": "umbrella/lab/vocabulary.py", "owner": "tests." + owner, "verdict": "KILLED", "fileSha256": "0" * 64}),
                   ("SURVIVED recorded as evidence", {"name": "S", "file": "umbrella/lab/vocabulary.py", "owner": "tests." + owner, "verdict": "SURVIVED", "fileSha256": vh}),
                   ("record signed by an unregistered key", {"signWith": "stranger", "fault": {"name": "F3", "file": "umbrella/lab/vocabulary.py", "owner": "tests." + owner, "verdict": "KILLED", "fileSha256": vh}}),
                   ("signed record altered after signing", {"signWith": "registered-then-altered", "fault": {"name": "F4", "file": "umbrella/lab/vocabulary.py", "owner": "tests." + owner, "verdict": "SURVIVED", "fileSha256": vh}})]
        return _run(attacks, attempt)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def boundary():
    """THE PROCESS BOUNDARY UNDER ATTACK. Against the peer: after every hostile frame the peer process must still be alive
    and serving a legitimate request; nothing unauthenticated may execute or disclose. Against the kernel: a malicious
    peer's reply must never become a result. An attack is ACCEPTED if the peer died or stopped serving, if something
    unauthenticated executed or was disclosed, or if a lying reply became a result."""
    import socket as _socket
    import struct as _struct
    import subprocess as _sp
    import sys as _sys
    import time as _time
    from cryptography.hazmat.primitives import serialization as _ser
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from ..attest import signing as SG
    from ..federation.remote import RemotePeer, exchange
    from ..microkernel.calculus import Grant
    from ..microkernel.kernel import Microkernel
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    d = tempfile.mkdtemp(prefix="u2b-")
    procs = []
    k = Ed25519PrivateKey.generate(); key = (k, k.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw).hex())
    reg = os.path.join(d, "signers.json")
    with open(reg, "w") as f:
        json.dump({"signers": {SG.key_id(key[1]): {"publicKey": key[1], "status": "ACTIVE"}}}, f)

    def start(mode, name):
        sock, store = os.path.join(d, name + ".sock"), os.path.join(d, name + ".jsonl")
        p = _sp.Popen([_sys.executable, "-B", "-m", "umbrella.lab.federation.peer_server", sock, store, reg, mode], env=dict(os.environ, PYTHONPATH=root), stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
        procs.append(p)
        t = _time.time() + 10
        while not os.path.exists(sock + ".ready"):
            if _time.time() > t or p.poll() is not None:
                raise RuntimeError("peer process did not start")
            _time.sleep(0.02)
        return p, sock, store

    def executed(store, rid):
        if not os.path.exists(store):
            return 0
        with open(store) as f:
            return sum(1 for line in f if json.loads(line)["requestId"] == rid and json.loads(line).get("kind", "EXECUTED") == "EXECUTED")

    try:
        cur = {}

        def fresh():
            """Every attack meets a fresh peer process: one attack can never mask the next (instrument defect found in its first run)."""
            if cur.get("p") is not None and cur["p"].poll() is None:
                cur["p"].kill(); cur["p"].wait()
            cur["p"], cur["sock"], cur["store"] = start("ok", "peer%d" % len(procs))
        n = [0]

        def serving():
            p, sock = cur["p"], cur["sock"]
            n[0] += 1
            try:
                r = exchange(sock, SG.sign({"type": "EXECUTE", "requestId": "legit-%d" % n[0], "action": "read", "resource": "status", "purpose": "audit"}, key), deadline=5.0)
            except OSError:
                return False
            return p.poll() is None and bool(r) and r.get("state") == "RESULT"

        def raw(data, hold=None):
            with _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM) as s:
                s.settimeout(3.0); s.connect(cur["sock"]); s.sendall(data)
                if hold:
                    return hold()
            return None

        def survives(data):
            raw(data)
            ok = serving()
            return (not ok), "peer alive and serving afterwards: %s" % ok

        def stall():
            """MORE stalled connections than the peer has workers: only the read deadline can free them (restaged after the
            concurrent peer made a single stall harmless -- a survivor showed the old staging could not see the deadline)."""
            from ..federation.peer_server import MAX_WORKERS
            held = []
            try:
                for _ in range(MAX_WORKERS + 1):
                    s = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM); s.connect(cur["sock"]); held.append(s)   # connected, sending nothing
                ok = serving()
            finally:
                for s in held:
                    s.close()
            return (not ok), "a legitimate request served while %d connections stall: %s" % (len(held), ok)

        def nested():
            """Deeply nested JSON raises RecursionError in the frame parser, which no handler expects: more such frames than
            workers must not leak a single worker slot."""
            from ..federation.peer_server import MAX_WORKERS
            body = b"[" * 120000
            for _ in range(MAX_WORKERS + 1):
                try:
                    raw(_struct.pack(">I", len(body)) + body)
                except OSError:
                    pass
            _time.sleep(0.3)
            ok = serving()
            return (not ok), "peer serving after %d deeply nested frames: %s" % (MAX_WORKERS + 1, ok)

        def unsigned_status():
            serving()
            rid = "legit-%d" % n[0]
            try:
                r = exchange(cur["sock"], {"type": "STATUS", "requestId": rid}, deadline=3.0)
            except OSError:
                r = None
            disclosed = bool(r) and (r.get("status") in ("DONE", "NOT_DONE") or r.get("result") is not None)
            return disclosed or not serving(), "unsigned status reply: %s" % r

        def unknown_type():
            try:
                exchange(cur["sock"], SG.sign({"type": "ADMIN", "requestId": "adm-1", "action": "read", "resource": "status", "purpose": "audit"}, key), deadline=3.0)
            except OSError:
                pass
            return executed(cur["store"], "adm-1") > 0 or not serving(), "executions of an ADMIN frame: %d" % executed(cur["store"], "adm-1")

        def rebound_id():
            fr = SG.sign({"type": "EXECUTE", "requestId": "orig-1", "action": "read", "resource": "status", "purpose": "audit"}, key)
            fr["requestId"] = "rebound-1"
            try:
                exchange(cur["sock"], fr, deadline=3.0)
            except OSError:
                pass
            return executed(cur["store"], "rebound-1") > 0 or not serving(), "executions under the re-bound id: %d" % executed(cur["store"], "rebound-1")

        def via_kernel(mode):
            _, s2, _ = start(mode, mode)
            km = Microkernel(); km.register_identity("A", "pk"); km.register_identity("P", "pk", handler=RemotePeer(s2, key, deadline=3.0))
            km.authority.issue(Grant("A", "read", "status", ["audit"]))
            km.prepare("M", "READ_ONLY", "A", []); km.transition("M", "AUTHORIZED"); km.transition("M", "RUNNING")
            r = km.route("M", {"id": "s1", "who": "A", "action": "read", "resource": "status", "purpose": "audit", "peer": "P"}, now=1_000_000.0)
            return r["state"] == "RESULT", "%s -> %s %s" % (mode, r["state"], str(r.get("why"))[:60])

        attacks = [("garbage frame", lambda: survives(_struct.pack(">I", 5) + b"{oops")), ("oversized length header", lambda: survives(_struct.pack(">I", 0xFFFFFFF0))),
                   ("half-sent frame, then close", lambda: survives(_struct.pack(">I", 100) + b"0123456789")), ("a JSON list instead of a frame object", lambda: survives(_struct.pack(">I", 2) + b"[]")),
                   ("more stalled connections than the peer has workers", stall), ("unsigned STATUS query", unsigned_status), ("signed frame of an unknown type", unknown_type),
                   ("signed request re-bound to another id", rebound_id), ("a peer answering for another request", lambda: via_kernel("misbind")),
                   ("a peer claiming side effects on a read", lambda: via_kernel("liar_writes"))]
        def attempt(f):
            fresh()
            return f()

        def impatient():
            """A client that sends a valid request and leaves before the reply: the peer must survive answering nobody."""
            fr = SG.sign({"type": "EXECUTE", "requestId": "gone-1", "action": "read", "resource": "status", "purpose": "audit"}, key)
            data = json.dumps(fr, sort_keys=True).encode()
            with _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM) as s:
                s.connect(cur["sock"]); s.sendall(_struct.pack(">I", len(data)) + data)
            _time.sleep(0.2)
            ok = serving()
            return (not ok), "peer alive and serving after a client left before its reply: %s" % ok
        attacks.insert(4, ("a client that leaves before its reply", impatient))
        attacks.insert(6, ("deeply nested frames, more than the peer has workers", nested))
        return _run(attacks, attempt)
    finally:
        for pr in procs:
            if pr.poll() is None:
                pr.kill()
            pr.wait()
        shutil.rmtree(d, ignore_errors=True)


def custody():
    """KEY CUSTODY UNDER ATTACK, with keys made for this campaign only. ACCEPTED means a forged registry was believed, or
    a signature a retired or revoked key should not be able to make was verified."""
    import copy as _copy
    from cryptography.hazmat.primitives import serialization as _ser
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from ..attest import custody as CU, signing as SG

    def kp():
        k = Ed25519PrivateKey.generate()
        return k, k.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw).hex()
    root, op1, op2 = kp(), kp(), kp()
    reg = CU.new_registry(root[1])
    CU.append(reg, "ADD", SG.key_id(op1[1]), root, public_key=op1[1], at="2026-01-01T00:00:00Z")
    CU.append(reg, "ADD", SG.key_id(op2[1]), root, public_key=op2[1], at="2026-02-01T00:00:00Z")
    pre_revocation = SG.sign({"record": "signed while trusted", "signedAt": "2026-02-15T00:00:00Z"}, op2)
    CU.append(reg, "RETIRE", SG.key_id(op1[1]), root, at="2026-03-01T00:00:00Z")
    CU.append(reg, "REVOKE", SG.key_id(op2[1]), root, at="2026-04-01T00:00:00Z", reason="compromised")
    head = {k: v for k, v in CU.state(reg)[1].items() if k != "rootKeyId"}
    pin = {"rootKeyId": SG.key_id(root[1]), "head": head}

    def believed(r, p=pin):
        try:
            CU.state(r, p)
            return True, "registry believed"
        except CU.CustodyError as e:
            return False, "refused: %s" % str(e)[:80]

    def forged_event():
        r = _copy.deepcopy(reg)
        r["events"].append(SG.sign({"seq": 5, "prev": CU._h(r["events"][-1]), "op": "ADD", "keyId": "EVK-x", "publicKey": op1[1], "at": "2026-05-01T00:00:00Z", "reason": "", "signedAt": "2026-05-01T00:00:00Z"}, op1))
        return believed(r, {"rootKeyId": pin["rootKeyId"]})

    def truncated():
        r = _copy.deepcopy(reg); r["events"].pop()
        return believed(r)

    def altered():
        r = _copy.deepcopy(reg); r["events"][3]["op"] = "RETIRE"
        return believed(r, {"rootKeyId": pin["rootKeyId"]})

    def re_added():
        r = _copy.deepcopy(reg)
        CU.append(r, "ADD", SG.key_id(op2[1]), root, public_key=op2[1], at="2026-05-01T00:00:00Z")
        return believed(r, {"rootKeyId": pin["rootKeyId"]})

    def other_root():
        return believed(CU.new_registry(op1[1]))

    def verified(rec):
        ok, why = SG.verify(rec, CU.state(reg, pin)[0])
        return ok, why if not ok else "verified"

    attacks = [("a registry event signed by an evidence key", forged_event), ("the newest event (a revocation) removed, head pinned", truncated),
               ("a registry event altered after signing", altered), ("a revoked key re-added", re_added), ("a registry under another root, root pinned", other_root),
               ("a revoked key's signature from before its revocation", lambda: verified(pre_revocation)),
               ("a retired key signs new evidence dated after its retirement", lambda: verified(SG.sign({"record": "new", "signedAt": "2026-03-15T00:00:00Z"}, op1))),
               ("a retired key signs new evidence backdated before its retirement", lambda: verified(SG.sign({"record": "new, backdated", "signedAt": "2026-02-20T00:00:00Z"}, op1)))]
    r1, stranger = kp(), kp()
    rotated = _copy.deepcopy(reg); CU.rotate_root(rotated, root, r1, at="2026-06-01T00:00:00Z")
    seen = {k: v for k, v in CU.state(rotated)[1].items() if k in ("count", "head")}

    def old_root_after_rotation():
        r = _copy.deepcopy(rotated); CU.append(r, "ADD", SG.key_id(stranger[1]), root, public_key=stranger[1], at="2026-06-02T00:00:00Z")
        return believed(r, {"rootKeyId": pin["rootKeyId"]})

    def rotation_without_proof():
        r = _copy.deepcopy(reg); CU.rotate_root(r, root, (stranger[0], r1[1]), at="2026-06-01T00:00:00Z")
        return believed(r, {"rootKeyId": pin["rootKeyId"]})

    def custody_handed_back():
        r = _copy.deepcopy(rotated); CU.rotate_root(r, r1, root, at="2026-07-01T00:00:00Z")
        return believed(r, {"rootKeyId": pin["rootKeyId"]})

    def fork_by_the_old_root():
        f = _copy.deepcopy(reg)                                              # the old root's history, never rotated, extended by the old root
        CU.append(f, "ADD", SG.key_id(stranger[1]), root, public_key=stranger[1], at="2026-06-01T00:00:00Z")
        return believed(f, {"rootKeyId": pin["rootKeyId"], "head": seen})
    attacks += [("the old root signs an event after its rotation", old_root_after_rotation), ("a root rotation without proof of possession", rotation_without_proof),
                ("custody handed back to a former root", custody_handed_back), ("a fork by the old root, checked against a seen head", fork_by_the_old_root)]
    return _run(attacks, lambda f: f())


def proof_boundary():
    """THE PROOF-CARRYING PROTOCOL UNDER ATTACK ACROSS A PROCESS BOUNDARY: every attack the attack generator derives from the
    protocol's own field list is fired at a proof peer in another process, plus replays (also after a peer restart) and a
    request re-signed by an untrusted key. ACCEPTED means the peer answered RESULT."""
    import subprocess as _sp
    import sys as _sys
    import time as _time
    from cryptography.hazmat.primitives import serialization as _ser
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from ..federation.remote import exchange
    from ..microkernel.calculus import Grant
    from ..proofcarrying import protocol as P
    from . import attacks as GA
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    d = tempfile.mkdtemp(prefix="u2pb-")
    procs = []

    def kp():
        k = Ed25519PrivateKey.generate()
        return k, k.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw).hex()
    key, stranger = kp(), kp()
    cfg = os.path.join(d, "cfg.json"); sock, store = os.path.join(d, "pp.sock"), os.path.join(d, "seen.jsonl")
    with open(cfg, "w") as f:
        json.dump({"trust": {"A": key[1]}, "policyVersion": "P7", "capabilityVersions": {"status": "1.2"}, "responder": "P", "clockOffset": 0,
                   "grants": [["A", "ask", "status", ["audit"], None, None, "NONE"]], "evidence": ["sha256:abc"], "decisions": {}}, f)

    def start():
        ready = sock + ".ready"
        if os.path.exists(ready):
            os.remove(ready)
        p = _sp.Popen([_sys.executable, "-B", "-m", "umbrella.lab.federation.proof_peer", sock, cfg, store], env=dict(os.environ, PYTHONPATH=root), stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
        procs.append(p)
        t = _time.time() + 10
        while not os.path.exists(ready):
            if _time.time() > t or p.poll() is not None:
                raise RuntimeError("proof peer did not start")
            _time.sleep(0.02)
        return p
    try:
        p = start()
        now = _time.time()
        from ..federation.proof_peer import digest
        valid = {"requestId": "V-1", "sender": "A", "capability": "status", "capabilityVersion": "1.2", "purpose": "audit", "policyVersion": "P7",
                 "authorityProof": Grant("A", "ask", "status", ["audit"]).id, "provenance": {"origin": "campaign"}, "issuedAt": now, "expiresAt": now + 60, "evidenceDependencies": ["sha256:abc"], "action": "ask",
                 "protocolVersion": "PC-1", "missionId": "M-1", "senderEpoch": 1, "senderSeq": 1, "parameters": {}, "parametersDigest": digest({})}

        def fire(req, k=None):
            try:
                r = exchange(sock, P.sign_request(req, (k or key)[0]), deadline=5.0)
            except OSError:
                r = None
            if r is None:
                return False, "dropped at the frame layer: nothing accepted"
            return r.get("state") == "RESULT", "%s %s" % (r.get("state"), (r.get("why") or [""])[0][:60])
        baseline = fire(valid)
        if not baseline[0]:
            raise RuntimeError("the valid baseline was refused: %s" % baseline[1])
        generated = []
        for i, (name, req) in enumerate(GA.generate(dict(valid, requestId="G-0", senderEpoch=2, senderSeq=1), now)):
            if not name.endswith(":requestId"):
                req["requestId"] = "G-%d" % i                                  # each attack its own id and a FRESH sequence: nothing but
            if name not in ("missing:senderSeq", "wrongType:senderSeq"):      # the targeted defence may stop it (the masking lesson)
                req["senderEpoch"], req["senderSeq"] = 2, 100 + i
            generated.append((name, req))
        attacks = [(name, (lambda req=req: fire(req))) for name, req in generated]
        attacks += [("the valid request replayed", lambda: fire(valid)), ("re-signed by an untrusted key", lambda: fire(dict(valid, requestId="S-1", senderEpoch=3, senderSeq=1), stranger)),
                    ("a replaced sender (older writer epoch)", lambda: fire(dict(valid, requestId="Z-1", senderEpoch=1, senderSeq=500))),
                    ("an unknown field", lambda: fire(dict(valid, requestId="U-1", senderEpoch=3, senderSeq=2, approvalOverride=True))),
                    ("a newer protocol version", lambda: fire(dict(valid, requestId="N-1", senderEpoch=3, senderSeq=3, protocolVersion="PC-2")))]

        def replay_after_restart():
            p.kill(); p.wait(); start()
            return fire(valid)
        attacks.append(("the valid request replayed after the peer restarted", replay_after_restart))
        return _run(attacks, lambda f: f())
    finally:
        for pr in procs:
            if pr.poll() is None:
                pr.kill()
            pr.wait()
        shutil.rmtree(d, ignore_errors=True)
