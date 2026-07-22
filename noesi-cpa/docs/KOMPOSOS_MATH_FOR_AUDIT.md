# KOMPOSOS math for audit — an orientation & idea map

*Written 2026-07-16 as a survey of **potential**. The goal is that any future
session lands oriented in this ecosystem instead of lost: what each math family
actually is, and every honest way it could serve an audit — forensic/fraud
**and** general assurance. Historic ideas and new ideas both count. Ground truth
for the math is the vendored core at `KOMPOSOS-V-base/`; overview docs in
`../komposos-docs/` describe an earlier (KOMPOSOS-IV) build — mine them for
concepts, don't cite them as current state.*

> This is a map of options, not a plan of record. Where noesi has already tried a
> family and reached a verdict, that verdict is noted **inline** so we don't
> re-litigate it — but a "deferred" verdict is a *cost/benefit call at one moment*,
> not a statement that the idea is dead. Survey the potential first.

---

## 0. Why this ecosystem fits audit at all

KOMPOSOS's foundation is **structural interpretation and compositional
reasoning**: build the thing (books, a graph, a proof) as a categorical object,
then verify it *composes and stays coherent*. A composite either type-checks,
runs, and glues — or it doesn't, and the failure is localizable. That is almost
exactly what an audit is: **honesty + structural interpretation**. "Do the pieces
the client asserts actually fit together into a consistent whole, and where they
don't, exactly where and how much?"

Two things carry across cleanly and are worth keeping in view the whole time:

1. **Structure substitutes for scale.** KOMPOSOS's edge in every domain is using
   *composition logic* to make logic-speed decisions over a whole population where
   an LLM would reason case-by-case. For audit this is **full-population triage**:
   batch millions of records into "coheres, leave it" vs "doesn't, research it,"
   cheaply. This is already noesi's strongest realized value (`audit/triage.py`).

2. **The dual-engine honesty backbone.** KOMPOSOS verifies a claim with **two
   independent engines** — CAT (categorical/structural) and ZFC
   (set-theoretic/logical) — and reads their *agreement* as a verdict:

   | | CAT says structure supports it | CAT says it doesn't |
   |---|---|---|
   | **ZFC proves it** | **AGREE** | **ORPHAN** (logic yes, structure no) |
   | **ZFC can't** | **HOLLOW** (structure yes, logic no) | **REJECT** |

   That vocabulary is *already* noesi's `SeamVerdict` (AGREE / ORPHAN / HOLLOW /
   REJECT, plus CLASH/first-class refusal). The whole product thesis — "the
   product IS the honesty" — is this table. Every idea below should ultimately emit
   a sealed verdict in this vocabulary.

### The one lens that decides what transfers

KOMPOSOS has two layers. The **interpretive core** (categorical/, core/, zfc/,
topology/, geometry/, cog/) *understands and verifies* structure. A newer
**learning/prediction layer** (oracle/ link-prediction strategies, OPTIMUS
self-refinement, PRONOIA, System-3 meta-learning) *guesses missing structure*.

Audit wants **verification, not confident guessing** — so the interpretive core is
the natural fit, and most of the `oracle/*.py` strategies (which predict *missing
edges*) are the wrong objective: an audit finding must be a checkable claim, not a
plausible completion. **But keep the door open** — §K shows a few predictive
pieces (MDL honesty, causal models, interpretable rule-learning) that yield real
audit ideas when pointed at "learn what *normal* looks like" or "which findings
matter," rather than "invent an edge."

**Maturity legend** used below:
`BUILT` (wired in noesi today) · `READY` (imports & runs, needs an audit adapter) ·
`ADAPT` (solid math, real modeling work to aim it at books) · `SPECULATIVE`
(interesting, unproven for audit) · `HERITAGE` (built for another domain; tangential).

---

## A. Structural identity & fingerprints — "who is structurally the same?"

**Modules:** `core/formal_yoneda.py`, `categorical/presheaf_topos.py` (Yoneda
embedding + subobject classifier), `oracle/yoneda_strategy.py`.

**What it interprets:** the Yoneda lemma says an object is completely determined by
its *profile of relationships* — `y(A) = Hom(-, A)`. Two nodes with isomorphic
relational profiles are the same object even under different names. `formal_yoneda`
turns "symmetric difference of sieves" into a **provable distance metric** (distance
0 ⇔ isomorphic), replacing arbitrary similarity thresholds with a derived bound.

