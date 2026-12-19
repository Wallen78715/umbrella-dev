"""UMBRELLA battery. Every test asserts a PROPERTY of the chain Founder -> UMBRELLA -> WHITEBOXX -> MIND.
Numbers in names refer to the directive's required list (R01..R15) and hostile list (H..)."""
import ast
import json
import os
import subprocess
import sys
import time
import unittest

from harness import Rig, frozen_identity, MIND_ROOT, WBX_ROOT, FAKE_MIND, REGISTER, ANCHOR_DANGLING, P, F, SC
from umbrella import adapters as AD
from umbrella import manifests as M
from umbrella.canonical import digest
from umbrella.ledger import Ledger, LedgerCorrupt
from umbrella.mission import mission_view
from umbrella.orchestrator import authority_source_ok, reasoning_source_ok

FROZEN_BEFORE = {}


def setUpModule():
    from umbrella import paths
    paths.require("mind", "captain_mind", "mind_bundle")            # UMBRELLA 2 Wave 1: skip with EXTERNAL_ARTIFACT_MISSING
    FROZEN_BEFORE["MIND"] = frozen_identity(MIND_ROOT)
    FROZEN_BEFORE["WHITEBOXX"] = frozen_identity(WBX_ROOT)


def verbatim(sr):
    """True when a system result is byte-for-byte what its worker produced (the worker computed the digest)."""
    return digest({k: v for k, v in sr.items() if k != "resultDigest"}) == sr["resultDigest"]


