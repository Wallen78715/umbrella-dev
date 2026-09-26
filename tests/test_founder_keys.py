"""FOUNDER KEY INTEGRATION POINT (R-03-003): not configured means nothing verifies; a lost key's earlier decisions
stand; a compromised key is refused whatever date its decision claims; a revoked key never returns."""
import json
import os
import shutil
import tempfile
import time
import unittest

from harness import F
from umbrella import claims as CL, founder_keys as K
from umbrella.canonical import canonical

SCOPE = {"jobId": "JOB-X"}


def decision(key_path, issued, ttl=120):
    d = {"decisionId": "DEC-" + os.urandom(4).hex(), "authority": "FOUNDER", "decision": "approve", "scope": SCOPE,
         "issuedAt": issued, "expiresAt": issued + ttl, "reversibility": "REVERSIBLE",
         "authorityType": "FOUNDER_CHANNEL", "contextDigest": "0" * 64}
    return {"decision": d, "signature": CL._key(key_path).sign(canonical(d)).hex()}


class FounderKeys(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="fkeys-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.a, self.b = os.path.join(self.d, "a.key"), os.path.join(self.d, "b.key")
        self.pa, self.pb = F.generate_keypair(self.a), F.generate_keypair(self.b)

    def reg(self, keys):
        p = os.path.join(self.d, "FOUNDER-PUBLIC-KEY.json")
        with open(p, "w") as f:
            json.dump({"keys": keys}, f)
        return K.load(p)

    def test_fr01_not_configured_verifies_nothing(self):
        reg = K.load(os.path.join(self.d, "absent.json"))
        self.assertEqual(reg["status"], "NOT_CONFIGURED")
        self.assertEqual(K.verify(reg, decision(self.a, time.time()), SCOPE), ["FOUNDER_KEY_NOT_CONFIGURED"])

    def test_fr02_only_the_active_key_speaks(self):
        reg = self.reg([{"publicKey": self.pa, "state": "ACTIVE", "source": "ruling"}])
        now = time.time()
        self.assertEqual(K.verify(reg, decision(self.a, now), SCOPE), [])
        self.assertEqual(K.verify(reg, decision(self.b, now), SCOPE), ["NOT_SIGNED_BY_ANY_FOUNDER_KEY"])
        self.assertNotEqual(K.verify(reg, decision(self.a, now), {"jobId": "OTHER"}), [])

    def test_fr03_a_lost_key_keeps_its_past_but_has_no_future(self):
        now = time.time()
        reg = self.reg([{"publicKey": self.pa, "state": "RETIRED", "until": now - 30, "source": "ruling"},
                        {"publicKey": self.pb, "state": "ACTIVE", "source": "ruling"}])
        self.assertEqual(K.verify(reg, decision(self.a, now - 60), SCOPE, now=now), [])          # signed before loss
        self.assertEqual(K.verify(reg, decision(self.a, now - 10), SCOPE, now=now), ["KEY_RETIRED"])
        self.assertEqual(K.verify(reg, decision(self.b, now), SCOPE, now=now), [])

    def test_fr04_a_compromised_key_is_refused_even_when_it_backdates(self):
        now = time.time()
        reg = self.reg([{"publicKey": self.pa, "state": "REVOKED", "source": "ruling"},
                        {"publicKey": self.pb, "state": "ACTIVE", "source": "ruling"}])
        forged = decision(self.a, now - 100, ttl=300)                   # the thief claims an old, innocent date
        self.assertEqual(K.verify(reg, forged, SCOPE, now=now), ["KEY_REVOKED"])
        with self.assertRaises(K.KeyRegistryError):
            self.reg([{"publicKey": self.pa, "state": "REVOKED", "source": "ruling"},
                      {"publicKey": self.pa, "state": "ACTIVE", "source": "ruling"}])     # never again


    def test_fr05_a_development_key_never_speaks_in_production(self):
        dev = [{"publicKey": self.pa, "state": "DEV_INTEGRATION", "source": "dev package"}]
        prod = self.reg(dev)
        self.assertEqual(prod["status"], "NOT_CONFIGURED")
        self.assertEqual(K.verify(prod, decision(self.a, time.time()), SCOPE),
                         ["KEY_DEV_ONLY: a development key never speaks for the Founder in production"])
        p = os.path.join(self.d, "FOUNDER-PUBLIC-KEY.json")
        integ = K.load(p, mode="integration")
        self.assertEqual((integ["status"], K.verify(integ, decision(self.a, time.time()), SCOPE)), ("CONFIGURED", []))

    def test_fr06_the_registered_founder_key_is_the_uploaded_development_key(self):
        import json
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "founder", "FOUNDER-PUBLIC-KEY.json")) as f:
            reg = json.load(f)
        self.assertEqual([k["state"] for k in reg["keys"]], ["DEV_INTEGRATION"])
        self.assertEqual(reg["productionStatus"][:14], "NOT_CONFIGURED")
        self.assertEqual(len(bytes.fromhex(reg["keys"][0]["publicKey"])), 32)


if __name__ == "__main__":
    unittest.main()
