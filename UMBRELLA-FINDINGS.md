# UMBRELLA — FINDINGS

Nothing here is repaired inside a frozen system. Frozen-system findings are recorded; UMBRELLA findings say what
was done.

## Carried from Phase 0 — MIND (`47f41a4`)
- **F-M1** START-HERE §2 still says the repair candidate "earned its frozen status independently"; the correction
  exists only in `mega/master/PROVENANCE-ADOPTION-98c731c.json`.
- **F-M2** `pyproject.toml` does not package `mind_language`, a listed surface. UMBRELLA runs from the checkout and
  is unaffected.
- **F-M3** MIND's tests leak temporary directories (MIND's own open finding, reproduced).
- **F-M4** A later lineage (`1f20f82`, mind-next-02-candidate) exists in another session under a separate closure
  programme. Per Founder ruling UMBRELLA pins `47f41a4`; a re-freeze changes `MIND_MANIFEST` and re-runs the gate.

## Carried from Phase 0 — WHITEBOXX (`469293d`)
- **F-W1** Two batteries import `dispose` from `/tmp`. **65/67 pass as shipped; 67/67 with the frozen `ops/` on the
  search path.** The "fresh materialization" claim was overstated.
- **F-W2** The review bundle has no `whiteboxx-pre-external-01` tag; the estate bundle's annotated tag `b364ecf`
  peels to `469293d`. The documented reconstruction step fails as written.
- **F-W3** `confirm_by_human()` sets a flag; the frozen code calls it itself (`backbone/closed_loop.py:143`,
  `snap/airlock.py:122`, `home/redundancy.py:172`). It is not evidence of a human act across the UMBRELLA boundary.
- **F-W4** Neither system knows the other; WHITEBOXX lists MIND federation as deliberately out of scope.
- **F-W5** WHITEBOXX's BRAIN/CORTEX/COMMAND cognition is NOT_CONNECTED.
- **F-W6** 175 commits authored "WBC-MEGA-003 Independent Auditor" are not evidence of independent review.
- **F-W7** The backbone has no public setter for the human decision; the adapter sets it as WHITEBOXX's batteries do.
- **F-W8** Sessions and challenges live in the adapter's memory. Consumed nonces are persisted, but because
  challenges do not survive a restart, the persisted nonces guard nothing reachable today (defence in depth).

## Found while building UMBRELLA
- **F-U1** The builder runs as root, so `chmod a-w` on the frozen checkouts is not enforced. Protection is
  detection: commit, tree and full porcelain status (including untracked and ignored) before and after every gate.
- **F-U2** DEFECT, fixed: WHITEBOXX's `execute()` refusal reasons (`why_not`) were dropped from the result. Found
  by the first battery run. Mutant M26 now guards it.
- **F-U3** DEFECT, fixed: a refusal MIND raises inside `execute()` (e.g. a second screenplay) was buried in a
  nested detail. Surfaced verbatim; M27 guards it. Such refusals arrive as FAILED, not REFUSED; UMBRELLA does not
  reclassify them.
- **F-U4** HARNESS DEFECT, fixed: mutant M03 was a no-op on the test data (MIND writes `UNKNOWN_NOTHING_ENTERED`,
  never a bare `"UNKNOWN"`), so its first survival meant nothing. Test and mutant strengthened.
- **F-U5** REDUNDANT GUARD, fixed: M15 (nonce) first survived because UMBRELLA's router blocked the replay first.
  A direct authority-boundary replay test now owns it.
- **F-U6** The gate refused a run because one of the builder's tests leaked a file handle and broke result-line
  accounting. Fixed in the test; the gate was not weakened.
- **F-U7** RESOLVED by Founder ruling: bearer sessions rejected. Replaced by request-bound session capabilities (protocol 1.1.0). Tests FU7-*, mutants M29–M33, M36.
- **F-U8** RESOLVED by Founder ruling as an explicit boundary: `UMBRELLA_ENFORCED`, single gateway, mechanically
  proven. MIND itself still cannot verify authority; this is stated, not hidden. Tests FU8-*, mutants M34, M35, M37.
- **F-U9** The Founder confirmation proves key possession, not presence. The private key is protected by file mode
  0600 only.
- **F-U10** Third-party dependency: `cryptography` (Ed25519), version 46.0.6 in this environment.
- **F-U11** Coverage limits (revised in Phase 1b): `mind.report` is proven for all six manifest kinds and
  `mind.anchor` for refusal and success. `mind.ingest` remains proven only on MIND's refusal path, because a
  positive ingest needs an empty project and project creation is NOT_CONNECTED.
- **F-U15** `mind.reveal_secret` is gated and reaches MIND, but no connected read surface (any `mind.ask` intent
  or manifest report kind) exposes a secret id, and its character arguments are entity ids that MIND's contract
  calls unstable. A Founder cannot use it through UMBRELLA today. It stays in the manifest so that any future
  use is gated; making it usable needs a MIND read surface that names secrets — a MIND-side change.
- **F-U16** TEST DEFECT, fixed: the first reveal test depended on a source another test had registered. In the
  shared rig MIND refused earlier, at evidence resolution with UNKNOWN — correct behaviour, wrong test. The test now
  registers its own source and passes alone and in the suite.
- **F-U17** CLEAN ROOM: in Phase 1b the UMBRELLA bundle was cloned fresh, both frozen systems were materialized
  from their own bundles against the pins, and the gate passed with both unchanged. This was still the same machine
  and the same builder; it proves reconstruction from artefacts, not independence.
- **F-U12** MIND's `validate_bridge_request/response` are not used. They define a Captain-bridge schema (domains
  WORLD/CHARACTER/SCENE/EVIDENCE); MIND's contract §11 permits calling the Platform API directly.
- **F-U13** The Founder ruling addressed the builder as "Fabel"; this session ran as Claude Opus 5.5 and every
  UMBRELLA commit records that.
- **F-U14** Challenge expiry uses wall-clock time; WHITEBOXX's envelope TTL (monotonic) independently bounds
  execution after confirmation.

