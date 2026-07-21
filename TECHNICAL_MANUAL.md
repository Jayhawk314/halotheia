# The Mechanics

### How the verification court actually works — every step, in two registers

*This manual is written twice at once. Each idea gets a **Plainly** pass (no
jargon) and a **Formally** pass (the types, the math, the algorithm). They
describe the same thing on purpose, so a reader from either side can use one to
decode the other. Where a formula appears, the plain paragraph above it is its
legend.*

*Companion to [POSSIBILITY_MANUAL.md](POSSIBILITY_MANUAL.md), which covers
**what** the system is for; this one covers **how** it works.*

---

## Contents

- Part I — The three objects: claim, receipt, decision
- Part II — Content addressing: why every object has a fingerprint
- Part III — Gates: the deterministic checkers
- Part IV — Wirings: four ways to schedule the checkers
- Part V — The policy: the decision function
- Part VI — The confidence algebra: a quantale with an annihilator
- Part VII — Disagreement: Dempster–Shafer fusion and the dual-engine square
- Part VIII — The categorical layer: horns, Kan extensions, sheaves, fibrations
- Part IX — Objective functions and the scoreboard
- Part X — Worked example: the honesty layer, end to end
- Part XI — Worked example: the law pipeline, end to end
- Part XII — Complexity, performance, and the invariants
- Appendix — Jargon ↔ plain glossary

---

# Part I — The three objects

Everything the system does is a transformation among three immutable objects.

### The claim

**Plainly.** A claim is one assertion someone wants checked, packaged with
everything needed to check it: the text, an optional subject–relation–object
skeleton (so "the config timeout is 30" becomes subject `config`, relation
`timeout`, object `30`), any evidence attached, how confident and how risky it
is, and which kinds of check it is asking for.

**Formally.** `ClaimEnvelope` is a frozen (immutable) dataclass — a product type

```
Claim = (id, text, subject?, relation?, obj?, proposer,
         confidence ∈ [0,1], risk ∈ [0,1],
         evidence : EvidenceRef*, requested : ℘(Capability),
         context : Map, created_at)
```

with invariants enforced at construction (`text` non-empty, `confidence, risk ∈
[0,1]`). `℘(Capability)` is the power set of a fixed capability enum
{GROUNDING, HONESTY, STRUCTURE, LOGIC, COHERENCE, CONSTRUCTION, CAUSAL,
OPTIMIZATION, AUDIT}. Immutability matters: a claim is a value, not a mutable
record, so its hash is stable and two subsystems can share it by reference
without either mutating the other.

### The receipt

**Plainly.** A receipt is one checker's answer about one claim. It records who
checked (the engine and its version), what kind of check it was, whether the
check actually ran or was degraded/skipped/errored, whether the checker *supports*
the claim, *contradicts* it, or is *unresolved*, and — crucially — the checker's
own native verdict word, kept verbatim so nothing is flattened into a fake score.

**Formally.** `EngineReceipt` is frozen:

```
Receipt = (id, claim_id, engine, engine_version, capability : Capability,
           role : GateRole, status : ReceiptStatus, stance : Stance,
           native_verdict : str, confidence ∈ [0,1],
           input_hash, output_hash, witness, detail, assumptions, duration_ms)
```

with three small enums doing the semantic work:

- `Stance ∈ {SUPPORT, CONTRADICT, UNRESOLVED}` — the checker's position.
- `ReceiptStatus ∈ {RAN, DEGRADED, SKIPPED, ERROR, EXPERIMENTAL}` — the
  epistemic quality of the run itself.
- `GateRole ∈ {CHECKER, ADVOCATE, SKEPTIC, ARBITER}` — used by the adversarial
  wiring.

The pair `(status, stance)` is the load-bearing signal: only `(RAN, SUPPORT)`
counts as genuine support downstream. `native_verdict` is preserved by contract
— the architecture's rule is that a wiring "may not rewrite what an engine
actually returned."

### The decision

**Plainly.** A decision is the court's final answer for one claim: accept,
quarantine, or reject, together with the receipts it was based on and the reasons.

**Formally.** `Decision = (claim, state : DecisionState, wiring, required :
℘(Capability), receipts : Receipt*, reasons : str*, duration_ms)` where
`DecisionState ∈ {ACCEPT, QUARANTINE, REJECT}`. It also exposes a derived metric,
`complete_receipt_fraction`:

