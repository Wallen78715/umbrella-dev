"""TRACK 2 PHASE 14: the chaos campaign is clean on honest code, reproducible from its seed, and able to say NO --
and the kernel never lets two live calls share one idempotency key (D-T2-011)."""
import time
import unittest

import harness  # noqa: F401
from umbrella.core import authority as A, kernel as K, mission as M, peers as P
from umbrella.lab import chaos as CH
from test_mission import envelope_for, step


class Chaos(unittest.TestCase):
    def test_ch01_honest_code_survives_chaos_without_violation(self):
        for seed in (7, 11):
            with self.subTest(seed=seed):
                s = CH.campaign(seed)
                self.assertEqual((s["violations"], s["kernelRaised"]), ([], 0))
                self.assertTrue(s["refusalCodes"])

    def test_ch02_the_same_seed_gives_the_same_campaign(self):
        self.assertEqual(CH.campaign(23)["digest"], CH.campaign(23)["digest"])               # §071

    def test_ch03_the_campaign_can_say_no(self):
        s = CH.campaign(7, defect="retry_new_key")
        self.assertTrue(any(v.startswith("DOUBLE_EXECUTION") for v in s["violations"]), s["violations"])

    def test_ch04_two_live_calls_never_share_one_key(self):
        g = [{"principal": "UMBRELLA", "action": "ask", "target": "SLOW", "capability": "act", "purpose": "mission"}]
        k = K.Kernel(A.Authority(g))
        ext = P.ExternalService("SLOW", "act", behaviour="slow_start", hang_s=0.15)
        k.register(ext)
        m = M.Mission("DBL", "mission", [step("pay", "SLOW", consequential=True, idempotent=True, timeoutMs=40)]).run(k, envelope_for)
        time.sleep(0.4)
        self.assertEqual((ext.effects_by_key, m.steps["pay"]["state"]), ({"DBL:pay": 1}, "OUTCOME_UNKNOWN"))


if __name__ == "__main__":
    unittest.main()
