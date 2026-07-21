# Scope: wiring noesi-cpa (audit) into the halotheia court

*Scoped 2026-07-20, the same way the law vertical was: by reading noesi-cpa's
real engine outputs and mapping them onto halotheia's contracts. This is a plan,
not an implementation.*

## Goal

Make audit a second domain in the same court that now judges law, so both run
under one constitutional accept/quarantine/reject policy and one scoreboard.
noesi-cpa stays the audit product; halotheia only adjudicates its findings.

## Why bother (what the court adds over noesi standalone)

noesi already ingests, checks, refuses, and seals receipts — it does not need
halotheia to be a product. Wiring it in buys four things it cannot do alone:

1. **Cross-engine disagreement as a first-class verdict.** noesi's `unify` tags
   each finding but does not adjudicate when two engines say different things
   about the *same key*. The court puts multiple gates on one claim, so
   "referential says clean, structural says anomaly" becomes an explicit
   quarantine with both receipts attached — the dual-engine idea applied to
   audit.
2. **One acceptance bar across law and audit.** The same `ConstitutionalPolicy`
   governs both; an orchestration change cannot quietly weaken audit acceptance.
3. **The wiring scoreboard.** Run the four wirings over an engagement and
   measure false-clear rate vs. research-queue size vs. latency — the instrument
   that answered the law question, now aimed at the audit field pilot's central
   question: which wiring minimizes false clears at acceptable review load?
4. **Adaptive escalation at population scale.** noesi runs all engines; the
   adaptive wiring runs cheap referential checks first and buys expensive
   fusion/closure only for items not already cleared.

## The seam

noesi's receipt is `noesis.seam.verdict.SeamVerdict` (frozen, content-addressed
via `receipt_id`, vocabulary AGREE / TENSION / CLASH / ORPHAN / AMBIGUOUS /
ERROR, plus a `finding_class` in `evidence` including REFUSAL / COMPOSES /
STRUCTURAL_ANOMALY / EXPECTED_BUT_MISSING / CONJECTURE). It maps onto
halotheia's `EngineReceipt` almost one-to-one — unsurprising, since both were
built on the same "absence is never evidence, every verdict leaves a receipt"
bet.

### Claim framing

**Each claim asserts one audit conclusion about one key** (a transaction,
control, or balance): *"finding F on key K is a reportable exception."* The
proposer is the engine that raised it; gates are the engines that can
corroborate or contradict. The court's three outcomes map exactly onto noesi's
own disposition tri-partition:

| court verdict | audit meaning | noesi analog |
|---|---|---|
| ACCEPT | supported, reportable exception | goes to the workpaper |
| QUARANTINE | needs substantive follow-up | research queue |
| REJECT | reconciles / dismissed | cleared / false positive |

This framing runs on the always-available Apollo engagement today. The
mirror-image "transaction X is *clean*" framing (proposer = triage's cleared
batch) is the natural extension once the AP structural corpus is available (see
Corpus).

### SeamVerdict -> EngineReceipt mapping

For an exception-claim, the raising engine's verdict becomes the stance:

| SeamVerdict | `finding_class` | halotheia Stance | ReceiptStatus | native_verdict |
|---|---|---|---|---|
| CLASH | (any) | SUPPORT | RAN | proved exception |
| ORPHAN | STRUCTURAL_ANOMALY / EXPECTED_BUT_MISSING | UNRESOLVED | RAN | anomaly (research) |
| TENSION | — | UNRESOLVED | RAN | tension (research) |
| AMBIGUOUS | CONJECTURE | UNRESOLVED | DEGRADED | ambiguous |
| AGREE | COMPOSES | CONTRADICT | RAN | reconciles (dismiss) |
| (any) | REFUSAL | UNRESOLVED | SKIPPED | scope limitation |
| ERROR | — | UNRESOLVED | ERROR | engine error |

Note the deliberate inversion: an engine that shows the item *reconciles*
(AGREE) **contradicts** the "this is an exception" claim, so the court dismisses
it — never a false accusation. This preserves noesi's cap that stacking weak
signals can never silently become an allegation.

### Capability mapping (engine -> halotheia Capability)

| noesi engine (`policy` prefix / domain) | Capability |
|---|---|
| referential integrity (`rockwood.`, AP recovery) | GROUNDING |
| structural composition closure (`triage`, `*_structural`) | STRUCTURE |
| bank/GL reconciliation (`closure.`, `gl.`) | LOGIC |
| Dempster–Shafer fusion (`fusion`) | COHERENCE |
| segregation-of-duties / controls | HONESTY |
| analytical / Beneish / Altman (`fs.`, `benford`, risk) | CAUSAL |