## Phase 1A (after Founder ruling F-U7 / F-U8)
- **F-U18** TEST WEAKNESS, fixed before the campaign: the first capture test changed the messageId as well as the
  payload, so a mutant removing payload binding (M30) would have survived on messageId binding alone. The attacker
  now keeps the messageId and swaps only the payload.
- **F-U19** The new source-scan test leaked file handles (same class as F-U6); fixed before any gate run.
- **F-U20** Found by the Phase 1A clean-room campaigns. The two principal checks — WHITEBOXX's session check and
  the capability's own — back each other up in R11, so a mutant removing either survived there: first M11, then,
  after I claimed the fix was complete without a run to show it, M38. (My first draft of this finding also described
  the shadowing backwards.) Each guard now has a test that only it can pass: the router passes the wrong principal
  with a valid proof (owner of M11), and a valid proof names another principal than the request executes for
  (owner of M38). One guard remains deliberately unmutated as unobservable defence in depth: discarding a write
  grant after its callback (a used grant is refused anyway).
- **F-U21** The reveal_secret success test uses a TEST ORACLE (`tests/fixtures/mind_oracle.py`) that opens the same
  MIND runtime read-only in a separate process to learn the secret id. UMBRELLA itself still has no such path.
- **F-U22** Protocol 1.1.0 is a breaking change: 1.0.0 envelopes are refused, by design.
- **F-U23** A fresh universe (`UMBRELLA_MIND_PROJECT=fresh:<id>`) is opened with `MindPlatform(root, id)` — the Platform
  API — not through the workstation's project registry.

## Trust Mesh (Founder ruling: option (a), synthetic nodes, UMBRELLA-side federation)
- **F-U24** The Trust Mesh is UMBRELLA-owned: UMBRELLA TRUST CORE, UMBRELLA EDGE GATE, UMBRELLA TRUST FABRIC, and an
  UMBRELLA-owned federated evidence store. Edges import the frozen WHITEBOXX backbone unmodified and are labelled
  "Powered by WHITEBOXX backbone 469293d". No artefact may name them WHITEBOXX CORE or WHITEBOXX EDGE (test m20).
- **F-U25** FIXED (Phase E): Edge signing keys live only in the Edge process, so a restarted Edge has a new key and
  peers refuse it until the Founder confirms a `REBIND_EDGE` change, which must carry the node's unchanged handshake.
  Replay and usage records persist across the restart. Test e02; mutants MR03, MR04.
- **F-U26** MIND's arm is the Phase 1A chain, registered as UMBRELLA-EDGE-MIND with no Edge signing key. No
  product-to-MIND route exists or is proven; the Trust Graph can only tighten the MIND arm (revoke, isolate).
- **F-U27** SYNTHETIC PROOF CEILING: TEST-NODE-* prove generic mechanics only. Nothing here shows that CyberKidz,
  HealthKidz, Lion Land, Captain Commander, Hollywood Zero or HQ is connected, or that any real data contract is right.
- **F-U28** Builder defects caught before the gate: the Founder confirmation was first recorded after delivery
  instead of before (evidence order); a meaningless line and an over-promising test name in the first test draft;
  a source scanner that credited enclosing functions; a test that would have crashed rather than failed (crash is
  not kill); a missing case for an Edge handed another Edge's policy.
- **F-U29** Policy reaches Edges by Fabric push. An Edge that misses a push fails closed on the next transaction
  (POLICY_STALE_AT_EDGE, proven). There is no pull/refresh yet.
- **F-U30** When policy expires, every operation fails closed. The directive allows explicitly designed degraded
  reads; none is designed, so none exists. Performance is not measured.
- **F-U31** The Trust Core's signing key is a 0600 file in UMBRELLA's state directory; under root that mode is not
  enforced (see F-U1).
- **F-U32** Found by the first mesh clean-room campaign (at `2612d80`): 11 of 69 mutants were CRASH, not KILLED —
  MM03, MM05, MM06, MM09, MM10, MM11, MM12, MM13, MM15, MM29, MM31. Cause: when a mutant let a crossing succeed, the
  owning test read `r["reasons"]` on a result that has none and raised `KeyError` before its assertion could fail.
  A crash is not a kill, so those guards were unproven. All 28 such reads now use `.get("reasons", [])`; the 11 were
  re-run individually and are KILLED on assertions, and the clean room was rebuilt from scratch.

## Phase E / F (resilience, observatory)
- **F-U33** FALSE CLAIM IN A DELIVERED CANDIDATE. `umbrella-02-trust-mesh-candidate` stamped every transaction with
  `coreOnDataPath: false`, but its Fabric read `core.policy_version` and wrote evidence through the Core object on
  every transaction. Proven mechanically: the new Core-down test (e01), run against that candidate's `fabric.py`,
  fails with "TRUST CORE UNAVAILABLE (touched: evidence)". Fixed: the policy version now comes from the source Edge's
  installed policy, and the Fabric writes evidence through its own handle to UMBRELLA's store. MR01 and MR02 restore
  each half of the defect and are killed. The `umbrella-02` tag is not moved; this finding is the correction.
- **F-U34** The refactor for F-U33 changed the line mutant MM28 targets. The campaign's pattern pre-check reported it
  before any run; MM28 was re-targeted and re-verified KILLED rather than left to report INVALID.
- **F-U35** What "Core down" proves: the Fabric and Edges complete reads and Founder-confirmed writes without touching
  the Core, and no policy can be pushed. It does NOT prove a separately hosted Core: Core and Fabric still share one
  UMBRELLA process and one evidence file, so if that process stops, both planes stop.
- **F-U36** The Observatory is built from the evidence file (read and chain-verified, never written) and a twin
  SNAPSHOT taken at construction; a long-lived Observatory can therefore show a stale graph. It reports only stages
  the evidence holds (MR08) and never counts a revoked route as a writer (MR09).
