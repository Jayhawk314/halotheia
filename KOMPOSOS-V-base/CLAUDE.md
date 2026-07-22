# KOMPOSOS‑V — guidance for Claude

This is the **integration repo**: six categorical engines over one shared
`Category`. It is the substrate, not a domain vertical (`domains/` is empty by
design). The sub‑package `operadum/` has its own `CLAUDE.md` — read it before
touching OPERADUM/PRONOIA.

## The one idea

**Structure substitutes for scale.** The system's value is that every kept
capability comes with a checkable receipt: it was *built, executed, verified,
grounded, and judged*. Your job when extending it is to **preserve that receipt**,
never to bypass it for convenience.

## Architectural invariants (do not break these)

1. **Proposal vs verification is sacred.** Generators/strategies/embeddings only
   *propose*. The symbolic layer (composition, COG, ZFC, honesty) *verifies*.
   Never let a proposal mechanism write to memory directly or stand in for a verdict.
2. **Embeddings are a proposal‑side Yoneda prior — nothing more.** `data/embeddings.py`
   may seed candidate edges (similarity); it must never gate, verify, or persist.
3. **n‑ary relations use operads, not hypergraphs.** Category theory already has
   the right tool (`categorical/operads.py`, OPERADUM). Do not add a hypergraph layer.
4. **Honesty + grounding are mandatory at every persistence point.** A claim enters
   memory only if COG ≠ REJECT *and* `HonestyGate` finds it grounded in committed
   evidence. The honesty claim MUST be serialized in the same vocabulary as the
   evidence (`"src name tgt conf"` lines) or grounding reads ~0 — see
   `loop._supporting_claim()`.
5. **A filled gap is a runnable, verified composite, not an assertion.**
   `ExecutableSynthesizer` builds the composite, runs it, and checks path‑coherence
   (multiple spines must agree). Verify‑fail rolls back.
6. **Rollback must actually remove.** Persistence is real; use `Category.remove_morphism`
   (it exists now — a prior silent no‑op bug let rejected edges survive).
7. **The loop is embedding‑free by default.** `embeddings=None` (structural only),
   `"auto"` to fit a real engine on the live graph, or pass an engine.

## The loop (`core/loop.py`)

```
observe (OPTIMUS | ConjectureEngine) → design (OPERADUM) → predict (PRONOIA, honest_rank)
→ ground (ExecutableSynthesizer) → remember‑gate (HonestyGate) → judge (COG) → keep/rollback
```

OPERADUM/PRONOIA are optional (loaded from `operadum/`); the loop degrades to
OPTIMUS+HOST+COG if absent.

## Layout

| Path | Role |
|---|---|
| `core/loop.py` | the self‑improvement spine + `_observe`/`_fill_gap`/`_supporting_claim` |
| `core/executable_synthesis.py` | build+run+verify the composite for a gap (#1 grounding) |
| `core/honesty_gate.py` | commit‑time grounding gate (#2), reusable for the KG write path |
| `core/scoreboard.py` | falsifiable recall/precision benchmark (#3) |
| `core/category.py` | the fused `Category` runtime (structure + persistence + enrichment) |
| `core/optimus.py`, `optimus_core.py` | OPTIMUS gap finder / refinement |
| `core/host.py` | FORGE‑backed plugin host seam (own "Orion"; swap behind this interface) |
| `oracle/strategies.py` | `create_all_strategies` registry (21) + `InferenceStrategy` base |
| `oracle/conjecture.py` | `ConjectureEngine` — proactive observe (`surface_candidates`) |
| `data/embeddings.py` | soft‑Yoneda embeddings backend (proposal‑side only) |
| `cog/`, `zfc/`, `categorical/`, `operadum/` | judge, logic, math engine room, construct+predict |

## How to extend

- **Add an oracle strategy** → subclass `InferenceStrategy` (`predict(source,target)
  -> List[Prediction]`), then add a guarded `try/import/append` in
  `create_all_strategies`. COG Tier‑4 picks it up automatically. Keep it generic;
  domain‑specific strategies belong behind a future `domains/` plugin.
- **Add a loop observer** → return `{source,target,via,path_confidence}` dicts from
  a `_observe_*` method and dispatch in `_observe`.
- **Add a persistence path (e.g. komposos_kg)** → route every write through
  `HonestyGate.check_claim`; do not write unconditionally.
- **Touch OPERADUM/PRONOIA** → read `operadum/CLAUDE.md` first; preserve the
  proposal/verification and type/resource‑gate separations.

## Conventions

- Python ≥ 3.10. Core loop/oracle/scoreboard are **numpy + stdlib**; keep them so.
- SPDX header + a module docstring that states the engine/dual it belongs to.
- Dataclasses for data, fused runtime classes for behaviour (mirror `Category`).
- Tests prove the laws and the gates, not just the happy path.

## Commands

```powershell
python -m core.loop                 # run the loop
python -m core.scoreboard           # measure it (PASS/FAIL)
python -m pytest tests/ -q          # 140 tests
```
