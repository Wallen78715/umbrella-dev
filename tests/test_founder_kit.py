"""The Founder key kit runs on the Founder's device without Umbrella; it must be byte-compatible with Umbrella."""
import importlib.util
import os
import stat
import tempfile
import time
import unittest
from tests._artifacts import needs  # UMBRELLA 2 Wave 1

from harness import F
from umbrella.canonical import canonical as umbrella_canonical
from umbrella.federation.decision import verify_decision

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("founder_tool", os.path.join(HERE, "founder-kit", "founder_tool.py"))
KIT = importlib.util.module_from_spec(spec)
spec.loader.exec_module(KIT)


@needs('captain_mind', 'mind', 'mind_bundle')
class FounderKit(unittest.TestCase):
    def test_fk01_the_kit_is_byte_compatible_with_umbrella(self):
        for obj in ({"b": 1, "a": [1, 2.5, "é"], "c": None}, {"x": {"y": True}}, [3, "ö", {"k": "v"}]):
            self.assertEqual(KIT.canonical(obj), umbrella_canonical(obj))
        d = tempfile.mkdtemp()
        me = KIT.keygen(os.path.join(d, "k"))
        self.assertEqual(me["keyId"], F.key_id(me["publicKey"]))
        ch = {"challengeId": "CH-1", "action": "x", "nonce": "n"}
        s = KIT.sign(os.path.join(d, "k"), ch)
        self.assertTrue(F.verify_signature(me["publicKey"], ch, s["signature"]))
        self.assertEqual(s["signer"], F.key_id(me["publicKey"]))
        dec = {"decisionId": "DEC-1", "authority": "FOUNDER", "decision": "approve", "scope": {"jobId": "JOB-0002"},
               "issuedAt": time.time(), "expiresAt": time.time() + 60, "reversibility": "REVERSIBLE",
               "authorityType": "FOUNDER_CHANNEL", "contextDigest": "0" * 64}
        self.assertEqual(verify_decision(KIT.sign(os.path.join(d, "k"), {"decision": dec}), me["publicKey"],
                                         {"jobId": "JOB-0002"}), [])
        tampered = KIT.sign(os.path.join(d, "k"), dec)
        tampered["decision"] = dict(dec, scope={"jobId": "JOB-9999"})
        self.assertTrue(verify_decision(tampered, me["publicKey"], {"jobId": "JOB-9999"}))   # signature breaks

    def test_fk02_the_key_is_private_and_never_replaced(self):
        d = tempfile.mkdtemp()
        me = KIT.keygen(os.path.join(d, "k"))
        mode = stat.S_IMODE(os.stat(os.path.join(d, "k", "founder.key")).st_mode)
        self.assertEqual(mode, 0o600)
        with self.assertRaises(SystemExit):
            KIT.keygen(os.path.join(d, "k"))                            # never silently overwritten
        self.assertEqual(KIT.show(os.path.join(d, "k"))["publicKey"], me["publicKey"])
        with open(os.path.join(d, "k", "founder.key")) as f:
            secret = f.read().strip()
        self.assertNotIn(secret, repr(KIT.show(os.path.join(d, "k"))))
        self.assertNotIn(secret, repr(KIT.sign(os.path.join(d, "k"), {"challengeId": "c"})))
        with self.assertRaises(SystemExit):
            KIT.sign(os.path.join(d, "k"), {"anything": "else"})        # nothing unrecognised is signed


    def test_fk03_the_kit_signs_a_degraded_read_umbrella_accepts(self):
        from harness import Rig
        from umbrella import degraded as DG
        from umbrella.canonical import digest
        g = Rig()
        try:
            g.u.disconnect("WHITEBOXX")
            env = g.envelope("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "briefing"},
                             capability="mind.ask")
            body = DG.signed_body(env, time.time())
            folder = os.path.join(g.dir, "founder-kit-key")
            os.makedirs(folder)
            with open(os.path.join(folder, "founder.key"), "w") as f, open(g.founder_key) as k:
                f.write(k.read())                                             # the rig's TEST key, in the kit's layout
            env["payload"]["degradedAuthorization"] = KIT.sign(folder, body)
            env["payloadDigest"] = digest(env["payload"])
            self.assertEqual(g.u.handle(env)["outcome"], "ANSWERED_UNVERIFIED")
        finally:
            g.destroy()


if __name__ == "__main__":
    unittest.main()