- **F-U30** revised: performance is now MEASURED on the builder machine (evidence/performance.json): Edge-to-Edge
  read median 3.1 ms, Founder-confirmed write 4.4 ms of machine time, MIND ask through the WHITEBOXX gate 10.8 ms
  (n = 20 each; local pipes, no network). Degraded reads under expired policy are still not designed, so none exist.

## Phase G (observatory page)
- **F-U37** EVIDENCE DEFECT, found by the Phase G page: envelopes presented through `Fabric.dispatch()` (e.g. a
  replay) got no RECEIVED record, so the evidence could not say who asked, from where, or to where -- the page
  crashed on the missing fields. Fixed at the source: every presentation is recorded with the identities it CLAIMS,
  before any Edge rules on them (a replayed transaction now shows two RECEIVED records). MG03 guards it. The page
  also shows a missing field as "not recorded" instead of failing.
- **F-U38** Caught in screenshot review, before publishing: the first page draft lit a corridor gold whose destination
  was isolated (more confident than the machine), and its code described the Core as signing policy for MIND, which
  it does not (MIND's arm is governed by the Trust Graph check). A corridor is now lit only if ACTIVE with both ends
  CONNECTED; the dotted lines are labelled "governed by the Trust Core".
- **F-U39** The page is a static snapshot of one recorded run, not live. Replay steps play at an even pace (recorded
  times are in the evidence). Web fonts load from Google Fonts with system fallbacks. The MIND panel quotes values
  captured from the run's result; the Phase 1A ledger holds only their digest.
- **F-U40** Found by the Phase G clean-room campaign (at `41045bb`): mutant MM25 ("evidence records the payload")
  SURVIVED. My F-U37 fix moved the normal-path RECEIVED record into `dispatch()`, leaving MM25's target on the rare
  source-unavailable branch, which no secrecy test exercises. The property held in the code but was no longer proven
  where every transaction writes. MM25 now targets the `dispatch()` record; re-verified KILLED; clean room rebuilt.

## Mutant reachability (assurance of the assurance)
- **F-U41** A mutant's kill only means something if its owning test executes the guard the mutant removes. After
  MM28 (F-U34) and MM25 (F-U40) lost their targets to refactors, `tests/reachability.py` now checks this for every
  mutant: a probe loaded into every Python process of the run (`tests/probe/sitecustomize.py`, including all worker
  processes) records whether the exact guard line executes under the owning test on an UNMUTATED copy. Validated
  both ways before use: a line inside an Edge worker process is REACHED, and MM25's old target at `41045bb` is
  UNREACHED -- the audit would have caught F-U40 before the clean room did.
- **F-U42** The first full audit found one UNREACHED edit: M17's second edit (line 249, the read-gate call it
  rewrites). That line is unreachable in the unmutated program precisely because M17's guard -- the first edit,
  which IS reached -- refuses first. The rule is now explicit: a mutant's first edit is its GUARD and must be
  reached; later edits are GLUE, reported when unreached rather than hidden. Only M17 has glue today.

## Phase 6 (separate Core, degraded reads)
- **F-U43** The UMBRELLA TRUST CORE is now its own OS process (`workers/core_host.py`) behind a versioned IPC contract
  (`mesh/core_client.py`, protocol 1.0.0): version mismatch refused, malformed messages refused without harming the
  process, timeouts become CORE_UNAVAILABLE, late replies discarded. It exposes no operation that signs caller-supplied
  material (a signing oracle would be a Core bypass). Evidence is split: the Core process keeps control-plane
  evidence, the Fabric keeps data-plane evidence -- two processes never append to one chain.
- **F-U44** BEHAVIOUR CHANGE BY FOUNDER DIRECTIVE: Phase E proved reads AND writes continue with the Core down (old
  test e01). Phase 6 requires writes and protected actions to fail closed without a current Core; e01 was replaced
  by the network-split test d01. Reads continue only as explicitly labelled DEGRADED_READ on opted-in routes.
- **F-U45** HARNESS DEFECT: the mutation classifier read only the last stderr line, so a warning printed at
  interpreter exit (by a mutant that leaked a Core process) turned a genuine failure into CRASH (MP14). It now reads
  the unittest summary line. The defect under-counted kills; every verdict was re-run under the fixed classifier.
- **F-U46** SHADOWING, again (the F-U20 pattern): MP09 (an old bundle restores CORE_ONLINE at Edge A) survived because
  Edge B independently still blocked the write. The test now asserts Edge A's own state and which gate refused.
- **F-U47** Not mutated separately, with reasons: "local revocation ignored in degraded mode" is the shared route
  check MM14 already owns; "a Core restart resurrects a change" is doubly guarded (pending proposals are lost on
  restart AND nonces persist), so neither half is observable alone.
- **F-U48** Degraded reads: opt-in per route operation, READ only, PUBLIC or INTERNAL only, capped at 60 s (bounds
  the revocation race to one minute of low-risk reads). Their basis is LAST_KNOWN_POLICY_PERMITTED, never current
  authorization; the MIND arm never degrades. CEILING: a CRASHED Core is noticed at once (a local process check
  before every dispatch, MP21); a STALLED Core is noticed only when the next health check or policy push times out,
  and until then Edges act on their still-valid cached policy.
- **F-U49** TRANSPORT DEFECT, found because the gate demands three identical passes: `test_p02` failed in the third
  clean-room run at `bdf8bda`. The RPC client waited with select() on the worker's descriptor but read through
  Python's buffered wrapper; when a worker waking from a stall answered two requests at once, both lines were pulled
  into the buffer, the stale one was discarded, and select() then waited on an empty descriptor for a line already
  received -- a timeout on data that had arrived. The client now reads the raw descriptor into its own buffer. A
  deterministic test (p04) forces two replies into one read; MP22 drops a buffered line and is killed. No candidate
  was tagged from the failed clean room.
