# ADVISORY FOR WHITEBOXX — X-01 (from Umbrella; WHITEBOXX's frozen candidate is NOT modified)

**Classification:** WHITEBOXX CLAIM: **CORRECT**. Historically: the reachability claim was **ASSERTED, NOT MEASURED**.

**What WHITEBOXX's receipts say.** Every kernel mutant receipt carries `"target_reachable": True`. In the harness
(`run_mutants()` in each `tests/test_wbk*.py`), that value is written as a literal; nothing measures it.

**What Umbrella measured (experiment X-01, disposable clone of `469293d`).** WHITEBOXX's own harness re-ran its own
campaign: 343/343 mutants killed, identical to the receipts. Umbrella's cross-process probe then measured that all
343 target lines execute during their batteries; a negative control (a line inside a module docstring) was reported
unreached, so the instrument can say no. Evidence: `evidence/experiments/wbx-kernel-mutants.json`,
`evidence/experiments/claim-validation.json`.

**Advice.** In a future WHITEBOXX generation, measure reachability in the harness (for example with a per-process
line probe) instead of asserting it, and keep REACHED and KILLED as separate fields. Reachability proves only that a
line ran; the kill by the owning check is the stronger evidence. Nothing here changes WHITEBOXX 469293d.
