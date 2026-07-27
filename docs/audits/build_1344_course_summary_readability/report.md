# Build 1344 course summary readability

- Source commit: `aa5789b`
- Installed app: `/Applications/debrief.app`
- Package: `dist/qa/debrief-0.1.0-1344-arm64-local-qa.dmg`

## Result

The installed course map keeps the current and upcoming quest facts fully visible:

- lesson part, duration, concept count, and evidence count use two stable lines;
- the current quest dock keeps its core concepts visible without clipping;
- the wide and narrow render checks show no text overlap.

Physical installed-app evidence: `01-course-summary-readable.jpeg`.

## Verification

- Full test suite: `1173 passed`
- Cross-platform live model flow: passed
- Native crash gate: passed with no new debrief crash reports
- Foreground motion idle gate: 3.953% of one CPU core, 0.016 MB RSS growth
- Earlier isolated real-project learning journey: all five generated lessons completed, progress restored after restart, spaced review completed, project switching and code replay passed
