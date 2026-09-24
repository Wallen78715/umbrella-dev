"""UMBRELLA ORCHESTRATOR -- routes, coordinates, preserves provenance, enforces workflow structure.

    UMBRELLA IS NOT A FOURTH BRAIN.

It never answers a domain question, never decides authority, and never edits what a system returned. Every result
it emits carries the producing system's output VERBATIM with the digest the producing worker computed, and the
authority section is copied from WHITEBOXX and from nowhere else.

Invariants enforced here (each has an owning test and a mutant in tests/mutation.py):
  I-1  malformed, undeclared or version-mismatched messages are rejected before routing
  I-2  a messageId is accepted once, ever
  I-3  a capability must exist in a CONNECTED system's manifest and match the request type
  I-4  reasoning comes only from a REASONING system; authority only from an AUTHORITY system
  I-5  every MIND read passes the WHITEBOXX read gate first; READ_PERMITTED never becomes a write
  I-6  a protected action executes only inside WHITEBOXX's execute(), after a verified Founder confirmation
  I-7  a disconnected or unavailable system yields NOT_CONNECTED; it is never bypassed or simulated
  I-8  system output is carried verbatim; UMBRELLA derives no truth class and upgrades nothing
  I-9  every result names who asked, which system produced it, which candidate, which authority, what transformed it
  I-10 a session id is never authority: reads and protected requests need a request-bound capability proof (F-U7)
  I-11 MIND's protected writes are UMBRELLA_ENFORCED through one gateway; the capability secret is never ledgered
"""
import os
import time
import uuid

from . import manifests as M
from . import claims as CL
from . import session_capability as SC
from .adapters import MindAdapter, WhiteboxAdapter, NotConnected, ENFORCEMENT
from .canonical import digest
from .ledger import Ledger
from .protocol import PROTOCOL_VERSION, validate_inbound
from .rpc import WorkerProtocolError

OUTCOMES = ("ANSWERED", "DECLINED", "READ_REFUSED", "SESSION_OPENED", "SESSION_REFUSED", "CHALLENGE_ISSUED",
            "EXECUTED", "REFUSED", "NOT_EXECUTED", "FAILED", "UNKNOWN", "NOT_CONNECTED", "INCOMPATIBLE",
            "REJECTED", "NOT_CAPABLE", "HEALTH", "CAPABILITIES")


def authority_source_ok(adapter) -> bool:
    """Authority may come from a system whose manifest role is AUTHORITY, and from nothing else."""
    return adapter.manifest["role"] == "AUTHORITY"


def reasoning_source_ok(adapter) -> bool:
    """Reasoning may come from a system whose manifest role is REASONING, and from nothing else."""
    return adapter.manifest["role"] == "REASONING"


