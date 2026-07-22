# noesi — architecture map & trim guide

*Written 2026-07-13; §2 refreshed 2026-07-17. Purpose: give you (a new coder) and
the next agent one place that says what is load-bearing, what is relic, and how to
keep the sprawl from swallowing the value. Archived companions (the 2026-07-13
planning cluster) are in `docs/archive/`.*

> **2026-07-17 checkpoint.** Since this was written, the human-in-the-loop audit
> product surface (`engagement_view` + `workflow`/`procedures`/`procedure_execution`/
> `review`/`field_intake`/`evidence_packet` and the `triage`/`fusion`/`closure`/
> `unified` structural engines) landed and is the load-bearing product — see §2.1.
> The trim guidance below is now *live*: the organism (§2.4) and the aero/seam-demo
> stack are the concrete dead-weight candidates a deliberate trim would quarantine.

> **Read this first if you are an agent.** The single biggest reason agents get
> lost in this codebase is that valuable code is un-exercised while superseded
> code is fully tested. Do not infer importance from test coverage alone. Use
> the tables below.

---

## 1. The invariant: what KOMPOSOS *is*, underneath every repo

KOMPOSOS has become a large category-theory library that wears a different face
in each repo (GRID = sheaf coherence, SEC = Gray 2-categories, CHEM = typed
morphisms + ZFC constraints, SILICON = homology + graph 2-colorability). That is
why it feels like "a huge math library that becomes different things." But every
one of those faces is an instance of the **same small invariant**, and that
invariant is the thing worth protecting from the sprawl:

1. **A category** — objects and morphisms (structure-preserving maps).
   *Here:* `noesis/graphstore.py` (`MiniGraph`); *sibling:* `core.category.Category`.
2. **A sheaf-style coherence check** — two local views of one reality that must
   *agree where they overlap*; the **obstruction to gluing them is the finding**.
   *Here:* the whole seam thesis, and quietly the AP insight that a netted
   subledger hides a duplicate sitting on both sides. *Sibling:* GRID's sheaf
   audit, SEC's Gray gap.
3. **A verdict lattice with refusal** — agree / partial-tension / contradiction /
   can't-compare. Every repo has its own names (`GLUE/TENSION/CONTRADICT`,
   `AGREE/TENSION/CLASH/ORPHAN/AMBIGUOUS`, `AGREE/ORPHAN/HOLLOW/REJECT`) but it
   is the same four-ish outcomes, and **refusal is a real outcome**, not an error.
4. **Composition + closure** — `A→B→C` entails `A→C`; iterate to a fixed point.
   *Here:* `transitive_closure` / `two_hop_gaps` in `graphstore.py`.
5. **A content receipt** — every verdict is hashed and traceable to its evidence.

**Everything else is a domain instantiation of these five things.** The z-score,
the Beneish formula, the homology computation, the ZFC constraints — each is one
plug-in policy for step 2, over one category from step 1, producing one verdict
from step 3. When a domain gets tried and abandoned, its instantiation becomes a
relic — but the five-part heart never changes. **If you protect the heart and
keep each domain as one thin adapter, the relics become obvious and separable.**

That is the whole trick to not getting lost: *the invariant is ~a few hundred
lines; the repos are big because they carry many instantiations, most dormant.*

---

## 2. noesi module map — load-bearing vs relic

Reachability is the honest test: a file is load-bearing if a live entry point
(`python -m …`) or a passing test reaches it. Verified against `tests/`,
`pyproject.toml`, and the module entry points on 2026-07-13; the audit product
rows re-verified 2026-07-17.

### 2.1 Load-bearing — the product-facing surface

