# Halotheia wiring laboratory

Halotheia is deliberately an experiment, not a new god-object. It compares ways
of wiring the existing engines while keeping their meanings and codebases
separate. The invariant is simple:

> A wiring may decide which engine runs next. It may not rewrite what an engine
> actually returned, hide a fallback, or turn an experimental result into proof.

## What is built and proven (status, 2026-07-20)

The kernel below is no longer only a vision. The court has been demonstrated
end to end on three real domains, all through the same contracts, wirings, and
`ConstitutionalPolicy`, with decisions invariant across all four wirings:

- **LLM honesty** (`halotheia/honesty.py`, `examples/honesty_mcp_server.py`) —
  session-standing verification that reproduces the origin-story catch by
  construction: a claim about an unopened file is HOLLOW, a conclusion on an
  unaccepted premise inherits it, a self-contradiction is rejected. Pure stdlib
  core, hash-chained ledger, slip-on MCP server. 7 tests.
- **Legal citations** (`halotheia/law_gates.py`, `examples/law_scoreboard.py`) —
  tiered gates over the real CourtListener API. Measured on five hash-pinned
  Supreme Court/DOJ briefs (199 citations): human-review rate driven 43.7% →
  14.6% with **zero false verifications**, almost entirely by better querying,
  not new data. The name-matching follow-through was handed to and completed by
  the aletheia session.
- **Financial audit** (`halotheia/audit_gates.py`, `examples/audit_scoreboard.py`)
  — noesi-cpa's `SeamVerdict` engines wrapped as gates; ACCEPT/QUARANTINE/REJECT
  reproduce the auditor's workpaper / research-queue / dismissed tri-partition.
  Apollo nine-cycle engagement: 17 workpaper / 8 research / 0 dismissed, **zero
  false clears**, 100% recall on proved exceptions.

Real PRONOIA honesty and real Aletheia notarization are wrapped and tested
(`examples/aletheia_smoke.py`). Court overhead is ~130 µs/claim (pure Python,
zero deps). See [POSSIBILITY_MANUAL.md](POSSIBILITY_MANUAL.md) for the full use
surface and [TECHNICAL_MANUAL.md](TECHNICAL_MANUAL.md) for the mechanics and math.

**Still aspirational** (design intent below, not yet wired to real engines): the
fast-court/slow-court split as drawn, the KOMPOSOS math engines (COG, the ZFC/CAT
dual engine, Optimus), and the categorical layer (horns, Kan extensions, sheaves,
fibrations, HoTT, game-theoretic scheduling). Their adapters in `halotheia.gates`
are shells awaiting connection to the real engines.

## The three realities

Do not merge these stores:

1. **KOMPOSOS `Category` is epistemic state** — objects, relations, executable
   morphisms, paths, and structural confidence: what appears related.
2. **OPERADUM `Operad` is constructive state** — typed operations, scarce
   resources, budgets, and executable assemblies: what can be built.
3. **Aletheia `Ledger` is historical state** — immutable claims, accesses,
   receipts, verdicts, and commits: what was actually checked and when.

They can refer to one another by hashes and stable identifiers. They should not
share mutable internal objects.

## Recommended constitutional wiring

```text
 observers / tasks / specifications
                 |
     +-----------+------------+
     |                        |
 proposal parliament      constructor
 Oracle, Optimus,         OPERADUM / WRIGHT
 PRONOIA-causal                |
     +-----------+------------+
                 |
          ClaimEnvelope
                 |
     fast court: grounding, PRONOIA honesty,
                 COG 0-2 / structural checks
                 |
       uncertain or high-risk claims
                 |
     slow court: ZFC || Category dual engine,
     sheaves, horns, HoTT/cubical, topology
                 |
       ACCEPT / QUARANTINE / REJECT
                 |
       Aletheia notarizes every receipt
                 |
       only ACCEPT enters durable memory
```

Noesis/uxok can host this constitution as a living system, but it does not own
the constitution. `halotheia.uxok_host` is intentionally a tiny optional shell.

## Four wiring styles now available

- **Sequential** is a cheap safety pipeline. It runs low-cost gates first and
  stops at an explicit contradiction. It is appropriate for bulk screening.
- **Council** runs every relevant engine. It is slower but preserves the full
  disagreement surface and is the best diagnostic/reference mode.
- **Adaptive** escalates by cost tier until every required capability has a
  real supporting receipt. This is the likely production default after
  calibration.
- **Adversarial** runs advocates, skeptics, and arbiters as distinct roles. It is
  useful for red-team/falsification experiments and game-theoretic scheduling.

All four feed the same `ConstitutionalPolicy`, so an orchestration experiment
cannot quietly weaken acceptance criteria.

## Where the mathematics belongs

- **Horns** describe a missing obligation. A horn filler proposes the missing
  face; it must not commit the face as fact.
- **Kan extensions** translate or extrapolate knowledge along a functor. Their
  output is a candidate with a receipt, not an observation.
- **Sheaves** reconcile local engine/domain views. A failed gluing condition is
  a first-class contradiction report.
