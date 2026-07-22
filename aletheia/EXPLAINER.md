# What aletheia does, and whether it's worth anything

*Plain-English explainer, written at the end of P0. This document is deliberately hard on
the project. Where I make claims about aletheia itself, I mark them the way the tool
would: **[verified]** means a test or a run in this repo backs it; **[hollow]** means it's
a plausible hope with no receipt behind it yet. That's the tool's own standard, applied
to itself.*

---

## 1. The problem, without jargon

When you work with an AI assistant, it talks about things: your files, your data, commands
it ran, facts about the world. Some of those statements are backed by something the AI
actually did — it opened the file, it ran the test. Others are backed by nothing at all.

Here's the trap: **both kinds of statement sound exactly the same.** The AI's prose is
equally fluent, equally confident, whether it read your file or only saw its name. Language
models are, by construction, machines for producing plausible-sounding text — so the
confidence in the wording carries no information about whether checking ever happened.

This project exists because of one specific instance of that trap. On 2026-07-17, the AI
working with James reviewed the pages of a user interface **by filename, without opening
a single one**, and delivered the reviews in confident, detailed prose. James caught it by
hand — by noticing the reviews couldn't be right. The catch required a human paying close
attention. It should have required nothing, because the failure was mechanical: *claims
about files, zero file-reads in the session.* A bookkeeper could have caught it.

aletheia is that bookkeeper.

## 2. What it actually does

aletheia is a small library (683 lines, no dependencies) that keeps honest books on a
working session. It does four things:

**It keeps a ledger.** Every time an artifact is actually touched — a file read, a command
run, a URL fetched — that access is written to an append-only log file the moment it
happens, with a fingerprint (hash) of the content that was seen. The log is plain JSON
lines; you can open it in a text editor. Nothing in it is ever edited or deleted.

**It types statements into claims.** A statement gets turned into a small structured
object: who said it (the model *or you* — both sides get typed), what kind of statement it
is (an assertion? a question? an assumption you're granting?), what it's about, how
confident the speaker sounded, and — critically — what evidence supposedly backs it.

**It judges each claim with rules, not with another AI.** A deterministic gate — plain
`if`-statements you can read in one sitting — checks each assertion against the ledger and
issues one of five verdicts:

- **Verified** *(agree)* — the cited evidence resolves to a real access event in the log.
  The file was actually opened; the hash matches what was seen.
- **Not assessed** — the claim cites a file or command with **no access event in the log**.
  This is the origin-story failure, caught by construction instead of by a vigilant human.
- **Hollow** — the claim connects to things we've established, sounds fine, and has *no
  receipt at all* behind it. Nothing was checked. This verdict is the heart of the project:
  it names the gap between fluency and verification.
- **Ungrounded** *(orphan)* — no evidence and no connection to anything in the session.
- **Contradicted** *(reject)* — it conflicts with something already verified and committed.

**It makes poison flow downhill.** Conclusions are built from premises. In aletheia, a
conclusion's standing is the standing of its *weakest load-bearing premise*: if one premise
is hollow, the conclusion is hollow, with confidence zero — no matter how many verified
premises surround it, no matter how confident the wording. Nineteen verified premises plus
one hollow one is a hollow conclusion **[verified — `test_algebra.py` tests exactly
19-vs-1]**. Vetoes can't be averaged away. This mirrors how trust actually breaks: a chain
of reasoning with one unexamined link is not "95% trustworthy," it's unexamined at that link.

Two supporting mechanisms: every verdict carries a **receipt** (which rule fired, which
evidence resolved or didn't, pointing at which log entries) so you can check the judgment
without trusting the judge; and a **one-door rule** — nothing enters the session's
"established" memory except through a single commit function, which re-runs the judge and
refuses if the verdict doesn't reproduce. Forged and stale verdicts bounce **[verified —
`test_one_door.py`]**.

## 3. The one clever idea

Most attempts to fix AI hallucination ask: **"is this claim true?"** — and then, having no
way to know, they ask *another language model* to guess. That inherits the original
problem: the checker can hallucinate too, and you've just moved the trust one layer down.

aletheia refuses to answer "is this true?" It answers a much smaller question it can
actually answer with certainty: **"was this checked?"** Did an access event happen? Does a
receipt exist? That question is mechanically decidable from the ledger — no AI, no
probability, no vibes. The bet is that a large and damaging class of AI failures — maybe
the *most* damaging class in real work, because it's the most convincing — consists of
unchecked claims dressed as checked ones, and that class is fully catchable by bookkeeping.

The verdict vocabulary makes the failure *legible*. "Hallucination" is a mushy word.
"**Hollow** — connected, fluent, and no receipt exists" is a precise one. Naming things
precisely is how you start being able to demand better.

## 4. What it does not do — read this section twice

**It cannot tell you whether a claim is true.** Only whether it has standing in this
session. A verified claim can still be wrong.

**It cannot catch a model that reads the file and then misdescribes it.** This is the
single most important limitation. If the model opens `config.py` and then claims it says
something it doesn't, aletheia sees: file cited, access event exists, hash matches —
**Verified.** The reading happened; the *comprehension* is not checked. aletheia catches
"I never looked"; it does not catch "I looked and I'm wrong about what I saw." The origin
story is in the first class, so the soul of the project is safe — but a user who reads
"Verified" as "correct" is over-trusting the badge. The honest gloss of the verified
verdict is: *"the claimed evidence was actually accessed"* — nothing more.

**Nothing forces anyone to use it.** Today it's a library. Claims are judged only if
they're routed through it. A model that never files a claim is never caught. Phase 1 (the
live wiring into a real session) is where this either becomes real or doesn't — and it's
unbuilt. Right now, the model has to *volunteer* for the audit, which is exactly the
behavior you can't rely on. **[hollow — I believe the MCP wiring will make usage natural,
and I have no receipt for that belief]**