**Audit uses**
- *Forensic:* **shell / duplicate / alias vendors**, **related parties**, **account
  twins** — entities that transact with the same counterparties in the same shape
  are structurally one entity wearing two names (a classic split-vendor / kickback
  conduit tell). Same machinery flags **duplicate customers** and **ghost
  employees** whose relational fingerprint mirrors a real one.
- *General:* **master-data hygiene** — near-duplicate vendor/customer/GL-account
  records that per-field fuzzy matching misses because they differ on names but
  agree on *structure*; **chart-of-accounts twins** (two accounts used
  identically) that should be merged.

**Maturity:** `BUILT` — noesi's first structural detector emits
`gl.structural_coherence_v1` twin verdicts via a Yoneda fingerprint on a local
`Category`. **Honest verdict on file:** on our graphs the Yoneda distance reduced
to ≈ weighted Jaccard on neighbor sets — keep it as *honest provenance* for twins,
not as a unique signal. The *potential* that's still unexploited: `presheaf_topos`
gives a **multi-perspective** fingerprint (a sieve, not a scalar) — "twins from the
purchasing view but not the payment view," which is strictly richer than a single
similarity number and worth revisiting if a case needs perspective-aware matching.

---

## B. Composition & chains — "does the transaction actually close?"

**Modules:** `core/category.py` (`find_paths`, and the O(V+E)
`CategoryGraph.reachable_from`), `core/independence.py` (linear-independence test),
`core/limits.py` (pullback / pushout / equalizer).

**What it interprets:** composition is the core categorical operation. A payment is
real iff a chain `PO → voucher → payment → bank → GL` *composes end to end*. Broken
composition = a chain break; a broken **transitive** chain is one no single-hop
foreign-key check can see.

**Audit uses**
- *Forensic:* **broken procure-to-pay chains** — payment with no upstream PO,
  voucher with no PO, disbursement with no recorded payment (fabricated
  disbursements, unauthorized payments). The transitive case is the differentiator:
  a payment that reaches a voucher but whose voucher has **no PO** is invisible to
  `Payments⋈Vouchers` alone.
- *General:* **three-way match** at population scale; **cutoff** (does the chain
  close in the right period?); **completeness** the other direction — every bank
  outflow should compose *back* to a payment.
- `limits`: a **pullback** is literally a reconciliation — `Bank ×_amount GL` is the
  set of items that agree on the shared key; the pushout / equalizer give
  three-way and duplicate-collapse reconciliations as *universal constructions*
  (canonical, not ad-hoc join code).
- `independence`: "is this capability a new primitive or a composition of existing
  ones?" reframes as **"is this journal entry explained by existing recurring
  postings, or is it genuinely novel?"** — a compositional novelty score for JE
  testing.

**Maturity:** `BUILT` and this is **the realized moat.** The two-batch triage pass
(`audit/triage.py`) uses categorical composition to sort a whole disbursement
population into a **sealed CLEARED batch** vs a **RESEARCH queue**. Real proof on
Rockwood: 5,241 payments → 5,232 cleared, 9 researched (0.17%), and the 9th was
exactly a *transitive* PO break single-hop checks miss. `closure.py` extends the
composite through bank + GL deterministically. `limits`-as-reconciliation is
`READY`/`ADAPT` and underused — the cleanest next categorical idea.

---

## C. Resource / linear logic — "spend each token once" (OPERADUM)

**Modules:** `operadum/operadum/core/linear.py` (Tensor / Lolli / OfCourse +
`LinearChecker`), `operadum/operadum/core/enrichment.py` (`LINEAR_TOKENS` monoid),
`categorical/operads.py` (n-ary typed operations).

**What it interprets:** ordinary logic is *cartesian* — a fact, once known, is
freely copied. A **resource** is not: you cannot duplicate a permit or silently
discard a paid-for material. Linear logic removes contraction and weakening, so a
token must be **used exactly once** (copying is allowed only under the explicit `!`
exponential). Operads lift categories from binary chains to **n-ary typed
operations** `(A₁,…,Aₙ) → B` with build-time type refusal.