- **F-U50** Found by the Phase 6 clean-room campaign at `da4e6eb`: MM26 ("Digital Twin aliases live Core state") was
  CRASH. With the Core behind a process boundary the twin always crosses as a copy, so a caller can no longer leak
  edits into the Core; but the mutant still corrupts the Core's live graph from INSIDE (it strips Edge keys), and the
  next policy request failed with an error rather than an assertion. The property still matters -- building a twin
  must never corrupt the Core. First fix attempt failed (still CRASH): the Fabric builds a twin on every policy push,
  so the corruption struck the shared test fixture before any test began. MM26 is now owned by a dedicated test (p05)
  that builds its own mesh and reports any consequence of a corrupted Core as this property's failure.

## Phase C0 (two-brain synergy: MIND x WHITEBOXX kernel)
- **F-U51** KERNEL RE-QUALIFICATION. WHITEBOXX's own manifest classifies its kernel (WBC-MEGA-002 lineage) as
  HISTORICAL: its 24 batteries are outside WHITEBOXX's current gate, and its only live callers are paths already
  NOT_CONNECTED. By Founder approval it was re-qualified before use: all 24 batteries green against the frozen commit,
  377/377 checks, every receipt identical to WHITEBOXX's recorded one except the machine path
  (`scripts/requalify_kernel.py`, evidence/kernel-requalification.json). NOT re-run: WHITEBOXX's own kernel mutation
  campaign (its 24 mutant receipts exist and are unchanged).
- **F-U52** The kernel's batteries REWRITE their receipts inside the WHITEBOXX tree. Re-qualification therefore runs
  in a disposable clone only; run against UMBRELLA's frozen checkout it would, correctly, fail the identity check.
  Process slip while establishing this: my first receipt comparison crashed on the mutant receipts (no machine-path
  field) and the copy was restored before it finished; the batteries were re-run and compared correctly.
- **F-U53** WHAT "VERIFIED" MEANS HERE. WHITEBOXX adjudicates a claim's provenance and currentness as an opaque
  reference (digest + bounded label, MEDIATION channel set by the adapter). It never sees MIND's content and never
  adjudicates truth: the kernel's own `is_true` is always null and `verified` false, and UMBRELLA carries both
  unchanged. A claim's self-asserted origin is recorded and not believed; a MIND claim can never mint authority.
- **F-U54** CARRIER SIGNATURE CEILING. UMBRELLA signs each claim with its own bridge key (0600 file in its state
  directory). The signature proves UMBRELLA carried that exact result digest; it does not prove MIND is right, and
  a compromised UMBRELLA process could sign anything (the F-U8 in-process ceiling applies).
- **F-U55** THIRD BRAIN NOT CONNECTED. Captain Commander has no frozen artefact or interface contract; every
  synergy result says so. Lion Beat and every other product likewise. Three-brain campaigns wait for artefacts.

## Universal consolidation
- **F-U56** The first gate run of the consolidation line FAILED although all 111 tests passed: the intake let git print
  "fatal: Not a valid object name ..." (from the test that must refuse a commit the artefact does not hold) into the
  test output, breaking one-result-line-per-test accounting. The intake now captures all git output. Same law as F-U6.
- **F-U57** Captain Commander's intelligence kernel ("Captain Mind", CM-04B, `3018537`) was inside the MIND bundle all
  along, preserved unmodified as MIND's base. Reproduced 707/707 x3. Its in-tree checkpoint file is stale (describes
  CM-01H), and its VOICE and BODY layers are NOT CONNECTED: the Captain kernel exists; Captain's communication does not.
- **F-U58** LATENT EVIDENCE DEFECT since Phase 1, found by the work-engine battery: `Ledger.append` stored a reference
  to the caller's `detail` object, so a caller changing that object later (a job advancing its status) silently
  changed the already-hashed event IN MEMORY; `verify()` then failed and `events()` returned altered history. The file
  on disk was always right. Fixed in the ledger itself: every event is frozen as its own copy. PW07 guards it.
- **F-U59** Shadowing again (F-U20, F-U46): PW03 (forbidden-path check removed) survived because the test's forbidden
  file was also outside the allowed globs. The test now includes a path the allowed globs admit but the forbid list
  refuses. PW05 crashed rather than failed; `approve()` now refuses a missing decision explicitly.
- **F-U60** JOB-0001, the first real job under the work engine: the review kit was found stale by self-diagnosis and
  updated on its own branch within scope `docs/review/*`; proofs (fresh-unzip reproduction of umbrella-07 with kernel
  re-qualification, gate x3 at 96 tests; tampered input refused) passed; status AWAITING_APPROVAL because distributing
  a review kit is Founder-gated. The engine did not, and cannot, approve it.
- **F-U61** The checkpoint-2 gate FAILED on my new work test leaking file handles (same class as F-U6, F-U19): fixed in
  the test; the gate was not weakened. A recurring builder habit, now recorded three times. The next gate run then
  failed on f04, which still expected Captain to be BLOCKED_EXTERNAL -- true before Captain Mind was found, false now.
  The assertion was updated to the new truth; process slip: the full suite was not run before the gate.

## Safety controls
- **F-U62** Kill switches (§087) are asymmetric: disabling a bridge is immediate and keeps the system's state;
  restoring needs a signed Founder decision scoped to exactly that bridge, used once. Incident mode (§088) opens when
  the evidence file on disk differs from the chain in memory or a frozen checkout drifts from its pin; while open,
  only health and capability requests are served, nothing is written onto doubtful evidence, and only a signed
  Founder decision closes it. A circuit breaker (§048) makes the Core client fail fast after a timeout. `canonical()`
  now refuses NaN and Infinity, which JSON cannot carry (§038).
- **F-U63** PS02 first CRASHED (restoring without a decision dereferenced None): explicit refusals added, the same
  pattern as PW05 (F-U59). A background clean-room run died silently when its tool call ended -- this environment ends
  background processes between calls -- so it produced no result and none is claimed; clean rooms run synchronously.
- **F-U64** GAP found while reading the clean-room result at `0c385e3`: `scripts/gate.py` checks that MIND and WHITEBOXX
  are unchanged before and after every run, but not Captain Mind, whose checkout is verified only inside test c02. Not
  patched retroactively into that run's evidence. FIXED in the next commit: the gate now checks all three frozen
  systems (MIND, WHITEBOXX, Captain Mind) before and after, and fails if any has drifted.