class Umbrella:
    def __init__(self, state_dir, *, mind_root, wbx_root, principals, mind_project="demo",
                 manifests=None, host_scripts=None, challenge_ttl=120.0, capability_ttl=900.0, timeout=60.0,
                 mesh=None, claim_valid_for=300.0, founder_public_key=None, founder_principal="founder"):
        os.makedirs(state_dir, exist_ok=True)
        self.state_dir = state_dir
        self.ledger = Ledger(os.path.join(state_dir, "ledger.jsonl"))
        man = manifests or {"MIND": M.get("MIND"), "WHITEBOXX": M.get("WHITEBOXX")}
        hs = host_scripts or {}
        for sid, m in man.items():
            v = M.validate_manifest(m)
            if v:
                raise ValueError("manifest for %s is not registrable: %s" % (sid, v))
        mind_home = os.path.join(state_dir, "mind-runtime")
        wbx_state = os.path.join(state_dir, "whiteboxx-adapter")
        os.makedirs(mind_home, exist_ok=True)
        os.makedirs(wbx_state, exist_ok=True)
        import json
        self._bridge_key = os.path.join(state_dir, "bridge.key")      # UMBRELLA signs claims it carries; 0600
        self.founder_public_key = founder_public_key   # R-02-004: PUBLIC key only; None = NOT_CONFIGURED
        self.founder_principal = founder_principal
        self.claim_valid_for = claim_valid_for
        self.systems = {
            "MIND": MindAdapter(man["MIND"], {"UMBRELLA_MIND_ROOT": mind_root, "MIND_WORKSTATION_HOME": mind_home,
                                              "UMBRELLA_MIND_PROJECT": mind_project},
                                host_script=hs.get("MIND"), timeout=timeout),
            "WHITEBOXX": WhiteboxAdapter(man["WHITEBOXX"], {"UMBRELLA_WBX_ROOT": wbx_root, "UMBRELLA_WBX_STATE": wbx_state,
                                                            "UMBRELLA_PRINCIPALS": json.dumps(principals),
                                                            "UMBRELLA_CHALLENGE_TTL": str(challenge_ttl),
                                                            "UMBRELLA_CAPABILITY_TTL": str(capability_ttl),
                                                            "UMBRELLA_BRIDGE_PUBLIC_KEY": CL.bridge_public_key(self._bridge_key)},
                                         host_script=hs.get("WHITEBOXX"), timeout=timeout),
        }
        self.mesh = mesh                 # optional UMBRELLA TRUST CORE: MIND routes are then also Trust Graph routes
        self._killed = {}                # §087 kill switches: system -> why; state is kept, the bridge is not used
        self.incident = None             # §088 incident mode: while open, only health and capability requests pass
        self._used_decisions = set()
        self._pending_payloads = {}      # challengeId -> action payload; also written to the ledger in full
        self._protected_outputs = {}     # ticket -> MIND output produced inside WHITEBOXX's execute()

    # ------------------------------------------------------------------------------------------ plug / unplug
    def connect(self, system_id):
        a = self.systems[system_id]
        if system_id in self._killed:
            r = {"state": "KILLED", "why": ["kill switch engaged: %s" % self._killed[system_id]["reason"],
                                            "restoring needs a signed Founder decision"]}
            self.ledger.append("SYSTEM_REFUSED_CONNECTION", system=system_id, detail=r)
            return r
        r = a.connect()
        etype = "SYSTEM_CONNECTED" if r["state"] == "CONNECTED" else "SYSTEM_REFUSED_CONNECTION"
        self.ledger.append(etype, system=system_id, candidate=a.candidate(), detail=r)
        return r

    def disconnect(self, system_id):
        r = self.systems[system_id].disconnect()
        self.ledger.append("SYSTEM_DISCONNECTED", system=system_id, detail=r)
        return r

    def _degraded_reasoning(self, env, a):
        """R-02-004: MIND answers while WHITEBOXX is down -- only on the Founder's signature, only as unverified advice."""
        from . import degraded as DG
        why = DG.refusal(env, whiteboxx_state=self.systems["WHITEBOXX"].state,
                         whiteboxx_killed="WHITEBOXX" in self._killed, founder_public_key=self.founder_public_key,
                         founder_principal=self.founder_principal)
        if why:
            self.ledger.append("DEGRADED_REFUSED", correlation_id=env["correlationId"], principal=env["principal"],
                               system="UMBRELLA", detail={"why": why})
            return self._result(env, "READ_REFUSED", reasons=why)
        thinker = self._require(a.system_id)             # MIND down: reasoning is unavailable, never synthesised
        answer, dg = thinker.ask(env["payload"]["question"]) if isinstance(env["payload"].get("question"), str) \
            else (None, None)
        if answer is None:
            return self._result(env, "REJECTED", reasons=["mind.ask needs a question string"])
        sr = self._system_result(thinker, answer, dg)
        understood = sr["output"].get("understood") is not False
        verdict = "ANSWERED_UNVERIFIED" if understood else "DECLINED_UNVERIFIED"
        self.ledger.append("DEGRADED_REASONING", correlation_id=env["correlationId"], principal=env["principal"],
                           system=thinker.system_id, candidate=thinker.candidate(),
                           detail={"outcome": verdict, "resultDigest": dg, "trust": "UNVERIFIED_ADVISORY",
                                   "whiteboxx": self.systems["WHITEBOXX"].state})
        return self._result(env, verdict, system_results=[sr], extra={
            "trust": "UNVERIFIED_ADVISORY",
            "verification": {"state": "UNAVAILABLE", "why": "WHITEBOXX is %s" % self.systems["WHITEBOXX"].state},
            "degradedAuthority": "FOUNDER_SIGNED_READ (R-02-004); no WHITEBOXX session was checked"})

    # ------------------------------------------------------------------------------------------ §087 / §088
    def kill_bridge(self, system_id, reason, actor):
        """TIGHTEN FAST: a bridge is disabled at once. Nothing the system owns is deleted."""
        self._killed[system_id] = {"reason": reason, "actor": actor, "at": time.time()}
        self.systems[system_id].disconnect()
        self.ledger.append("KILL_SWITCH", system=system_id, detail={"reason": reason, "actor": actor})
        return {"state": "KILLED"}

    def restore_bridge(self, system_id, decision, founder_public_key):
        """LOOSEN DELIBERATELY: only a signed Founder decision scoped to exactly this bridge restores it."""
        from .federation.decision import verify_decision
        if not decision:
            raise PermissionError("restore refused: no decision object")
        why = verify_decision(decision, founder_public_key, {"restoreBridge": system_id}, used=self._used_decisions)
        if why:
            raise PermissionError("restore refused: %s" % why)
        self._used_decisions.add(decision["decision"]["decisionId"])
        del self._killed[system_id]
        self.ledger.append("BRIDGE_RESTORED", system=system_id, detail={"decisionId": decision["decision"]["decisionId"]})
        return self.connect(system_id)

    def check_integrity(self):
        """If the evidence or a frozen system can no longer be trusted, open an incident and stop -- never continue
        silently. Returns the problems found."""
        problems = []
        disk = self.ledger.verify_disk()
        if disk:
            problems.append(disk)
        for sid, a in self.systems.items():
            problems += a.live_identity_violations()
        if problems and self.incident is None:
            self.incident = {"incidentId": "INC-" + uuid.uuid4().hex[:12], "problems": problems, "at": time.time()}
            if not disk:                               # never write onto evidence that is itself in doubt
                self.ledger.append("INCIDENT_OPENED", detail=self.incident)
        return problems

    def resolve_incident(self, decision, founder_public_key):
        from .federation.decision import verify_decision
        if self.incident is None:
            return None
        if not decision:
            raise PermissionError("incident stays open: no decision object")
        why = verify_decision(decision, founder_public_key, {"resolveIncident": self.incident["incidentId"]},
                              used=self._used_decisions)
        if why:
            raise PermissionError("incident stays open: %s" % why)
        self._used_decisions.add(decision["decision"]["decisionId"])
        closed, self.incident = self.incident, None
        return closed

    def shutdown(self):
        for a in self.systems.values():
            a.disconnect()

    # ------------------------------------------------------------------------------------------ entry point
    def handle(self, env):
        try:
            v = validate_inbound(env)
        except Exception as e:       # a message that crashes validation is malformed, not an error to propagate
            v = ["validation raised %s" % type(e).__name__]
        if v:
            self.ledger.append("MESSAGE_REJECTED", correlation_id=_safe(env, "correlationId"),
                               principal=_safe(env, "principal"), detail={"why": v, "messageId": _safe(env, "messageId")})
            return self._result(env, "REJECTED", reasons=v)
        if self.incident is not None and env["messageType"] not in ("HEALTH_REQUEST", "CAPABILITY_REQUEST"):
            return self._result(env, "REFUSED", reasons=["INCIDENT_MODE: %s; only health and capability requests are "
                                                         "served until the Founder resolves it" % self.incident["incidentId"]])
        if self.ledger.seen(env["messageId"]):
            self.ledger.append("MESSAGE_REJECTED", correlation_id=env["correlationId"], principal=env["principal"],
                               detail={"why": ["REPLAY: messageId already accepted"], "messageId": env["messageId"]})
            return self._result(env, "REJECTED", reasons=["REPLAY: messageId already accepted"])
        self.ledger.append("MESSAGE_ACCEPTED", correlation_id=env["correlationId"], principal=env["principal"],
                           detail={"messageId": env["messageId"], "messageType": env["messageType"],
                                   "capability": env["capability"], "payloadDigest": env["payloadDigest"]})
        route = {"SESSION_OPEN_REQUEST": self._session_open_request,
                 "SESSION_OPEN_CONFIRM": self._session_open_confirm,
                 "REASONING_REQUEST": self._reasoning,
                 "PROTECTED_ACTION_REQUEST": self._protected_request,
                 "PROTECTED_ACTION_CONFIRM": self._protected_confirm,
                 "HEALTH_REQUEST": self._health,
                 "CAPABILITY_REQUEST": self._capabilities}[env["messageType"]]
        try:
            return route(env)
        except NotConnected as e:
            self.ledger.append("SYSTEM_UNAVAILABLE", correlation_id=env["correlationId"], principal=env["principal"],
                               detail={"why": str(e)})
            return self._result(env, "NOT_CONNECTED", reasons=[str(e)])
        except WorkerProtocolError as e:
            return self._result(env, "FAILED", reasons=["worker protocol error: %s" % e])

    # ------------------------------------------------------------------------------------------ helpers
    def _require(self, system_id):
        a = self.systems[system_id]
        if a.state != "CONNECTED":
            raise NotConnected("%s is %s%s" % (system_id, a.state, (": " + a.why) if a.why else ""))
        return a

    def _capability(self, env, kinds):
        cid = env["capability"]
        for sid, a in self.systems.items():
            cap = a.manifest["capabilities"].get(cid)
            if cap is not None:
                if cap["kind"] not in kinds:
                    return None, None, "capability %r is %s, not usable for %s" % (cid, cap["kind"], env["messageType"])
                return a, cap, None
        return None, None, "capability %r is not declared by any registered system" % cid

    def _payload_fields(self, env, *names):
        missing = [n for n in names if n not in env["payload"]]
        return missing

    def _result(self, env, outcome, *, reasons=(), system_results=(), authority=None, extra=None):
        ok_env = isinstance(env, dict)
        ev = self.ledger.events(_safe(env, "correlationId")) if ok_env and _safe(env, "correlationId") else []
        res = {"protocolVersion": PROTOCOL_VERSION, "messageId": uuid.uuid4().hex,
               "correlationId": _safe(env, "correlationId"), "causationId": _safe(env, "messageId"),
               "timestamp": time.time(), "sourceSystem": "UMBRELLA", "destinationSystem": _safe(env, "sourceSystem"),
               "messageType": "CHALLENGE" if outcome == "CHALLENGE_ISSUED" else "RESULT",
               "principal": _safe(env, "principal"), "outcome": outcome, "reasons": list(reasons),
               "systemResults": list(system_results), "authority": authority,
               "provenance": {"requestedBy": _safe(env, "principal"),
                              "producedBy": [{"system": s["system"], "candidate": s["candidate"]} for s in system_results],
                              "authorityBy": ({"system": authority["authoritySystem"], "candidate": authority["candidate"],
                                               "decision": authority["decision"]} if authority else None),
                              "transformations": [t for s in system_results for t in s.get("transformations", [])]
                              + ["wrapped verbatim in an UMBRELLA RESULT envelope"]},
               "evidenceRefs": [e["hash"] for e in ev]}
        if extra:
            res.update(extra)
        return res

    def _system_result(self, adapter, result, rdigest):
        if result.get("system") != adapter.system_id:
            raise WorkerProtocolError("worker for %s returned a result claiming to be from %r"
                                      % (adapter.system_id, result.get("system")))
        if result.get("candidate") != adapter.candidate():
            raise WorkerProtocolError("result candidate %r is not the pinned candidate" % result.get("candidate"))
        return dict(result, resultDigest=rdigest)      # the worker's result, verbatim, with the worker's digest

    def _mesh_refusal(self, env, capability):
        """With a Trust Core attached, a MIND route must also be ACTIVE in the Trust Graph and MIND not ISOLATED.
        This only ever tightens the Phase 1A chain; it never grants anything."""
        if self.mesh is None:
            return None
        from .mesh.core_client import CoreUnavailable
        try:
            why = self.mesh.route_permits("FOUNDER_CHANNEL", "MIND", capability)
        except CoreUnavailable as e:        # the MIND arm never degrades: no Trust Graph, no MIND (Founder directive)
            why = ["CORE_UNAVAILABLE: the Trust Graph cannot be consulted, so the MIND arm fails closed (%s)" % e]
        if why:
            self.ledger.append("PROTECTED_REFUSED", correlation_id=env["correlationId"], principal=env["principal"],
                               system="UMBRELLA_TRUST_CORE", detail={"why": why})
        return why or None

    def _authority(self, adapter, decision):
        if not authority_source_ok(adapter):
            raise WorkerProtocolError("%s is not an authority system; its output cannot carry authority"
                                      % adapter.system_id)
        return decision

    # ------------------------------------------------------------------------------------------ sessions
    def _session_open_request(self, env):
        missing = self._payload_fields(env, "workspace", "scope")
        if missing or not isinstance(env["payload"].get("scope"), list):
            return self._result(env, "REJECTED", reasons=["payload needs workspace and a scope list"])
        wbx = self._require("WHITEBOXX")
        for cid in env["payload"]["scope"]:
            if not any(cid in a.manifest["capabilities"] for a in self.systems.values()):
                return self._result(env, "NOT_CAPABLE", reasons=["scope names undeclared capability %r" % cid])
        r, _ = wbx.session_challenge(env["principal"], env["payload"]["workspace"], env["payload"]["scope"])
        auth = self._authority(wbx, r)
        if r["decision"] != "CHALLENGE":
            self.ledger.append("SESSION_REFUSED", correlation_id=env["correlationId"], principal=env["principal"],
                               system="WHITEBOXX", candidate=wbx.candidate(), detail=r)
            return self._result(env, "SESSION_REFUSED", reasons=r["why"], authority=auth)
        self.ledger.append("SESSION_CHALLENGE_ISSUED", correlation_id=env["correlationId"], principal=env["principal"],
                           system="WHITEBOXX", candidate=wbx.candidate(), detail={"challenge": r["challenge"]})
        return self._result(env, "CHALLENGE_ISSUED", extra={"challenge": r["challenge"]})

    def _session_open_confirm(self, env):
        if self._payload_fields(env, "challengeId", "signer", "signature"):
            return self._result(env, "REJECTED", reasons=["payload needs challengeId, signer, signature"])
        wbx = self._require("WHITEBOXX")
        p = env["payload"]
        r, _ = wbx.session_confirm(p["challengeId"], p["signer"], p["signature"])
        secret = r.pop("sessionCapability", None)         # returned once to the requester; never ledgered
        auth = self._authority(wbx, r)
        if r["decision"] != "SESSION_OPENED":
            self.ledger.append("SESSION_REFUSED", correlation_id=env["correlationId"], principal=env["principal"],
                               system="WHITEBOXX", candidate=wbx.candidate(), detail=r)
            return self._result(env, "SESSION_REFUSED", reasons=r["why"], authority=auth)
        self.ledger.append("SESSION_OPENED", correlation_id=env["correlationId"], principal=env["principal"],
                           system="WHITEBOXX", candidate=wbx.candidate(), detail=r)
        return self._result(env, "SESSION_OPENED", authority=auth,
                            extra={"session": r["session"], "sessionCapability": secret,
                                   "capabilityId": r["capabilityId"], "capabilityExpiresAt": r["capabilityExpiresAt"]})

    # ------------------------------------------------------------------------------------------ reasoning
    def _reasoning(self, env):
        a, cap, why = self._capability(env, ("READ",))
        if why:
            return self._result(env, "NOT_CAPABLE", reasons=[why])
        if not reasoning_source_ok(a):
            return self._result(env, "NOT_CAPABLE", reasons=["%s is not a reasoning system" % a.system_id])
        mesh_why = self._mesh_refusal(env, env["capability"])
        if mesh_why:
            return self._result(env, "READ_REFUSED", reasons=mesh_why)
        if "workspace" not in env["payload"]:
            return self._result(env, "REJECTED", reasons=["payload needs workspace"])
        if "degradedAuthorization" in env["payload"]:
            return self._degraded_reasoning(env, a)
        wbx = self._require("WHITEBOXX")
        mind = self._require(a.system_id)
        gate, _ = wbx.read_gate(env["session"], env["principal"], env["payload"]["workspace"], [env["capability"]],
                                SC.binding(env), env["sessionProof"])
        auth = self._authority(wbx, gate)
        if gate["decision"] != "READ_PERMITTED":
            self.ledger.append("READ_REFUSED", correlation_id=env["correlationId"], principal=env["principal"],
                               system="WHITEBOXX", candidate=wbx.candidate(), detail=gate)
            return self._result(env, "READ_REFUSED", reasons=gate["why"], authority=auth)
        if env["capability"] == "mind.ask":
            if not isinstance(env["payload"].get("question"), str):
                return self._result(env, "REJECTED", reasons=["mind.ask needs a question string"], authority=auth)
            out, d = mind.ask(env["payload"]["question"])
        else:
            if not isinstance(env["payload"].get("kind"), str) or not isinstance(env["payload"].get("args", {}), dict):
                return self._result(env, "REJECTED", reasons=["mind.report needs a kind and an args object"],
                                    authority=auth)
            try:
                out, d = mind.report(env["payload"]["kind"], env["payload"].get("args", {}))
            except ValueError as e:
                return self._result(env, "NOT_CAPABLE", reasons=[str(e)], authority=auth)
        sr = self._system_result(mind, out, d)
        declined = sr["operation"] == "mind.ask" and sr["output"].get("understood") is False
        outcome = "DECLINED" if declined else "ANSWERED"
        self.ledger.append("REASONING_RESULT", correlation_id=env["correlationId"], principal=env["principal"],
                           system=mind.system_id, candidate=mind.candidate(),
                           detail={"outcome": outcome, "resultDigest": d, "operation": sr["operation"],
                                   "readGate": gate["decision"]})
        extra = None
        if env["payload"].get("withVerification") is True:
            # SYNERGY: MIND reasons, WHITEBOXX adjudicates provenance and currentness of the claim, the Founder
            # decides. The three are returned side by side and never merged; Captain is not connected.
            claim = CL.make_claim(sr, correlation_id=env["correlationId"], principal=env["principal"],
                                  valid_for=self.claim_valid_for, key_path=self._bridge_key, asserted_at=time.time())
            self.ledger.append("CLAIM_ISSUED", correlation_id=env["correlationId"], principal=env["principal"],
                               system="UMBRELLA", detail={"claimId": claim["claimId"], "resultDigest": d,
                                                          "producer": sr["system"]})
            verdict, _ = wbx.verify_claim(claim)
            verdict = self._authority(wbx, verdict)
            self.ledger.append("CLAIM_VERDICT", correlation_id=env["correlationId"], principal=env["principal"],
                               system="WHITEBOXX", candidate=wbx.candidate(),
                               detail={"claimId": claim["claimId"], "verdict": verdict["verdict"],
                                       "currentness": verdict.get("currentness"),
                                       "mayMintAuthority": verdict.get("mayMintAuthority")})
            extra = {"claim": claim, "verification": verdict,
                     "captain": "NOT_CONNECTED -- no frozen artefact or interface contract exists"}
        return self._result(env, outcome, system_results=[sr], authority=auth, extra=extra)

    # ------------------------------------------------------------------------------------------ protected
    def _protected_request(self, env):
        a, cap, why = self._capability(env, ("PROTECTED_WRITE",))
        if why:
            return self._result(env, "NOT_CAPABLE", reasons=[why])
        mesh_why = self._mesh_refusal(env, env["capability"])
        if mesh_why:
            return self._result(env, "REFUSED", reasons=mesh_why)
        if self._payload_fields(env, "workspace", "target", "actionPayload") or \
                not isinstance(env["payload"].get("actionPayload"), dict):
            return self._result(env, "REJECTED", reasons=["payload needs workspace, target, actionPayload object"])
        wbx = self._require("WHITEBOXX")
        self._require(a.system_id)
        p = env["payload"]
        r, _ = wbx.protected_challenge(env["session"], env["principal"], p["workspace"], env["capability"],
                                       p["target"], [env["capability"]], digest(p["actionPayload"]),
                                       SC.binding(env), env["sessionProof"])
        auth = self._authority(wbx, r)
        if r["decision"] != "CHALLENGE":
            self.ledger.append("PROTECTED_REFUSED", correlation_id=env["correlationId"], principal=env["principal"],
                               system="WHITEBOXX", candidate=wbx.candidate(), detail=r)
            return self._result(env, "REFUSED", reasons=r["why"], authority=auth)
        c = r["challenge"]
        self._pending_payloads[c["challengeId"]] = p["actionPayload"]
        self.ledger.append("PROTECTED_CHALLENGE_ISSUED", correlation_id=env["correlationId"], principal=env["principal"],
                           system="WHITEBOXX", candidate=wbx.candidate(),
                           detail={"challenge": c, "actionPayload": p["actionPayload"]})
        return self._result(env, "CHALLENGE_ISSUED", extra={"challenge": c})

    def _on_callback(self, name, args, grant):
        if name != "mind_write":
            raise PermissionError("undeclared callback %r" % name)
        mind = self.systems["MIND"]
        out, d = mind.execute_protected(grant, args["action"], args["payload"])
        sr = self._system_result(mind, out, d)
        self._protected_outputs[args["ticket"]] = sr
        refused = isinstance(sr["output"], dict) and "refused" in sr["output"]
        return {"state": "REFUSED" if refused else "SUCCEEDED"}

    def _protected_confirm(self, env):
        if self._payload_fields(env, "challengeId", "signer", "signature"):
            return self._result(env, "REJECTED", reasons=["payload needs challengeId, signer, signature"])
        wbx = self._require("WHITEBOXX")
        p = env["payload"]
        payload = self._pending_payloads.get(p["challengeId"])
        if payload is None:
            return self._result(env, "REFUSED", reasons=["no pending protected action for that challenge"])
        pending_cap = next((e["detail"]["challenge"]["action"] for e in reversed(self.ledger.events())
                            if e["type"] == "PROTECTED_CHALLENGE_ISSUED"
                            and e["detail"]["challenge"]["challengeId"] == p["challengeId"]), None)
        mesh_why = self._mesh_refusal(env, pending_cap)       # the route may be revoked while the Founder decides
        if mesh_why:
            return self._result(env, "REFUSED", reasons=mesh_why)
        mind_ok = self.systems["MIND"].state == "CONNECTED"
        r, _ = wbx.protected_confirm(p["challengeId"], p["signer"], p["signature"], payload, mind_ok, self._on_callback)
        auth = self._authority(wbx, r)
        self._pending_payloads.pop(p["challengeId"], None)
        if r["decision"] != "EXECUTE_RETURNED":
            self.ledger.append("PROTECTED_REFUSED", correlation_id=env["correlationId"], principal=env["principal"],
                               system="WHITEBOXX", candidate=wbx.candidate(), detail=r)
            return self._result(env, "REFUSED", reasons=r["why"], authority=auth)
        srs = [self._protected_outputs.pop(r["ticket"])] if r.get("ticket") in self._protected_outputs else []
        state = r["whiteboxxResult"]["state"]
        outcome = {"SUCCEEDED": "EXECUTED", "PARTIAL": "EXECUTED", "DEGRADED": "EXECUTED", "REFUSED": "REFUSED",
                   "NOT_EXECUTED": "NOT_EXECUTED", "FAILED": "FAILED", "TIMED_OUT": "FAILED"}.get(state, "UNKNOWN")
        self.ledger.append("PROTECTED_RESULT", correlation_id=env["correlationId"], principal=env["principal"],
                           system="WHITEBOXX", candidate=wbx.candidate(),
                           detail={"outcome": outcome, "whiteboxxState": state, "envelopeId": r["envelopeId"],
                                   "confirmationStatus": r["confirmationStatus"], "ticket": r["ticket"],
                                   "mindResultDigest": srs[0]["resultDigest"] if srs else None})
        return self._result(env, outcome, system_results=srs, authority=auth, extra={"enforcement": ENFORCEMENT},
                            reasons=([] if outcome == "EXECUTED" else
                                     ["WHITEBOXX result state %s" % state]
                                     + list(r["whiteboxxResult"].get("why_not", []))
                                     + ([r["whiteboxxResult"]["why"]] if "why" in r["whiteboxxResult"] else [])
                                     + ([r["whiteboxxResult"]["detail"]["error"]]
                                        if isinstance(r["whiteboxxResult"].get("detail"), dict)
                                        and "error" in r["whiteboxxResult"]["detail"] else [])))

    # ------------------------------------------------------------------------------------------ meta
    def _health(self, env):
        h = {sid: {"state": a.state, "why": a.why, "pinnedCandidate": a.candidate(),
                   "runningCandidate": (a.identity or {}).get("commit")} for sid, a in self.systems.items()}
        self.ledger.append("HEALTH", correlation_id=env["correlationId"], principal=env["principal"], detail=h)
        return self._result(env, "HEALTH", extra={"health": h, "ledgerChainOk": self.ledger.verify() is None})

    def _capabilities(self, env):
        caps = {}
        for sid, a in self.systems.items():
            for cid, cap in a.manifest["capabilities"].items():
                caps[cid] = {"system": sid, "kind": cap["kind"],
                             "state": "CONNECTED" if a.state == "CONNECTED" else a.state}
        not_connected = {sid: a.manifest["notConnected"] for sid, a in self.systems.items()}
        return self._result(env, "CAPABILITIES", extra={"capabilities": caps, "notConnected": not_connected})


def _safe(env, k):
    return env.get(k) if isinstance(env, dict) and isinstance(env.get(k), (str, type(None))) else None