**Audit uses** — this is one of the most *natural and least-exploited* fits in the
whole ecosystem:
- Model a transaction as an operad operation
  `(vendor, PO, voucher, amount, approver) → payment` with **build-time type
  refusal**: wrong-typed wiring (an approver where a vendor belongs, a voucher from
  the wrong entity) can't even be constructed. Structural segregation-of-duties and
  authorization typing, enforced by the type checker rather than a rules list.
- Treat each **PO line / voucher / budget line / receipt** as a **linear token,
  spendable once.** Then the fraud vocabulary becomes *resource-unsoundness*
  detected structurally:
  - *duplicate payment* = one voucher token consumed twice (contraction violation),
  - *split / structuring* = one budget token illegally divided,
  - *overbilling* = spending more of a PO token than exists,
  - *double-dipping expense* = one receipt banged into two claims.
  The `!` exponential is the audit-legitimate exception (a blanket PO *meant* to be
  drawn many times) — so the model distinguishes real reuse from abuse.

**Maturity:** `ADAPT` — the checker and monoid exist and are clean stdlib; the work
is authoring the transaction operad and the token algebra for AP/expense data. High
upside: it turns duplicate/split/overbill — which noesi does today with per-record
heuristics in `ap/` — into a **single structural soundness judgement** with a
uniform "consumed twice" explanation. Strong candidate for the next prototype.

---

## D. Topology — coherence a pairwise check can't see

**Modules:** `topology/persistent_homology.py`, `topology/persistent_sheaves.py`,
`topology/temporal_sheaves.py`; strategy wrapper `oracle/topological_anomaly.py`.

**What it interprets:** global shape. Betti numbers count connected components (H0)
and independent loops (H1); a **loop that never fills in** is a cycle no local path
check sees. Sheaves ask whether *local* agreements **glue** into one *global*
consistent section — H¹ measures the obstruction to gluing.

**Audit uses**
- `persistent_homology` (**H1 loops**): *forensic* — **round-tripping / lapping /
  circular payments** (A→B→C→A money loops, revenue round-trips, related-party
  circularity). *General* — circular intercompany references, reciprocal-balance
  loops.