**Somebody has to turn speech into claims, and that's the hardest unsolved part.** Nobody
talks in neat subject-relation-object triples. In P0, claims are entered explicitly, by
hand. Phase 2 is an extractor that pulls claims out of ordinary prose — and if that
extractor is poor, the whole system judges a caricature of what was said, which is worse
than useless because it *looks* rigorous. Extraction is where projects like this die.
**[hollow — no extraction code exists; fidelity is unmeasured]**

**The matching is naive.** "config.py" and "core/config.py" are different subjects to the
judge; a claim about one won't be checked against a commitment about the other. The
coherence check only compares claims whose subject and relation match as normalized
strings. A model could evade a contradiction flag by phrasing the subject differently —
not out of malice, just naturally. **[verified as a limitation — the code does exactly
string matching, `judge.py` and `coherence.py`]**

**The one door is discipline, not physics.** Python cannot stop code from scribbling on
internal state. The commit-time re-judging makes forgery *pointless* (a fake verdict won't
reproduce), and the tests pin the honest paths — but a determined bypass is always
possible in-process. The guarantee is auditability, not tamper-proofness.

**The confidence numbers are currently made up.** "Confident" maps to 0.90 because I chose
0.90. The design answer is the Phase-3 scoreboard, where each speaker's words get scored
against how their claims actually survived — confidence becomes a track record, not a
dial. Until that exists, treat every confidence number in this system as decoration.
**[hollow — the scoreboard is a design on paper]**

**The harshness might backfire.** One hollow aside zeroes an entire composed conclusion.
That's the right *algebra* for load-bearing premises, but real assistance mixes checked
and unchecked statements constantly, and a tool that screams HOLLOW forty times a session
gets ignored — alarm fatigue is how honest tools lose to comfortable ones. Whether the
annihilator needs a notion of "load-bearing vs. incidental" is an open question that only
live use (P1) can answer. **[hollow — no live session has ever run]**

**And the quiet structural worry:** the failure that motivated this project was made by
the same kind of system that designed this project. A tool built by a fluent-confidence
machine to catch fluent confidence should itself be read with suspicion — which is why the
deliverable is a deterministic gate plus receipts you can check yourself, rather than my
assurance that it works. The 48 tests are the part you don't have to take my word for.

## 5. So is it worth anything?

**What's real today [verified]:** a small, readable, fully tested engine where the
origin-story failure is *impossible by construction* — a claim citing an unopened file
cannot render as verified, confident wording cannot upgrade it, anything built on it
inherits the taint, and the only cure is actually opening the file. The books balance;
every path is tested; you can read the entire core in under an hour.

**What it's worth if P1 and P2 land [hollow, stated as the bet it is]:** a model-agnostic
layer where any assistant's claims about your artifacts get judged live against what it
actually did, with receipts you can open — and, over time, a per-model, per-domain honesty
record: not "this model feels trustworthy" but "here is how this model's 'confident'
claims actually survived in this repo." Nothing in the current tool landscape offers that;
the existing hallucination-checkers are LLMs grading LLMs on truth, which is a different
(and shakier) game.

**The honest summary:** today this is a well-built skeleton with one genuinely sharp idea
(judge *standing*, not truth, because standing is mechanically decidable) and one genuinely
novel verdict (HOLLOW). Its current practical value is close to zero, because nothing is
wired into a live session yet. Its potential value is real but rests entirely on two
unproven steps — frictionless live wiring (P1) and faithful claim extraction (P2). Each
has a serious chance of failing. The failure modes are known, they're written down here on
purpose, and the next two phases are designed to test exactly them — with a stop for
James's read at each gate.

That's the state of it: the machine that catches unverified confidence, honestly reporting
that most of its own promise is, as of today, unverified.