| Module | Entry point | Test | Role |
|---|---|---|---|
| `noesis/seam/verdict.py` | — (imported by all) | `test_seam.py` | **The canonical core.** Verdict envelope + SHA-256 receipt + refusal vocab. Protect this. |
| `noesis/audit/engagement_view.py` | `python -m noesis.audit.engagement_view --serve [--manifest]` | `test_engagement_view.py` | **The product.** Operable HITL engagement UI + all workflow/dispose/evidence/lock APIs; serves demo, client-CSV, or hash-verified field engagements. |
| `noesis/audit/workflow.py`, `procedures.py`, `procedure_execution.py`, `review.py` | via `engagement_view` | `test_workflow.py`, `test_procedures.py`, `test_procedure_execution.py`, `test_review.py` | Persistent stage/risk/control/scope/completion state, 11 versioned procedure contracts + coverage compiler, evidence-driven incremental executors, separation-of-duties, immutable runs, sealed lock. |
| `noesis/audit/field_intake.py` | `python -m noesis.audit.field_intake [--draft]` | `test_field_intake.py` | External manifest validation + draft-from-folder; the field-pilot boundary. |
| `noesis/audit/triage.py`, `fusion.py`, `closure.py`, `structural.py`, `unified.py` | via `unified`/`engagement_view` | `test_triage.py`, `test_fusion.py`, `test_closure.py`, `test_structural_audit.py`, `test_unified.py` | The structural engines (KOMPOSOS composition triage, DS fusion, bank/GL closure) tagged into one process-shaped report. |
| `noesis/audit/evidence_packet.py`, `disposition.py`, `trail.py`, `ranking.py` | `python -m noesis.audit.evidence_packet`, `.ranking` | `test_evidence_packet.py`, `test_disposition.py`, `test_trail.py`, `test_ranking.py` | Sealed workpaper export, SAD, hash-chained decision trail, materiality-weighted queue. |
| `noesis/audit/engagement_ingest.py`, `gl.py`, `rockwood.py`, `acl.py`, `policy.py` | `python -m noesis.audit.engagement_ingest`, `.gl` | `test_engagement_ingest.py`, `test_gl.py`, `test_rockwood.py`, `test_acl.py`, `test_policy.py` | Client-CSV / ACL / GL ingestion onto canonical roles with lineage + refusal. |
| `noesis/ap/*` | `ap.first_result`, `ap.audit` | `test_ap.py` | AP recovery; ran on real Schmidt data. |
| **`noesis/fs/*`** | `python -m noesis.fs` (live EDGAR), `fs.first_result` | `test_fs.py` | Beneish/Altman on real SEC data, emitting canonical receipts. Side capability (public-company screening), not the single-company audit spine. |

### 2.2 Stranded — valuable but reached by nothing (fix or lose)

*(Was: `noesis/fs/*`. **Resolved 2026-07-13** — it graduated to §2.1 exactly via
the "wire it in, don't delete" path this doc prescribes: it got a `__main__`
CLI, a `verdicts.py` seam mapper, a labeled-panel `first_result.py`, a README,
and `test_fs.py`. Kept here as the worked example of §3 step 3's
"stranded-valuable" fate. No module currently sits in this bucket.)*

### 2.3 Demoted — works and is tested, but superseded (keep as pedagogy, do not extend)

