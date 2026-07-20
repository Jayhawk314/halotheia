# Halotheia

Halotheia is an experimental wiring laboratory for the reasoning systems in
this workspace. It does not replace KOMPOSOS, OPERADUM, PRONOIA, COG,
Aletheia, Noesis, or uxok. It gives them stable claim/receipt contracts and lets
us compare different ways of composing them before choosing an architecture.

The current wiring styles are sequential, council, adaptive, and adversarial.
All use the same conservative decision policy:

- explicit contradiction rejects;
- missing, degraded, errored, skipped, or experimental checks quarantine;
- acceptance requires a real supporting receipt for every required capability;
- native engine verdicts remain attached to receipts and are never flattened
  away.

Read [HALOTHEIA_ARCHITECTURE.md](HALOTHEIA_ARCHITECTURE.md) for the system map,
math-engine roles, alternative wirings, risks in the copied trees, and proposed
experiments.

## Run

Core (Python 3.10+; no dependencies):

```powershell
python -m pytest -q
python -m examples.wiring_lab_demo
```

The real PRONOIA + Aletheia smoke test, against the authoritative homes (the
in-repo `operadum` tree and the live `..\aletheia` sibling checkout — there are
no vendored engine snapshots in this repo):

```powershell
pip install -e .\operadum          # exposes the real pronoia package
$env:PYTHONPATH="..\aletheia;$PWD"
python -m examples.aletheia_smoke
```

Optional uxok host (Python 3.12+). Install the local checkout or put its `src`
folder on `PYTHONPATH`, then run:

```powershell
$env:PYTHONPATH="C:\Users\JAMES\github\uxok-main\src;$PWD"
py -3.12 -m examples.uxok_smoke
```

The uxok integration is intentionally a shell. Halotheia's contracts and
decision policy do not import uxok, so we can hot-swap the host or replace it
without rewriting engine adapters.