## Journeys 2-3 and the product adapter contract
- **F-U65** VERIFY FIRST, REASON SECOND, with real MIND and WHITEBOXX: a synthetic product's valid, corrupted and stale
  records are told apart by WHITEBOXX itself (signature check, then the re-qualified kernel's currentness):
  VERIFIED / FAILED / STALE. Only the verified record reaches MIND, through a Founder-confirmed protected write, and
  MIND's answer changes with it: "no recorded knowledge for MARA yet" (it knows MARA exists) versus "I couldn't
  identify that character uniquely. I won't guess." A communicator can neither launder nor omit a record's fate.
- **F-U66** Builder-quality slips caught before they counted: a no-op assertion line and a vacuous assertion in the
  first draft of j03 (rewritten to MIND's exact answers), and FJ05 first CRASHED because an unregistered product
  failed by exception instead of an explicit FAILED (§013) -- the test now requires a clean refusal.
- **F-U67** Universal product adapter contract 1.0.0: surfaces may not overlap, every writable surface needs declared
  authority, products may originate only OBSERVED / USER_STATED / UNKNOWN, a product owns its own state, and unknown
  recovery or test instructions keep it at REGISTERED. No declaration was invented for any real product; they get a
  template in which everything is UNKNOWN.

## Portfolio knowledge
- **F-U68** First drafts of the portfolio views would have overstated the portfolio: "tests READY" inferred by searching
  evidence text for the word "tests"; Captain Mind shown as externally BLOCKED although its blockers are a capability
  gap, a stale document and an unknown lineage; "what is connected" hard-coded. Replaced before commit: readiness reads
  an OBSERVED reproduction record written by the intake (MIND 1361 tests and Captain Mind 707 tests reproduced; WHITEBOXX
  stays UNKNOWN until an intake reproduces its batteries), blockers carry a class that routes them, and connections are
  derived from the matrix's evidence cells. PK01-PK07.
- **F-U69** The knowledge battery first failed to import (it did not load `harness`, which puts the repository on the
  path), so every mutant "crashed" by inheriting that error; and PK05 was first written as a mutant that crashes instead
  of one that invents an answer. Both fixed; a mutant must model a plausible regression, not a broken program.

## UMB-X lab experiments
- **F-U70** X-01 (cross-project transfer, §102): WHITEBOXX's kernel mutant receipts write `"target_reachable": True`
  as a literal -- asserted, never measured. In a disposable clone, WHITEBOXX's own harness re-ran its campaign:
  343/343 killed, identical to its receipts; Umbrella's probe then MEASURED all 343 targets reachable, with a negative
  control (a docstring line reported UNREACHED) proving the instrument can say no. WHITEBOXX was right, unmeasured.
  Advice recorded for WHITEBOXX; WHITEBOXX not modified.
- **F-U71** X-02 (UI autorepair, §101) on Umbrella's own Observatory page: visual QA found 24 contrast failures in the
  light theme (gold "Allowed" 2.66:1, coral "Stopped at ..." 3.67:1 at 17 px; WCAG needs 4.5:1); no overflow at 320-
  1280 px. JOB-0002 fixed only the text colours on its own branch (the rendered page differs in exactly five CSS lines;
  the embedded recorded run is untouched); QA after: 8/8 views PASS. Status AWAITING_APPROVAL: publishing is gated.
  Two builder errors corrected on the way: a hand estimate claimed the dark theme's product labels failed (they are
  drawn in the text colour, not the grey; the instrument was right), and the first "content unchanged" check looked
  for a script block that does not exist -- a proof that cannot find its object was replaced by the real diff.
- **F-U72** The first mechanical component inventory over-reported: it listed each system's own modules (WHITEBOXX's
  namespace packages, Umbrella's worker loads of the frozen systems) as third-party dependencies, because "local" was
  checked only at the top of each tree and only for packages with `__init__.py`. Corrected before any gate: own
  modules are found anywhere in the tree, including namespace packages, and Umbrella's loads of other systems are
  their own category. Result: UMBRELLA uses cryptography and playwright (lab only); MIND uses flask
  (mind_workstation/app.py) and defusedxml (Final Draft import); WHITEBOXX uses cryptography; Captain Mind uses none.
- **F-U73** The review-kit self-check was blind to Candidate 1: it listed tags matching `umbrella-*-candidate`, and
  `umbrella-08-federation-candidate-1` ends in `-1`, so it reported the kit (still at umbrella-07) as current. Found
  when JOB-0003 was about to be derived from it. Fixed to see every numbered candidate tag and order them by number;
  test w06 covers both naming forms; mutant PW08 restores the old pattern and is killed.
- **F-U74** The Founder cockpit claimed "nothing typed in" while its list of open decisions was typed into the script, and
  it had gone stale (it still asked about the umbrella-07 kit and omitted JOB-0002 and JOB-0003). Approvals are now
  derived from the job records (every job AWAITING_APPROVAL, nothing superseded); the two decisions that are not jobs
  live in a data register with a source each; JOB-0001 was formally SUPERSEDED by JOB-0003 through the work engine.

## Founder key kit
- **F-U75** A standalone kit (`founder-kit/`) lets the Founder make and use a real signing key on HIS OWN device:
  keygen (0600, never overwrites), show (public key + a fingerprint to read aloud), sign (challenges and decisions
  only; refuses anything else). The private key never leaves the Founder's folder; Umbrella holds only the public key.
  Registration is trust-on-first-use, confirmed by the Founder reading the fingerprint. Its byte-compatibility test
  caught the builder's own error before any real use: the first draft gave key IDs a "FOUNDER-" prefix Umbrella does
  not use -- written from an assumption instead of from `umbrella/founder.py`. FK01-FK04.

## Order 02 execution
- **F-U76** PROCESS DEFECT (builder): JOB-0004's recorded base was captured BEFORE the builder's own bookkeeping commit,
  so its real diff included two out-of-scope files; the work engine correctly marked it FAILED. The builder then
  merged the branch anyway, because the merge was chained after completion without checking the job's status --
  nothing prevented a failed job from reaching the line. Remedy without rewriting history: the merge was reverted by
  a new commit; `scripts/merge_job.py` is now the only merge path and refuses any job that is not mergeable or whose
  real diff leaves its scope (it refused JOB-0004); the work is redone as JOB-0005 with a correctly recorded base.
- **F-U77** SECOND PROCESS FAILURE while remedying F-U76 (builder): `git revert -q` is not a valid invocation; it failed
  inside an `&&` chain, so the revert and the creation of `scripts/merge_job.py` were silently skipped, a following
  `|| echo "(expected ...)"` printed a misleading success-looking line, and commit 804ebc3 was made with a message
  claiming a revert and a merge script that did not exist. The builder also edited JOB-0005's base directly in its
  JSON file, bypassing the work engine, so file and ledger disagreed. Corrected by new commits (history not rewritten):
  the revert was performed and verified, `merge_job.py` was created and refused the failed JOB-0004 (exit 2), JOB-0005
  was restored from its ledger record and SUPERSEDED through the engine. Rules adopted: no chained step may hide a
  failure; every step's result is checked explicitly; job records change only through the engine.
- **F-U78** SCOPE-CHECK HOLE found while reading JOB-0006's result: `git diff --name-only` reports a rename by its NEW
  path only, so a job could carry a forbidden file (say `umbrella/x.py`) into an allowed area undetected. The check now
  uses `--no-renames`, so both the deletion and the addition are judged; test w03 moves a forbidden file into the
  allowed area; mutant PW09 restores rename detection and is killed. Re-checked JOB-0006 with the fixed check below.
- **F-U79** DEGRADED MIND MODE (Founder ruling R-02-004): with WHITEBOXX unavailable, MIND answers `mind.ask` for the
  Founder only, on a request the Founder signed (fresh for 120 s, bound to the exact message, principal, capability and
  payload), as `ANSWERED_UNVERIFIED` with trust `UNVERIFIED_ADVISORY` and verification `UNAVAILABLE`; the explainer must
  say verification is unavailable and cannot call it verified. Design choices, reversible by ruling: (1) authentication
  moves from WHITEBOXX's session check to the Founder's signature, because the session secret lives in WHITEBOXX;
  (2) a KILLED WHITEBOXX bridge is not an outage -- degraded mode never loosens a kill switch; (3) degraded mode never
  applies while WHITEBOXX is up; (4) protected actions still require WHITEBOXX. Consequence: until the Founder's key is
  registered, degraded mode is built and tested but unusable (DEGRADED_MODE_UNAVAILABLE). Matrix dm01-dm05 with real
  MIND, WHITEBOXX and Captain Mind (each also runs with no Umbrella on the path); DG01-DG09; the old M17 still killed.
  DG09 first CRASHED (no key raised a type error): the test now requires a clean refusal, as FJ05 and PS02 before it.
- **F-U80** FROZEN-TREE WRITE caught by the gate: the first version of test dm05 imported each frozen system directly
  (to prove it runs without Umbrella) without suppressing bytecode, so Python wrote 53 `__pycache__` files into the
  frozen checkouts (MIND 2, WHITEBOXX 1, Captain Mind 50). No tracked file changed -- they are git-ignored caches --
  but the gate's frozen-identity check (`frozen_unchanged=False`) and test c02 both refused it. The checkouts were
  clean including ignored files beforehand, so `git clean -X` restored them exactly (verified: 0 entries each). dm05
  now runs with `-B` / `PYTHONDONTWRITEBYTECODE=1` and itself asserts that all three frozen trees are unchanged after.

## Discovery (Order 02 §027-§032)
- **F-U81** THE EIGHT HQ LIONS RECOVERED FROM AN ARTEFACT. Captain Mind's `captain_mind/capability_engine.py` (@3018537,
  CM-02E) defines HQ_LIONS = Strategy, Product, Education, Health, Safety, Story, Operations, Research, and HZ_LIONS =
  Script, Previs, Render, Sound, Edit, VFX, Pipeline, Release, with authority RECOMMEND_ONLY ("a specialist may
  recommend; Captain synthesizes; Ebrahim remains final authority") and bounded delegation. Registered as MODELED with
  that evidence; the placeholders AI_LION_01..08 are gone. That these are the Founder's eight AI lions is DERIVED and
  awaits confirmation. The work engine now assigns only OBSERVED FUNCTIONAL agents -- a recovered name takes no work.
  Also found: the Captain Command Bridge repo (client half, Captain<->Hollywood Zero; e165349/d4f24c3) BY REFERENCE
  only; 6 HQ modules PARTIAL, 15 MISSING from every artefact supplied; Captain's explain() EXISTS but is unwired and
  needs writes into Captain's world model; Cinematic Mind is AMBIGUOUS (MIND carries the HZ Cinematic Mind forge
  directive). Defect found on the way: the registry seed never removed entries it no longer produced, so placeholders
  and recovered lions coexisted (46 entries); the registry is now rebuilt from evidence each time (test, PF08).
