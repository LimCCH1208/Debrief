# Build 1104 Project Transfer Checkpoint Audit

## Problem

The saved first lesson preserved real learner activity, but its final transfer checkpoint repeated the worked example from section 3. Deleting or regenerating the whole lesson would have discarded the learner's submitted answer.

## Installed-app result

- Installed application: `/Applications/debrief.app`
- Build: `1104`
- Active lesson: `程序从哪里开始运行`
- Preserved answer: `程序从入口开始，再按顺序执行后面的指令；后一步可以使用前一步产生的结果。`
- Only the untouched final transfer checkpoint was replaced.
- The replacement is a `describe_state` checkpoint grounded in verified project evidence at `main.py:14`.
- The replacement code is `if __name__ == "__main__":` and asks the learner to trace what runs next.
- Answered or graded transfer checkpoints are never replaced.
- The installed application resumed at `当前关卡等待模型` without resetting the route.

The pre-migration course file is preserved at `/private/tmp/curriculum_9-before-transfer-repair.json` for local rollback inspection.

## Verification

- Targeted curriculum cache and lesson quality tests: 32 passed.
- Full test suite: 891 passed.
- A temporary copy of the real course migrated successfully before the installed app touched user data.
- Frozen live-model flow passed model discovery, SSE, injected 503 recovery, repaired lesson prefetch, grading, adaptive repair, and separate-process resume.
- Product flow, exercise sandbox, quest flow, DMG verification, and native crash gates passed.
- Foreground motion idle power: 2.543% of one CPU core; RSS peak 279.594 MB; growth 0 MB.
- DMG: `dist/qa/debrief-0.1.0-1104-arm64-local-qa.dmg`
- SHA-256: `e717f2c4e4e99f1b78b846202d72189c6a92675e5e545b53c98d94ba5473c6b4`

## Evidence

- `installed-course-recovery.jpeg`: installed Build 1104 resumes the saved course and exposes the model recovery action without discarding learner progress.