An exception claim is ACCEPT-eligible only on a proved corroboration
(GROUNDING/STRUCTURE/LOGIC SUPPORT) with no CONTRADICT; a CAUSAL/risk signal
alone quarantines — a risk flag is a reason to look, never a reported finding.

## Gate adapters to build (in halotheia, injection-pure)

New module `halotheia/audit_gates.py`, mirroring `law_gates.py`: no import of
noesi. A single `SeamVerdictGate` wraps one engine as a gate — it is handed
(a) a `run(key) -> Sequence[SeamVerdict-as-dict]` callable and (b) the
capability + cost tier, and it maps each returned verdict through the table
above. The example runner (`examples/audit_scoreboard.py`) is where noesi is
imported and the callables are constructed from `unified_cycle_audit` /
`unified_ap_audit`. This keeps the kernel engine-agnostic exactly as the audit
docs require ("do not add copied trees or sys.path mutation as architecture").

Concretely:
- `SeamVerdictGate(name, capability, cost_tier, run)` — generic adapter.
- A grouping step: findings arrive keyed by `SeamVerdict.key`; the runner builds
  one `ClaimEnvelope` per key, with all engines' verdicts on that key routed to
  the relevant gates (this is what produces cross-engine disagreement).
- Reuse `AletheiaAuditSink` unchanged to notarize accepted findings, so audit
  decisions land in the same ledger law uses.

## Corpus & runtime

- **Primary corpus: Apollo Shoes** (`noesis.audit.reconstruct.build_apollo` +
  `unified_cycle_audit`) — reconstructed nine-cycle engagement, always shipped,
  28 verdicts across 8 cycles today. This is the audit analog of the five briefs
  and needs no external data.
- **Richer corpus (fast-follow): AP structural** (`unified_ap_audit` over the
  Rockwood/ACL tables) — adds the cleared batch (AGREE), ORPHAN/CLASH policy
  seams, fusion, and refusals, enabling the full clean-vs-research-vs-exception
  scoreboard and the "transaction is clean" framing. The ACL corpus is
  git-ignored in noesi, so this phase needs the data present locally.
- **Runtime: Python 3.12** (noesi requires it; halotheia is 3.10+, so nothing
  breaks). Verified: noesi's audit engines import and run under 3.12 with numpy
  and **without uxok** — the audit layer does not need the host. aletheia is not
  required for the audit path (only if notarizing).

## Scoreboard & what it measures

`examples/audit_scoreboard.py`, mirroring `law_scoreboard.py`: build one claim
per finding-key, run all four wirings, report per-wiring accept/quarantine/
reject, decomposed review reasons (anomaly vs tension vs refusal vs risk-only),
receipts, and the objective scores under SAFETY_FIRST vs EXPLORATION_FIRST.
The decision that matters — analogous to law's "zero false verifications" — is
**zero false clears**: no CLASH-backed exception may be silently dismissed, and
no risk-only signal may be auto-accepted as a reported finding.

## Phasing

1. **`audit_gates.py` + tests** — the `SeamVerdictGate` and the mapping table,
   tested offline with synthetic `SeamVerdict` dicts (no noesi import in tests).
2. **`audit_scoreboard.py` on Apollo** — one claim per finding-key, four
   wirings, first audit scoreboard; commit with `benchmarks/audit/`.
3. **Cross-engine disagreement demo** — a key where two engines disagree,
   showing the court quarantines with both receipts (the headline value).
4. **AP structural corpus (fast-follow)** — wire `unified_ap_audit`, add the
   cleared-batch "clean" claims, measure false-clear rate at population scale.
5. **Notarize via `AletheiaAuditSink`** — accepted findings sealed into the
   shared ledger, so law and audit share one tamper-evident record.

## Constraints and what stays untouched

- **Do not modify noesi-cpa.** Adapters compose its public functions
  (`unified_cycle_audit`, `unified_ap_audit`, the engine functions returning
  `SeamVerdict`s); the audit-gate module imports nothing from noesi. noesi is
  committed with a clean worktree and a field pilot pending — leave it that way.
- **Population scale.** Judge noesi's *findings*, not raw transactions: triage
  already separates cleared from research in one O(V+E) pass, so the court
  adjudicates the research queue and cross-engine relations, not every row.
- **Assertion tags are advisory.** noesi's `unify` says its assertion tagging is
  "a convenience for review, not an audit opinion" — carry that caveat onto the
  receipts; the court's verdict is about standing, not a CPA opinion.