```
crf = | { c ∈ required : ∃ r ∈ receipts, r.capability = c
                          ∧ r.status = RAN ∧ r.stance = SUPPORT } |  /  |required|
```

— the fraction of required capabilities that got real supporting receipts (1.0
if nothing was required). This is the "how covered are we" number the scoreboard
consumes.

---

# Part II — Content addressing

**Plainly.** Every object gets a fingerprint computed from its content, so any
later change is detectable and two identical objects get the same fingerprint.
The fingerprint is made by first writing the object out in one exact canonical
way (so the same content always serialises identically), then running it through
SHA-256.

**Formally.** Two functions in `contracts.py`:

```
canonical_json(x) = json.dumps(jsonable(x), sort_keys=True,
                               separators=(",",":"), ensure_ascii=False)
digest(x)         = "sha256:" ‖ SHA256( canonical_json(x) )
```

Canonicalisation is what makes the hash a *function of content* rather than of
representation: keys are sorted, whitespace is stripped, enums are lowered to
their values, dataclasses to dicts, sets to sorted lists. Then `input_hash =
digest(claim)` and `output_hash = digest(output_view_of_receipt)`. This is
content-addressing in the Merkle sense: identical content ⇒ identical hash,
and any mutation ⇒ different hash with overwhelming probability (SHA-256
collision resistance).

**The hash chain (tamper evidence).** The honesty ledger and the audit trail
extend this to a linked list where each entry commits to the previous one:

```
entryₙ.prev_hash  = entryₙ₋₁.entry_hash
entryₙ.entry_hash = SHA256( canonical_json(entryₙ without entry_hash) )
```

**Plainly:** each page of the logbook is stamped with a seal that includes the
previous page's seal, so you cannot alter, insert, or remove any page without
breaking every seal after it. `ledger_ok()` re-derives the chain from scratch and
returns false on the first mismatch — the origin story's tamper test.

---

# Part III — Gates

**Plainly.** A gate is one real check wrapped in a standard shape. You give it a
claim; it does its work (a lookup, a recomputation, a comparison) and hands back
one or more receipts. The gate never decides accept/reject — it only reports what
it found. That separation is the whole trick: the reporters are specialised and
possibly fallible, but the judge that reads their reports is simple and fixed.

**Formally.** A gate is a structural type (Python `Protocol`) — anything with:

```
Gate = { name : str,
         capabilities : ℘(Capability),
         role : GateRole,
         cost_tier : ℕ,
         evaluate : Claim → Receipt* }
```

Gates are the system's only source of contact with the outside world (files,
databases, engines). They are injected, never imported into the kernel — the
adapters (`law_gates.py`, `audit_gates.py`, the honesty gates) compose external
engines but the court depends on none of them. Two design rules give the system
its integrity:

1. **Failure becomes data.** If `evaluate` raises, the wiring catches it and
   emits an `ERROR` receipt (`_error_receipts`), so a crashed engine turns into a
   visible unresolved receipt, never silence. Formally the wiring lifts
   `evaluate : Claim → Receipt*` into a total function `Claim → Receipt*` by
   mapping exceptions to error receipts.
2. **`cost_tier` orders escalation.** A natural number ranking cheap checks
   (cache/local, tier 0) below expensive ones (network/heavy compute, tier 2+).

---

# Part IV — Wirings

**Plainly.** A wiring decides which gates to run and in what order — but it is
forbidden from changing what any receipt *means*. Four wirings exist because
there are four sensible strategies with different cost/thoroughness trade-offs.
All four hand their receipts to the same judge.

**Formally.** A wiring is `Wiring = (Claim, Gate*, required) → WiringRun`, where
`WiringRun = (name, receipts, trace, duration_ms)`. The four implementations are
scheduling policies over the gate set:

**Council** — run everything.
```
receipts = ⋃_{g ∈ gates} invoke(g, claim)
```
Plainly: the full disagreement surface, the diagnostic reference mode. Cost
O(Σ tᵢ) where tᵢ is each gate's runtime; no early exit.

**Sequential** — cheap-first with a short circuit.
```
for g in sort(gates, key=cost_tier):
    receipts ⊕= invoke(g, claim)
    if ∃ r ∈ last : r.status=RAN ∧ r.stance=CONTRADICT: break
```
Plainly: run the cheapest checks first and stop the moment one flatly
contradicts the claim — bulk screening. Best case O(cheapest gate).