| Module | Why it's demoted |
|---|---|
| `noesis/seam/checker.py` (`ClashChecker`/`MergedChecker`), `aligner.py`, `model.py`, `synthetic.py`, `domains.py`, `first_result.py` | The **scalar z-score demo**. Explicitly labeled synthetic-only in the handoffs; the repository-native adapters (`external.py`) are the real path. It is load-bearing *for the falsifiability story* (the `MergedChecker` control proving merged reconciliation can't see a symmetric clash) — so keep it, but never build production detectors on it. This is the clearest example of "tested ≠ important." |

### 2.4 The organism — a research core, orthogonal to the product

| Module | Note |
|---|---|
| `noesis/host.py`, `scoreboard.py`, `plugins/*` (`workspace`, `observer`, `proposer`, `memory`, `judge`, `introspector`, `supervisor`, `watcher`, `shutdown`), `komposos_bridge.py` | The live observe→propose→judge→remember loop. Fully tested (`test_loop`, `test_scoreboard`, `test_hotswap`). **It is the intellectual heart and the honesty-gate proof, but it is *not* on the audit/AP/fs product path.** Its value to the product is the *discipline* (`judge.py`: LLM proposals die if ungrounded), which becomes a customer benefit only as continuous audit + the AI-CPA harness (`docs/archive/VALUE_AND_ROADMAP.md §6–7`). **2026-07-17: the concrete trim candidate** — ~5k lines off the product path and the suite. Keep = deliberate research-thesis decision, not default. |
| `noesis/aero/*` (`ncmapss.py`, `monitor.py`, `baseline.py`, `host.py`) | The DRIFT monitor (turbofan telemetry), tested via `test_aero.py`. Adjacent domain, synthetic-only, not on the audit product path. Same trim/keep judgment as the organism. |
| `plugins/claude_conjecturer.py` | Dormant without API credits. Not a relic — a documented optional organ. |

---

## 3. How to trim (a method a new coder can actually run)

You said you haven't learned to trim, and that agents accumulate relics. Here is
the method that does not require bravery — it requires *reachability*.

**The rule:** *Code that no live entry point and no passing test reaches is a
relic candidate. You do not delete boldly; you make reachability visible and let
it point.*

1. **List the live entry points.** For this repo they are the `python -m …`
   targets and `scripts/*`. Write them down (they're in §2 and the READMEs).
   Anything not reachable from one of these or a test is suspect *by default*.
2. **Run the tests with coverage, once.** `pytest --cov=noesis --cov-report=term-missing`.
   Files at 0% that are also not entry points are your relic shortlist. (`fs`
   will show 0% — but §2.2 says *wire it in*, not delete. Coverage flags; you
   judge.)
3. **Separate "stranded-valuable" from "superseded-dead."** Two very different
   fates:
   - *Stranded-valuable* (like `fs`): give it an entry point + a test. That
     converts a relic-in-waiting into load-bearing.
   - *Superseded-dead* (a domain instantiation you abandoned): move it to a
     `relics/` or `attic/` folder — **do not delete on first pass.** Deleting
     destroys the record of what you tried. Quarantining preserves it while
     removing it from the live surface the next agent reads.
4. **Leave a one-line marker at the top of demoted files** ("superseded by X;
   kept for the falsifiability control"). One sentence stops the next agent from
   either trusting it as production or deleting it as garbage. `seam/checker.py`
   should get this marker.
5. **Keep this map current.** When a capability graduates or dies, edit §2. This
   file is the map that stops agents (and you) from getting lost; a stale map is
   worse than none.

**Why agents get lost, precisely:** an agent starting cold infers importance
from what it can see running — tests and entry points. In this repo that signal
is *inverted* in two places (`fs` is important but invisible; `seam/checker.py`
is visible but superseded). This map exists to correct that inversion. Point
every new agent at it first.

---

## 4. The one architectural rule that keeps the value from sprawling away

Every domain — audit, AP, aero, fs, and the four sibling bridges — should be
**one thin adapter over the §1 invariant**, never a re-implementation of it. The
danger sign is a domain module that grows its own verdict vocabulary, its own
receipt format, or its own coherence logic instead of emitting a
`noesis-seam-verdict-v1`. When that happens you get another face of KOMPOSOS and
another pile of relics.

Concretely, the deep-moat work in `docs/archive/VALUE_AND_ROADMAP.md §8` — *fusing the actual
gluing-obstruction computation into accounting reconciliations instead of just
labeling a z-test `CLASH`* — is the same act as protecting the invariant: it
means the `audit`/`ap` surface would compute step-2 coherence with the real
sheaf machinery, not a bespoke rule. Do that, and the math stops being stranded
and the code stops sprawling, in one move.
