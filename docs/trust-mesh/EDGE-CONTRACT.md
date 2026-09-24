# EDGE CONTRACT — DRAFT (not implemented)

An Edge gate is a small deterministic enforcement node in front of exactly one sovereign product. It is NOT a copy
of WHITEBOXX and holds no product logic.

**It evaluates, for every crossing:** caller principal · source node · destination node (itself) · operation ·
target · workspace · session · capability reference · scope · policy version · payload digest · confirmation
requirement · replay · expiry · destination availability.

**It may:** verify capabilities and signed policy material; refuse with a precise reason; require Founder
confirmation; record evidence (digests and states, never raw payload); isolate its own product on instruction.

**It may not:** reason; answer product questions; widen scope; forward to any node other than its own product;
accept authority from a product response; treat route existence, discovery or ecosystem membership as permission;
act on expired, unverifiable or stale policy for any protected operation (fail closed).

**Authority engine inside an Edge.** The only proven authority engine is the frozen WHITEBOXX backbone. The draft
design runs one backbone instance per Edge process (sessions, `BackboneRequest.narrow`, `AuthorityEnvelope`,
`execute`), exactly as the UMBRELLA WHITEBOXX adapter does today. Who owns and names this code is a Founder
decision (see `IMPLEMENTATION-PLAN.md`).

**Local enforcement.** An Edge may enforce previously issued, signed, unexpired policy without contacting the policy
authority, but only for operations whose route contract marks them LOCAL_OK. Protected writes always require a live
Founder confirmation and fail closed if revocation state cannot be established.