**Adaptive** — escalate by cost only until the required cover is complete.
```
for tier in ascending(distinct cost_tiers):
    run all gates at this tier; receipts ⊕= their outputs
    if contradiction(receipts): stop
    if required ⊆ supported(receipts): stop        # bought enough information
    else: continue                                  # escalate: still missing coverage
```
where `supported(R) = { r.capability : r ∈ R, r.status=RAN, r.stance=SUPPORT }`.
Plainly: buy expensive reasoning **only** while some required check is still
unmet — the production default. This is the law pipeline's cost win: 56% fewer
live lookups than council on the same corpus.

**Adversarial** — run by role, not by cost.
```
for role in (ADVOCATE, SKEPTIC, ARBITER, CHECKER):
    for g in sort({g : g.role=role}, key=cost_tier): receipts ⊕= invoke(g, claim)
```
Plainly: hear the advocate, then the skeptic, then the arbiter — for
falsification and red-teaming. Advocate output gets no special authority; the
same judge still decides.

**The invariant that makes this safe.** Every wiring returns a receipt multiset
and nothing else; the *meaning* of a receipt is fixed in Part I. Formally, for
any wiring W and policy P, `P ∘ W` shares the same P — so changing W can change
*which* receipts exist (and thus the decision) but can never change the decision
*rule*. An orchestration experiment cannot quietly weaken acceptance.

---

# Part V — The policy

**Plainly.** The judge is a short, fixed procedure. First it works out which
kinds of check this claim *requires* (a baseline set, plus anything the claim
explicitly asked for, plus a deeper set if the claim is high-risk). Then: if any
checker flatly contradicted the claim, reject. Otherwise, if every required kind
of check got at least one genuine "I support this," accept. Otherwise — something
required is missing, degraded, or merely uncertain — quarantine for a human.

**Formally.** `ConstitutionalPolicy` computes the required set

```
required(claim) = baseline ∪ claim.requested ∪ (risk ≥ θ ? deep : ∅)
```

(default `baseline = {GROUNDING, HONESTY, STRUCTURE}`, `deep = {LOGIC,
COHERENCE}`, `θ = 0.7`). The decision function over the receipt multiset R is a
priority rule:

```
decide(required, R):
    if ∃ r ∈ R : r.status = RAN ∧ r.stance = CONTRADICT      → REJECT
    if ∀ c ∈ required : ∃ r ∈ R (r.capability=c ∧
                                 r.status=RAN ∧ r.stance=SUPPORT) → ACCEPT
    otherwise                                                 → QUARANTINE
```

**This is a three-valued logic, deliberately asymmetric.** Read ACCEPT = true,
REJECT = false, QUARANTINE = unknown. Unlike classical logic, "unknown" is the
*default* and dominates unless every obligation is discharged by positive
evidence; and a single genuine "false" (a `RAN`/`CONTRADICT`) overrides any
amount of support. In Kleene-three-valued terms the acceptance condition is a
conjunction over required capabilities, each a disjunction over its receipts —
but with the twist that missing/degraded/skipped/experimental all collapse to
"unknown," never to "true." That asymmetry is the entire safety posture: absence
of evidence is never evidence.

The lab restricts which gates even run to those relevant to the required set:

```
relevant = { g ∈ gates : capabilities(g) ∩ required(claim) ≠ ∅ }
```

which is why an advisory-only capability (e.g. an unrequested risk signal) does
not run under a policy that does not require it — a real design constraint, not
an accident (it surfaced building the audit gates).

---

# Part VI — The confidence algebra

This is the math that governs how a *conclusion* built from several premises
inherits their trustworthiness. It lives in aletheia (`algebra.py`); halotheia's
honesty layer uses the same shape for `built_on` composition.

**Plainly.** When you build a conclusion out of premises, two things happen. Its
numeric confidence is the product of the premises' confidences — so it can only
go *down* as you chain more steps, never up. And its *status* is set by the
weakest premise. The key rule: if any premise is hollow, ungrounded, unassessed,
or rejected, the conclusion's confidence is forced to exactly zero and that veto
survives no matter how deeply it is buried. You cannot dilute one rotten premise
by surrounding it with good ones.

**Formally.** A *commutative quantale with an absorbing element (annihilator)*.
Over premises with confidences `cᵢ ∈ [0,1]` and statuses `sᵢ`:

```
confidence:  c = ∏ᵢ cᵢ                              (monotone non-increasing)
status:      s = argmin over the strength order
             STRENGTH = {AGREE:4, HOLLOW:3, ORPHAN:2, NOT_ASSESSED:1, REJECT:0}
annihilator: s ∈ {HOLLOW, ORPHAN, NOT_ASSESSED, REJECT}  ⇒  c := 0
```

