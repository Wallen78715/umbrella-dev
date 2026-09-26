"""TRACK 2 §006/§044: a signed envelope is accepted only from its registered source, untampered."""
import os
import shutil
import tempfile
import unittest

from harness import F
from umbrella import claims as CL
from umbrella.core import authority as A, kernel as K, peers as P, signing as S
from test_kernel import env


class Signing(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp(prefix="sign-")
        self.addCleanup(shutil.rmtree, d, True)
        self.keys, self.trust = {}, {}
        for sid in ("UMBRELLA", "WHITEBOXX"):
            path = os.path.join(d, sid + ".key")
            self.trust[sid] = F.generate_keypair(path)
            self.keys[sid] = CL._key(path)
        self.k = K.Kernel(A.Authority([{"principal": "UMBRELLA", "action": "ask", "target": "VERIFIER", "capability": "verify.hash", "purpose": "review"}]))
        self.peer = P.Peer("VERIFIER", "VERIFIER", "verify.hash")
        self.k.register(self.peer)

    def test_sg01_a_correctly_signed_envelope_is_routed(self):
        self.assertEqual(S.route_signed(self.k, S.sign(env(), "UMBRELLA", self.keys["UMBRELLA"]), self.trust)["state"], "RESULT")

    def test_sg02_tampering_spoofing_and_strangers_are_refused_before_any_peer(self):
        w = S.sign(env(), "UMBRELLA", self.keys["UMBRELLA"])
        w["envelope"]["purpose"] = "marketing"                                         # tampered after signing
        spoof = S.sign(env(), "WHITEBOXX", self.keys["WHITEBOXX"])                     # WHITEBOXX signs as UMBRELLA
        stranger = S.sign(env(), "UMBRELLA", self.keys["WHITEBOXX"])                   # the wrong key for the name
        ghost = S.sign(dict(env(), sourceSystem="GHOST"), "GHOST", self.keys["WHITEBOXX"])
        for w_, code in ((w, "BAD_SIGNATURE"), (spoof, "SIGNER_NOT_SOURCE"), (stranger, "BAD_SIGNATURE"), (ghost, "UNKNOWN_SIGNER"),
                         ({"envelope": env()}, "UNSIGNED_OR_MALFORMED_WRAPPER")):
            with self.subTest(code):
                r = S.route_signed(self.k, w_, self.trust)
                self.assertIn(code, str(r["refusalReason"]))
        self.assertEqual(self.peer.calls, 0)


if __name__ == "__main__":
    unittest.main()