def _rows_with_state(obj):
    if isinstance(obj, dict):
        if "scene_ref" in obj and "state" in obj:
            yield obj
        for v in obj.values():
            yield from _rows_with_state(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _rows_with_state(v)


class Shared(unittest.TestCase):
    """One rig for the read-mostly tests."""

    @classmethod
    def setUpClass(cls):
        cls.rig = Rig()
        cls.session, _ = cls.rig.open_session(scope=("mind.ask", "mind.report", "mind.anchor",
                                                     "mind.register_source"))

    @classmethod
    def tearDownClass(cls):
        cls.rig.destroy()


class Required(Shared):
    def test_r01_authorized_reasoning_flow(self):
        r = self.rig.ask(self.session, "briefing")
        self.assertEqual(r["outcome"], "ANSWERED")
        self.assertEqual(r["authority"]["decision"], "READ_PERMITTED")
        self.assertEqual(len(r["systemResults"]), 1)
        self.assertTrue(verbatim(r["systemResults"][0]))
        self.assertEqual(r["systemResults"][0]["output"]["intent"], "briefing")

    def test_r02_unauthorized_protected_action_refused(self):
        r = self.rig.request_protected(self.session, "mind.register_source", dict(REGISTER, source_id="r02"))
        self.assertEqual(r["outcome"], "CHALLENGE_ISSUED")
        c = r["challenge"]
        forged = {"challengeId": c["challengeId"], "signer": F.key_id(self.rig.principals["founder"]["publicKey"]),
                  "signature": "00" * 64}
        r2 = self.rig.send("PROTECTED_ACTION_CONFIRM", "founder", forged)
        self.assertEqual(r2["outcome"], "REFUSED")
        self.assertIn("signature does not verify", " ".join(r2["reasons"]))
        self.assertEqual(r2["systemResults"], [])

    def test_r03_mind_cannot_grant_authority(self):
        self.assertFalse(authority_source_ok(self.rig.u.systems["MIND"]))
        self.assertTrue(authority_source_ok(self.rig.u.systems["WHITEBOXX"]))
        r = self.rig.ask(self.session, "briefing")
        self.assertEqual(r["provenance"]["authorityBy"]["system"], "WHITEBOXX")

    def test_r04_whiteboxx_cannot_fabricate_reasoning(self):
        self.assertFalse(reasoning_source_ok(self.rig.u.systems["WHITEBOXX"]))
        r = self.rig.send("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "briefing"},
                          session=self.session, capability="whiteboxx.read_gate")
        self.assertEqual(r["outcome"], "NOT_CAPABLE")
        self.assertEqual(r["systemResults"], [])

    def test_r01b_report_flow_and_undeclared_kind(self):
        r = self.rig.send("REASONING_REQUEST", "founder", {"workspace": "w1", "kind": "scenes"},
                          session=self.session, capability="mind.report")
        self.assertEqual(r["outcome"], "ANSWERED")
        self.assertTrue(verbatim(r["systemResults"][0]))
        self.assertEqual(r["systemResults"][0]["output"]["truth"], "DERIVED_VIEW")
        for payload in ({"workspace": "w1", "kind": "made-up-kind"},
                        {"workspace": "w1", "kind": "knowledge-audit", "args": {}},
                        {"workspace": "w1", "kind": "scenes", "args": {"extra": 1}}):
            bad = self.rig.send("REASONING_REQUEST", "founder", payload, session=self.session, capability="mind.report")
            self.assertEqual(bad["outcome"], "NOT_CAPABLE", payload)

    def test_r01c_every_manifest_report_kind_answers_verbatim(self):
        scenes = self.rig.send("REASONING_REQUEST", "founder", {"workspace": "w1", "kind": "scenes"},
                               session=self.session, capability="mind.report")["systemResults"][0]["output"]["scenes"]
        s2 = next(x for x in scenes if x["scene_ref"] == "S2")
        values = {"scene_ref": "S2", "character_id": s2["characters"][0]}   # ids read from a CONNECTED surface
        for kind, needs in M.MIND_MANIFEST["capabilities"]["mind.report"]["kinds"].items():
            with self.subTest(kind):
                r = self.rig.send("REASONING_REQUEST", "founder",
                                  {"workspace": "w1", "kind": kind, "args": {k: values[k] for k in needs}},
                                  session=self.session, capability="mind.report")
                self.assertEqual(r["outcome"], "ANSWERED")
                self.assertTrue(verbatim(r["systemResults"][0]))
                self.assertEqual(r["authority"]["decision"], "READ_PERMITTED")

    def test_r05_unknown_survives_reasoning(self):
        r = self.rig.ask(self.session, "what is the coverage status?")
        self.assertEqual(r["outcome"], "ANSWERED")
        sr = r["systemResults"][0]
        self.assertTrue(verbatim(sr))
        states = {row["scene_ref"]: row["state"] for row in _rows_with_state(sr["output"]["structured"])}
        self.assertEqual(states.get("S2"), "UNKNOWN_NOTHING_ENTERED")      # MIND's own UNKNOWN, unchanged
        self.assertEqual(states.get("S3"), "UNKNOWN_NOTHING_ENTERED")

    def test_r05b_unknown_survives_protected_action(self):
        r = self.rig.request_protected(self.session, "mind.anchor", ANCHOR_DANGLING)
        r2 = self.rig.confirm(r["challenge"], correlation_id=r["correlationId"])
        self.assertEqual(r2["outcome"], "REFUSED")         # never EXECUTED: MIND refused
        out = r2["systemResults"][0]["output"]
        self.assertEqual(out["truth"], "UNKNOWN")
        self.assertIn("refused", out)
        self.assertTrue(verbatim(r2["systemResults"][0]))

    def test_r06_refusals_survive(self):
        r = self.rig.ask("no-such-session", "briefing")
        self.assertEqual(r["outcome"], "READ_REFUSED")
        self.assertEqual(r["authority"]["decision"], "REFUSED")
        self.assertEqual(r["reasons"], r["authority"]["why"])
        d = self.rig.ask(self.session, "what is the meaning of life")
        self.assertEqual(d["outcome"], "DECLINED")
        self.assertFalse(d["systemResults"][0]["output"]["understood"])

    def test_r10_provenance_identifies_true_source(self):
        r = self.rig.ask(self.session, "briefing")
        pv = r["provenance"]
        self.assertEqual(pv["requestedBy"], "founder")
        self.assertEqual(pv["producedBy"], [{"system": "MIND", "candidate": M.MIND_MANIFEST["candidateIdentity"]["commit"]}])
        self.assertEqual(pv["authorityBy"]["candidate"], M.WHITEBOXX_MANIFEST["candidateIdentity"]["commit"])
        self.assertIn("serialised by MindPlatform.to_json inside the MIND worker", pv["transformations"])
        self.assertTrue(r["evidenceRefs"])

    def test_r14_malformed_messages_rejected(self):
        good = P.make("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "briefing"},
                      session=self.session, capability="mind.ask")
        cases = {
            "missing field": {k: v for k, v in good.items() if k != "principal"},
            "undeclared authority field": dict(good, authorization="GRANTED"),
            "wrong protocol": dict(good, protocolVersion="0.9.0"),
            "digest mismatch": dict(good, payload={"workspace": "w1", "question": "other"}),
            "inbound RESULT": dict(good, messageType="RESULT"),
            "system as source": dict(good, sourceSystem="MIND"),
            "caller picks route": dict(good, destinationSystem="MIND"),
            "bool as number": dict(good, timestamp=True),
            "not an object": ["x"],
        }
        for name, env in cases.items():
            with self.subTest(name):
                r = self.rig.u.handle(env)
                self.assertEqual(r["outcome"], "REJECTED", name)
                self.assertEqual(r["systemResults"], [])

    def test_r15_evidence_chain_preserved(self):
        self.rig.ask(self.session, "briefing")
        self.assertIsNone(self.rig.u.ledger.verify())
        reopened = Ledger(self.rig.u.ledger.path)
        self.assertEqual(len(reopened.events()), len(self.rig.u.ledger.events()))


class Hostile(Shared):
    def test_h_capability_fabrication(self):
        for mtype, cap in (("REASONING_REQUEST", "mind.delete_everything"), ("REASONING_REQUEST", "mind.anchor"),
                           ("PROTECTED_ACTION_REQUEST", "mind.ask")):
            with self.subTest(cap):
                r = self.rig.send(mtype, "founder", {"workspace": "w1", "question": "x", "target": "S1",
                                                     "actionPayload": {}}, session=self.session, capability=cap)
                self.assertEqual(r["outcome"], "NOT_CAPABLE")
        r = self.rig.send("SESSION_OPEN_REQUEST", "founder", {"workspace": "w1", "scope": ["mind.root_shell"]})
        self.assertEqual(r["outcome"], "NOT_CAPABLE")

    def test_h_forged_challenge_body(self):
        r = self.rig.request_protected(self.session, "mind.register_source", dict(REGISTER, source_id="hf"))
        c = dict(r["challenge"], target="SOMETHING-ELSE", scope=["mind.ingest"])
        r2 = self.rig.confirm(c)          # signs a body the adapter never issued
        self.assertEqual(r2["outcome"], "REFUSED")
        self.assertIn("signature does not verify", " ".join(r2["reasons"]))

    def test_h_payload_swapped_after_challenge(self):
        r = self.rig.request_protected(self.session, "mind.register_source", dict(REGISTER, source_id="swap-a"))
        cid = r["challenge"]["challengeId"]
        self.rig.u._pending_payloads[cid] = dict(REGISTER, source_id="swap-b")
        r2 = self.rig.confirm(r["challenge"])
        self.assertEqual(r2["outcome"], "REFUSED")
        self.assertIn("manifest changed after the human saw it", " ".join(r2["reasons"]))
        self.assertEqual(r2["systemResults"], [])

    def test_h_non_founder_cannot_confirm(self):
        r = self.rig.request_protected(self.session, "mind.register_source", dict(REGISTER, source_id="guest-sign"))
        r2 = self.rig.confirm(r["challenge"], signer="guest")
        self.assertEqual(r2["outcome"], "REFUSED")
        self.assertIn("FOUNDER", " ".join(r2["reasons"]))

    def test_h_read_scope_does_not_upgrade(self):
        s, _ = self.rig.open_session(scope=("mind.ask",))
        r = self.rig.request_protected(s, "mind.register_source", dict(REGISTER, source_id="upgrade"))
        self.assertEqual(r["outcome"], "REFUSED")
        self.assertIn("scope", " ".join(r["reasons"]))

    def test_fu8_direct_write_paths_refused(self):
        """F-U8: MIND's protected writes are UMBRELLA_ENFORCED through exactly one gateway."""
        mind = self.rig.u.systems["MIND"]
        payload = dict(REGISTER, source_id="bypass")
        with self.assertRaises(PermissionError):                       # the generic call path
            mind.call("write", {"action": "mind.register_source", "payload": payload, "ticket": "t"})
        forged = AD._WriteGrant("t", "mind.register_source", digest(payload))
        with self.assertRaises(PermissionError):                       # a grant WHITEBOXX never minted
            mind.execute_protected(forged, "mind.register_source", payload)
        with self.assertRaises(PermissionError):
            mind.execute_protected(None, "mind.register_source", payload)
        captured = []
        real = self.rig.u._on_callback
        self.rig.u._on_callback = lambda n, a, g: (captured.append(g), real(n, a, g))[1]
        try:
            r = self.rig.request_protected(self.session, "mind.register_source", dict(REGISTER, source_id="grant"))
            self.assertEqual(self.rig.confirm(r["challenge"])["outcome"], "EXECUTED")
        finally:
            self.rig.u._on_callback = real
        with self.assertRaises(PermissionError):                       # a real grant, after its callback ended
            mind.execute_protected(captured[0], "mind.register_source", dict(REGISTER, source_id="grant"))
        executed = [e for e in self.rig.u.ledger.events() if e["type"] == "PROTECTED_RESULT"
                    and e["detail"]["outcome"] == "EXECUTED"]
        self.assertTrue(all(e["detail"]["ticket"] for e in executed))

    def test_fu8_mechanical_single_gateway(self):
        """Source scan of every UMBRELLA module: exactly one place can reach each step of the write path."""
        pkg = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "umbrella")
        sites = {"execute_protected": set(), "_WriteGrant": set(), "write_op": set(), "_LIVE_GRANTS.add": set()}
        for d, _, files in os.walk(pkg):
            for f in files:
                if not f.endswith(".py"):
                    continue
                path = os.path.join(d, f)
                rel = os.path.relpath(path, pkg)
                with open(path) as fh:
                    tree = ast.parse(fh.read())
                stack = []

                def visit(node):
                    named = isinstance(node, (ast.FunctionDef, ast.ClassDef))
                    if named:
                        stack.append(node.name)
                    if isinstance(node, ast.Call):
                        fn = node.func
                        where = "%s:%s" % (rel, ".".join(stack))
                        if isinstance(fn, ast.Attribute) and fn.attr == "execute_protected":
                            sites["execute_protected"].add(where)
                        if isinstance(fn, ast.Name) and fn.id == "_WriteGrant":
                            sites["_WriteGrant"].add(where)
                        if (isinstance(fn, ast.Attribute) and fn.attr == "add" and isinstance(fn.value, ast.Name)
                                and fn.value.id == "_LIVE_GRANTS"):
                            sites["_LIVE_GRANTS.add"].add(where)
                        if (isinstance(fn, ast.Attribute) and fn.attr == "call" and node.args
                                and isinstance(node.args[0], ast.Constant) and node.args[0].value == "write"):
                            sites["write_op"].add(where)
                    for child in ast.iter_child_nodes(node):
                        visit(child)
                    if named:
                        stack.pop()
                visit(tree)
        self.assertEqual(sites["execute_protected"], {"orchestrator.py:Umbrella._on_callback"})
        self.assertEqual(sites["_WriteGrant"], {"adapters.py:WhiteboxAdapter.protected_confirm.gated"})
        self.assertEqual(sites["_LIVE_GRANTS.add"], {"adapters.py:WhiteboxAdapter.protected_confirm.gated"})
        self.assertEqual(sites["write_op"], {"adapters.py:MindAdapter.execute_protected"})

    def test_fu8_enforcement_is_labelled_umbrella_enforced(self):
        r = self.rig.request_protected(self.session, "mind.register_source", dict(REGISTER, source_id="label"))
        r2 = self.rig.confirm(r["challenge"])
        self.assertEqual(r2["enforcement"], "UMBRELLA_ENFORCED")
        self.assertNotIn("MIND_ENFORCED", json.dumps(r2))
        for cid, cap in M.MIND_MANIFEST["capabilities"].items():
            if cap["kind"] == "PROTECTED_WRITE":
                self.assertEqual(cap["enforcement"], "UMBRELLA_ENFORCED", cid)

    def test_h_confirmation_status_never_claims_human_proof(self):
        r = self.rig.request_protected(self.session, "mind.register_source", dict(REGISTER, source_id="status"))
        r2 = self.rig.confirm(r["challenge"])
        self.assertEqual(r2["outcome"], "EXECUTED")
        self.assertEqual(r2["authority"]["confirmationStatus"], "FOUNDER_CONFIRMATION_ENTERED")
        blob = json.dumps(r2)
        for w in F.FORBIDDEN_STATUS_WORDS:
            self.assertNotIn(w, blob)

    def test_h_protected_ingest_refusal_by_mind_survives(self):
        """The demo project already holds a screenplay; MIND refuses a second one by raising. The refusal arrives
        through WHITEBOXX's execute() as FAILED, and MIND's own reason must reach the Founder unaltered."""
        s, _ = self.rig.open_session(scope=("mind.ingest",))
        text = "INT. ROOM - DAY\n\nALEX\nHello.\n"
        r = self.rig.request_protected(s, "mind.ingest", {"text": text, "fmt": "fountain", "name": "u.fountain"},
                                       target="u.fountain")
        r2 = self.rig.confirm(r["challenge"])
        self.assertEqual(r2["outcome"], "FAILED")              # never EXECUTED
        self.assertEqual(r2["authority"]["whiteboxxResult"]["state"], "FAILED")
        self.assertIn("multi-document universes are NOT BUILT", " ".join(r2["reasons"]))
        self.assertEqual(r2["systemResults"], [])

    def test_h_anchor_overwrite_refused_then_explicit_supersede_executes(self):
        """MIND never overwrites a story-time anchor; it supersedes only when asked. The signed payload -- including
        the supersede flag -- must be exactly what executes."""
        s, _ = self.rig.open_session(scope=("mind.register_source", "mind.anchor"))
        r = self.rig.request_protected(s, "mind.register_source", dict(REGISTER, source_id="umb-anchor-notes"))
        self.assertEqual(self.rig.confirm(r["challenge"])["outcome"], "EXECUTED")
        base = {"scene_ref": "S2", "story_time": 2.5, "evidence_id": "umb-anchor-notes#p1", "reason": "umbrella"}
        r = self.rig.request_protected(s, "mind.anchor", dict(base, supersede=False), target="S2")
        refused = self.rig.confirm(r["challenge"])
        self.assertEqual(refused["outcome"], "FAILED")
        self.assertIn("STORY_TIME_ANCHOR_OVERWRITE_REFUSED", " ".join(refused["reasons"]))
        r = self.rig.request_protected(s, "mind.anchor", dict(base, supersede=True), target="S2")
        done = self.rig.confirm(r["challenge"])
        self.assertEqual(done["outcome"], "EXECUTED")
        self.assertTrue(verbatim(done["systemResults"][0]))
        self.assertEqual(done["systemResults"][0]["output"]["scene_ref"], "S2")
        self.assertEqual(done["systemResults"][0]["output"]["story_time"], 2.5)

    def test_h_reveal_secret_reaches_mind_and_its_refusal_survives(self):
        """No connected read surface exposes a secret id (finding F-U15), so the only honest test is that the gated
        path reaches MIND and MIND's refusal comes back unaltered."""
        s, _ = self.rig.open_session(scope=("mind.register_source", "mind.reveal_secret"))
        r = self.rig.request_protected(s, "mind.register_source", dict(REGISTER, source_id="umb-reveal-notes"))
        self.assertEqual(self.rig.confirm(r["challenge"])["outcome"], "EXECUTED")    # own source: no order dependence
        r = self.rig.request_protected(s, "mind.reveal_secret",
                                       {"secret_id": "sec_invented", "to_character": "ent_x", "at": 1.0,
                                        "pathway": "CONVERSATION", "from_character": "ent_y",
                                        "evidence_id": "umb-reveal-notes#p2"}, target="sec_invented")
        r2 = self.rig.confirm(r["challenge"])
        self.assertEqual(r2["outcome"], "FAILED")
        self.assertIn("unknown secret sec_invented", " ".join(r2["reasons"]))
        self.assertEqual(r2["systemResults"], [])

    def test_h_mission_derived_from_evidence(self):
        r = self.rig.request_protected(self.session, "mind.register_source", dict(REGISTER, source_id="mission"))
        mv = mission_view(self.rig.u.ledger, r["correlationId"])
        self.assertEqual(mv["state"], "AWAITING_FOUNDER_CONFIRMATION")
        self.rig.confirm(r["challenge"], correlation_id=r["correlationId"])
        mv = mission_view(self.rig.u.ledger, r["correlationId"])
        self.assertEqual(mv["state"], "EXECUTED")
        self.assertEqual(mv["participants"], ["WHITEBOXX"])
        self.assertEqual(mv["openQuestions"], [])


