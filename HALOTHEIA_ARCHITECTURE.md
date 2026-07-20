# Halotheia wiring laboratory

Halotheia is deliberately an experiment, not a new god-object. It compares ways
of wiring the existing engines while keeping their meanings and codebases
separate. The invariant is simple:

> A wiring may decide which engine runs next. It may not rewrite what an engine
> actually returned, hide a fallback, or turn an experimental result into proof.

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

The copied snapshots (root-level `cog`, `pronoia`, `optimus_core.py`, and the
`aletheia-base` / `noesis -base` trees) were verified redundant against their
authoritative homes and removed on 2026-07-19. The authoritative homes are:

- `KOMPOSOS-V-base` (in-repo): Category, COG, OPTIMUS, ZFC/CAT, and the math
  engines;
- `operadum` (in-repo): OPERADUM/WRIGHT, domain contracts, and PRONOIA —
  install with `pip install -e .\operadum`, which exposes the real `pronoia`
  package;
- `C:\Users\JAMES\github\aletheia` (live sibling): ledger/notary, now with
  receipts v2, the MCP server, and the law vertical;
- `C:\Users\JAMES\github\noesi-cpa` (live sibling): the audit organism that
  superseded the old `noesis -base` snapshot;
- `halotheia`: contracts, experimental wirings, adapters, and benchmarks only.

Use editable installs or explicit adapter construction. Do not add copied
trees or `sys.path` mutation as architecture.

## Immediate experiments

1. Run synthetic known-truth graphs through all four wirings and measure the
   safety/exploration objectives.
2. Fix the COG-to-`DualEngineBridge` constructor seam (`StoreAdapter(category)`
   is currently required) and expose fallback depth in the receipt.
3. Wrap real COG, dual ZFC/CAT, PRONOIA honesty, and Aletheia using the adapters
   in `halotheia.gates` and `halotheia.audit`.
4. Host the calibrated lab in uxok and hot-swap only wiring policies first.
   Hot-swapping engine implementations comes after receipt equivalence tests.
5. Promote a wiring only after its scoreboard beats the alternatives on held-
   out truths, planted contradictions, degraded-engine cases, and resource
   budgets.