The two operations: confidence composes under multiplication (a monoid on [0,1]
with identity 1, order-preserving, so composition is a contraction toward 0);
status composes under `min` in the strength lattice. The set of "veto" statuses
acts as an absorbing element — `x ⊗ annihilator = annihilator` — and because a
nested `Composition` carries its already-decayed confidence and status *unchanged*
into an outer composition, the veto is preserved at arbitrary depth. In algebraic
terms: vetoes are a two-sided zero, and the fold is associative, so depth cannot
launder them.

**Why it is built this way.** The comment in the source names the lesson (a
materials-chemistry pore-veto case): a single disqualifying property must not be
averaged away by many favourable ones. Averaging is the wrong operation for
safety; annihilation is the right one.

---

# Part VII — Disagreement as information

Two mechanisms keep conflict visible instead of collapsing it.

## Dempster–Shafer fusion (the audit arm)

**Plainly.** When several detectors each have an opinion about whether one entity
is a concern, naive approaches average the opinions (which hides conflict) or take
the max (which over-alarms). Evidence theory does something better: each detector
places a *mass* of belief, discounted by how reliable it is; combining them yields
a **belief–plausibility interval** (a lower and upper bound on how concerned to
be) *and* a **conflict number** that rises when detectors disagree. High conflict
is reported as "ambiguous" — fusion never turns disagreement into false certainty.

**Formally.** Over a frame of discernment `Θ = {CONCERN, BENIGN}`, each detector
contributes a mass function `m : ℘(Θ) → [0,1]`, `Σ m = 1`, discounted by
reliability `α`: `mᵅ(A) = α·m(A)` for `A ⊊ Θ`, `mᵅ(Θ) = 1 − α·(1−m(Θ))`.
Dempster's rule combines two masses:

```
(m₁ ⊕ m₂)(A) = (1/(1−K)) · Σ_{B ∩ C = A} m₁(B) m₂(C),   A ≠ ∅
K            = Σ_{B ∩ C = ∅} m₁(B) m₂(C)            (the conflict mass)
```

and the reported quantities are

```
Bel(A) = Σ_{B ⊆ A} m(B)          (lower bound / belief)
Pl(A)  = Σ_{B ∩ A ≠ ∅} m(B)      (upper bound / plausibility)
uncertainty = Pl(A) − Bel(A)
```

When `K ≥ threshold` the verdict is annotated `AMBIGUOUS`/high-conflict rather
than forced to a point value — the audit analog of the annihilator's refusal to
manufacture certainty.

## The dual-engine square (the math arm)

**Plainly.** For a claim that a logic engine (set theory) and a structure engine
(category theory) both weigh in on, you get four cases, and the two *mixed* cases
are the interesting ones — they should be quarantined and turned into the next
experiment, not flattened to a single "fail."

**Formally.** A product of two boolean valuations `(ZFC, CAT) ∈ 𝔹 × 𝔹`:

| ZFC | CAT | reading |
|---|---|---|
| ⊤ | ⊤ | logically licensed and structurally witnessed |
| ⊤ | ⊥ | entailment without structural grounding *(quarantine → next test)* |
| ⊥ | ⊤ | structural witness the logic model can't yet explain *(quarantine)* |
| ⊥ | ⊥ | unsupported by both |

Keeping the pair un-collapsed (not projecting `𝔹×𝔹 → 𝔹`) is the point: the
off-diagonal carries directionality that a single scalar destroys.

---

# Part VIII — The categorical layer

The architecture assigns each piece of category theory a specific epistemic job.
These are the intended homes for the "slow court" reasoning; here is what each one
*is*, plainly and formally.

