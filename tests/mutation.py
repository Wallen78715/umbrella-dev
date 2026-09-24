#!/usr/bin/env python3
"""UMBRELLA MUTATION CAMPAIGN.

Each mutant breaks ONE invariant in a copy of the repository and names the ONE test that owns that invariant.
  KILLED       the owning test FAILED on an assertion
  CRASH        the owning test errored -- not a kill: a crash is not a pass and not a kill
  SURVIVED     the owning test passed with the invariant broken
  INVALID      the mutation did not apply exactly once, or produced uncompilable code
A control run of every owning test on the unmutated copy must pass first, or the campaign is void.
"""
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
O, W, A, L, R, PR, MF = ("umbrella/orchestrator.py", "umbrella/workers/whiteboxx_host.py", "umbrella/adapters.py",
                         "umbrella/ledger.py", "umbrella/rpc.py", "umbrella/protocol.py", "umbrella/founder.py")
REQ, HOS, FR = "test_umbrella.Required.", "test_umbrella.Hostile.", "test_umbrella.Fresh."

MUTANTS = [
    ("M01 remove the Founder signature check", W,
     [('if not F.verify_signature(rec["publicKey"], c, signature):', "if False:")],
     REQ + "test_r02_unauthorized_protected_action_refused"),
    ("M02 MIND refusal reported as success", O,
     [('return {"state": "REFUSED" if refused else "SUCCEEDED"}', 'return {"state": "SUCCEEDED"}')],
     REQ + "test_r05b_unknown_survives_protected_action"),
    ("M03 upgrade UNKNOWN to OBSERVATION in transit", O,
     [('return dict(result, resultDigest=rdigest)      #',
       'return __import__("json").loads(__import__("re").sub(r\'"UNKNOWN[A-Z_]*"\', \'"OBSERVATION"\', __import__("json").dumps(dict(result, resultDigest=rdigest))))  #')],
     REQ + "test_r05_unknown_survives_reasoning"),
    ("M04 drop a WHITEBOXX read refusal", O,
     [('if gate["decision"] != "READ_PERMITTED":', "if False:")],
     REQ + "test_r06_refusals_survive"),
    ("M05 change the producing system in provenance", O,
     [('"producedBy": [{"system": s["system"]', '"producedBy": [{"system": "UMBRELLA"')],
     REQ + "test_r10_provenance_identifies_true_source"),
    ("M06 remove the evidence hash binding", L,
     [('"prev": self._events[-1]["hash"] if self._events else GENESIS', '"prev": GENESIS')],
     REQ + "test_r15_evidence_chain_preserved"),
    ("M07 reuse a messageId", O,
     [('if self.ledger.seen(env["messageId"]):', "if False:")],
     FR + "test_r07_duplicate_protected_action_executes_once"),
    ("M08 accept undeclared envelope fields", PR,
     [("for k in sorted(set(env) - set(FIELDS)):", "for k in []:")],
     REQ + "test_r14_malformed_messages_rejected"),
    ("M09 skip payload digest validation", PR,
     [('if env["payloadDigest"] != digest(env["payload"]):', "if False:")],
     REQ + "test_r14_malformed_messages_rejected"),
    ("M10 allow a capability of the wrong kind", O,
     [('if cap["kind"] not in kinds:', "if False:")],
     HOS + "test_h_capability_fabrication"),
    ("M11 remove principal isolation", W,
     [('if meta["principal"] != principal:', "if False:")],
     FR + "test_h_principal_isolation_at_the_authority_boundary"),
    ("M12 UMBRELLA authors a result when a system is gone", O,
     [('return self._result(env, "NOT_CONNECTED", reasons=[str(e)])',
       'return self._result(env, "ANSWERED", system_results=[{"system": "MIND", "candidate": "", "output": {"prose": "umbrella fallback"}}])')],
     FR + "test_r08_mind_unavailable_no_fake_reasoning"),
    ("M13 let MIND grant authority", O,
     [('return adapter.manifest["role"] == "AUTHORITY"', "return True")],
     REQ + "test_r03_mind_cannot_grant_authority"),
    ("M14 let WHITEBOXX create reasoning", O,
     [('return adapter.manifest["role"] == "REASONING"', "return True")],
     REQ + "test_r04_whiteboxx_cannot_fabricate_reasoning"),
    ("M15 remove the nonce replay guard", W,
     [('if c["nonce"] in CONSUMED:', "if False:")],
     FR + "test_h_replay_at_the_authority_boundary"),
    ("M16 remove the confirmation expiry", W,
     [('if time.time() > c["expiresAt"]:', "if False:")],
     FR + "test_h_stale_authority_expires"),
    ("M17 route around WHITEBOXX when it is down", O,
     [('        wbx = self._require("WHITEBOXX")\n        mind = self._require(a.system_id)\n        gate, _ = wbx.read_gate(',
       '        wbx = self.systems["WHITEBOXX"]\n        mind = self._require(a.system_id)\n        gate = {"decision": "READ_PERMITTED", "authoritySystem": "WHITEBOXX", "candidate": wbx.candidate(), "why": []} if wbx.state != "CONNECTED" else None\n        _unused = None if gate else wbx.read_gate('),
      ('                                SC.binding(env), env["sessionProof"])\n        auth = self._authority(wbx, gate)',
       '                                SC.binding(env), env["sessionProof"])[0] if gate is None else None\n        gate = gate or _unused\n        auth = self._authority(wbx, gate)')],
     FR + "test_r09_whiteboxx_unavailable_no_bypass"),
    ("M18 skip the pinned API version check", A,
     [('if k.isupper() and hello.get(k) != want:', "if False:")],
     FR + "test_r13_version_mismatch_refuses"),
    ("M19 unbind the confirmation from the executed payload", W,
     [('manifest={"payloadDigest": actual}', 'manifest={"payloadDigest": c["payloadDigest"]}')],
     HOS + "test_h_payload_swapped_after_challenge"),
    ("M20 accept a non-Founder confirmation", W,
     [('if rec.get("role") != "founder":', "if False:")],
     HOS + "test_h_non_founder_cannot_confirm"),
    ("M21 let read scope upgrade to a protected action", W,
     [('if not set(scope) <= meta["scope"]:', "if False:")],
     HOS + "test_h_read_scope_does_not_upgrade"),
    ("M22 claim human proof", MF,
     [('CONFIRMATION_STATUS = "FOUNDER_CONFIRMATION_ENTERED"', 'CONFIRMATION_STATUS = "HUMAN_VERIFIED"')],
     HOS + "test_h_confirmation_status_never_claims_human_proof"),
    ("M23 revive an ended session", W,
     [("        s.touch()\n    except SessionRefused", "        s.state()\n    except SessionRefused")],
     FR + "test_h_ended_session_refused"),
    ("M24 accept a result whose digest does not match", R,
     [('if msg.get("resultDigest") != digest(msg.get("result")):', "if False:")],
     FR + "test_h_forged_source_and_authority_from_worker"),
    ("M25 accept a result claiming another system", O,
     [('if result.get("system") != adapter.system_id:', "if False:")],
     FR + "test_h_forged_source_and_authority_from_worker"),
    ("M26 drop WHITEBOXX's execute() refusal reasons", O,
     [('+ list(r["whiteboxxResult"].get("why_not", []))', '+ []')],
     HOS + "test_h_payload_swapped_after_challenge"),
    ("M27 drop MIND's refusal reason raised inside execute()", O,
     [('+ ([r["whiteboxxResult"]["detail"]["error"]]', '+ ([]')],
     HOS + "test_h_protected_ingest_refusal_by_mind_survives"),
    ("M28 drop optional arguments the Founder signed (e.g. supersede)", "umbrella/workers/mind_host.py",
     [("    out = getattr(platform(), name)(**payload)",
       "    out = getattr(platform(), name)(**{k: v for k, v in payload.items() if k in required})")],
     HOS + "test_h_anchor_overwrite_refused_then_explicit_supersede_executes"),
    ("M29 skip the session capability proof", W,
     [('if not SC.verify(cap["secret"], bound, proof):', "if False:")],
     FR + "test_fu7_stolen_session_id_reads_nothing"),
    ("M30 unbind the capability proof from the payload", "umbrella/session_capability.py",
     [('"capability", "payloadDigest", "timestamp")', '"capability", "timestamp")')],
     FR + "test_fu7_captured_proof_cannot_be_reused"),
    ("M31 allow a capability proof to be replayed", W,
     [('if bound.get("messageId") in cap["used"]:', "if False:")],
     FR + "test_fu7_captured_proof_cannot_be_reused"),
    ("M32 remove capability expiry", W,
     [('if now > cap["expiresAt"]:', "if False:")],
     FR + "test_fu7_capability_expiry_and_stale_timestamp"),
    ("M33 remove the request timestamp window", W,
     [("if not isinstance(ts, (int, float)) or abs(now - ts) > PROOF_SKEW:", "if False:")],
     FR + "test_fu7_capability_expiry_and_stale_timestamp"),
    ("M34 write gateway accepts any grant", A,
     [("if not isinstance(grant, _WriteGrant) or grant not in _LIVE_GRANTS or grant.used:", "if False:")],
     HOS + "test_fu8_direct_write_paths_refused"),
    ("M35 generic call reaches the MIND write operation", A,
     [('if op == "write" and not self._writing:', "if False:")],
     HOS + "test_fu8_direct_write_paths_refused"),
    ("M36 ledger the capability secret", O,
     [('secret = r.pop("sessionCapability", None)', 'secret = r.get("sessionCapability")')],
     FR + "test_fu7_capability_secret_never_ledgered_or_echoed"),
    ("M37 claim MIND_ENFORCED", A,
     [('ENFORCEMENT = "UMBRELLA_ENFORCED"', 'ENFORCEMENT = "MIND_ENFORCED"')],
     HOS + "test_fu8_enforcement_is_labelled_umbrella_enforced"),
    ("M38 capability proof accepted for another principal", W,
     [('if bound.get("principal") != cap["principal"] or bound.get("session") != session:', "if False:")],
     FR + "test_h_capability_proof_bound_to_its_own_principal"),
] + [(n, f, e, "test_mesh." + o) for n, f, e, o in [
    ("MM01 source Edge accepts a node lying about its identity", "umbrella/workers/edge_host.py",
     [('    if txn.get("sourceNode") != NODE_ID:', "    if False:")], "Containment.test_m06_node_lying_about_its_identity"),
    ("MM02 destination Edge accepts a transaction for another node", "umbrella/workers/edge_host.py",
     [('    if txn.get("destinationNode") != NODE_ID:', "    if False:")],
     "Octopus.test_m14_tampered_signed_transaction_and_destination_mismatch"),
    ("MM03 capability accepted without the Trust Core signature", "umbrella/workers/edge_host.py",
     [('    if not F.verify_signature(CORE_KEY, _unsigned(cap, "coreSignature"), cap.get("coreSignature", "")):',
       "    if False:")], "Octopus.test_m12_core_bypass_foreign_signatures_and_policy_schema"),
    ("MM04 capability reused across nodes, principals or workspaces", "umbrella/workers/edge_host.py",
     [("        if cap.get(field) != want:", "        if False:")],
     "Octopus.test_m05_cross_node_capability_reuse_wrong_destination_route_hopping"),
    ("MM05 expired capability accepted", "umbrella/workers/edge_host.py",
     [('    if time.time() > cap.get("expiresAt", 0):', "    if False:")], "Containment.test_m08_expired_capability"),
    ("MM06 capability usage count ignored", "umbrella/workers/edge_host.py",
     [('    if USES.get(cap.get("capId"), 0) >= cap.get("maxUses", 0):', "    if False:")],
     "Containment.test_m07_replay_and_usage_count"),
    ("MM07 replayed transaction accepted", "umbrella/workers/edge_host.py",
     [('    if txn.get("transactionId") in SEEN:', "    if False:")], "Containment.test_m07_replay_and_usage_count"),
    ("MM08 source Edge signature not verified", "umbrella/workers/edge_host.py",
     [('        why.append("SOURCE_EDGE_SIGNATURE_INVALID: not signed by the source node\'s bound Edge")', "        pass")],
     "Octopus.test_m14_tampered_signed_transaction_and_destination_mismatch"),
    ("MM09 policy accepted from an unpinned Core", "umbrella/workers/edge_host.py",
     [('        why.append("POLICY_SIGNATURE_INVALID: not signed by the pinned Trust Core")', "        pass")],
     "Octopus.test_m12_core_bypass_foreign_signatures_and_policy_schema"),
    ("MM10 policy downgrade accepted", "umbrella/workers/edge_host.py",
     [('        why.append("POLICY_DOWNGRADE: %s < installed %s" % (bundle["policyVersion"], POLICY["policyVersion"]))',
       "        pass")], "Containment.test_m11_stale_downgraded_and_expired_policy_fail_closed"),
    ("MM11 stale policy at the Edge accepted", "umbrella/workers/edge_host.py",
     [('    if txn.get("policyVersion", 0) > POLICY["policyVersion"]:', "    if False:")],
     "Containment.test_m11_stale_downgraded_and_expired_policy_fail_closed"),
    ("MM12 expired policy installed", "umbrella/workers/edge_host.py",
     [('        why.append("POLICY_EXPIRED")', "        pass")],
     "Containment.test_m11b_expired_policy_is_not_installed"),
    ("MM13 isolated node reachable", "umbrella/workers/edge_host.py",
     [('            why.append("NODE_%s: %s" % (st or "UNKNOWN", end))', "            pass")],
     "Containment.test_m10_isolation_is_contained_in_both_directions"),
    ("MM14 revoked route still usable", "umbrella/workers/edge_host.py",
     [('        why.append("ROUTE_REVOKED")', "        pass")],
     "Containment.test_m09_revoking_one_route_leaves_other_arms_intact"),
    ("MM15 Edge accepts a forged Founder confirmation", "umbrella/workers/edge_host.py",
     [("    if signer != F.key_id(FOUNDER_KEY) or not F.verify_signature(FOUNDER_KEY, c, signature):", "    if False:")],
     "Containment.test_m03_forged_and_replayed_founder_confirmation_at_the_edge"),
    ("MM16 Edge accepts a replayed Founder confirmation", "umbrella/workers/edge_host.py",
     [('    if c["nonce"] in NONCES:', "    if False:")],
     "Containment.test_m03_forged_and_replayed_founder_confirmation_at_the_edge"),
    ("MM17 write executes a payload the Founder never saw", "umbrella/workers/edge_host.py",
     [('manifest={"payloadDigest": digest(payload)})', 'manifest={"payloadDigest": c["payloadDigest"]})')],
     "Containment.test_m04_payload_swapped_after_founder_confirmation"),
    ("MM18 minimum disclosure removed", "umbrella/workers/edge_host.py",
     [("    released = {f: response[f] for f in fields}", "    released = dict(response)")],
     "Octopus.test_m01_edge_to_edge_read_with_minimum_disclosure"),
    ("MM19 malformed response accepted", "umbrella/workers/edge_host.py",
     [("    if not isinstance(response, dict) or any(f not in response for f in fields):", "    if False:")],
     "Containment.test_m18_malformed_destination_response_is_refused"),
    ("MM20 node reachable without its Edge", "umbrella/mesh/fabric.py",
     [('        if op == "handle" and not self._delivering:', "        if False:")],
     "Octopus.test_m13_edge_bypass_is_unavailable"),
    ("MM21 Core commits a change without the Founder signature", "umbrella/mesh/core.py",
     [('            why.append("the Founder signature does not verify over the change this Core proposed")', "            pass")],
     "Containment.test_m16_core_changes_need_a_fresh_founder_signature"),
    ("MM22 Core change confirmation replayable", "umbrella/mesh/core.py",
     [('        elif c["nonce"] in self._consumed:', "        elif False:")],
     "Containment.test_m16_core_changes_need_a_fresh_founder_signature"),
    ("MM23 synthetic node may take a real product's name", "umbrella/mesh/graph.py",
     [("            if node_id in RESERVED or not SYNTHETIC_ID.match(node_id):", "            if False:")],
     "Containment.test_m15_no_impersonation_of_real_products_or_mind"),
    ("MM24 real product connected without its frozen identity", "umbrella/mesh/core.py",
     [('                    raise GraphError("%s identity does not match its pinned frozen candidate" % ch["node_id"])',
       "                    pass")], "Containment.test_m15_no_impersonation_of_real_products_or_mind"),
    ("MM25 evidence records the payload", "umbrella/mesh/fabric.py",
     [('                    payloadDigest=txn["payloadDigest"], capabilityId=txn["capability"].get("capId"))',
       '                    payloadDigest=txn["payloadDigest"], capabilityId=txn["capability"].get("capId"), payload=txn["payload"])')],
     "Containment.test_m17_evidence_survives_restart_holds_no_secrets_and_refuses_tampering"),
    ("MM26 Digital Twin aliases live Core state", "umbrella/mesh/core.py",
     [("        v = self.graph.view()", "        v = self.graph.data")],
     "ProcessBoundary.test_p05_building_a_twin_never_corrupts_the_core"),
    ("MM27 MIND arm ignores the Trust Graph", "umbrella/orchestrator.py",
     [('        why = self.mesh.route_permits("FOUNDER_CHANNEL", "MIND", capability)', "        why = []")],
     "Containment.test_m22_revoking_the_mind_route_refuses_the_mind_arm"),
    ("MM28 fabricated bridge telemetry", "umbrella/mesh/fabric.py",
     [('                     "states": self.evidence.transaction(txid),',
       '                     "states": ["RECEIVED", "SOURCE_EDGE_AUTHORIZED", "DISPATCHED", "REMOTE_EXECUTING", "DESTINATION_RESPONDED", "RESPONSE_VALIDATED", "COMPLETE"],')],
     "Containment.test_m09_revoking_one_route_leaves_other_arms_intact"),
    ("MM29 classification ignored", "umbrella/workers/edge_host.py",
     [('        why.append("CLASSIFICATION_MISMATCH")', "        pass")],
     "Octopus.test_m21_envelope_version_and_undeclared_fields_rejected"),
    ("MM30 Founder confirmation missing from the evidence order", "umbrella/mesh/fabric.py",
     [('            if self._confirming == args["transactionId"]:', "            if False:")],
     "Containment.test_m02_write_requires_founder_and_evidence_order_is_true"),
    ("MM31 Edge installs another Edge's policy", "umbrella/workers/edge_host.py",
     [('        why.append("POLICY_FOR_ANOTHER_EDGE")', "        pass")],
     "Octopus.test_m12_core_bypass_foreign_signatures_and_policy_schema"),
]] + [(n, f, e, "test_mesh." + o) for n, f, e, o in [
    ("MR01 the Core back on the data path (policy version)", "umbrella/mesh/fabric.py",
     [('                "policyVersion": status["policyVersion"]})', '                "policyVersion": self.core.policy_version})')],
     "Degraded.test_d01_network_split"),
    ("MR02 the data plane asks the Core for permission", "umbrella/mesh/fabric.py",
     [("        src_edge = self.edges.get(source_node)",
       '        self.core.route_permits(txn["sourceNode"], txn["destinationNode"], txn["operation"])\n        src_edge = self.edges.get(source_node)')],
     "Degraded.test_d01_network_split"),
    ("MR03 re-bind accepts a different node", "umbrella/mesh/graph.py",
     [('        if identity != n["identity"]:', "        if False:")],
     "Resilience.test_e02_restarted_edge_is_refused_until_founder_rebind"),
    ("MR04 replay records lost on Edge restart", "umbrella/workers/edge_host.py",
     [('SEEN = {r["txid"] for r in _load("seen-transactions.jsonl")}', "SEEN = set()")],
     "Resilience.test_e02_restarted_edge_is_refused_until_founder_rebind"),
    ("MR05 a discovered node may take routes", "umbrella/mesh/graph.py",
     [('            if self.node(end)["state"] != "CONNECTED":', "            if False:")],
     "Resilience.test_e03_discovered_node_is_not_trusted"),
    ("MR06 removing a node revokes unrelated routes", "umbrella/mesh/graph.py",
     [('                if node_id in (r["source"], r["destination"]):', "                if True:")],
     "Containment.test_m19_unavailable_destination_and_node_removal"),
    ("MR07 the Observatory writes to the evidence", "umbrella/mesh/observatory.py",
     [('        return [e for e in self._ledger.events(txid) if e["type"] == "TXN_STATE"]',
       '        self._ledger.append("TXN_STATE", correlation_id=txid, detail={"state": "OBSERVED"})\n        return [e for e in self._ledger.events(txid) if e["type"] == "TXN_STATE"]')],
     "Resilience.test_f02_observatory_writes_nothing_and_holds_no_authority"),
    ("MR08 the Observatory more confident than the machine", "umbrella/mesh/observatory.py",
     [('"REFUSED": "DENIED"', '"REFUSED": "ALLOWED"')],
     "Resilience.test_f01_observatory_reconstructs_and_explains_from_evidence"),
    ("MR09 revoked routes shown as writers", "umbrella/mesh/observatory.py",
     [('            if r["destination"] != node_id or r["state"] != "ACTIVE":', '            if r["destination"] != node_id:')],
     "Resilience.test_f01_observatory_reconstructs_and_explains_from_evidence"),
]] + [(n, f, e, "test_mesh." + o) for n, f, e, o in [
    ("MG01 the cockpit shows fewer refusals than the machine recorded", "umbrella/mesh/observatory.py",
     [('                "blocked": self.blocked(),', '                "blocked": [],')],
     "Resilience.test_g01_cockpit_export_is_exactly_the_evidence"),
    ("MG02 the cockpit rewrites a timeline", "umbrella/mesh/observatory.py",
     [('                "transactions": [dict(self.transaction(t), explanation=self.explain(t)) for t in seen],',
       '                "transactions": [dict(self.transaction(t), explanation=self.explain(t), timeline=[{"state": "COMPLETE", "at": "FABRIC", "time": 0, "reasons": None}]) for t in seen],')],
     "Resilience.test_g01_cockpit_export_is_exactly_the_evidence"),
]] + [(n, f, e, "test_mesh." + o) for n, f, e, o in [
    ("MG03 a presented envelope leaves no record of who asked", "umbrella/mesh/fabric.py",
     [('        self._state(txid, "RECEIVED", at="FABRIC", principal=txn["principal"], sourceNode=txn["sourceNode"],',
       '        if False: self._state(txid, "RECEIVED", at="FABRIC", principal=txn["principal"], sourceNode=txn["sourceNode"],')],
     "Containment.test_m07_replay_and_usage_count"),
]] + [(n, f, e, "test_mesh." + o) for n, f, e, o in [
    ("MP01 Edges never told the Core is gone", "umbrella/mesh/fabric.py",
     [('                edge.call("core_unavailable", {"since": self.core_since})', "                pass")],
     "Degraded.test_d01_network_split"),
    ("MP02 stale policy treated as current (Core down ignored)", "umbrella/workers/edge_host.py",
     [('    core_down = CORE_STATE["state"] == "CORE_UNAVAILABLE" or expired', "    core_down = False")],
     "Degraded.test_d01_network_split"),
    ("MP03 degraded read on a route that did not opt in", "umbrella/workers/edge_host.py",
     [("        elif not grace:", "        elif False:")], "Degraded.test_d01_network_split"),
    ("MP04 degraded write allowed", "umbrella/workers/edge_host.py",
     [('        if spec["kind"] == "WRITE":', "        if False:")], "Degraded.test_d01_network_split"),
    ("MP05 protected action confirmed without a current Core", "umbrella/workers/edge_host.py",
     [("    why, _ = _policy_checks(txn)                     # policy -- or the Core -- may have changed while the Founder decided",
       "    why = []")], "Degraded.test_d01_network_split"),
    ("MP06 degraded window ignored", "umbrella/workers/edge_host.py",
     [("        elif now > since + grace:", "        elif False:")], "Degraded.test_d01_network_split"),
    ("MP08 reconnection does not reconcile policy", "umbrella/mesh/fabric.py",
     [('            self.core_state, self.core_since = "CORE_ONLINE", None',
       '            self.core_state, self.core_since = "CORE_ONLINE", None\n            return {"core": "CORE_ONLINE"}')],
     "Degraded.test_d02_revocation_race_and_reconciliation"),
    ("MP09 an old bundle restores CORE_ONLINE", "umbrella/workers/edge_host.py",
     [('    if CORE_STATE["state"] == "CORE_UNAVAILABLE" and bundle["issuedAt"] > CORE_STATE["since"]:',
       '    if CORE_STATE["state"] == "CORE_UNAVAILABLE":')], "Degraded.test_d01_network_split"),
    ("MP10 degraded reported as a normal completion", "umbrella/mesh/fabric.py",
     [('        outcome = "COMPLETE_DEGRADED" if r.get("degraded") else "COMPLETE"', '        outcome = "COMPLETE"')],
     "Degraded.test_d01_network_split"),
    ("MP11 Observatory reports the Core green while it is gone", "umbrella/mesh/observatory.py",
     [('        core = "CORE_ONLINE" if h["core"]["state"] == "CORE_ONLINE" else "CORE_UNAVAILABLE"',
       '        core = "CORE_ONLINE"')], "Degraded.test_d04_observatory_reports_measured_mesh_states"),
    ("MP12 one Edge's death takes the other Edges down", "umbrella/mesh/fabric.py",
     [('            self._state(txid, "UNAVAILABLE", at="DESTINATION_EDGE", why=str(e))',
       '            self.shutdown()\n            self._state(txid, "UNAVAILABLE", at="DESTINATION_EDGE", why=str(e))')],
     "ProcessBoundary.test_p03_edge_and_product_deaths_are_contained"),
    ("MP13 the Core's death takes the data plane down", "umbrella/mesh/fabric.py",
     [('        if self.core_state == "CORE_ONLINE":\n            self.core_state, self.core_since = "CORE_UNAVAILABLE", time.time()',
       '        self.shutdown()\n        if self.core_state == "CORE_ONLINE":\n            self.core_state, self.core_since = "CORE_UNAVAILABLE", time.time()')],
     "Degraded.test_d01_network_split"),
    ("MP14 a Core speaking another protocol is accepted", "umbrella/mesh/core_client.py",
     [('        if hello.get("coreProtocol") != CORE_PROTOCOL_VERSION:', "        if False:")],
     "ProcessBoundary.test_p02_ipc_contract_version_malformed_oracle_and_timeout"),
    ("MP15 a malformed message kills the process", "umbrella/workers/host_common.py",
     [("            continue                       # a malformed line is refused; it never takes the process down",
       "            raise SystemExit(1)")],
     "ProcessBoundary.test_p02_ipc_contract_version_malformed_oracle_and_timeout"),
    ("MP16 a late reply is used as the answer", "umbrella/rpc.py",
     [('                if isinstance(msg.get("id"), int) and msg["id"] < rid:', "                if False:")],
     "ProcessBoundary.test_p02_ipc_contract_version_malformed_oracle_and_timeout"),
    ("MP17 the MIND arm degrades silently", "umbrella/orchestrator.py",
     [('            why = ["CORE_UNAVAILABLE: the Trust Graph cannot be consulted, so the MIND arm fails closed (%s)" % e]',
       "            why = []")], "Degraded.test_d01_network_split"),
    ("MP18 degraded reads allowed on writes or sensitive data", "umbrella/mesh/graph.py",
     [('                if spec["kind"] != "READ" or spec["classification"] not in DEGRADABLE_CLASSIFICATIONS:',
       "                if False:")], "Degraded.test_d03_only_low_risk_reads_may_opt_in"),
    ("MP19 degraded grace uncapped", "umbrella/mesh/graph.py",
     [("MAX_DEGRADED_READ_SECONDS = 60", "MAX_DEGRADED_READ_SECONDS = 3600")],
     "Degraded.test_d03_only_low_risk_reads_may_opt_in"),
    ("MP20 the Core offers a signing oracle", "umbrella/workers/core_host.py",
     [('         "twin": lambda: CORE.twin()})', '         "twin": lambda: CORE.twin(), "sign": lambda obj: CORE.sign(obj)})')],
     "ProcessBoundary.test_p02_ipc_contract_version_malformed_oracle_and_timeout"),
    ("MP21 a crashed Core goes unnoticed until the next probe", "umbrella/mesh/fabric.py",
     [('            self._core_down("the Trust Core process is not running")', "            pass")],
     "Degraded.test_d06_write_blocked_the_moment_the_core_process_dies"),
    ("MP22 a line already received is lost to the transport", "umbrella/rpc.py",
     [('        line, self._buf = self._buf.split(b"\\n", 1)', '        line, self._buf = self._buf.split(b"\\n", 1)[0], b""')],
     "ProcessBoundary.test_p04_two_replies_in_one_read_are_both_seen"),
]] + [(n, f, e, "test_synergy.Synergy." + o) for n, f, e, o in [
    ("MB01 WHITEBOXX accepts a claim UMBRELLA never signed", "umbrella/workers/whiteboxx_host.py",
     [('    if not BRIDGE_KEY or not F.verify_signature(BRIDGE_KEY, body, claim["carrierSignature"] or ""):', "    if False:")],
     "test_s02_tampered_or_foreign_claims_are_refused"),
    ("MB02 a claim chooses its own provenance channel", "umbrella/workers/whiteboxx_host.py",
     [('    sub = WK_CEILING.submit("MEDIATION", assertion, asserted_origin=claim["assertedOrigin"])',
       '    sub = WK_CEILING.submit("CONTROL" if claim["assertedOrigin"] else "MEDIATION", assertion, asserted_origin=claim["assertedOrigin"])')],
     "test_s04_a_claim_cannot_choose_its_own_provenance"),
    ("MB03 a stale claim reported as current", "umbrella/workers/whiteboxx_host.py",
     [('            "currentness": cur["currentness"], "isTrue": cur.get("is_true"),',
       '            "currentness": "CURRENT", "isTrue": cur.get("is_true"),')],
     "test_s03_stale_claims_are_expired_never_current"),
    ("MB04 WHITEBOXX's verdict written into MIND's answer", "umbrella/orchestrator.py",
     [('            extra = {"claim": claim, "verification": verdict,',
       '            sr["output"]["verified"] = True\n            extra = {"claim": claim, "verification": verdict,')],
     "test_s01_mind_reasons_whiteboxx_adjudicates_founder_decides"),
    ("MB05 the verdict claims the answer is true", "umbrella/workers/whiteboxx_host.py",
     [('"isTrue": cur.get("is_true"), "verified": cur.get("verified", False),', '"isTrue": True, "verified": True,')],
     "test_s01_mind_reasons_whiteboxx_adjudicates_founder_decides"),
    ("MB06 the claim is not bound to the exact answer", "umbrella/claims.py",
     [('"resultDigest": system_result["resultDigest"]', '"resultDigest": digest(out)')],
     "test_s01_mind_reasons_whiteboxx_adjudicates_founder_decides"),
    ("MB07 MIND's content leaks into WHITEBOXX", "umbrella/claims.py",
     [('    label = ("%s %s" % (system_result["operation"], out.get("intent") or "")).strip()[:LABEL_MAX]',
       '    label = ("%s %s" % (system_result["operation"], out.get("prose") or "")).strip()')],
     "test_s01_mind_reasons_whiteboxx_adjudicates_founder_decides"),
    ("MB08 undeclared claim fields accepted", "umbrella/workers/whiteboxx_host.py",
     [('    if not isinstance(claim, dict) or set(claim) != set(CLAIM_FIELDS) or claim.get("claimVersion") != CLAIM_VERSION:',
       "    if not isinstance(claim, dict):")],
     "test_s05_content_and_authority_never_cross_into_whiteboxx"),
]] + [(n, f, e, "test_federation.Federation_." + o) for n, f, e, o in [
    ("FD01 a transformation exceeds its ceiling", "umbrella/federation/truth.py",
     [("    return weakest if STRENGTH[weakest] <= STRENGTH[cap] else cap", "    return weakest")], "test_f01_truth_law"),
    ("FD02 absence of evidence treated as evidence", "umbrella/federation/truth.py",
     [("    if any(s in ABSENT for s in input_states):", "    if False:")], "test_f01_truth_law"),
    ("FD03 a role originates states beyond its ceiling", "umbrella/federation/truth.py",
     [("    return state in MAY_EMIT.get(role, frozenset())", "    return True")], "test_f01_truth_law"),
    ("FD04 a stale verification reported as verified", "umbrella/federation/truth.py",
     [('    return {"CURRENT": "VERIFIED", "EXPIRED": "STALE",', '    return {"CURRENT": "VERIFIED", "EXPIRED": "VERIFIED",')],
     "test_f07_disagreement_is_preserved_not_resolved"),
    ("FD05 a future-dated message accepted", "umbrella/federation/truth.py",
     [("    if asserted_at > now + FUTURE_SKEW:", "    if False:")], "test_f03_the_federation_envelope"),
    ("FD06 an AI-made approval accepted as a Founder decision", "umbrella/federation/decision.py",
     [('    if not F.verify_signature(founder_public_key, d, signed["signature"]):', "    if False:")],
     "test_f02_human_decisions_cannot_be_forged_stretched_or_reused"),
    ("FD07 a decision used outside its scope", "umbrella/federation/decision.py",
     [('        if d["scope"].get(k) != v:', "        if False:")],
     "test_f02_human_decisions_cannot_be_forged_stretched_or_reused"),
    ("FD08 a decision reused", "umbrella/federation/decision.py",
     [('    if used is not None and d["decisionId"] in used:', "    if False:")],
     "test_f02_human_decisions_cannot_be_forged_stretched_or_reused"),
    ("FD09 execution without authorisation", "umbrella/federation/decision.py",
     [("        if to not in NEXT[self.state]:", "        if False:")],
     "test_f02_human_decisions_cannot_be_forged_stretched_or_reused"),
    ("FD10 an envelope accepted without its sender's signature", "umbrella/federation/envelope.py",
     [('            return ["FAILED_INTEGRITY"], None', "            pass")], "test_f03_the_federation_envelope"),
    ("FD11 a replayed envelope accepted", "umbrella/federation/envelope.py",
     [("        if key in self._seen:", "        if False:")], "test_f03_the_federation_envelope"),
    ("FD12 replay protection lost on restart", "umbrella/federation/envelope.py",
     [('                self._seen = {json.loads(ln)["key"] for ln in f if ln.strip()}', "                self._seen = set()")],
     "test_f03_the_federation_envelope"),
    ("FD13 an envelope's truth state exceeds its sender's role", "umbrella/federation/envelope.py",
     [('        if env["truthState"] is not None and not may_emit(sender["role"], env["truthState"]):', "        if False:")],
     "test_f03_the_federation_envelope"),
    ("FD14 a communicator strengthens wording", "umbrella/federation/communicator.py",
     [("        if phrase not in PHRASES.get((kind, state), ()):", "        if False:")],
     "test_f05_a_communicator_cannot_launder_invent_hide_decide_or_impersonate"),
    ("FD15 a communicator restates a state", "umbrella/federation/communicator.py",
     [("        if state != items[about]:", "        if False:")],
     "test_f05_a_communicator_cannot_launder_invent_hide_decide_or_impersonate"),
    ("FD16 a communicator drops an unknown or a warning", "umbrella/federation/communicator.py",
     [('            v.append("OMITTED: %s must be explained" % must)', "            pass")],
     "test_f05_a_communicator_cannot_launder_invent_hide_decide_or_impersonate"),
    ("FD17 a communicator impersonates Captain Commander", "umbrella/federation/communicator.py",
     [('    if explanation.get("communicator") not in allowed_communicators:', "    if False:")],
     "test_f05_a_communicator_cannot_launder_invent_hide_decide_or_impersonate"),
    ("FD18 a decision attached without verification", "umbrella/federation/journey.py",
     [('        why = verify_decision(signed, founder_public_key, {"packetId": packet["packetId"]}, used=used)', "        why = []")],
     "test_f08_only_a_signed_founder_decision_decides"),
    ("FD19 UMBRELLA calls an unverified answer a recommendation", "umbrella/federation/journey.py",
     [('    status = "RECOMMENDATION" if (mind["state"] == "ADVISORY" and verification is not None',
       '    status = "RECOMMENDATION" if (mind["state"] == "ADVISORY" or verification is not None')],
     "test_f07_disagreement_is_preserved_not_resolved"),
    ("FD20 UMBRELLA loses MIND's unknowns", "umbrella/federation/journey.py",
     [('        unknowns = _unknown_index(sr["output"].get("structured"))', "        unknowns = []")],
     "test_f04_reason_verify_explain_decision_packet"),
    ("FD21 UMBRELLA authors an answer when MIND is gone (a fourth brain)", "umbrella/federation/journey.py",
     [('        mind = {"state": check_emit("UMBRELLA", "UNAVAILABLE"), "why": result.get("reasons", [])}',
       '        mind = {"state": "ADVISORY", "why": [], "answer": "UMBRELLA\'s own best guess"}')],
     "test_f06_degraded_without_communicator_or_mind"),
]] + [(n, f, e, "test_federation.Federation_." + o) for n, f, e, o in [
    ("FD22 a timed-out explanation reported as faithful", "umbrella/federation/journey.py",
     [('            packet["explanation"] = {"state": "UNAVAILABLE", "why": str(e)}\n            return packet\n        failures',
       '            packet["explanation"] = {"state": "FAITHFUL", "statements": []}\n            return packet\n        failures')],
     "test_f09_stalls_time_out_to_partial_results_never_to_success"),
    ("FD23 a hung system is not marked unavailable", "umbrella/adapters.py",
     [('            self._drop("UNAVAILABLE", str(e))\n            raise NotConnected("%s became UNAVAILABLE: %s" % (self.system_id, e))',
       '            raise NotConnected("%s became UNAVAILABLE: %s" % (self.system_id, e))')],
     "test_f09_stalls_time_out_to_partial_results_never_to_success"),
    ("FD24 a partial result reported as complete", "umbrella/federation/journey.py",
     [('    return {"layers": layers, "state": "COMPLETE" if all(layers.values()) else "PARTIAL"}',
       '    return {"layers": layers, "state": "COMPLETE"}')],
     "test_f09_stalls_time_out_to_partial_results_never_to_success"),
]]


