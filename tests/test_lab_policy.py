"""UMBRELLA 2 LAB -- POLICY COMPILER. A policy compiles into an executable guard: deny by default; MAY_NOT outranks MAY;
every verdict names its rule, policy version and digest; a policy edited under the same version is detected; the diff
shows new, removed, widened and narrowed authority; only a human may be granted 'authorize'."""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.policy import compiler as C  # noqa: E402

P7 = {"version": "P7", "rules": [{"id": "mind-advises", "principal": "MIND", "may": ["advise", "read"], "mayNot": ["execute", "mutate"], "resources": [], "purposes": ["explain"]},
                                 {"id": "founder", "principal": "FOUNDER", "may": ["authorize", "read"], "mayNot": []},
                                 {"id": "captain-status", "principal": "CAPTAIN", "may": ["read"], "resources": ["status"], "purposes": ["present"], "until": 2000}]}


class Policy(unittest.TestCase):
    def setUp(self):
        self.g = C.compile_policy(P7)

    def test_pc01_mind_may_advise_but_may_not_execute_is_executable(self):
        self.assertEqual(self.g.check("MIND", "advise", "story", "explain", 100)["verdict"], "ALLOW")
        d = self.g.check("MIND", "execute", "story", "explain", 100)
        self.assertEqual((d["verdict"], d["rule"]), ("DENY", "mind-advises"))
        self.assertTrue(d["why"].startswith("MAY_NOT"))
        self.assertEqual(self.g.check("MIND", "advise", "story", "marketing", 100)["verdict"], "DENY")           # purpose limitation
        self.assertTrue(self.g.check("WHITEBOXX", "verify", "x", "y", 100)["why"].startswith("DEFAULT_DENY"))    # deny by default

    def test_pc02_prohibition_outranks_permission_even_when_both_match(self):
        p = copy.deepcopy(P7); p["rules"].append({"id": "sneaky", "principal": "MIND", "may": ["execute"], "resources": [], "purposes": []})
        self.assertEqual(C.compile_policy(p).check("MIND", "execute", "story", "explain", 100)["verdict"], "DENY")

    def test_pc03_every_verdict_names_version_and_digest_and_version_reuse_is_detected(self):
        v = self.g.check("CAPTAIN", "read", "status", "present", 100)
        self.assertEqual((v["verdict"], v["policyVersion"], v["policyDigest"]), ("ALLOW", "P7", C.digest(P7)))
        self.assertEqual(self.g.check("CAPTAIN", "read", "status", "present", 2000)["verdict"], "DENY")            # expired exception
        self.assertTrue(self.g.check("CAPTAIN", "read", "status", "present", 100, presented_version="P6")["why"].startswith("POLICY_VERSION_MISMATCH"))
        edited = copy.deepcopy(P7); edited["rules"][0]["mayNot"] = []                                                # same version, different bytes
        self.assertFalse(C.check_version_binding({"P7": C.digest(P7)}, edited)["ok"])
        self.assertTrue(C.check_version_binding({"P7": C.digest(P7)}, P7)["ok"])

    def test_pc04_only_a_human_may_be_granted_authorize(self):
        p = copy.deepcopy(P7); p["rules"].append({"principal": "MIND", "may": ["authorize"]})
        with self.assertRaises(ValueError):
            C.compile_policy(p)

    def test_pc05_the_diff_shows_authority_changes_not_text_changes(self):
        p8 = copy.deepcopy(P7); p8["version"] = "P8"
        p8["rules"][2] = {"id": "captain-status", "principal": "CAPTAIN", "may": ["read"], "resources": [], "purposes": ["present"], "until": None}   # widened: any resource, no expiry
        p8["rules"][0]["mayNot"] = ["execute"]                                                                       # lifted prohibition on mutate
        d = C.diff(P7, p8)
        self.assertEqual(d["liftedProhibitions"], [("MIND", "write")])                                             # 'mutate' normalizes to 'write' (§154)
        self.assertTrue(any(w["principal"] == "CAPTAIN" and w["action"] == "read" for w in d["widenedScope"]))
        self.assertTrue(any(x[4] == 2000 for x in d["expiredExceptions"]))
        self.assertEqual(C.diff(P7, P7)["widenedScope"], [])


if __name__ == "__main__":
    unittest.main()