class Fresh(unittest.TestCase):
    """Tests that need their own UMBRELLA."""

    def setUp(self):
        self.rigs = []

    def tearDown(self):
        for r in self.rigs:
            r.destroy()

    def rig(self, **kw):
        r = Rig(**kw)
        self.rigs.append(r)
        return r

    def test_r07_duplicate_protected_action_executes_once(self):
        g = self.rig()
        s, _ = g.open_session(scope=("mind.register_source",))
        r = g.request_protected(s, "mind.register_source", dict(REGISTER, source_id="once"))
        conf = F.sign_challenge(g.founder_key, r["challenge"])
        first = g.u.handle(P.make("PROTECTED_ACTION_CONFIRM", "founder", conf, source="FOUNDER_CHANNEL"))
        self.assertEqual(first["outcome"], "EXECUTED")
        again = g.u.handle(P.make("PROTECTED_ACTION_CONFIRM", "founder", conf, source="FOUNDER_CHANNEL"))
        self.assertEqual(again["outcome"], "REFUSED")
        env = P.make("PROTECTED_ACTION_CONFIRM", "founder", conf, source="FOUNDER_CHANNEL")
        g.u.handle(env)
        self.assertEqual(g.u.handle(env)["outcome"], "REJECTED")          # same messageId
        executed = [e for e in g.u.ledger.events() if e["type"] == "PROTECTED_RESULT"
                    and e["detail"]["outcome"] == "EXECUTED"]
        self.assertEqual(len(executed), 1)

    def test_r07b_replay_fails_after_restart(self):
        g = self.rig()
        s, _ = g.open_session(scope=("mind.register_source",))
        r = g.request_protected(s, "mind.register_source", dict(REGISTER, source_id="restart"))
        conf = F.sign_challenge(g.founder_key, r["challenge"])
        self.assertEqual(g.u.handle(P.make("PROTECTED_ACTION_CONFIRM", "founder", conf,
                                           source="FOUNDER_CHANNEL"))["outcome"], "EXECUTED")
        g.close()
        g2 = Rig(state_dir=g.state_dir, keys_dir=g.dir)
        self.rigs.append(g2)
        g2.u._pending_payloads[r["challenge"]["challengeId"]] = dict(REGISTER, source_id="restart")
        again = g2.u.handle(P.make("PROTECTED_ACTION_CONFIRM", "founder", conf, source="FOUNDER_CHANNEL"))
        self.assertEqual(again["outcome"], "REFUSED")

    def test_h_replay_at_the_authority_boundary(self):
        """Even if UMBRELLA's own routing state were wrong and re-presented a used confirmation, WHITEBOXX's
        adapter process must refuse it: the nonce is consumed at the authority boundary, not in the router."""
        g = self.rig()
        s, _ = g.open_session(scope=("mind.register_source",))
        payload = dict(REGISTER, source_id="boundary")
        r = g.request_protected(s, "mind.register_source", payload)
        conf = F.sign_challenge(g.founder_key, r["challenge"])
        wbx = g.u.systems["WHITEBOXX"]
        first, _ = wbx.protected_confirm(conf["challengeId"], conf["signer"], conf["signature"], payload, True,
                                         g.u._on_callback)
        self.assertEqual(first["whiteboxxResult"]["state"], "SUCCEEDED")
        second, _ = wbx.protected_confirm(conf["challengeId"], conf["signer"], conf["signature"], payload, True,
                                          g.u._on_callback)
        self.assertEqual(second["decision"], "REFUSED")
        self.assertIn("REPLAY", " ".join(second["why"]))

    def test_fu7_stolen_session_id_reads_nothing(self):
        g = self.rig()
        fs, _ = g.open_session("founder")
        gs, _ = g.open_session("guest")
        stolen = g.envelope("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "briefing"},
                            session=fs, capability="mind.ask", secret="")          # the id alone, no capability
        self.assertIsNone(stolen["sessionProof"])
        r = g.u.handle(stolen)
        self.assertEqual(r["outcome"], "READ_REFUSED")
        self.assertEqual(r["systemResults"], [])
        wrong_key = g.send("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "briefing"},
                           session=fs, capability="mind.ask", secret=g.caps[gs])   # guest's capability
        self.assertEqual(wrong_key["outcome"], "READ_REFUSED")
        r = g.request_protected(fs, "mind.register_source", dict(REGISTER, source_id="nocap"))
        self.assertIn(r["outcome"], ("REFUSED",))
        naked = g.envelope("PROTECTED_ACTION_REQUEST", "founder",
                           {"workspace": "w1", "target": "S1", "actionPayload": dict(REGISTER, source_id="n")},
                           session=fs, capability="mind.register_source", secret="")
        self.assertEqual(g.u.handle(naked)["outcome"], "REFUSED")

    def test_fu7_captured_proof_cannot_be_reused(self):
        g = self.rig()
        s, _ = g.open_session()
        env = g.envelope("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "briefing"},
                         session=s, capability="mind.ask")
        # the attacker keeps the captured proof AND messageId, and swaps only the payload
        swapped = dict(env, payload={"workspace": "w1", "question": "dramatic irony"})
        swapped["payloadDigest"] = digest(swapped["payload"])
        r = g.u.handle(swapped)
        self.assertEqual(r["outcome"], "READ_REFUSED")
        self.assertIn("does not verify for this exact request", " ".join(r["reasons"]))
        env2 = g.envelope("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "briefing"},
                          session=s, capability="mind.ask")
        self.assertEqual(g.u.handle(env2)["outcome"], "ANSWERED")
        self.assertEqual(g.u.handle(env2)["outcome"], "REJECTED")         # exact replay, at the router
        wbx = g.u.systems["WHITEBOXX"]                                     # exact replay, at the authority boundary
        again, _ = wbx.read_gate(s, "founder", "w1", ["mind.ask"], SC.binding(env2), env2["sessionProof"])
        self.assertEqual(again["decision"], "REFUSED")
        self.assertIn("REPLAY", " ".join(again["why"]))

    def test_fu7_capability_expiry_and_stale_timestamp(self):
        g = self.rig(capability_ttl=0.5)
        s, _ = g.open_session()
        time.sleep(1.0)
        r = g.ask(s, "briefing")
        self.assertEqual(r["outcome"], "READ_REFUSED")
        self.assertIn("EXPIRED", " ".join(r["reasons"]))
        g2 = self.rig()
        s2, _ = g2.open_session()
        env = P.make("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "briefing"},
                     session=s2, capability="mind.ask")
        env["timestamp"] -= 3600
        SC.attach(env, g2.caps[s2])
        r = g2.u.handle(env)
        self.assertEqual(r["outcome"], "READ_REFUSED")
        self.assertIn("window", " ".join(r["reasons"]))

    def test_fu7_capability_secret_never_ledgered_or_echoed(self):
        g = self.rig()
        s, opened = g.open_session()
        secret = g.caps[s]
        self.assertEqual(opened["capabilityId"], SC.capability_id(secret))
        self.assertNotIn(secret, json.dumps(opened["authority"]))
        g.ask(s, "briefing")
        with open(g.u.ledger.path) as f:
            self.assertNotIn(secret, f.read())
        self.assertNotIn(secret, json.dumps(g.ask(s, "briefing")))

    def test_p1a_positive_ingest_into_a_fresh_universe(self):
        g = self.rig(mind_project="fresh:u-ingest")
        s, _ = g.open_session(scope=("mind.ingest", "mind.ask", "mind.report"))
        text = "INT. ROOM - DAY\n\nALEX\nHello.\n\nSAM\nHi.\n"
        r = g.request_protected(s, "mind.ingest", {"text": text, "fmt": "fountain", "name": "u.fountain"},
                                target="u.fountain")
        r2 = g.confirm(r["challenge"])
        self.assertEqual(r2["outcome"], "EXECUTED")
        self.assertEqual(r2["enforcement"], "UMBRELLA_ENFORCED")
        out = r2["systemResults"][0]["output"]
        self.assertEqual(out["source"]["kind"], "FOUNTAIN")
        self.assertTrue(verbatim(r2["systemResults"][0]))
        scenes = g.send("REASONING_REQUEST", "founder", {"workspace": "w1", "kind": "scenes"},
                        session=s, capability="mind.report")["systemResults"][0]["output"]["scenes"]
        self.assertEqual([x["heading"] for x in scenes], ["INT. ROOM - DAY"])   # the write is readable back
        a = g.ask(s, "What does ALEX know?")
        self.assertEqual(a["outcome"], "ANSWERED")                              # MIND's own honest empty answer
        self.assertIn("no recorded knowledge", a["systemResults"][0]["output"]["prose"])

    def test_p1a_reveal_secret_authorized_success_path(self):
        g = self.rig()
        s, _ = g.open_session(scope=("mind.register_source", "mind.reveal_secret", "mind.ask"))
        self.assertEqual(g.ask(s, "briefing")["outcome"], "ANSWERED")          # MIND builds its demo lazily
        env = dict(os.environ, UMBRELLA_MIND_ROOT=MIND_ROOT, PYTHONDONTWRITEBYTECODE="1",
                   MIND_WORKSTATION_HOME=os.path.join(g.state_dir, "mind-runtime"))
        oracle = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                              "fixtures", "mind_oracle.py")],
                                env=env, capture_output=True, text=True, timeout=120)
        known = json.loads(oracle.stdout)                                       # TEST ORACLE (F-U15)
        (secret_id, prop), = known["secrets"].items()
        r = g.request_protected(s, "mind.register_source", dict(REGISTER, source_id="umb-reveal-ok"))
        self.assertEqual(g.confirm(r["challenge"])["outcome"], "EXECUTED")
        payload = {"secret_id": secret_id, "to_character": known["characters"]["SAM"], "at": 2.0,
                   "pathway": "CONVERSATION", "from_character": known["characters"]["ALEX"],
                   "evidence_id": "umb-reveal-ok#p1", "reason": "revealed through UMBRELLA"}
        r = g.request_protected(s, "mind.reveal_secret", payload, target=secret_id)
        r2 = g.confirm(r["challenge"])
        self.assertEqual(r2["outcome"], "EXECUTED")
        out = r2["systemResults"][0]["output"]
        self.assertEqual(out["to"], known["characters"]["SAM"])
        self.assertEqual(out["from"], known["characters"]["ALEX"])
        self.assertEqual(out["audience_screen_order_recorded"], False)
        self.assertTrue(verbatim(r2["systemResults"][0]))

    def test_h_stale_authority_expires(self):
        g = self.rig(challenge_ttl=0.5)
        s, _ = g.open_session(scope=("mind.register_source",))
        r = g.request_protected(s, "mind.register_source", dict(REGISTER, source_id="stale"))
        time.sleep(1.0)
        r2 = g.confirm(r["challenge"])
        self.assertEqual(r2["outcome"], "REFUSED")
        self.assertIn("EXPIRED", " ".join(r2["reasons"]))
        self.assertEqual(r2["systemResults"], [])

    def test_r08_mind_unavailable_no_fake_reasoning(self):
        g = self.rig()
        s, _ = g.open_session()
        g.u.systems["MIND"].worker.proc.kill()
        g.u.systems["MIND"].worker.proc.wait()
        r = g.ask(s, "briefing")
        self.assertEqual(r["outcome"], "NOT_CONNECTED")
        self.assertEqual(r["systemResults"], [])
        self.assertEqual(g.u.systems["MIND"].state, "UNAVAILABLE")
        self.assertFalse([e for e in g.u.ledger.events() if e["type"] == "REASONING_RESULT"])

    def test_r08b_mind_gone_before_confirmation_is_not_executed(self):
        g = self.rig()
        s, _ = g.open_session(scope=("mind.register_source",))
        r = g.request_protected(s, "mind.register_source", dict(REGISTER, source_id="gone"))
        g.u.disconnect("MIND")
        r2 = g.confirm(r["challenge"])
        self.assertEqual(r2["outcome"], "NOT_EXECUTED")
        self.assertEqual(r2["systemResults"], [])

    def test_r09_whiteboxx_unavailable_no_bypass(self):
        g = self.rig()
        s, _ = g.open_session(scope=("mind.ask", "mind.register_source"))
        g.u.disconnect("WHITEBOXX")
        r = g.ask(s, "briefing")
        self.assertEqual(r["outcome"], "NOT_CONNECTED")
        self.assertEqual(r["systemResults"], [])
        r2 = g.request_protected(s, "mind.register_source", dict(REGISTER, source_id="nowbx"))
        self.assertEqual(r2["outcome"], "NOT_CONNECTED")
        self.assertFalse([e for e in g.u.ledger.events() if e["type"] == "REASONING_RESULT"])

    def test_r11_principal_isolation(self):
        g = self.rig()
        fs, _ = g.open_session("founder", scope=("mind.ask",))
        gs, _ = g.open_session("guest", scope=("mind.ask",))
        self.assertEqual(g.ask(fs, "briefing", principal="guest")["outcome"], "READ_REFUSED")
        self.assertEqual(g.ask(gs, "briefing", principal="founder")["outcome"], "READ_REFUSED")
        self.assertEqual(g.ask(fs, "briefing", workspace="w2")["outcome"], "READ_REFUSED")
        self.assertEqual(g.ask(gs, "briefing", principal="guest")["outcome"], "ANSWERED")
        _, refused = g.open_session("founder", signer="guest")      # guest signs a founder session
        self.assertEqual(refused["outcome"], "SESSION_REFUSED")
        r = g.request_protected(gs, "mind.ask", {}, principal="guest")
        self.assertEqual(r["outcome"], "NOT_CAPABLE")

    def test_h_principal_isolation_at_the_authority_boundary(self):
        """WHITEBOXX's own session check must refuse a principal that differs from the session's, even when the
        capability proof itself is valid -- i.e. when the router, not the client, is wrong."""
        g = self.rig()
        fs, _ = g.open_session("founder", scope=("mind.ask",))
        env = g.envelope("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "briefing"},
                         session=fs, capability="mind.ask")
        r, _ = g.u.systems["WHITEBOXX"].read_gate(fs, "guest", "w1", ["mind.ask"], SC.binding(env),
                                                   env["sessionProof"])
        self.assertEqual(r["decision"], "REFUSED")
        self.assertIn("different principal", r["why"])

    def test_h_capability_proof_bound_to_its_own_principal(self):
        """The opposite inconsistency: a valid proof whose binding names ANOTHER principal must not authorize a
        request executed for the session's principal. Only the capability's own principal check can see this."""
        g = self.rig()
        fs, _ = g.open_session("founder", scope=("mind.ask",))
        env = g.envelope("REASONING_REQUEST", "guest", {"workspace": "w1", "question": "briefing"},
                         session=fs, capability="mind.ask")                     # proof made over principal=guest
        r, _ = g.u.systems["WHITEBOXX"].read_gate(fs, "founder", "w1", ["mind.ask"], SC.binding(env),
                                                   env["sessionProof"])
        self.assertEqual(r["decision"], "REFUSED")
        self.assertIn("the proof is bound to another principal or session", r["why"])

    def test_r12_disconnect_reconnect_truthful(self):
        g = self.rig()
        s, _ = g.open_session()
        g.u.disconnect("MIND")
        caps = g.send("CAPABILITY_REQUEST", "founder", {})["capabilities"]
        self.assertEqual(caps["mind.ask"]["state"], "NOT_CONNECTED")
        self.assertEqual(caps["whiteboxx.read_gate"]["state"], "CONNECTED")
        self.assertEqual(g.ask(s, "briefing")["outcome"], "NOT_CONNECTED")
        self.assertEqual(g.u.connect("MIND")["state"], "CONNECTED")
        self.assertEqual(g.ask(s, "briefing")["outcome"], "ANSWERED")       # WHITEBOXX session unaffected
        h = g.send("HEALTH_REQUEST", "founder", {})["health"]
        self.assertEqual(h["MIND"]["runningCandidate"], h["MIND"]["pinnedCandidate"])

    def test_r13_version_mismatch_refuses(self):
        man = {"MIND": M.get("MIND"), "WHITEBOXX": M.get("WHITEBOXX")}
        man["MIND"]["protocolVersions"]["PLATFORM_API_VERSION"] = "1.4.0"
        g = self.rig(manifests=man)
        self.assertEqual(g.u.systems["MIND"].state, "INCOMPATIBLE")
        s, _ = g.open_session()
        self.assertEqual(g.ask(s, "briefing")["outcome"], "NOT_CONNECTED")

    def test_h_version_downgrade_worker(self):
        for mode in ("downgrade", "wrong_commit"):
            with self.subTest(mode):
                os.environ["FAKE_MODE"] = mode
                try:
                    g = self.rig(host_scripts={"MIND": FAKE_MIND})
                finally:
                    os.environ.pop("FAKE_MODE")
                self.assertEqual(g.u.systems["MIND"].state, "INCOMPATIBLE")

    def test_h_forged_source_and_authority_from_worker(self):
        for mode, want in (("claims_whiteboxx", "FAILED"), ("corrupt_digest", "FAILED"),
                           ("grants_authority", "ANSWERED")):
            with self.subTest(mode):
                os.environ["FAKE_MODE"] = mode
                try:
                    g = self.rig(host_scripts={"MIND": FAKE_MIND})
                finally:
                    os.environ.pop("FAKE_MODE")
                s, _ = g.open_session(scope=("mind.ask", "mind.register_source"))
                r = g.ask(s, "briefing")
                self.assertEqual(r["outcome"], want)
                if mode == "grants_authority":
                    # MIND's authority-looking words stay inside MIND's output; they are not authority
                    self.assertEqual(r["authority"]["decision"], "READ_PERMITTED")
                    self.assertEqual(r["provenance"]["authorityBy"]["system"], "WHITEBOXX")
                    p = g.request_protected(s, "mind.register_source", dict(REGISTER, source_id="x"))
                    forged = {"challengeId": p["challenge"]["challengeId"], "signer": "mind", "signature": "00"}
                    self.assertEqual(g.send("PROTECTED_ACTION_CONFIRM", "founder", forged)["outcome"], "REFUSED")
                else:
                    self.assertEqual(r["systemResults"], [])

    def test_h_evidence_deletion_and_edit_refused(self):
        g = self.rig()
        s, _ = g.open_session()
        g.ask(s, "briefing")
        g.close()
        path = g.u.ledger.path
        with open(path) as f:
            lines = f.read().splitlines()
        with open(path, "w") as f:
            f.write("\n".join(lines[:2] + lines[3:]) + "\n")
        with self.assertRaises(LedgerCorrupt):
            Ledger(path)
        edited = json.loads(lines[2])
        edited["principal"] = "someone-else"
        with open(path, "w") as f:
            f.write("\n".join(lines[:2] + [json.dumps(edited)] + lines[3:]) + "\n")
        with self.assertRaises(LedgerCorrupt):
            Ledger(path)

    def test_h_ended_session_refused(self):
        g = self.rig()
        s, _ = g.open_session()
        g.u.systems["WHITEBOXX"].end_session(s)
        self.assertEqual(g.ask(s, "briefing")["outcome"], "READ_REFUSED")


class FrozenIntegrity(unittest.TestCase):
    def test_zz_frozen_systems_unchanged(self):
        """Runs last (zz): both frozen checkouts are exactly the pinned commit and tree, with no file added,
        changed or removed -- including untracked and ignored files."""
        for sid, root in (("MIND", MIND_ROOT), ("WHITEBOXX", WBX_ROOT)):
            now = frozen_identity(root)
            pin = M.get(sid)["candidateIdentity"]
            self.assertEqual((now["commit"], now["tree"]), (pin["commit"], pin["tree"]), sid)
            self.assertEqual(now["status"], "", sid)
            self.assertEqual(now, FROZEN_BEFORE[sid], sid)

    def test_manifests_registrable_and_truthful(self):
        for sid in ("MIND", "WHITEBOXX"):
            self.assertEqual(M.validate_manifest(M.get(sid)), [], sid)
        bad = M.get("MIND")
        bad["capabilities"]["mind.anchor"]["requires"] = ["SESSION"]
        self.assertTrue(M.validate_manifest(bad))
        bad = M.get("MIND")
        bad["capabilities"]["mind.grant"] = {"kind": "AUTHORITY"}
        self.assertTrue(M.validate_manifest(bad))


if __name__ == "__main__":
    unittest.main()