- **Horns** — *Plainly:* a description of a missing obligation ("to have this,
  you still owe that face"). A horn-filler proposes the missing piece but must not
  commit it as fact. *Formally:* an inner/outer horn `Λⁿₖ ⊂ Δⁿ` in a simplicial
  set; a filler is a lift `Λⁿₖ → X` extended to `Δⁿ → X`, emitted as a *candidate
  with a receipt*, never as an observation.
- **Kan extensions** — *Plainly:* translating knowledge from one setting into
  another along a mapping; the output is an educated guess, not a measurement.
  *Formally:* `Lanꜰ G` / `Ranꜰ G` along a functor `F`; the universal property makes
  it the best approximation, but it yields a candidate claim, not evidence.
- **Sheaves** — *Plainly:* stitching many local views into one global picture;
  if they cannot be stitched consistently, that failure is a real contradiction
  report. *Formally:* sections over a cover `{Uᵢ}`; the gluing axiom
  (`sᵢ|_{Uᵢ∩Uⱼ} = sⱼ|_{Uᵢ∩Uⱼ} ⇒ ∃! s`) failing is a first-class `CONTRADICT`.
- **Fibrations** — *Plainly:* truth indexed by context — domain, time, dosage,
  jurisdiction — so moving a claim to a new context is an explicit act, not an
  assumption of global truth. *Formally:* a (Grothendieck) fibration `p : E → B`;
  transport along a base morphism relocates a claim's fibre, changing context on
  the record instead of pretending context-independence.
- **HoTT / cubical paths** — *Plainly:* a way to ask whether two proofs or two
  executions are "the same." *Formally:* a path `p : a =_A b`; used to test whether
  two constructions or factorisations are equivalent.
- **Game theory** — *Plainly:* decide which expensive test to run next by which
  buys the most information per unit cost; it allocates tests, it does not vote
  truth into being. *Formally:* engines bid `(expected information gain, cost,
  risk)`; scheduling maximises expected information per budget — the principled
  generalisation of `cost_tier` escalation.

---

# Part IX — Objective functions and the scoreboard

**Plainly.** To compare wirings you need a score, but there is no single honest
score — so the weights are made explicit and replaceable, and you compare more
than one weighting. Each decision earns points for being correct, points for how
completely it was receipted, and loses points for latency and for engine errors;
quarantine earns partial credit because a cautious "I'm not sure" is better than a
confident mistake.

**Formally.** `WeightedObjective` is a linear scalarisation over a decision d
against an expected state e:

```
correctness(d,e) = 1               if state(d) = e
                 = quarantine_credit if state(d) = QUARANTINE
                 = −1              otherwise
score(d,e) = w_c · correctness(d,e)
           + w_r · complete_receipt_fraction(d)
           − w_l · duration_ms(d)
           − w_e · #{ r ∈ d.receipts : r.status = ERROR }
```

Two reference scalarisations bound the trade-off: `SAFETY_FIRST` (large `w_c`,
`w_e`; high `quarantine_credit = 0.7`) and `EXPLORATION_FIRST` (small credit,
higher latency tolerance). **Plainly:** one weighting rewards caution, the other
rewards coverage; you look at both. The scoreboard reports each wiring's outcome
counts, mean receipt fraction, mean latency, and objective scores, and never
picks a single scalar merely because it sorts easily — the Pareto frontier is kept
visible.

---

# Part X — Worked example: the honesty layer

Putting Parts I–V together on one real subsystem (`halotheia/honesty.py`).

**Plainly.** The session remembers what the model actually accessed. A claim about
a file is grounded only if that file was accessed; a conclusion is grounded only
if the claims it was built on were accepted; and a claim that restates a
previously-committed fact with a different value is a contradiction. Grounding and
consistency are the two required checks; both must genuinely support before a
claim is accepted.

**Formally.** Let `A ⊆ Locator` be the session's access set and `C : (Subject ×
Relation) ⇀ Object` its committed partial map. Two gates:

```
grounding(claim):
    if built_on ≠ ∅:  SUPPORT if ∀ p ∈ built_on, decision[p] = ACCEPT
                      else UNRESOLVED  (INHERITS_HOLLOW)
    elif refs ≠ ∅:    SUPPORT if refs ⊆ A            (GROUNDED)
                      else UNRESOLVED  (HOLLOW, witness = refs∖A)
    else:             UNRESOLVED (ORPHAN)

consistency(claim):    let k = (subject, relation)
    CONTRADICT if k ∈ dom(C) ∧ claim.obj ≠ C(k)      (CONFLICT)
    else SUPPORT
