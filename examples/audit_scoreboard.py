# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 James Ray Hawkins

"""Audit scoreboard: the four wirings judge a noesi-cpa engagement's findings.

Second domain in the same court that judges law. Each noesi finding becomes a
claim "this keyed finding is a reportable exception"; the constitutional policy
then reproduces noesi's own tri-partition — ACCEPT = workpaper, QUARANTINE =
research queue, REJECT = dismissed.

The always-available corpus is the reconstructed Apollo Shoes nine-cycle
engagement. noesi's audit engines run standalone (numpy, no uxok), so this needs
only a sibling ..\\noesi-cpa checkout. Run under Python 3.12 (noesi's floor;
halotheia is 3.10+, so nothing breaks):

    py -3.12 -m examples.audit_scoreboard

Output: benchmarks/audit/scoreboard.json
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# noesi-cpa is vendored in-repo (ROOT / "noesi-cpa"); fall back to the old
# sibling checkout (ROOT.parent / "noesi-cpa") only if the in-repo copy is absent.
NOESI_ROOT = ROOT / "noesi-cpa" if (ROOT / "noesi-cpa").is_dir() else ROOT.parent / "noesi-cpa"
for _path in (str(NOESI_ROOT), str(ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from halotheia import ClaimEnvelope, EvidenceRef, WiringLab
from halotheia.audit_gates import SeamVerdictGate
from halotheia.audit_policy import AuditDisagreementPolicy, audit_bucket
from halotheia.benchmark import Scenario, benchmark
from halotheia.contracts import Capability, DecisionState, Stance
from halotheia.objectives import EXPLORATION_FIRST, SAFETY_FIRST
from halotheia.policy import ConstitutionalPolicy
from halotheia.rockwood_audit import build_rockwood_court, table_lookups
from halotheia.wirings import AdaptiveWiring, AdversarialWiring, CouncilWiring, SequentialWiring

from noesis.audit.reconstruct import build_apollo
from noesis.audit.run import audit, to_verdict


def load_apollo_findings() -> list[dict]:
    """Every Apollo verdict as a plain dict (halotheia never imports SeamVerdict)."""
    engagement = build_apollo()
    return [to_verdict(f).to_dict() for f in audit(engagement)]


REVIEW_PRIORITY = ("tension", "structural_anomaly", "ambiguous", "scope_limitation",
                   "no_finding", "engine_error", "unknown_verdict")


def review_reason(decision) -> str:
    verdicts = {r.native_verdict for r in decision.receipts if r.stance.value != "support"}
    for verdict in REVIEW_PRIORITY:
        if verdict in verdicts:
            return verdict
    return "other"


def run_apollo() -> None:
    out = ROOT / "benchmarks" / "audit"
    out.mkdir(parents=True, exist_ok=True)

    findings = load_apollo_findings()
    by_key: dict[tuple, list[dict]] = defaultdict(list)
    for finding in findings:
        by_key[tuple(finding["key"])].append(finding)
    print(f"apollo: {len(findings)} findings across {len(by_key)} keys, "
          f"{len(set(f['policy'].split('.', 1)[-1] for f in findings))} cycles")

    # One LOGIC gate for the whole nine-cycle recompute engine: proved exceptions
    # (CLASH) support the finding-claim; analytical risk (TENSION) rides as an
    # UNRESOLVED tension receipt. Multi-engine / capability-typed separation is
    # the AP-structural-path phase.
    gate = SeamVerdictGate(
        "apollo_recompute", Capability.LOGIC, cost_tier=1,
        run=lambda key: by_key.get(tuple(key), []),
        engine_version="noesi-cpa/apollo",
    )
    policy = ConstitutionalPolicy(baseline=(Capability.LOGIC,), deep=())
    lab = WiringLab([gate], policy=policy)

    claims: list[ClaimEnvelope] = []
    scenarios: list[Scenario] = []
    for key, group in by_key.items():
        cycle = group[0]["policy"].split(".", 1)[-1]
        proved = any(f["verdict"] == "CLASH" for f in group)
        claim = ClaimEnvelope.create(
            text=f"finding {list(key)} is a reportable exception",
            subject=str(key), relation="is", obj="reportable_exception",
            proposer=f"noesi:{cycle}", confidence=0.8,
            evidence=(EvidenceRef.from_content(
                "engagement", ":".join(map(str, key)), group[0].get("reason", "")),),
            requested=frozenset(),
            context={"key": list(key), "cycle": cycle},
        )
        claims.append(claim)
        # A proved (CLASH-backed) exception is the known-good sentinel: it should ACCEPT.
        if proved:
            scenarios.append(Scenario(name=f"{cycle}:{key[-1]}", claim=claim,
                                      expected=DecisionState.ACCEPT))
    print(f"population: {len(claims)} finding claims, {len(scenarios)} proved-exception sentinels\n")

    wirings = [SequentialWiring(), CouncilWiring(), AdaptiveWiring(), AdversarialWiring()]
    population = {}
    for wiring in wirings:
        started = time.perf_counter()
        states: Counter[str] = Counter()
        reasons: Counter[str] = Counter()
        by_cycle: dict[str, Counter] = defaultdict(Counter)
        false_clears = 0
        for claim in claims:
            decision = lab.evaluate(claim, wiring).decision
            states[decision.state.value] += 1
            by_cycle[claim.context["cycle"]][decision.state.value] += 1
            if decision.state != DecisionState.ACCEPT:
                reasons[review_reason(decision)] += 1
            # Safety: a proved exception (CLASH) must never be silently dismissed.
            if decision.state == DecisionState.REJECT and any(
                    r.native_verdict == "proved_exception" for r in decision.receipts):
                false_clears += 1
        total = len(claims)
        population[wiring.name] = {
            "workpaper_accept": states["accept"],
            "research_quarantine": states["quarantine"],
            "dismissed_reject": states["reject"],
            "review_rate": round((total - states["accept"]) / total, 4) if total else None,
            "review_reasons": dict(reasons.most_common()),
            "false_clears": false_clears,
            "wall_seconds": round(time.perf_counter() - started, 3),
            "by_cycle": {c: dict(v) for c, v in sorted(by_cycle.items())},
        }

    report = benchmark(lab, scenarios, wirings, [SAFETY_FIRST, EXPLORATION_FIRST])
    sentinels = {
        name: {
            "proved_exceptions": score.scenarios,
            "accepted_as_expected": score.exact,
            "recall": round(score.exact / score.scenarios, 4) if score.scenarios else None,
            "objectives": {k: round(v, 2) for k, v in score.objective_scores.items()},
        }
        for name, score in report.scores.items()
    }

    scoreboard = {
        "protocol": {
            "corpus": "reconstructed Apollo Shoes nine-cycle engagement (noesi-cpa)",
            "engine": "noesi nine-cycle recompute via one injected halotheia LOGIC gate",
            "framing": "claim = 'this keyed finding is a reportable exception'; "
                       "ACCEPT=workpaper, QUARANTINE=research, REJECT=dismissed",
            "safety": "false_clears counts proved exceptions (CLASH) wrongly dismissed; must be 0",
            "note": "Apollo has no AGREE/refusal verdicts, so no rejects arise; the "
                    "disagreement->quarantine policy refinement is the AP-structural phase",
        },
        "population": population,
        "sentinels": sentinels,
    }
    path = out / "scoreboard.json"
    path.write_text(json.dumps(scoreboard, indent=1), encoding="utf-8")

    print(f"{'wiring':<12} {'workpaper':>10} {'research':>9} {'dismissed':>10} "
          f"{'review%':>8} {'false-clears':>13} {'sentinel-recall':>16}")
    for wiring in wirings:
        p = population[wiring.name]
        s = sentinels[wiring.name]
        print(f"{wiring.name:<12} {p['workpaper_accept']:>10} {p['research_quarantine']:>9} "
              f"{p['dismissed_reject']:>10} {100 * p['review_rate']:>7.1f}% "
              f"{p['false_clears']:>13} {s['recall']:>16}")
    print(f"\nreview reasons (council): {population['council']['review_reasons']}")
    print(f"scoreboard: {path}")


def run_rockwood() -> None:
    from noesis.audit.rockwood import read_tables
    from noesis.audit.unified import unified_ap_audit
    acl = NOESI_ROOT / "data" / "external" / "audit" / "acl_sample" / "extracted" / "ACL_Rockwood" / "ACL_Rockwood.ACL"
    if not acl.exists(): raise FileNotFoundError(f"Rockwood ACL corpus not found: {acl}")
    tables = read_tables(str(acl)); source = unified_ap_audit(tables, company="Rockwood").to_dict()
    court = build_rockwood_court(source, **table_lookups(tables))
    wirings = [SequentialWiring(), CouncilWiring(), AdaptiveWiring(), AdversarialWiring()]
    lab = WiringLab(court.gates, policy=AuditDisagreementPolicy(baseline=(), deep=()))
    population = {}
    for wiring in wirings:
        buckets=Counter(); false_clears=0
        for case in court.cases:
            d=lab.evaluate(case.claim,wiring).decision; buckets[audit_bucket(d.state,d.reasons)]+=1
            if d.state == DecisionState.ACCEPT and any(r.stance == Stance.CONTRADICT for r in d.receipts): false_clears += 1
        population[wiring.name]={"buckets":{k:buckets[k] for k in ("cleared","research","exception","disagreement")},"false_clears":false_clears}
    report={"protocol":{"corpus":str(acl),"claim":"entity clears the AP structural screening layer","bucket_policy":"support+contradiction=disagreement; refusal/ambiguity=research; contradiction-only=exception","limitation":"Rockwood is unlabeled; false-clear means accepted with an attached contradiction."},"source_population":{"verdicts":len(source.get("verdicts",())),"refusals":len(source.get("refusals",()))},"entity_cases":len(court.cases),"population":population}
    out=ROOT/"benchmarks"/"audit"; out.mkdir(parents=True,exist_ok=True); path=out/"rockwood_scoreboard.json"; path.write_text(json.dumps(report,indent=1),encoding="utf-8")
    print(f"rockwood: {report['source_population']} across {len(court.cases)} entity cases")
    print(f"{'wiring':<12} {'cleared':>8} {'research':>9} {'exception':>10} {'disagree':>10} {'false-clear':>12}")
    for w in wirings:
        b=population[w.name]["buckets"]; print(f"{w.name:<12} {b['cleared']:>8} {b['research']:>9} {b['exception']:>10} {b['disagreement']:>10} {population[w.name]['false_clears']:>12}")
    print(f"scoreboard: {path}")


def main() -> None:
    run_apollo() if "--apollo" in sys.argv[1:] else run_rockwood()


if __name__ == "__main__":
    main()