- **Fibrations** index truth by context: domain, time, environment, dosage,
  jurisdiction, or experimental regime. Transporting a claim changes context
  explicitly instead of pretending it is globally true.
- **HoTT and cubical paths** compare proofs, executions, and rewrites. They are
  especially natural for checking whether two OPERADUM constructions or two
  OPTIMUS factorizations are equivalent.
- **Game theory** should allocate tests and compute budgets. Engines bid with
  expected information gain, cost, and risk; it should not vote truth into
  existence.
- **Optimus** proposes graph shortcuts and better factorizations.
  Higher-Order Optimus is currently admissible at the tested 2-cell level;
  levels 3 and 4 remain `EXPERIMENTAL` until their placeholder confidences are
  replaced by real fibration/functor computations.

## Dual-engine disagreement is information

Do not flatten the ZFC/Category square too early:

| ZFC | CAT | Halotheia reading |
|---|---|---|
| yes | yes | logically licensed and structurally witnessed |
| yes | no | logical entailment without structural grounding |
| no | yes | structural witness not yet explained by the logic model |
| no | no | unsupported by both |

The middle rows should normally be quarantined and used to generate the next
test. Calling both of them simply `HOLLOW` or `ORPHAN` throws away useful
directionality.

## Candidate objective functions

There is no honest single objective yet. `halotheia.objectives` therefore makes
the weights explicit and replaceable. Initial experiments should measure:

- precision/false-commit rate (largest penalty);
- recall of known derivable claims;
- counterexample discovery rate;
- receipt completeness and degraded-engine frequency;
- latency and compute/resource cost;
- calibration by proposer and by engine;
- information gained per expensive check;
- stability under engine hot-swap and order changes.

Compare at least a safety-first and exploration-first scalarization. Keep the
Pareto frontier visible; do not choose one scalar merely because it is easy to
sort.

## Physical repository rule

Copied snapshots were verified redundant against their authoritative homes and
removed: the `cog` / `pronoia` / `optimus_core.py` / `aletheia-base` /
`noesis -base` trees on 2026-07-19, and the vendored `KOMPOSOS-V-base` (which was
byte-identical to the sibling) on 2026-07-21. halotheia is a **hub**: it refers
to each engine, it does not contain it. The authoritative homes are:

- `C:\Users\JAMES\github\KOMPOSOS-V-base` (sibling): Category, COG, OPTIMUS,
  ZFC/CAT, and the math engines — currently dormant (no halotheia code imports
  it; the `CogGate` / `DualZfcCategoryGate` adapters are shells);
- `operadum` (in-repo, load-bearing): OPERADUM/WRIGHT, domain contracts, and
  PRONOIA — install with `pip install -e .\operadum`, which exposes the real
  `pronoia` package (used by the honesty-gate adapter test);
- `C:\Users\JAMES\github\aletheia` (live sibling): ledger/notary + law vertical —
  install with `pip install -e ..\aletheia` (it now ships a `pyproject.toml`);
- `C:\Users\JAMES\github\noesi-cpa` (live sibling): the audit organism (Apollo +
  the Rockwood AP-structural corpus);
- `halotheia`: the court — contracts, wirings, policy, the honesty layer, the
  kit, engine adapters, and benchmarks only. Zero external dependencies.

Use editable installs or explicit adapter construction. Do not vendor copied
trees or mutate `sys.path` as architecture.

## Experiments

Done (see "What is built and proven"):

- ~~Run known-truth corpora through all four wirings and measure objectives.~~
  Superseded by real-corpus scoreboards (law: 199 citations; audit: Apollo) that
  went beyond synthetic graphs. Wiring-invariance of decisions is confirmed.
- ~~Wrap real PRONOIA honesty and Aletheia.~~ Done and tested.

Open:

1. **Wire the real KOMPOSOS math engines.** The `CogGate` and
   `DualZfcCategoryGate` adapters in `halotheia.gates` are shells; connect them to
   real COG and the ZFC/CAT dual engine, fix the COG-to-`DualEngineBridge`
   constructor seam (`StoreAdapter(category)` is currently required), and expose
   fallback depth in the receipt.
2. **The AP-structural audit corpus.** Wire `unified_ap_audit` (Rockwood/ACL) to
   add the cleared-batch "clean" claims, fusion, ORPHAN/CLASH policy seams, and
   refusals — this is where cross-engine disagreement and false-clear rate become
   measurable, and it needs the git-ignored ACL data present. It also needs the
   disagreement→quarantine policy refinement (a proved exception colliding with a
   reconciliation must quarantine, not reject).
3. **Multi-candidate + reporter-normalized retrieval** to push the law review
   rate below the current 14.6%, and the tier-2 quote-attribution run at scale.
4. **Host the calibrated lab in uxok** and hot-swap wiring policies first;
   hot-swapping engine implementations comes after receipt-equivalence tests.
5. **Promote a wiring only** after its scoreboard beats the alternatives on
   held-out truths, planted contradictions, degraded-engine cases, and resource
   budgets. (The current three domains show decisions are wiring-invariant, so
   promotion will turn on cost/latency, not correctness.)