```

with `required = {GROUNDING, HONESTY}`. Feed these through the policy of Part V:

- claim about an unopened file → grounding UNRESOLVED → no SUPPORT for GROUNDING →
  **QUARANTINE** (the "hollow" catch).
- after `record_access`, `refs ⊆ A` → grounding SUPPORT, consistency SUPPORT →
  **ACCEPT**.
- `built_on` a quarantined premise → INHERITS_HOLLOW → **QUARANTINE** (this is the
  Part VI annihilator, realised operationally: an un-accepted premise cannot lift
  its conclusion).
- restating `(config, timeout)` with a new object → consistency CONTRADICT →
  **REJECT** (a functional-dependency violation: `C` must remain a function, so a
  second value for the same key is a conflict).

The consistency check is exactly the database notion of a functional dependency
`(subject, relation) → object`; committing a claim asserts one, and a later
violation is detected because `C` is required to stay single-valued.

---

# Part XI — Worked example: the law pipeline

**Plainly.** Each citation is a claim. Cheap local checks run first; only if they
fail to confirm does the system pay for a live database call; and confirmation
requires the party name *and* the decision year to agree, so a citation that
resolves to a different case is held for review rather than passed. Caching makes
repeats instant.

**Formally.** Gates are cost-tiered: `citation_cache` (tier 0), `courtlistener`
lookup with search fallback (tier 1), `name_year` and `opinion_quotes` (tier 2),
all carrying capability GROUNDING (and COHERENCE for quotes). Under the **adaptive**
wiring, tier 1 is invoked only when tier 0 leaves GROUNDING unsupported — the
escalation predicate of Part IV. The confirmation logic is a conjunction with a
fail-closed third value:

```
names_agree(brief, db) ∈ {True, False, None}    (None = uncomparable)
confirmed = names_agree(brief, db) = True  ∧  year(brief) = year(db)
```

Because `names_agree` returns `None` (not `False`) when it cannot compare, and the
policy treats non-SUPPORT as QUARANTINE, an uncheckable name fails *closed*. The
measured effect of this pipeline: review rate 43.7% → 14.6% across five briefs,
**zero false verifications** — the empirical signature of the fail-closed
three-valued logic from Part V.

---

# Part XII — Complexity, performance, invariants

**Performance.**
- Court overhead per claim (no-op gates): **~130 µs**, ~7,700 claims/s,
  single-threaded, pure Python — dominated by two SHA-256 digests (claim +
  receipt) and small dict work. Gates add only their own cost.
- Per claim the court is `O(|relevant gates|)` gate invocations plus `O(|R|·|receipts|)`
  for the decision scan.
- Structural triage in the audit arm is `O(V + E)` over the transaction graph —
  a single linear pass separates cleared from research.

**The invariants, stated once.**
1. **Meaning is fixed in the objects (Part I), never in the wiring (Part IV).**
   `P ∘ W` always shares P.
2. **Non-support is unknown, never true (Part V).** Missing / degraded / skipped /
   experimental all quarantine.
3. **A single genuine contradiction dominates (Parts V–VI).** REJECT beats any
   amount of support; the annihilator zeroes composed confidence.
4. **Failure is data (Part III).** Exceptions become ERROR receipts.
5. **Every object is content-addressed and every ledger is hash-chained (Part
   II).** Tampering is detectable by re-derivation.

These five are what let very different domains — an LLM's self-report, a citation,
a journal entry, a supply chain — run through one court and get an answer that is
conservative, auditable, and honest about what it does not know.

---

# Appendix — Jargon ↔ plain glossary

| Formal term | Plain meaning |
|---|---|
| content-addressed | its name is a fingerprint of its contents |
| SHA-256 digest | a tamper-evident fingerprint |
| hash chain / Merkle | a logbook where each page seals the previous one |
| frozen dataclass / value type | an object that can't be changed after creation |
| three-valued logic | true / false / unknown, with unknown as the default |
| fail-closed | when unsure, refuse rather than pass |
| quantale with annihilator | multiply-only confidence with a "one rotten premise zeroes it" rule |
| absorbing element | a value that swallows whatever it combines with |
| functional dependency | a fact that maps a key to exactly one value |
| Dempster–Shafer mass | how much belief a detector places, weighted by reliability |
| belief / plausibility interval | lower and upper bounds on how sure to be |
| conflict mass K | how much the detectors disagree |
| Grothendieck fibration | truth tagged by context (time, place, dosage…) |
| Kan extension | a best-guess translation into a new setting |
| sheaf gluing | stitching local views; a failure to stitch is a real conflict |
| horn filler | proposing a missing piece as a candidate, not a fact |
| scalarisation | turning several goals into one score with explicit weights |
| Pareto frontier | the set of trade-offs where you can't improve one goal without hurting another |
| cost tier | how expensive a check is; cheap ones run first |
| adaptive escalation | buy expensive checks only until the required ones are covered |
