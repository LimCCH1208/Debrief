# debrief gameful coding learning study

Date: 2026-07-17

## Product thesis

debrief should not decorate a quiz with coins. Its advantage is that the source
material is the learner's own project. The game loop should therefore make a
real piece of code produce an immediate, legible change in a persistent course
world:

`observe evidence -> predict behavior -> run or answer -> repair one gap -> unlock route`

The professional shell and the learning world can deliberately contrast. Agent
selection, model routing, project memory, and code evidence stay restrained.
The course map, mission opening, live validation, and settlement can use more
color, depth, sound-ready timing, and playful motion. Shared typography, focus
behavior, state colors, and animation curves keep both modes in one product.

## Competitive findings

### Swift Playgrounds

Apple's strongest decision is not the mascot or the 3D art. Real Swift commands
immediately move a character through a visible world. The learner sees causality
before being asked to memorize terminology. The same product later moves from
guided puzzles to experiments, app previews, and real SwiftUI apps, so the game
does not become a dead-end toy.

Adopt:

- a split between the learner's action and an immediate visible consequence;
- one concrete goal per level;
- code completion and constrained choices early, then more freedom;
- a bridge from guided puzzles to an authentic project artifact.

Do not copy:

- Byte, Apple's worlds, or the visual composition;
- a universal fantasy scene unrelated to the user's repository;
- Swift-specific interaction assumptions.

