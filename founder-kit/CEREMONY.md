# Founder key ceremony (prepared under ruling R-03-003 — no key has been created)

**Status: FOUNDER_SIGNING_KEY = NOT_CONFIGURED.** Nobody but you can change that. Umbrella never generates, holds or
claims your identity.

## Creating the key (about ten minutes, once)
1. On a computer you trust, with nobody else's software watching: `python3 founder_tool.py keygen founder.key`.
   It refuses to overwrite an existing file and writes it readable only by you.
2. `python3 founder_tool.py show founder.key` prints your **public** key. That line is safe to share; it is the
   only thing Umbrella ever needs.
3. Make two backups of `founder.key` on offline media (for example two encrypted USB sticks in two places). Never
   email it, never paste it into a chat, never upload it — including to Claude.

## Connecting it (the integration point)
Give the public key line to the builder. It is recorded, as a human record with its date, in
`docs/founder/FOUNDER-PUBLIC-KEY.json`; from then on Umbrella verifies your signed decisions, challenges and degraded
reads (R-02-004) against it, and signed workflows move from NOT_CONFIGURED to available.

## If the key is lost (you can no longer sign)
Your written ruling, dated and recorded, declares the old public key RETIRED from a stated moment; you create a new
key and hand over its public key. Decisions signed with the old key after that moment are refused.

## If the key may be compromised (someone else could sign)
Sign a revocation with the old key if you still can, otherwise give a written ruling; the old key is REVOKED from
the stated moment, Umbrella opens incident mode and lists every decision the old key signed for your review; you
create a new key. A revoked key never becomes valid again.

## How Umbrella applies this
`umbrella/founder_keys.py` reads `docs/founder/FOUNDER-PUBLIC-KEY.json`. With no file, Umbrella is NOT_CONFIGURED and
verifies nothing. An ACTIVE key verifies decisions. A RETIRED (lost) key keeps the decisions it signed before its
retirement moment and none after. A REVOKED (possibly stolen) key is refused for everything presented after
revocation, even if the decision claims an earlier date, because a thief can write any date; and a revoked key can
never be made active again. Tested in `tests/test_founder_keys.py`.
