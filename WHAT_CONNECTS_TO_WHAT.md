# What connects to what — the plain-English wiring map

This doc answers three questions you kept asking:

1. **What is imported from where?**
2. **What can I move, and what can't I?**
3. **Where does the "shared" stuff actually live?**

Everything below was checked against the real code, not guessed. File:line
references are given so you can click and verify.

---

## 1. The folder picture

Inside `C:\Users\JAMES\github\halotheia\` there are now **four engine folders
plus the court itself**:

```
halotheia\                         <-- THE REPO (this is the one with .git)
├─ halotheia\                      <-- THE COURT (the package that decides accept/reject)
│    gates.py, lab.py, policy.py, wirings.py, audit.py ...
│
├─ KOMPOSOS-V-base\                <-- MATH ENGINES: COG, OPTIMUS, ZFC/CAT, the loop
│    └─ operadum\                  <-- a SECOND copy of operadum lives nested in here
│
├─ operadum\                       <-- DESIGN + PREDICT engine
│    └─ pronoia\                   <-- honesty/ranking lives INSIDE operadum
│
├─ aletheia\                       <-- LAW / LEDGER engine  (inner .git removed; now tracked)
│
├─ noesi-cpa\                      <-- AUDIT engine — MOVED IN (code only; no .git/.venv/data)
│
├─ examples\                       <-- runnable demos that glue court + engines together
└─ tests\                          <-- the court's own test suite