Sources: [Apple Developer overview](https://developer.apple.com/swift-playground/),
[Apple product page](https://www.apple.com/sg/swift/playgrounds/),
[Apple user guide](https://support.apple.com/guide/playgrounds-ipad/welcome/ipados).

### Duolingo

Duolingo combines a single ordered path with short sessions, explicit goals,
quests, streaks, XP, and milestone feedback. The more useful lesson is in its
own metric evolution: raw sessions and raw XP can reward easy grinding. Its
`Time Spent Learning Well` work weights progress on the main path more highly
and changed monthly challenges from XP accumulation to meaningful quests.

Adopt:

- one obvious next action, with the full syllabus still available;
- daily goals based on meaningful course progress;
- fast, varied completion feedback;
- a placement or skip path for knowledge already demonstrated by evidence.

Reject:

- hearts that punish beginner mistakes;
- public leagues and pressure by default;
- rewards for repeating easy actions without new evidence;
- an economy that distracts from project understanding.

Sources: [Duolingo feature tour](https://blog.duolingo.com/duolingo-101-how-to-learn-a-language-on-duolingo/),
[Time Spent Learning Well](https://blog.duolingo.com/time-spent-learning-well/).

### Mimo

Mimo found that learners need navigation guidance, not just a catalogue. Its
redesigned path interleaves concept introduction, practice, later concepts, and
return practice. It focuses the default view on current content and leaves the
complete syllabus behind an explicit overview action.

Adopt:

- interleave explanation, practice, and spaced return;
- show the current mission prominently and keep overview one action away;
- preserve progress when the generated route changes;
- treat challenges as part of mastery, not optional decoration.

Source: [Mimo learning-path redesign](https://mimo.org/blog/meet-your-new-learning-path).

### CodeCombat

CodeCombat makes typed Python or JavaScript control a visible hero. The level
goal, code editor, available commands, execution, and failure state occupy one
causal loop. This is stronger than adding badges after a conventional test.

Adopt:

- real code, not a fake block language, whenever the learner is ready;
- replayable execution with the first divergence made visible;
- hints that narrow the search space instead of revealing the final answer;
- optional advanced challenges after the core route.

Reject:

- fantasy combat, equipment, or character progression unrelated to learning;
- a large game engine that increases Mac power use and packaging risk;
- visual spectacle that shrinks the code editor.

Source: [CodeCombat product explanation](https://codecombat.zendesk.com/hc/en-us/articles/4410481859095-What-is-CodeCombat).

### Brilliant

Brilliant frames mistakes as part of discovery and uses interactive,
step-by-step problems rather than long passive explanations. Its tutoring
position is to guide thinking without giving away the answer.

Adopt:

- formative feedback that explains the first wrong assumption;
- worked examples for unfamiliar structures, then gradually remove support;
- short interactive steps with a visible conceptual consequence;
- no progress loss for a wrong answer.

Source: [Brilliant learning approach](https://brilliant.org/help/why-brilliant/).

### Scratch, CodinGame, and CheckiO

Scratch contributes the `low floor, wide walls, high ceiling` principle and a
creative path from following to making. CodinGame and CheckiO show how missions,
bots, optimization, and solution comparison can keep experienced programmers
engaged after beginner guidance becomes restrictive.

Adopt later:

- optional remix missions using a safe copy of the user's code;
- alternative valid solutions after completion;
- optimization or bot missions only when the concept supports them;
- learner choice among a small set of project-relevant side quests.

Sources: [Scratch about](https://scratch.mit.edu/help/about/),
[CodinGame](https://www.codingame.com/start/),
[CheckiO](https://checkio.org/).

## Learning and motivation rules

1. Reward evidence, not clicks. XP and streak events require a new verified
   checkpoint, repaired misconception, completed review, or finished mission.
2. Keep failure cheap and informative. A wrong answer preserves progress and
   opens a smaller repair route.
3. Make the causal result visible. The UI must show what changed because of the
   submitted prediction or code.
4. Keep one primary objective. Side quests never compete visually with the next
   required mission.
5. Fade support. Start with worked evidence and constrained choices; move toward
   prediction, explanation, code editing, and transfer to a new location.
6. Vary feedback, not rules. Animation and copy can surprise; state transitions
   stay predictable.
7. Protect intrinsic motivation. Avoid public ranking, artificial scarcity, and
   punitive streak loss in the beginner path.

Research support: interactive programming games can provide immediate feedback
and a safe space to visualize execution, but gameplay without instructional
structure can leave fragmented understanding. Worked examples and practice are
useful for different kinds of learning and should be sequenced rather than
treated as competitors.

Sources: [Wu's Castle evaluation](https://doi.org/10.1145/1508865.1508980),
[programming-game learner experience](https://www.frontiersin.org/journals/computer-science/articles/10.3389/fcomp.2026.1766830/full),
[worked examples and retrieval practice](https://www.ijcai.org/proceedings/2024/940).

## debrief course loop

Each generated mission has five beats:

1. **Reveal**: frame one mystery from a real file, line range, Agent trace, or
   runtime behavior.
2. **Predict**: the learner commits to what the code will do before seeing the
   explanation.
3. **Run**: execute in the existing sandbox when safe, otherwise validate a
   structured answer against project evidence.
4. **Repair**: highlight the first divergence and generate one smaller task.
5. **Archive**: bind the verified explanation to the project memory and unlock
   the next mission.

The visible world is the project route itself. Nodes are evidence checkpoints;
connections represent verified dependency or execution paths. A successful
submission should light the exact segment it verified. This gives Swift
Playgrounds-style causality without inventing a character that has nothing to
do with the project.

## Visual direction

### Shell mode

- graphite and near-black surfaces;
- restrained code typography and pixel display titles;
- quiet monochrome navigation;
- motion only for live backend work and focus changes.

### Quest mode

- chapter zones with cyan, electric blue, coral, gold, and mint accents;
- layered linear light fields and contour paths instead of decorative blobs;
- large, legible mission beacons with an obvious locked/current/verified state;
- a brighter full-screen mission opening and settlement scene;
- short event-driven particles and route pulses, with no permanent GPU-heavy
  scene and a complete reduced-motion state.

The contrast is intentional: opening a mission should feel like entering a
playable space, while returning to evidence should feel like returning to an
instrument panel.

## Backend contracts

No animation may guess that work succeeded. The UI consumes persisted events:

- `mission_opened(project_id, lesson_id)`;
- `prediction_committed(exercise_id, answer_hash)`;
- `validation_started(exercise_id, source)`;
- `validation_result(exercise_id, grade, divergence, evidence_ids)`;
- `repair_opened(root_exercise_id, support_level)`;
- `checkpoint_verified(event_key, xp, evidence_ids)`;
- `mission_archived(event_key, unlocked_lesson_id)`;
- `review_due(lesson_id, concept_ids)`.

Awards remain idempotent through stable event keys. Course regeneration must
preserve completed checkpoints whose evidence identity still matches.

## Delivery sequence

1. **Quest-world slice**: colorful chapter fields, state-bound route light,
   mission and settlement feedback, reduced-motion parity.
2. **Execution theatre**: show the first changed value, branch, output, or test
   result beside the learner action.
3. **Adaptive repair**: shrink scope after misses and fade hints after success.
4. **Review missions**: spaced transfer tasks using another real code location.
5. **Creative side quests**: safe sandbox remixes and alternative solutions.

Success is not more animation. It is a beginner being able to say what changed,
why it changed, and where the same idea appears in their own project.