def run_test(copy, test_id):
    p = subprocess.run([sys.executable, "-m", "unittest", test_id], cwd=os.path.join(copy, "tests"),
                       capture_output=True, text=True, timeout=600)
    # the unittest SUMMARY line decides, not whatever happened to be printed last (F-U45: a warning emitted at
    # interpreter exit once pushed the summary off the last line and turned a real failure into CRASH)
    summaries = [ln.strip() for ln in p.stderr.splitlines() if re.match(r"^(OK|FAILED \(.*\))", ln.strip())]
    tail = summaries[-1] if summaries else (p.stderr.strip().splitlines()[-1] if p.stderr.strip() else "")
    if p.returncode == 0 and tail.startswith("OK"):
        return "PASSED", tail
    if re.search(r"errors=\d", tail):
        return "ERRORED", tail
    if re.search(r"failures=\d", tail):
        return "FAILED", tail
    return "ERRORED", tail


def fresh_copy():
    d = tempfile.mkdtemp(prefix="umbrella-mutant-")
    shutil.copytree(ROOT, os.path.join(d, "repo"), ignore=shutil.ignore_patterns(".git", "__pycache__"))
    return os.path.join(d, "repo")


def main():
    results = {"controls": [], "mutants": []}
    owners = sorted({m[3] for m in MUTANTS})
    base = fresh_copy()
    for t in owners:
        status, tail = run_test(base, t)
        results["controls"].append({"test": t, "status": status})
        if status != "PASSED":
            print("CONTROL FAILED:", t, tail)
            print(json.dumps(results, indent=1))
            sys.exit(2)
    shutil.rmtree(os.path.dirname(base))
    for name, path, edits, owner in MUTANTS:
        copy = fresh_copy()
        target = os.path.join(copy, path)
        with open(target) as f:
            src = f.read()
        verdict, detail = None, ""
        for old, new in edits:
            if src.count(old) != 1:
                verdict, detail = "INVALID", "pattern found %d times" % src.count(old)
                break
            src = src.replace(old, new)
        if verdict is None:
            with open(target, "w") as f:
                f.write(src)
            try:
                py_compile.compile(target, doraise=True)
            except py_compile.PyCompileError as e:
                verdict, detail = "INVALID", str(e)[:120]
        if verdict is None:
            status, detail = run_test(copy, owner)
            verdict = {"FAILED": "KILLED", "PASSED": "SURVIVED", "ERRORED": "CRASH"}[status]
        results["mutants"].append({"mutant": name, "file": path, "owner": owner, "verdict": verdict,
                                   "detail": detail})
        print("%-9s %s" % (verdict, name), flush=True)
        shutil.rmtree(os.path.dirname(copy))
    counts = {}
    for m in results["mutants"]:
        counts[m["verdict"]] = counts.get(m["verdict"], 0) + 1
    results["counts"] = counts
    out = os.path.join(ROOT, "evidence", "mutation-results.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        json.dump(results, f, indent=1, sort_keys=True)
    print(json.dumps(counts))
    sys.exit(0 if counts.get("KILLED", 0) == len(MUTANTS) else 1)


if __name__ == "__main__":
    main()
