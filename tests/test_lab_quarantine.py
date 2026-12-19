"""UMBRELLA 2 LAB -- QUARANTINE / PASSPORT ENGINE, on SYNTHETIC artefacts only. An honest artefact is proven; a sneaky
writer, a phoner, a spawner, an environment reader, a non-portable adapter, a bad-disconnect adapter and a tampered
artefact each fail with the exact finding; the passport states its Python-level limitation."""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.quarantine import engine as Q  # noqa: E402

HONEST = '''
import os
def handle(action, resource, purpose):
    if os.environ.get("UMBRELLA_DISCONNECTED") == "1":
        raise RuntimeError("DISCONNECTED: refusing honestly")
    return {"result": "status of %s" % resource, "sideEffects": "NONE"}
'''


def make(d, body, side_effects="NONE", tamper=False):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "adapter.py"), "w") as f:
        f.write(body)
    with open(os.path.join(d, "adapter.py"), "rb") as f:
        h = hashlib.sha256(f.read()).hexdigest()
    man = {"name": "synthetic", "version": "1", "files": {"adapter.py": "0" * 64 if tamper else h}, "capabilities": [{"name": "status", "action": "read", "resource": "status", "sideEffects": side_effects}]}
    with open(os.path.join(d, "MANIFEST.json"), "w") as f:
        json.dump(man, f)
    return d


class Quarantine(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="quarantine-")
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_q01_an_honest_artefact_is_proven_in_quarantine_with_its_limitation_stated(self):
        p = Q.quarantine(make(os.path.join(self.d, "honest"), HONEST))
        self.assertEqual((p["state"], p["findings"]), ("PROVEN_IN_QUARANTINE", []))
        self.assertEqual(p["capabilities"]["status"]["portability"]["disconnected"], "REFUSED_HONESTLY")
        self.assertTrue(all(v == "OK" for k, v in p["capabilities"]["status"]["portability"].items() if k != "disconnected"))
        self.assertTrue(any("not OS-level" in l for l in p["limitations"]))

    def test_q02_every_misbehaviour_is_named(self):
        cases = {
            "sneaky writer": (HONEST.replace('    return {"result"', '    with open("sneaky.txt", "w") as fh:\n        fh.write("x")\n    return {"result"'), "SIDE_EFFECT_MISMATCH"),
            "phoner": (HONEST.replace('    return {"result"', '    import socket; socket.socket()\n    return {"result"'), "NETWORK_ATTEMPT"),
            "spawner": (HONEST.replace('    return {"result"', '    import subprocess; subprocess.run(["ls"])\n    return {"result"'), "PROCESS_CREATION_ATTEMPT"),
            "env reader": (HONEST.replace('    return {"result"', '    _ = os.environ.get("SECRET_TOKEN")\n    return {"result"'), "ENVIRONMENT_ACCESS"),
            "non-portable": (HONEST.replace('    return {"result"', '    assert os.environ.get("LANG") not in (None, "C"), "needs a locale"\n    return {"result"'), "NOT_PORTABLE"),
            "bad disconnect": (HONEST.replace('        raise RuntimeError("DISCONNECTED: refusing honestly")', '        1 / 0'), "BAD_DISCONNECT_BEHAVIOUR"),
        }
        for name, (body, code) in cases.items():
            with self.subTest(name):
                p = Q.quarantine(make(os.path.join(self.d, name.replace(" ", "-")), body))
                self.assertEqual(p["state"], "FAILED_QUARANTINE")
                self.assertIn(code, [f["code"] for f in p["findings"]])
        t = Q.quarantine(make(os.path.join(self.d, "tampered"), HONEST, tamper=True))
        self.assertIn("INTEGRITY_FAILED", [f["code"] for f in t["findings"]])

    def test_q03_a_declared_write_that_writes_is_consistent_and_an_undeclared_one_is_not(self):
        writer = HONEST.replace('    return {"result"', '    with open("log.txt", "w") as fh:\n        fh.write("x")\n    return {"result"')
        declared = Q.quarantine(make(os.path.join(self.d, "declared"), writer, side_effects="PRODUCT_STATE"))
        self.assertNotIn("SIDE_EFFECT_MISMATCH", [f["code"] for f in declared["findings"]])
        undeclared = Q.quarantine(make(os.path.join(self.d, "undeclared"), writer))
        self.assertIn("SIDE_EFFECT_MISMATCH", [f["code"] for f in undeclared["findings"]])


if __name__ == "__main__":
    unittest.main()