- **F-U82** SYNERGY PATTERN 001 (external claim validation, Order 02 §008-§012) is reusable: one checker, a standard
  mutation-evidence schema (§012 fields) and per-project adapters. Run on two projects: WHITEBOXX (X-01) 343/343 CORRECT
  for both "reached" and "killed"; Umbrella's own campaign 193/193 CORRECT for both. REACHED and KILLED are separate
  facts and never inferred from each other (§011): a mutant whose line ran but survived is FALSE for "killed"; an
  unmeasured claim is INCOMPLETE, never CORRECT. Advisory for WHITEBOXX: docs/advisories/WHITEBOXX-ADVISORY-X01.md
  (claim CORRECT; historically asserted, not measured). CC01-CC03.
- **F-U83** The gate refused the claim-checker commit: the new test l03 leaked file handles (`json.load(open(...))`) -- the
  FOURTH time this builder habit reached the gate (F-U6, F-U19, F-U61). Fixed, and test l04 now scans every battery for
  the pattern so it is caught before the gate has to.

## Lab X-03 (Captain explains, Order 02 §027-§029)
- **F-U84** The REAL Captain Mind code (a throwaway instance per call; frozen checkout and production state untouched)
  explains a federation packet in its own world model. Mapping: "MIND produced this answer" -> OBSERVED_FACT with
  WHITEBOXX's provenance verdict as its only evidence; "MIND's advice" -> EXTERNAL_CLAIM with no strong evidence;
  MIND's UNKNOWN labels -> UNKNOWN. Captain's own strength rules then agree with the federation law: provenance
  VERIFIED and sure, advice ASSERTED and not sure, unknowns kept; with WHITEBOXX down Captain is sure of nothing.
  Captain states what would change its view. It explains in STRUCTURE; it still cannot speak (voice NOT CONNECTED).
  §029 truth tests c05-c07; CX01-CX04. Status: X4 TESTED (not production).

