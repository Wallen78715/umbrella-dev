"""PORTFOLIO REGISTRY battery: every project in any condition, and never a stated status passing as a verified one."""
import json
import os
import subprocess
import tempfile
import unittest
from tests._artifacts import needs  # UMBRELLA 2 Wave 1

from harness import F
from umbrella.portfolio import registry as R

from umbrella import paths as _paths  # noqa: E402
WBX_BUNDLE, MIND_BUNDLE = _paths.wbx_bundle(), _paths.mind_bundle()


@needs('captain_mind', 'mind', 'mind_bundle')
class Portfolio(unittest.TestCase):
    def test_p01_a_stated_status_never_passes_as_a_verified_one(self):
        with self.assertRaises(R.RegistryViolation):
            R.fact("FROZEN", "OBSERVED")                                  # an observation without evidence
        m = R.new_manifest("CYBERKIDZ", "CyberKidz", "PRODUCT", maturity="FROZEN")
        self.assertEqual(m["maturity"]["class"], "USER_STATED")
        m["maturity"] = {"value": "FROZEN", "class": "OBSERVED", "evidence": None}   # hand-edited promotion
        with self.assertRaises(R.RegistryViolation):
            R.validate(m)
        with self.assertRaises(R.RegistryViolation):
            R.observe(R.new_manifest("X", "X", "PRODUCT", maturity="PARTIAL"), "maturity", "FROZEN", None)

    def test_p02_registration_grants_no_work(self):
        m = R.new_manifest("HEALTHKIDZ", "HealthKidz", "PRODUCT", maturity="PARTIAL")
        self.assertEqual((m["stage"], m["allowedOperations"]), ("REGISTERED", ["read"]))
        with self.assertRaises(R.RegistryViolation):
            R.enable_work(m, "WORK_ENABLED", decision_ok=False)
        R.enable_work(m, "CONNECTED_READONLY", decision_ok=False)          # read-only stages need no decision
        R.enable_work(m, "WORK_ENABLED", decision_ok=True)
        self.assertIn("branch", m["allowedOperations"])
        self.assertIn("deploy", m["prohibitedOperations"])                 # work never implies deployment

    def test_p03_intake_is_verified_and_never_modifies_the_artefact(self):
        before = subprocess.run(["sha256sum", MIND_BUNDLE], capture_output=True, text=True).stdout.split()[0]
        i = R.intake_git_bundle(MIND_BUNDLE, "3018537ed5e2cc9ae651870de77bd1a2ae88b798")
        self.assertEqual((i["commit"][:7], i["files"]), ("3018537", 87))
        with self.assertRaises(R.RegistryViolation):
            R.intake_git_bundle(MIND_BUNDLE, "3018537ed5e2cc9ae651870de77bd1a2ae88b798", expected_sha256="0" * 64)
        with self.assertRaises(R.RegistryViolation):
            R.intake_git_bundle(MIND_BUNDLE, "0" * 40)                     # a commit the artefact does not hold
        after = subprocess.run(["sha256sum", MIND_BUNDLE], capture_output=True, text=True).stdout.split()[0]
        self.assertEqual(before, after)

    def test_p04_configured_is_not_connected(self):
        for state in ("CONNECTED", "READ_ONLY", "WORK_ENABLED", "EXPERIMENTAL"):
            with self.subTest(state), self.assertRaises(R.RegistryViolation):
                R.matrix_cell(state)                                          # contact is proven, never configured
        self.assertEqual(R.matrix_cell("CONNECTED", "a passing test id")["state"], "CONNECTED")
        self.assertEqual(R.matrix_cell("CONTRACT_READY")["state"], "CONTRACT_READY")
        with self.assertRaises(R.RegistryViolation):
            R.matrix_cell("LIVE")

    def test_p05_ai_lions_without_canon_cannot_receive_work(self):
        lion = R.new_manifest("AI_LION_01", "AI Lion 01", "AGENT", maturity="ROLE_CANON_REQUIRED",
                              maturity_class="UNKNOWN")
        self.assertFalse(R.assignable(lion))
        modeled = R.observe(R.new_manifest("HQ_LION_STRATEGY", "STRATEGY_LION", "AGENT", maturity="MODELED"),
                            "maturity", "MODELED", "captain_mind/capability_engine.py")
        self.assertFalse(R.assignable(modeled))                            # a recovered NAME is not a running agent
        runs = R.observe(R.new_manifest("BUILDER", "Builder", "AGENT", maturity="FUNCTIONAL"), "maturity", "FUNCTIONAL", "commits")
        self.assertTrue(R.assignable(runs))
        product = R.new_manifest("LION_BEAT", "Lion Beat", "PRODUCT", maturity="REVIEW_CANDIDATE")
        self.assertFalse(R.assignable(product))                            # only agents take work

    def test_p06_the_seeded_portfolio_is_honest(self):
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
        import portfolio_seed as S
        out = tempfile.mkdtemp()
        reg, matrix = S.seed(out, WBX_BUNDLE, MIND_BUNDLE, reproduce_captain=False)
        ms = {m["projectId"]: m for m in reg.all()}
        for pid in ("MIND", "WHITEBOXX", "CAPTAIN_MIND"):
            self.assertEqual(ms[pid]["source"]["class"], "OBSERVED")
            self.assertTrue(ms[pid]["source"]["evidence"])
        for pid, m in ms.items():
            if any(b.startswith("ARTIFACT_MISSING") for b in m["blockers"]):
                if m["maturity"]["value"] != "ARTIFACT_MISSING":             # an observed ABSENCE is an observation;
                    self.assertIn(m["maturity"]["class"], ("USER_STATED", "UNKNOWN"), pid)   # a status claim is not
                self.assertNotEqual(m["source"]["class"], "OBSERVED", pid)
        connected = [(a, b) for a, row in matrix.items() for b, c in row.items() if c["state"] == "CONNECTED"]
        self.assertEqual(sorted(connected), [("MIND", "UMBRELLA"), ("MIND", "WHITEBOXX"), ("UMBRELLA", "MIND"),
                                             ("UMBRELLA", "WHITEBOXX"), ("WHITEBOXX", "MIND"), ("WHITEBOXX", "UMBRELLA")])
        for pid, row in matrix.items():                                       # no product without its artefact
            if any(b.startswith("ARTIFACT_MISSING") for b in ms[pid]["blockers"]):  # claims any contact at all
                self.assertTrue(all(c["state"] in ("ARTIFACT_REQUIRED", "NOT_NEEDED") for c in row.values()), pid)
        self.assertTrue(all(c["evidence"] for row in matrix.values() for c in row.values() if c["state"] == "CONNECTED"))
        hq = sorted(m["name"] for m in ms.values() if m["projectId"].startswith("HQ_LION_"))
        self.assertEqual(hq, sorted(["STRATEGY_LION", "PRODUCT_LION", "EDUCATION_LION", "HEALTH_LION", "SAFETY_LION",
                                     "STORY_LION", "OPERATIONS_LION", "RESEARCH_LION"]))   # recovered, not invented
        for m in ms.values():
            if "_LION_" in m["projectId"]:
                self.assertEqual((m["maturity"]["value"], m["maturity"]["class"]), ("MODELED", "OBSERVED"))
                self.assertTrue(m["maturity"]["evidence"].startswith("captain_mind/capability_engine.py"))
                self.assertFalse(R.assignable(m))
        self.assertFalse(any(pid.startswith("AI_LION_") for pid in ms))
        stale = R.new_manifest("STALE_ENTRY", "left over", "PRODUCT", maturity="PARTIAL")
        reg.save(stale)
        reg2, _ = S.seed(out, WBX_BUNDLE, MIND_BUNDLE, reproduce_captain=False)      # re-seeding the same directory
        self.assertNotIn("STALE_ENTRY", {m["projectId"] for m in reg2.all()})       # nothing stale survives
        self.assertIn("VOICE and BODY layers NOT CONNECTED", " ".join(ms["CAPTAIN_MIND"]["blockers"]))


