"""UMBRELLA 2 LAB -- DEVICE / EDGE FEDERATION. A connection is never an identity; illegal trust transitions are rejected;
constrained devices get a DECLARED degraded mode; events are strict; the firewall refuses on authority, purpose,
subject, privacy, version, freshness and device trust; the bus never interprets a semantic action."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.devices import bus as B  # noqa: E402

T0 = 1_000_000.0


class Devices(unittest.TestCase):
    def setUp(self):
        self.reg = B.DeviceRegistry(); self.reg.declare("paws-1", "wearable"); self.reg.transition("paws-1", "DEVICE_CONNECTED")
        self.fw = B.Firewall(self.reg)
        self.fw.subscribe("LION_LAND", types=["SEMANTIC_ACTION"], purposes=["play"], subjects=["kid-7"], privacy=["PUBLIC", "PERSONAL"], versions=["1"])
        self.fw.subscribe("HOLLYWOOD_ZERO", types=["SEMANTIC_ACTION"], purposes=["play"], subjects=["*"], privacy=["PUBLIC"], versions=["1"])

    def step(self, **kw):
        base = dict(type_="SEMANTIC_ACTION", version="1", subject="kid-7", purpose="play", privacy="PERSONAL", device="paws-1", payload={"action": "STEP"}, observed_at=T0)
        base.update(kw); return B.event(**base)

    def test_dv01_a_connection_is_never_an_identity_and_illegal_transitions_are_rejected(self):
        with self.assertRaises(B.IllegalDeviceTransition):
            self.reg.transition("paws-1", "DEVICE_ATTESTED")                                             # no attestation evidence
        with self.assertRaises(B.IllegalDeviceTransition):
            self.reg.transition("paws-1", "DEVICE_CALIBRATED")                                           # cannot skip attestation
        self.reg.transition("paws-1", "DEVICE_ATTESTED", evidence={"kind": "attestation", "by": "WHITEBOXX-sim"})
        self.reg.transition("paws-1", "DEVICE_CALIBRATED", evidence={"kind": "calibration"})
        self.reg.transition("paws-1", "DEVICE_UNTRUSTED")
        with self.assertRaises(B.IllegalDeviceTransition):
            self.reg.transition("paws-1", "DEVICE_CONNECTED")                                            # untrusted is terminal
        self.assertEqual(self.reg.devices["paws-1"]["history"], ["DEVICE_UNKNOWN", "DEVICE_DECLARED", "DEVICE_CONNECTED", "DEVICE_ATTESTED", "DEVICE_CALIBRATED", "DEVICE_UNTRUSTED"])

    def test_dv02_only_attested_devices_inject_and_the_firewall_refuses_each_violation(self):
        e = self.step()
        self.assertTrue(self.fw.deliver(e, "LION_LAND", now=T0).get("why", "").startswith("DEVICE_TRUST"))          # connected but not attested
        self.reg.transition("paws-1", "DEVICE_ATTESTED", evidence={"kind": "attestation"})
        self.assertTrue(self.fw.deliver(e, "LION_LAND", now=T0)["delivered"])
        cases = [("authority", self.step(type_="TELEMETRY"), "AUTHORITY"), ("purpose", self.step(purpose="marketing"), "PURPOSE"), ("subject", self.step(subject="kid-9"), "SUBJECT"),
                 ("privacy", self.step(privacy="SENSITIVE"), "PRIVACY"), ("version", self.step(version="2"), "VERSION"), ("freshness", self.step(observed_at=T0 - 60), "FRESHNESS"),
                 ("no subscription", e, "NO_SUBSCRIPTION")]
        for name, ev, code in cases:
            with self.subTest(name):
                r = self.fw.deliver(ev, "NOBODY" if name == "no subscription" else "LION_LAND", now=T0)
                self.assertFalse(r["delivered"]); self.assertTrue(r.get("why", "").startswith(code), r["why"])
        self.assertTrue(self.fw.deliver(e, "HOLLYWOOD_ZERO", now=T0).get("why", "").startswith("PRIVACY"))          # a PERSONAL event never reaches a PUBLIC-only subscriber
        with self.assertRaises(ValueError):
            B.event("SEMANTIC_ACTION", "1", "kid-7", "play", "PUBLIC", "paws-1", {"action": "TELEPORT"}, T0)         # not a semantic action

    def test_dv03_the_bus_never_interprets_and_products_do_so_in_their_own_worlds(self):
        e = self.step()
        self.assertEqual(B.interpret({"STEP": "walk the lion forward"}, e), "walk the lion forward")
        self.assertEqual(B.interpret({"STEP": "advance one scene"}, e), "advance one scene")
        self.assertEqual(B.interpret({}, e), "UNINTERPRETED")
        self.assertEqual(e["payload"], {"action": "STEP"})                                                   # unchanged by either interpretation

    def test_dv04_constrained_devices_get_a_declared_degraded_mode(self):
        self.reg.declare("paws-2", "wearable", constraints={"battery": 10})
        m = self.reg.negotiate("paws-2")
        self.assertEqual((m["mode"], m["actions"], m.get("declaredBecause")), ("LOW_POWER", ["STEP", "TURN", "BRAKE"], {"battery": 10}))
        self.reg.declare("paws-3", "wearable", constraints={"offline": True})
        self.assertEqual(self.reg.negotiate("paws-3")["mode"], "OFFLINE_QUEUE")
        self.assertEqual(self.reg.negotiate("paws-1")["mode"], "FULL")


if __name__ == "__main__":
    unittest.main()