## Standing intake order (Order 02 §016-§023, §042, §076)
- **F-U85** Ready before Lion Beat arrives: `python3 scripts/intake.py <PROJECT> <artefact>` quarantines a read-only
  copy, fingerprints it (sha256, type, refs, tags, commit), inventories archives WITHOUT extracting them and runs
  NOTHING they contain, then moves KNOWN -> ARTIFACT_RECEIVED -> IDENTITY_VERIFIED -> INVENTORIED only against the
  recorded expected identity (Lion Beat: lion-beat-nextgen-candidate-4). Paths leaving an archive, links, executables
  and oversize members hold it before RECOVERED; running the project's own tests (TESTED) needs an explicit intake
  policy. Proven on the real MIND bundle (INVENTORIED; identity 47f41a4), on the MIND bundle presented as Lion Beat
  (CANDIDATE_MISMATCH) and on a hostile archive (every escape flagged, nothing extracted). IN01-IN06.

## Order 02 §035-§036, §053-§055, §079-§080
- **F-U86** Connection matrix under Order 02's nine states and five columns, derived: every READ_ONLY, CONNECTED,
  WORK_ENABLED or EXPERIMENTAL cell must cite a passing test (6 CONNECTED, 4 EXPERIMENTAL for lab X-03, 2 READ_ONLY
  for Captain status, 88 ARTIFACT_REQUIRED). Recovery map derived per project; RECOVERABLE only on an OBSERVED recovery;
  expected identities (Lion Beat tag; Command Bridge and Hollywood Zero by reference) shown as EXPECTED, never as
  available. Job lifecycle aligned with §036: every state change goes through one legal-transition table and is
  written to the job ledger (ASSIGNED -> RUNNING -> TESTING -> EVIDENCE_READY -> CANDIDATE_READY/AWAITING_APPROVAL);
  no one-line success; completing an unassigned job is refused. Experiment register (X0-X7) with evidence-backed
  maturity (four experiments X4, proof-carrying work X3) and a capability graph from observed evidence only.
  Registry correction found by the cockpit's own count: Umbrella's source had never been recorded as OBSERVED.
  PK09, PW10, PK10; PW04 retargeted.

## Data policy and external-action truth (Order 02 §049-§052, §084)
- **F-U87** Minimum sharing, default deny: a project reaches another's data only with a bridge contract naming exactly
  (requester, owner, class, purpose); CHILD_DATA and HEALTH_DATA additionally need a SIGNED Founder decision, verified
  inside the policy -- a first draft accepted any dict that merely claimed the right scope, caught by the builder's
  own test run before commit. Umbrella holds metadata only (§052). HeartAid work can never run under standing build
  authority (§049). Expected data classes per product are recorded as USER_STATED by grouping, to be confirmed at
  intake. An external action (email, listing, publication, deployment, payment ...) is recorded as done only with a
  connector receipt: connector, response, how it was verified. JOB-0002's record predates this rule; it holds every
  element of a receipt (URL, read-back identical sha256) but not the structured form, and is not rewritten.
  PO01 first crashed (a mutant that crashed instead of modelling "allow without contract"); retargeted. PO01-PO04.
- **F-U88** X-04 PROOF-CARRYING WORK reaches X4 TESTED: a job packet names exact commits, the digest of the job's
  whole diff, its changed files, scope result, evidence hashes, ledger trail and approval; `packet.verify()` recomputes
  every checkable field from the repository and the ledger. Packets for JOB-0002, JOB-0006 and JOB-0007 verify; a
  forger who alters a packet and RE-SEALS its digest is still caught on each field, because nothing is trusted that can
  be recomputed. PX01-PX03 (first numbered PK01-PK03, colliding with the knowledge mutants; renamed, and test l05 now
  requires every mutant ID to be unique).
- **F-U89** RESOURCE LEAK -> DISK EXHAUSTED -> GATE FAILED (117 errors). The registry intake cloned a whole bundle on every
  call and never removed it; lion discovery did the same; test s03 left a MIND clone per run; Captain tests left state
  directories; old clean rooms accumulated. /tmp reached 9.9 GB and the disk 100%, so every test needing a temporary
  directory failed. Freed 9.8 GB (only this session's own leftovers); the leaks are fixed at their source (try/finally
  cleanup), heavy tests clean up, test i05 MEASURES that intake and discovery leave nothing behind (RL01), and the gate
  now refuses up front when less than 2 GB is free instead of failing in a hundred places.
- **F-U90** FALSE KILLS in the builder's quick checks, caught by the clean-room campaign at `c0bf769`: the harness runs
  owner tests in a copy WITHOUT `.git`, so the packet test (which verifies commits) failed even unmutated; the
  campaign's control check refused to run any mutant and left the old evidence file untouched -- which the builder
  noticed because the file still said 212 mutants, not 220. The builder's own quick loop had reported PX01-PX03
  "KILLED" without running the control, so those kills were meaningless. Fixed: packet tests take the source
  repository's objects from UMBRELLA_SOURCE_REPO (set by the harness and the reachability audit) and fail loudly
  without it; `scripts/check_mutants.py` always runs the control first and flags any kill whose control did not pass.
  All 30 mutants added in this round re-checked with controls: 30 valid kills. No evidence was bound from `c0bf769`.