class AdapterContract(unittest.TestCase):
    def test_p07_declarations_are_admitted_only_within_the_contract(self):
        from umbrella.portfolio import adapter_contract as AC
        ok = dict(AC.SYNTHETIC_TEST_PRODUCT)
        self.assertEqual(AC.validate_declaration(ok), [])
        cases = {"overlap": dict(ok, writableSurfaces=["user_data"], authorityRequirements={"user_data": ["SESSION"]}),
                 "truth": dict(ok, truthStates=["OBSERVED", "VERIFIED"]),
                 "owner": dict(ok, stateOwnership="UMBRELLA"),
                 "authority": dict(ok, writableSurfaces=["notes"]),
                 "requests": dict(ok, supportedRequests=["DELETE_EVERYTHING"])}
        for name, d in cases.items():
            with self.subTest(name):
                self.assertTrue(AC.validate_declaration(d), name)
        self.assertTrue(AC.validate_declaration(dict(ok, extra=1)))

    def test_p08_unknown_recovery_keeps_a_product_registered(self):
        from umbrella.portfolio import adapter_contract as AC
        self.assertEqual(AC.highest_stage(AC.SYNTHETIC_TEST_PRODUCT), "CONNECTED_READONLY")
        self.assertEqual(AC.highest_stage(dict(AC.SYNTHETIC_TEST_PRODUCT, recovery="UNKNOWN")), "REGISTERED")
        self.assertEqual(AC.highest_stage(AC.TEMPLATE_FOR_REAL_PRODUCTS), "REGISTERED")   # a template is not a product
        writable = dict(AC.SYNTHETIC_TEST_PRODUCT, writableSurfaces=["notes"],
                        authorityRequirements={"notes": ["FOUNDER_CONFIRMATION"]})
        self.assertEqual(AC.highest_stage(writable), "WORK_ENABLED")


if __name__ == "__main__":
    unittest.main()