- `persistent_sheaves` (**global reconciliation coherence**): *general* — every
  pairwise reconciliation can tie while the **global** picture is inconsistent
  (subledger↔GL↔bank↔confirmations can't all hold at once). H¹ > 0 localizes the
  smallest set of accounts that can't be glued — a *systemic* reconciliation break,
  not a line item.
- `temporal_sheaves` (**event-order coherence**) — this docstring is written for
  audit-shaped problems already: it detects **events out of order** (temporal
  evasion), **conflicting events in the same window** (data tampering), and **gaps
  that violate causality** (log manipulation), with the worked example being
  *impossible travel* (same user, two cities, overlapping windows). Map to:
  approval **after** payment, receipt dated **before** PO, backdated contracts,
  post-period-end postings timestamped inside the period, **weekend/after-hours
  posting bursts**, an approver acting in two places at once.

**Maturity:** persistent homology is `READY` but **DEFERRED as forcing** on file —
it ran, but a directed amount/time **cycle DFS** was already more specific than
Betti-1 for the round-trip case; don't wire it until a labeled case rewards it. By
contrast **`temporal_sheaves` and `persistent_sheaves` are the unexploited gems**
here (`ADAPT`): event-ordering and *global* reconciliation coherence are audit
problems noesi doesn't yet touch, and they catch failures that are *definitionally*
invisible to pairwise checks. If any topology gets prototyped next, make it the
temporal one.

---

## E. Geometry — conduits, communities, bottlenecks

**Modules:** `geometry/ricci.py`, `geometry/fast_ricci.py` (Ollivier–Ricci
curvature via optimal transport), `geometry/spectral.py` (graph Laplacian /
Fiedler / Cheeger), `geometry/flow.py` (discrete Ricci flow → community
decomposition).

**What it interprets:** the *shape* of the transaction graph. Edge curvature
measures neighborhood overlap: **negative curvature = a bridge** between otherwise
separate clusters (a funnel/conduit); positive = a tight cluster. Spectral methods
find communities and **bottlenecks** (the Cheeger constant is exactly a
minimum-cut / structuring-choke measure). Ricci flow decomposes the graph into its
natural communities.

**Audit uses**
- *Forensic:* **conduit / funnel / pass-through entities** (shell companies, money
  mules, nominee accounts) show up as **negative-curvature bridges** carrying flow
  between communities that shouldn't be connected. **Collusion rings / undisclosed
  related-party clusters** show up as spectral communities that cut across
  org-chart boundaries. **Layering / structuring** shows up in Cheeger bottlenecks.
- *General:* graph **decomposition to scope the audit** — Ricci flow / spectral
  clustering partition a giant vendor/customer graph into coherent sub-populations
  to sample and test independently; **anomaly-via-spectrum-perturbation** for
  "which entities changed the graph's shape this period."

**Maturity:** Ricci is `READY` but **DEFERRED as forcing** on file — it ran on a
planted conduit and *barely* separated it from ordinary nodes; the directed
amount/time signal was more specific. `spectral` for **collusion/community
clustering** is the more promising, less-tried member (`ADAPT`) — community
detection that ignores the declared org chart is a genuinely forensic lens, and
Cheeger bottlenecks for structuring are a clean, cheap signal worth a look before
committing to optimal-transport curvature.

---

## F. Evidence fusion & multi-valued truth — "how sure, and how conflicted?"

**Modules:** `categorical/dempster_shafer.py`, `categorical/presheaf_topos.py` +
`categorical/topos_logic.py`, `categorical/enriched_category.py` +
`categorical/quantales.py`.

**What it interprets:** how to combine many weak, independent signals into one
belief **without pretending to a prior**, and how to represent truth that is
*partial* rather than binary.

**Audit uses**
- `dempster_shafer`: fuse per-entity evidence from independent detectors into a
  **belief / plausibility interval + an explicit conflict degree** — the audit-right
  way to say "three weak signals point at this vendor, but its clean history
  *conflicts*, so belief is 0.6 with high conflict," never collapsing "no evidence"
  and "contradictory evidence" into one number.
- `topos_logic` / `presheaf_topos`: **multi-valued truth for the finding lattice.**
  An audit finding is not true/false — it is *proved exception* / *anomaly* /
  *expected-but-missing* / *refused (can't check)*. Intuitionistic logic ("not
  disproven ≠ proven") is the correct logic for **an evidence gap**: absence of
  evidence is its own truth value, not falsity. `ToposDelta` even gives a three-way
  CAT-vs-ZFC-vs-Topos comparison that maps onto AGREE/ORPHAN/HOLLOW.
- `quantales` / `enriched_category`: composition weights live in a **quantale**, and
  the docstring already lists a `Fraud: flow=ADDITIVE, confidence=MULTIPLICATIVE`
  enrichment. This is the principled home for **materiality and confidence as
  path-algebra**: dollar exposure accumulates *additively* along a chain,
  confidence *multiplicatively*, so "the material, high-confidence path" is a single
  enriched shortest-path query.

**Maturity:** `dempster_shafer` is `BUILT` — `audit/fusion.py` collapses scattered
findings into per-entity concerns ranked by belief, with clean-history conflict
annotated (Rockwood: 9 orphans → 4 ranked vendor concerns). `topos_logic` and the
**quantale-materiality** idea are `READY`/`ADAPT` and genuinely novel for audit —
multi-valued findings and materiality-as-enrichment would both make the workpaper
more honest, not just fancier.

---

## G. The dual-engine honesty backbone — the ZFC (logical) half

**Modules:** `zfc/logic.py` (first-order logic / entailment), `zfc/separation.py`
("consistency engine"), `zfc/proof_engine.py` (dual-verified proof),
`zfc/bridge.py` (CAT-over-ZFC delta), with `categorical/topos_logic.py` as the
intuitionistic bridge.

**What it interprets:** the **logical** half of honesty. Where CAT asks "do the
pieces compose?", ZFC asks "is the set of assertions *satisfiable* — is there any
world where all these rules hold at once?" `separation.py` finds the **smallest
inconsistent subset** (minimal conflict) when they can't.

**Audit uses**
- *General & powerful:* **formal verification of the policy/control ruleset
  itself.** Before testing transactions, ask whether the client's control
  policies + accounting rules are even mutually satisfiable — `separation.py`
  returns the **minimal conflicting subset** of rules, i.e. exactly *which* policies
  contradict each other. That's a control-design finding no substantive test
  produces.
- *Forensic:* internal-consistency of assertions — "vendor is arm's-length" AND
  "shares an address with an employee" AND "approves its own POs" is an
  unsatisfiable constraint set; the engine names the conflict.
- The **AGREE/ORPHAN/HOLLOW/REJECT** delta (`bridge.py`, `proof_engine.py`) is the
  literal source of noesi's verdict vocabulary — a finding that ZFC entails but CAT
  can't structurally support is an **ORPHAN** (a rule says it should exist but the
  books don't show it → *expected-but-missing*); the reverse is **HOLLOW** (the
  structure is there but no rule justifies it → *unauthorized/unexplained*).

**Maturity:** the *vocabulary* is `BUILT` into `SeamVerdict`; the *engine* is
`READY`/`ADAPT` and **the biggest unexploited strategic idea in this document.**
noesi today reasons structurally (CAT) and calls the logical half by analogy.
Actually running ZFC as a second independent engine — policy-satisfiability +
minimal-conflict on the control set, cross-checked against the structural findings —
would make the "dual-engine honesty" claim *literally true* instead of aspirational.
Effort is real (you must express controls as formulae), but it's the thing that
would most distinguish noesi from every per-record analytics tool.

---

## H. Categorical interpretive scaffolding — typing, extension, mediation

These are the "understand the structure" utilities. Each is `ADAPT`/`SPECULATIVE`
for audit but several are genuinely intriguing.

- **`grothendieck.py` / `fibrations.py` — typed hierarchies & cross-boundary
  patterns.** The Grothendieck construction glues per-category *fibers* into one
  total category and detects **patterns that cross classification boundaries** —
  the domain-agnostic API docstring already lists `Fraud: departments, employees`.
  Audit use: model the org as base = departments/entities, fiber = accounts/
  employees; find morphisms that **cross fibers illegitimately** (an employee in
  dept X approving dept Y's vouchers; intercompany flows that shouldn't exist).
  Cross-boundary is where fraud hides.
- **`kan_extensions.py` / `streaming_kan.py` — extend partial evidence to the
  expected whole.** A Kan extension is "best approximation of the missing part from
  what's known." Audit use: given the transactions you *did* see, Ran/Lan gives the
  **expected completion** — and the gap between expected and actual is an
  **analytical-procedures expectation** with a categorical pedigree. `streaming_kan`
  updates that expectation in **O(1) per new transaction**, i.e. continuous/real-time
  analytics. (Caveat: this is prediction-flavored — keep it as *advisory
  expectation*, never a proved exception.)
- **`natural_transformations.py` — pattern variants.** A natural transformation
  relates two processes that follow **the same abstract shape with different
  concrete steps.** Audit use: a known fraud scheme is a shape; a *variant* (same
  structure, new vendors/accounts) is caught as a naturality-preserving map even
  though every literal value differs. Fraud-typology matching that generalizes past
  exact signatures.
- **`two_categories.py` / `gray_category.py` — cross-engine agreement &
  order-sensitivity.** 2-cells are "morphisms between morphisms"; the **interchange
  law** checks that two ways of composing agree. Audit use: reconciling **two
  independent derivations of the same balance** (they must 2-commute), and
  order-sensitive controls (does approval-then-payment vs payment-then-approval
  matter? the Gray "swap cost" flags controls that aren't order-invariant when they
  should be).
- **`boundary_profunctor.py` + `activity_system.py` — shared artifacts &
  contradiction detection.** Written for exactly this: the docstring's example is *a
  DeFi protocol and a money-laundering operation sharing a boundary object.* A
  **boundary object** is an artifact two systems share (a shell entity, a joint
  account, a shared address); the profunctor measures how differently each side uses
  it. `activity_system` models an org as six components (subject/object/tool/rule/
  community/division-of-labor) and detects **contradictions as non-commuting
  diagrams** — a native "the process as designed contradicts the process as
  operated" finding.

---

## I. Triage / energy routing — cheap-first verification (COG)

**Modules:** `cog/engine.py`, `cog/energy.py`, `cog/router.py`, `cog/schema.py`.

**What it interprets:** *how surprising* a claim is, and therefore how much
verification to spend on it. COG is an **energy-routed, progressively-refining**
gate: Tier 0 graph lookup (~1 ms) → Tier 1 composition (~10 ms) → Tier 2
sheaf/Kan (~100 ms) → Tier 3 ZFC → Tier 4 topology/Ricci (budgeted ≤30 s), early-
exiting when confident. `energy.py` scores novelty / path-resistance /
contradiction / confidence-gap / type-mismatch.

**Audit uses:** this is the **triage philosophy itself** and the reason full-
population structural audit is *affordable*. Cheap filters clear the 99% that
compose trivially; expensive math (curvature, homology, ZFC) escalates only to the
handful that resist. `energy.py`'s five components map directly onto audit risk
signals (a transaction that is novel + contradictory + type-mismatched is a
high-energy = high-risk item). It's the natural home for a principled,
**explainable risk score** and for routing the audit's compute budget.

**Maturity:** the *pattern* is `BUILT` (triage's cheap→expensive escalation, the
`routing` map with `komposos_invoked`/`candidates`/`escalated`); adopting COG's
`energy.py` scoring wholesale as the audit risk-ranker is a clean `ADAPT`.

---

## J. Game theory — collusion & adversarial behavior

**Modules:** `game/nash.py`, `game/open_games.py`.

**What it interprets:** stable strategy profiles. Open games are **compositional**
(games as morphisms in a monoidal category), so multi-party incentive structures
compose the way transactions do.

**Audit uses:** *forensic* — **collusion modeling** (a Nash equilibrium among
colluding parties is a stable kickback/bid-rigging arrangement; deviation from
best-response flags who broke ranks / who's the mark); **adversarial fraud** —
model the fraudster-vs-control loop as an open game to find where controls are
*not* an equilibrium (i.e., where cheating pays). *General* — mechanism-design lens
on whether incentive structures make a control self-enforcing.

**Maturity:** `SPECULATIVE` for audit — powerful framing, but it needs a payoff
model you'd have to author from engagement facts. Best kept as a forensic
special-investigation tool, not a routine-audit pass.

---

## K. The predictive / learning layer — keep an open mind

Mostly the *wrong* objective (confident guessing), but three pieces genuinely
help, precisely because they're about **honesty** and **"what is normal"** rather
than inventing edges.

- **`operadum/pronoia/honesty_mdl.py` — honesty as compression fidelity.** An
  honest explanation *losslessly regenerates* the actual reasoning trace; a lie is
  a **compression failure** — HIDDEN steps (trace has content the explanation
  omits), FABRICATION (explanation asserts content not in the trace), DISTORTION
  (justification differs). Uses zlib conditional description length. **This is a
  management-representation / narrative-audit tool:** score whether a client's
  *explanation* of a transaction is actually grounded in the transaction's
  evidence, or whether it fabricates/omits. Directly on-thesis ("the product is the
  honesty") and already partly reused in noesi's grounding gate idea. `ADAPT`, and
  arguably the most *thematically* aligned predictive piece.
- **`operadum/pronoia/tsetlin.py` — interpretable rule learning.** Learns
  predictions as **human-readable if-then clauses**, no gradients, no floats. Audit
  use: learn "what a *normal* posting for this account looks like" as **auditable
  rules** (not a black box), then flag transactions that violate the learned
  clauses — an anomaly detector whose every decision is an inspectable rule you can
  put in a workpaper. The interpretability is exactly what makes it audit-safe.
- **`operadum/pronoia/scm.py` — structural causal models.** `do()`-interventions vs
  passive observation. Audit use: distinguish "this account *correlates* with
  period-end" from "management *sets* it at period-end" — the observation-vs-
  intervention gap is the difference between a coincidence and an earnings-
  management lever, and causal models survive the distribution shift a new period
  brings. `SPECULATIVE` but a sharp analytical-review idea.
- **`operadum/pronoia/vsa.py` (hyperdimensional memory)** and the **~22 oracle
  strategies / OPTIMUS / System-3 meta-learning**: mostly out of scope. The one
  reframe worth remembering — **meta-learning could learn *which findings matter*
  to a given firm/engagement** (rank the research queue by what humans historically
  dispositioned as real), which is a legitimate *triage-ranking* aid as long as it
  never manufactures a finding. `SPECULATIVE`.

---

## L. Heritage & tangential — note, don't chase

- **`categorical/cellular_automata.py`** — evolution as an endofunctor; models
  **contagion/cascade spread** (built for epidemics/worm-propagation). Reframe:
  **fraud-ring propagation** or control-failure cascade through an org graph.
  `SPECULATIVE`, cute, low priority.
- **`categorical/prime_theory.py` + `categorical/crypto_category.py`** — Yoneda
  anomaly detection on cryptographic keys ("don't factor keys, build the category,
  find the odd Hom-profile"). `HERITAGE` — the *method* (anomaly = unusual
  relational profile) is the same Yoneda idea as §A; the crypto content is
  irrelevant to books.
- **`hott/`, `cubical/`** — identity/path types: "all the ways two things are
  equal," with composition/inversion of equality proofs. Conceivable as a rigorous
  substrate for **"these two representations of the same balance are provably
  equivalent"** reconciliations, but `two_categories`/`limits` reach the same audit
  outcomes with far less machinery. `SPECULATIVE`, deep, low ROI.
- **`core/evidence_tiers.py` + `core/evidence_classification.py`** — not
  category theory, but **directly audit-shaped**: a MEASURED / ESTABLISHED /
  INFERRED / HYPOTHESIS / SPECULATIVE / NOISE grading with provenance, source, and
  "does this mutate stored evidence? (no)" discipline. This is essentially an
  **audit-evidence hierarchy** (sufficient appropriate evidence, corroborating vs
  inquiry-only) already implemented. `READY` to reuse as noesi's evidence-grading
  vocabulary on every verdict.
- **`geometry/` protein modules** (esmfold_*, contact_prediction, etc.) — protein
  structure heritage, no audit relevance. Ignore.

---

## Synthesis — the handful most worth prototyping first

Ranked by (fit × differentiation × how much is already built), honestly:

1. **Lean into composition triage — it's the moat, and it's real.** (§B, `BUILT`.)
   Extend it with `limits`-as-reconciliation (pullback = the actual reconciliation
   object) and push the composite all the way through bank+GL. Lowest risk, highest
   proven value. Everything else is a bet; this is a fact.

2. **Resource / linear-logic transaction model.** (§C, `ADAPT`.) Turn
   duplicate/split/overbill from three per-record heuristics into **one structural
   soundness judgement** — "this voucher token was consumed twice." Clean stdlib
   modules already exist; the work is authoring the transaction operad + token
   algebra. Best combination of natural-fit and genuine novelty.

3. **Make the dual engine literally dual — run ZFC.** (§G, `ADAPT`.) Policy/control
   **satisfiability + minimal-conflict** as a real second engine, cross-checked
   against structural findings. This is the idea that would most turn "honesty" from
   a slogan into a mechanism, and it produces control-*design* findings nothing else
   here does. Highest strategic upside, real modeling cost.

4. **Temporal-sheaf event-ordering coherence.** (§D, `ADAPT`.) Approval-after-
   payment, backdated documents, post-period postings inside the period, impossible-
   travel approvers. The `temporal_sheaves` docstring is already written for this,
   and it catches a class of failure pairwise checks *definitionally* cannot.

5. **Multi-valued findings + materiality-as-quantale.** (§F, `READY`/`ADAPT`.) A
   finding lattice (proved / anomaly / missing / refused) via `topos_logic`, and
   dollar-exposure-additive / confidence-multiplicative path algebra via
   `quantales`. Makes the workpaper *more honest*, complements (doesn't replace) the
   `BUILT` Dempster–Shafer fusion.

**Honest guardrails (carried from the settled 2026-07-15 review):**
- **Ricci and persistent homology are DEFERRED as forcing** — they ran but a
  directed amount/time cycle DFS was more specific. Don't wire them until a labeled
  case rewards the cost. (The *sheaf* topology in §D is a different, better bet than
  the *homology* in the same directory.)
- **Yoneda ≈ weighted Jaccard** on our graphs — keep as honest twin provenance, not
  a unique signal; the unexploited upside is the *multi-perspective* sieve version.
- The **oracle link-prediction strategies are the wrong objective** — they produce
  confident guesses, not checkable findings. Use the **math modules directly**, not
  the `oracle/*.py` wrappers (they need `EmbeddingsEngine`; the structural detectors
  don't).
- Everything emits a **sealed `SeamVerdict`**; **exception vs advisory** stays a
  hard wall; **refusal is first-class** ("cannot check X"); nothing self-authored is
  presented as a real accuracy number. The honesty *is* the product.
