# Structural audit dependency boundary

This report is based on the Python implementation in this repository. It does
not treat project documentation or mathematical names as proof of capability.

## Boundary used by the first slice

The implemented dependency closure is deliberately small:

    noesis.audit.structural
      -> noesis.komposos_bridge
      -> KOMPOSOS-V-base/core/category.py
      -> core/types.py, enrichment.py, persistence.py, hooks.py
      -> noesis.seam.verdict

Full-population AP rows remain in the audit-owned evidential graph. Only vendor
pairs selected by cheap accounting signatures are copied into a temporary local
KOMPOSOS Category. The native Category enumerates their alternative feature
paths. The generic oracle is not invoked.

## Code-grounded mechanism decisions

| Mechanism | Actual contract and output | Audit meaning | Placement |
|---|---|---|---|
| core Category | Object/Morphism graph; composition, weighted Hom values, simple-path enumeration | Proves only that encoded paths/edges exist; accounting meaning comes from the adapter | Used for routed structural escalation |
| core types | Named objects and morphisms with confidence/provenance; Path is a list of morphism IDs and a weight | Suitable substrate, but not an evidence model by itself | Used behind the adapter |
| generic CategoricalOracle | Requires embeddings; returns ranked missing-edge Predictions merged across strategies | Conjecture generator, never an exception engine | Excluded from this slice |
| YonedaPatternStrategy | Predicts an edge when a same-typed object has overlapping outgoing relation/target sets | Useful idea for alias triage, but its output is a link conjecture | Replaced by audit-owned bidirectional role fingerprints on Category |
| formal_yoneda | Builds incoming weighted presheaves and uses a heuristic bidirectional high-confidence isomorphism test | Its proof labels exceed what accounting data establishes | Excluded |
| Kan/composition/horns | Propose a missing composite from observed paths; horn confidence is a product with a spread heuristic | Can express expected evidence only under an explicit document policy | Later conjecture/corroboration |
| oracle coherence | Compares Prediction relation strings on shared endpoints and selected antonym rules | Does not test accounting document amounts or general round trips | Excluded |
| persistent homology | Builds an undirected simplicial complex and returns persistence pairs | Topological holes are not economic circulation | Later corroboration only |
| Ricci geometry | Converts Category adjacency to curvature/region scores | May rank bridges or funnels; cannot establish an exception | Later escalation experiment |
| ZFC logic/proof/separation | Verifies explicit Formula/ProofStep/model constraints or pairwise prediction constraints | Potential independent checker after accounting policies are formalized | Later proof corroboration |
| enriched category | Combines Hom values with a quantale and compares path weights | Useful only after confidence and amount semantics are calibrated | Later path comparison |
| local Gray category | Accepts bioorthogonal ReactionMorphism values and returns reaction swap costs | Not an accounting API | Excluded |
| cubical/HoTT | Operates on PathType, partial faces, identity paths, and homotopy classes | No current mapping from source documents to valid proof terms | Excluded |
| operads | Composes typed n-ary Operation values and checks associativity | Candidate for multi-input controls after schemas exist | Later |
| activity theory | Infers activity components from metadata and returns heuristic contradictions | Requires reliable role/tool/rule semantics | Excluded for current Rockwood fields |
| cellular dynamics | Evolves SIR/SIS/SEIR states on a network | No defensible audit question in this slice | Excluded |
| COG energy/router | Scores CogClaim novelty/path/type rules and chooses a tier | Rules are cognitive/security-specific, not accounting policy | Audit-specific energy routing implemented instead |
| honesty gate | Text compression grounding; degrades open when PRONOIA is unavailable | Cannot authenticate accounting evidence | Excluded from exception proof |

## Finding semantics

- PROVED_EXCEPTION is reserved for deterministic policy violations.
- STRUCTURAL_ANOMALY is a review target, including coherent round trips and
  relational twins.
- EXPECTED_BUT_MISSING requires an explicit document schema.
- CONJECTURE is a predicted relation and cannot be promoted by heuristic voting.
- REFUSAL records absent GL links, incomplete flow populations, unavailable
  mechanisms, or routing caps.

Every emitted receipt includes source table/row identifiers, SHA-256 row hashes,
the mechanism, graph path or shared features, and an explicit limit statement.

## Current Rockwood boundary

Rockwood supplies PO, voucher, payment, vendor, employee, and control fields but
no general ledger or counterparty-to-company receipt flow. The engine therefore
runs the AP chain population and records explicit refusals for payment-to-GL
coherence and closed-population round-trip conclusions.
