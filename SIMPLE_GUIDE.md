# The Simple Guide

### What everything means, explained like you're ten

This whole project is one idea: **a machine that only believes things when there's
proof.** That's it. Everything else is just details about how it does that.

Imagine you have a friend who tells you lots of stuff. Sometimes they really
checked — they looked in the box, they read the page. Other times they're just
guessing and *sounding* sure. This machine is a helper that can tell the
difference, and it never lets a guess pretend to be a fact.

---

## The three stamps

When the machine looks at something someone says, it gives it one of three
stamps. That's the most important thing to understand.

- ✅ **ACCEPT (green check)** — "Yes, this has real proof behind it."
- 🟡 **QUARANTINE (yellow question mark)** — "I'm not sure. Nobody checked this yet.
  A person should look." *This is not a 'no' — it's an honest 'I don't know.'*
- ❌ **REJECT (red X)** — "This is actually wrong. It clashes with something we
  already know is true."

The magic rule: **if the machine isn't sure, it says yellow — never green.** It
would rather admit "I don't know" than pretend. That one rule is why you can trust
it.

---

## The important words

- **Claim** — something someone says. Like "the cat is on the mat" or "I already
  did my homework." A claim is just a sentence we want to check.

- **Gate** — one little helper whose only job is to check one thing. Think of a
  hall monitor at a door. One gate checks "is this book really in the library?"
  Another checks "did anyone actually open this file?" Each gate is simple.

- **Receipt** — the little note a gate leaves behind saying what it found, like a
  receipt from a shop that proves you bought the milk. Every check leaves a
  receipt, so later you can look back and see exactly who checked what.

- **Wiring** — the *order* you ask the helpers. Sometimes you ask the cheap, fast
  helper first and stop early if it finds a problem. Sometimes you ask everybody.
  The cool part: changing the order **never** changes what's true — it only changes
  how fast or thorough you are.

- **Hollow** — a claim that *sounds* smart and confident but nobody actually
  checked. Like a kid who says "yeah I totally read the whole book" but never
  opened it. Hollow claims get the yellow stamp.

- **Orphan** — a claim floating all by itself with nothing holding it up. No proof,
  not connected to anything. Also yellow.

- **Conflict** — when a new claim fights something we already wrote down as true.
  If you told me the door is locked, and later you say the door is open, that's a
  conflict. Red stamp.

- **Standing vs. Truth** — this is the honest part. The machine does **not** say "this
  is true in the whole world." It says "in *this* check, did we find real proof?"
  That's called *standing*. Knowing if something is true everywhere is a job for
  people and the real world. The machine's job is smaller and it never pretends
  otherwise — which is exactly why it's trustworthy.

---

## What the numbers mean

- **14.6%** *(the law result)* — We checked 199 court cases that a lawyer wrote
  down. At first, out of every 100, about **44** needed a human to double-check.
  After we made the machine smarter, only about **15 out of 100** need a human now.
  Lower is better — it means the machine handled more of the work by itself. And it
  did this *without needing more data* — it just learned to ask the right way.

- **0 false clears** *(the safety number — the most important one)* — A "false
  clear" would be the machine saying "all good!" about something that was actually
  a problem. That number is **zero**, everywhere, every time. The machine has never
  once waved through something bad. If it's not sure, remember — it says yellow.

- **5 disagreements** *(the audit result)* — When we checked a company's money
  records, there were **5 times** where two different helpers *disagreed* about the
  same thing — one said "looks fine," the other said "looks wrong." Instead of
  picking one and ignoring the other, the machine said "these two disagree, so a
  person should decide," and kept *both* notes. Most machines throw one answer
  away. This one keeps the argument, because the argument is useful information.

- **Grounding rate** — out of everything someone claimed, how many had real proof.
  **Higher is better.** If a model has a 75% grounding rate and another has 25%, the
  first one backs up its claims three times as often.

- **Review rate** — how many claims need a person to look. **Lower is better.** It's
  just the opposite of the grounding rate.

- **130 microseconds** — how long the machine's own thinking takes for one claim.
  That's about **a thousand times faster than a blink of your eye.** So adding this
  safety check doesn't slow anything down — you'd never feel it.

- **77 tests passing** — we wrote 77 tiny automatic checks that make sure every part
  of the machine still works. All 77 pass. It's like having 77 smoke detectors and
  every single one says "all clear."

---

## What the features do

- **The honesty layer** — this is the star. Imagine a robot helper that says "I read
  all your files and everything looks great!" — but it never actually opened them.
  This feature *catches that*. The robot has to leave a receipt each time it really
  opens a file. If it makes a claim about a file with no receipt, the machine stamps
  it yellow: "you never actually looked." It's a lie-detector for helpers, and it's
  running live right now.

- **The auto-recorder (`--wrap`)** — makes the honesty catch even stronger. The robot
  doesn't even have to *remember* to leave receipts — the tools leave them
  automatically every time they're really used. So the robot can't fake it even if
  it wanted to.

- **The ledger** — a special notebook where every check is written down, and the
  pages are locked together so nobody can secretly erase or change one. If someone
  tries, the machine notices instantly. It's a notebook that can't be cheated.

- **The dashboard** — a picture version of the report card. Bars and numbers showing
  how often each helper's claims held up, and why the rest didn't. Easy to look at
  in one glance.

- **The kit** — a build-your-own-checker box. Before, making the machine check a new
  kind of thing (like "is this medicine safe?" or "is this food really organic?")
  took a lot of work. Now it takes about four lines. You just tell it the one rule to
  check, and it does the rest.

---

## The one big thing to remember

Most machines, when they're not sure, guess — and a confident guess can fool you.

**This machine, when it's not sure, tells you it's not sure.** It never dresses up a
guess as a fact. The worst thing it will ever do is say "a person should check this."
It will never, ever falsely say "yes, this is true."

That's the whole invention. In a world full of computers and robots that sound very
confident about things they never checked, this is a machine that stays honest.