C:\Users\JAMES\github\noesi-cpa\   <-- the ORIGINAL sibling: untouched 283MB backup w/ full history
```

> Status note (2026-07-21): noesi-cpa is now vendored in-repo — only the ~2.5 MB
> of actual code (`noesis\`, `tests\`, `scripts\`, `seeds\`, `state\`, docs). Its
> 125 MB git-ignored `data\` corpus, its `.venv`, its `.git`, and its duplicate
> nested `KOMPOSOS-V-base\` were deliberately left out. aletheia's inner `.git`
> was removed so halotheia tracks its files. The sibling folders in `github\`
> remain as full backups.

**The one-sentence summary:** the court (`halotheia\halotheia\`) is the boss. The
four engine folders are workers it calls. `noesi-cpa` is a worker that still
lives in another building.

---

## 2. The golden rule of the court: it NEVER imports the engines

This is the single most important thing to understand, and it's why you got
confused. **The court does not `import cog` or `import zfc` or `import aletheia`
anywhere.** On purpose.

Instead, the court defines empty "sockets" (called *gates* and *sinks*). You
plug a real engine into a socket from the *outside* — in an example script or a
test — and hand it to the court. The court only ever talks to the socket.

Evidence:
- `halotheia\gates.py:1` — *"Adapters over the engines already present in the workspace."*
- `halotheia\audit_gates.py:3` — *"These gates never import noesi."*
- `halotheia\law_gates.py:3` — *"These gates never import aletheia."*
- `halotheia\rockwood_audit.py:3` — *"No Noesi classes cross this boundary."*

So when you grep the court for `import cog` and find nothing — **that's not a
bug, that's the design.** The wiring happens in the example scripts.

The sockets in `halotheia\gates.py`:

| Socket (class) | Which engine plugs in | Line |
|---|---|---|
| `CogGate` | COG (from `KOMPOSOS-V-base\cog\`) | `gates.py:203` |
| `DualZfcCategoryGate` | ZFC/CAT dual engine (from `KOMPOSOS-V-base\zfc\`) | `gates.py:160` |
| `PronoiaHonestyGate` | pronoia honesty (from `operadum\pronoia\`) | `gates.py:131` |
| `WrightConstructionGate` | operadum's Wright designer | `gates.py:236` |
| `AletheiaAuditSink` | aletheia ledger (in `audit.py`) | `audit.py:28` |
| `SeamVerdictGate` / rockwood | noesi-cpa findings | `audit_gates.py`, `rockwood_audit.py` |

---

## 3. Who imports what, concretely

### The court by itself imports NOTHING external
`halotheia\pyproject.toml:10` says `dependencies = []`. The court is pure Python
+ stdlib. It runs with zero engines installed — it just has nothing to judge with.

### The engines get connected in the example/test scripts. Here's each one:

**A. pronoia + aletheia** — `examples\aletheia_smoke.py`
```
aletheia_smoke.py:7   from aletheia import Evidence, Ledger, judge_and_record, new_claim
aletheia_smoke.py:8   from pronoia.honest_rank import grounding_of
```
✅ Verified: I ran this. Output `accept 1` (claim accepted, 1 record in ledger).

**B. the KOMPOSOS math engines (COG + ZFC/CAT)** — proven working in `examples\komposos_court.py`
```
from core.category import Category
from cog.engine import CogEngine ; from cog.session import CogSession
from zfc.bridge import DualEngineBridge ; from zfc.store_adapter import StoreAdapter
```
These come from inside `KOMPOSOS-V-base\`. ✅ Verified: high-risk claim ran
through the full court, all five engines returned `support`, decision `accept`.
Run it yourself: `python -m examples.komposos_court`. The matching regression
test is `tests\test_komposos_court.py` (part of the passing suite).

> ⚠ Name-collision footnote: `operadum\` ships its own `examples\` package. When
> `operadum` is on `sys.path`, a bare `import examples.komposos_court` binds to
> operadum's tree instead of the repo's. The test loads the example by file path
> to dodge this. Something to remember if you ever `import examples...` directly.

**C. noesi audit** — `examples\audit_scoreboard.py`
```
audit_scoreboard.py:27   NOESI_ROOT = ROOT / "noesi-cpa" if present else ROOT.parent / "noesi-cpa"
audit_scoreboard.py:42   from noesis.audit.reconstruct import build_apollo
```
✅ Now points at the in-repo copy first. Verified: the in-repo `noesis.audit`
imports and reconstructs the Apollo engagement (28 findings) on Python 3.10.

### How scripts find the engine folders: `sys.path`
None of this uses "installed packages." Each script manually adds the engine
folder to Python's search path at the top, e.g.:
```
law_scoreboard.py:32     ALETHEIA_ROOT = ROOT.parent / "aletheia"   <-- ⚠ STALE, points outside
audit_scoreboard.py:27   NOESI_ROOT   = ROOT.parent / "noesi-cpa"   <-- points outside (correct, noesi is still outside)
```
`ROOT.parent` means "the github folder, one level up." That was right when the
engines were siblings. Now that aletheia lives **inside** halotheia,
`law_scoreboard.py:32` is looking in the wrong place — it should be
`ROOT / "aletheia"`. (This is on the fix list.)

---

## 4. What you CAN move, and what you CAN'T

### ✅ Safe to move INTO the halotheia repo
- **Plain code folders** (no inner `.git`): `KOMPOSOS-V-base` and `operadum`
  are already moved in and have **no `.git` of their own** — clean. Good.
- **noesi-cpa** can be moved in the same way aletheia was — BUT see the warning
  below about the `.git` folder first.

### ⚠ The `.git`-inside-a-folder trap (this is the real gotcha)
When you drag a folder that has its **own `.git`** inside it into a git repo,
git gets confused — it treats it as a half-broken "submodule" and often
**refuses to track the files inside**. You then think you moved it, but git
doesn't really see the contents.

- `aletheia\.git` **was removed** (2026-07-21), so halotheia now tracks its files
  normally. The sibling `github\aletheia\` keeps the full history as backup.
- `KOMPOSOS-V-base` and `operadum` never had this problem (no inner `.git`).
- `noesi-cpa` was brought in **code-only** — no `.git` was copied, so no cleanup
  needed. This is the general recipe: copy files, leave the inner `.git` behind.

### ❌ What you should NOT do
- Don't move the **halotheia repo's own top-level `.git`** — that's the repo
  itself.
- Don't delete the sibling copies out on disk (`..\aletheia`, `..\KOMPOSOS-V-base`,
  etc.) until the in-repo copies are confirmed tracked by git — they're your
  backup right now.

---

## 5. The confusing part, said simply

You have the same engine in **two places** in a couple of cases, and that's what
makes it feel tangled:

- **operadum exists twice:** once at `halotheia\operadum\` and once nested at
  `halotheia\KOMPOSOS-V-base\operadum\`. The KOMPOSOS loop loads its *own* nested
  copy (`KOMPOSOS-V-base\core\loop.py:58` adds its local `operadum` to the path).
  The court examples use the *top-level* `halotheia\operadum\`. They don't fight,
  but it's two copies to keep in sync. **Pick one as the home eventually.**
- **aletheia / noesi / KOMPOSOS also still exist as sibling folders** out in
  `github\`. Those are the OLD copies. The working copies are the ones inside
  `halotheia\`. (This exact confusion is why sessions kept "jumping repos.")

---

## 6. Cheat sheet: to run the whole thing in one process

Add these four folders to `sys.path`, then import normally:
```python
import sys
ROOT = r"C:\Users\JAMES\github\halotheia"
for p in (ROOT, ROOT + r"\KOMPOSOS-V-base", ROOT + r"\operadum", ROOT + r"\aletheia"):
    if p not in sys.path:
        sys.path.insert(0, p)
```
Then: `core.*` and `cog.*` and `zfc.*` come from KOMPOSOS-V-base, `operadum`/
`pronoia` from operadum, `aletheia` from aletheia, and `halotheia.*` is the court.

**Gotcha to remember:** the court's default policy only runs the cheap gates
(grounding, honesty, structure). COG and ZFC only wake up when a claim is marked
`risk >= 0.7` (`halotheia\policy.py:34-50`). If COG "isn't running," that's why —
set `risk=0.9` on the claim.
