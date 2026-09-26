"""SIGNED ENVELOPES (Track 2 §006, §044): for federation across processes. The strict v2 envelope carries no signature
field; a wrapper does -- {"envelope", "signer", "signature"} -- so the signature covers exactly the envelope's canonical
bytes. The kernel accepts a wrapper only if the signer's key is explicitly registered, the signature verifies, and the
signer IS the envelope's source (no one signs in another system's name); then the envelope takes the normal strict path."""
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from ..canonical import canonical


def sign(env, signer, private_key):
    return {"envelope": env, "signer": signer, "signature": private_key.sign(canonical(env)).hex()}


def verify(wrapper, trust):
    """Every reason this wrapper must be refused; [] means the signature is good for this source."""
    if not isinstance(wrapper, dict) or set(wrapper) != {"envelope", "signer", "signature"}:
        return ["UNSIGNED_OR_MALFORMED_WRAPPER"]
    env, signer = wrapper["envelope"], wrapper["signer"]
    if signer not in trust:
        return ["UNKNOWN_SIGNER: %s has no registered key" % signer]
    why = []
    if not isinstance(env, dict) or env.get("sourceSystem") != signer:
        why.append("SIGNER_NOT_SOURCE: %s signed an envelope from %s" % (signer, env.get("sourceSystem") if isinstance(env, dict) else None))
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(trust[signer])).verify(bytes.fromhex(wrapper["signature"]), canonical(env))
    except (InvalidSignature, ValueError, TypeError):
        why.append("BAD_SIGNATURE: the signature does not match this envelope and %s's key" % signer)
    return why


def route_signed(kernel, wrapper, trust, now=None):
    why = verify(wrapper, trust)
    env = wrapper.get("envelope", {}) if isinstance(wrapper, dict) else {}
    if why:
        return kernel._refuse(env if isinstance(env, dict) else {}, "REFUSED", "SIGNATURE: " + "; ".join(why))
    return kernel.route(env, now=now)
