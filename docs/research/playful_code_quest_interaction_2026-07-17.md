# Debrief Playful Code Quest Interaction

Date: 2026-07-17

## Research question

How can Debrief become more game-like without turning learning into cosmetic XP,
adding a fictional teacher, or losing the quiet Mac product shell?

## Product evidence from comparable systems

### Swift Playgrounds

Apple's core interaction is immediate causality: learners write real Swift code
and instantly see a character, puzzle world, or app preview change. The playful
world is not a separate reward layer; it is the output surface of the code itself.
Apple also keeps each challenge goal concrete and lets later concepts build on
earlier ones.

Debrief decision: the checkpoint result should become a visible code world. The
world must use the actual exercise lines and the real sandbox receipt whenever a
safe run exists.

### Duolingo

Duolingo's current product writing distinguishes raw activity from learning that
moves a learner down the path. Its Time Spent Learning Well metric gives path
lessons more weight and moved monthly challenges from XP grinding to quest
completion.

Debrief decision: animation and daily progress only fire after a verified learning
event. Opening a page, waiting, replaying an old state, or clicking repeatedly does
not earn progress or replay the event.

### Exercism

Exercism's learning mode unlocks later exercises through prerequisites, and a
solution is verified by tests. Exercises are intentionally small enough to expose
the details of one concept.

Debrief decision: the route stays ordered, each checkpoint remains small, and the
visible result must remain attached to a test, sandbox receipt, or explicit course
evidence.

### CodeCombat and Brilliant

CodeCombat makes learner code control visible game behavior and describes hints
as pointing out errors and explaining why without giving away the full solution.
Brilliant emphasizes guided inquiry and interactive discovery instead of passive
reading.

Debrief decision: a wrong answer opens one visible repair branch at the first
divergence. It does not remove progress, reveal the final solution, or add lives,
items, currencies, pets, or fictional companions.

## Design language

- The Agent homepage, settings, project memory, and evidence tools stay quiet and
  work-focused.
- A checkpoint may briefly become brighter and more spatial because the learner's
  code is actively changing a result.
- The playfield uses actual L1-L4 source nodes, a single moving signal, and a
  result destination. It is not an abstract progress bar.
- Source structure changes the playfield vocabulary: assignments expose state
  cells, conditions expose muted candidate branches, loops expose a return arc,
  and calls expose nested transfer frames. The verified signal still follows
  bounded source-line order, so static analysis never impersonates runtime trace.
- Correct runs use cool cyan, mint, and restrained warm light. Repair uses warm
  amber only on the causal branch.
- Motion is one-shot and event-bound. Reduced-motion mode displays the final state
  immediately, and hidden pages stop the animation.
- The playfield never claims execution when only model grading exists; the source
  label remains explicit.

## Acceptance criteria

1. The backend execution trace carries bounded real source lines.
2. A successful sandbox run displays bounded stdout as the destination result.
3. A failed or blocked run remains visibly distinct from a learner knowledge grade.
4. A wrong prediction creates one repair branch at the first divergence.
5. Wide and 720 px layouts remain readable without overlapping labels.
6. The animation runs once, has no persistent timer, and resolves under reduced
   motion.
7. The installed Mac app passes the existing quest, sandbox, native-crash, and
   foreground idle-power gates.

## Primary references

- Apple Swift Playgrounds: https://developer.apple.com/swift-playground/
- Apple Swift Playgrounds product page: https://www.apple.com/uk/swift/playgrounds/
- Apple Swift Playgrounds documentation: https://developer.apple.com/documentation/swift-playgrounds
- Duolingo Time Spent Learning Well: https://blog.duolingo.com/time-spent-learning-well/
- Duolingo teaching method: https://blog.duolingo.com/duolingo-teaching-method/
- Exercism getting started: https://exercism.org/docs/using/getting-started
- Exercism FAQ and learning mode: https://exercism.org/docs/using/faqs
- CodeCombat features: https://codecombat.com/features/
- Brilliant interactive science learning: https://brilliant.org/science/