## Content, rights and provenance (Order 02 §088-§091)
- **F-U91** Every produced item carries its project (brand), source idea, generator (AI items: tool and date,
  mandatory), assets, rights state, approval, destination and receipt. Rights move only along legal transitions;
  AI creation is never approval -- APPROVED needs a Founder ruling or a signed decision named by reference; PUBLISHED
  needs cleared rights, approval and a connector receipt; one brand's content is never published under another
  without an explicit licence; nothing becomes canon by any of these steps. The two real pages are registered:
  CONTENT-0001 (the published Observatory repair) DRAFT -> RIGHTS_CLEARED -> APPROVED (ruling R-02-002) -> PUBLISHED
  (read-back receipt); CONTENT-0002 (the cockpit) RIGHTS_CLEARED, awaiting the Founder. CN01-CN05.

## Foundation items (Founder ruling R-03-006)
- **F-U92** FOUNDER NO-TECH MODE: "Fix HealthKidz mobile" becomes a bounded job (project, UI scope, standing
  authority, prohibitions incl. health claims and child data, required UI QA, completion condition) that is BLOCKED
  because HealthKidz's files are not here; HeartAid work and publication become Founder decisions; undeclared
  sentences ("delete everything") are UNKNOWN and nothing is guessed. Mutant NT04 first CRASHED because the work
  engine's own high-assurance refusal (defence in depth) surfaced as an unhandled exception -- the Founder would have
  seen a crash, not an answer. The translator now returns the engine's refusal as an answer. NT01-NT04.
- **F-U93** SECRET SCAN: every tracked file (231), the evidence and the delivered outputs scanned by six pattern
  detectors plus raw keys inside key files: 0 findings (evidence/secret-scan.json). Attacked with a planted secret of
  every kind including a raw key in the Founder-key format: all found; the serialized report contains none of them;
  fingerprints are salted per run and cannot be linked across reports; a hex line outside a key file is not
  mistaken for a key. The test file builds its fake secrets at runtime so it never trips the scan itself. SS01-SS04. On its first
  pre-commit run the scan flagged ITSELF: the detector module held the literal OpenSSH key header in its own regex
  (now assembled at runtime); and its first clean result had been hollow, because only TRACKED files were scanned, so
  a new file was invisible until after its commit. It now scans tracked and untracked-but-not-ignored files.
- **F-U94** ONE WRITER, MECHANICALLY: an atomic lock inside the git directory names the writer; a second writer is
  refused at acquire, check and release; nobody may write while no lock is held; a pre-commit hook refuses any commit
  whose identity does not hold the lock (proven with real commits in a scratch repository: the intruder's commit is
  refused and absent from the log, the holder's lands); scripts/merge_job.py checks the lock before merging. The
  builder acquired the lock and installed the hook in this repository: every later commit here passes it, and a
  commit by another identity in this repository was refused. WR01-WR03; WR03 first survived as an EQUIVALENT mutant
  (removing the no-lock check changes nothing, the next line refuses anyway) and was retargeted to the realistic
  regression, allowing writes when nobody holds the lock.
- **F-U95** DERIVED-DOCUMENT DRIFT: every derived portfolio document and the cockpit are regenerated in a scratch copy
  and compared byte-for-byte with the repository (74 files, no drift; evidence/derived-drift.json). Attacked three
  ways: a hand edit of the recovery map, a registry source changed without regenerating the views (the work queue
  no longer matches), and a broken generator -- each caught and named; a failing generator is GENERATOR_FAILED,
  never "no drift". DD01-DD02. The builder's first broken-generator attack was itself ineffective (the failure was
  appended after the generator's own sys.exit(0)); the control run exposed it, and the attack now fails first.
- **F-U96** JOB-0007 PUBLISHED under ruling R-03-001 as the INTERNAL Founder/Umbrella cockpit (private to the Founder,
  not a public or marketing publication): pre-publication checks on the exact page (UI QA 8/8, claim law clean, 0
  secrets, no drift), published, read back, sha256 identical; recorded with a structured connector receipt (§084) and
  CONTENT-0002 moved RIGHTS_CLEARED -> APPROVED (R-03-001) -> PUBLISHED. JOB-0006 approved to send under R-03-002:
  sending Package A to a genuinely separate reviewer is the Founder's physical act -- the builder has no channel to a
  reviewer, so no execution is recorded and Package B stays sealed. The UI QA instrument crashed on a relative path;
  it now resolves paths itself.
- **F-U97** CORRECTION OF THE BUILDER'S OWN RECORD: the earlier session summary gave Package A's sha256 as
  a34e13f4...; the transcript shows that was the build of JOB-0004 (FAILED, reverted). The Package A actually in the
  outputs (sha256 97f19f67...) had never had its hash recorded. It was verified by CONTENT before any sending: its
  three input checksums, its four operative documents byte-identical to job/JOB-0006, its Umbrella bundle carrying
  exactly Candidate 1's tag object, both frozen inputs equal to their published checksums, and no builder material.
  Its identity is now recorded in docs/review/DISTRIBUTION.json. Lesson: a hash quoted from a summary is a claim.
- **F-U98** FOUNDER KEY INTEGRATION POINT (R-03-003): docs/founder/FOUNDER-PUBLIC-KEY.json via umbrella/founder_keys.py;
  NOT_CONFIGURED verifies nothing; a RETIRED (lost) key keeps its earlier decisions and none after; a REVOKED
  (possibly stolen) key is refused even for a decision that claims an earlier date, since a thief can backdate; a
  revoked key can never be re-activated. The key kit in the outputs was stale (no ceremony guide); rebuilt with it.
  No key was created. FR01-FR04.
