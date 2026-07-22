# Build 1180 Initial Model Setup And Real Project Acceptance

Build 1180 keeps the neutral graphite, warm-white, and restrained silver-green
visual language from Build 1174. This round adds an acceptance gate, not a visual
redesign.

## Newly proven route

The frozen installed app now has to start with an empty model configuration and
complete this visible route before course generation:

`选择模型 -> 自定义中转站 -> API Base -> API Key -> 读取模型目录 -> 选择模型 -> 确认发送范围 -> 保存`

The gate rejects a build when the picker is skipped, the live catalog is empty,
the selected route changes, or `00-model-picker-ready.png` is missing. The model
key is masked in the screenshot and the report does not contain it.

## Real project journey

- Installed `/Applications/debrief.app` Build 1180.
- Opened the picker through the real top-level command.
- Performed two `/v1/models` requests: backend protocol discovery and visible
  picker discovery.
- Preserved `relay / openai/debrief-qa-learning` through course generation,
  grading, repair, replay, and restart.
- Scanned 518 files in `/Users/a1-6/Documents/debrief` and extracted 1848 concepts.
- Generated 5 lessons; all 5 contained in-project source evidence.
- Opened the real replay anchor at `main.py:8`.
- Completed 25 streamed model requests and 9 intentional 503 recovery requests.
- Preserved course and progress after a separate-process restart.
- Kept project sources and the user's source database unchanged.

## Delivery gates

- 961 tests passed before packaging and again during packaging.
- DMG checksum, credential store, exercise sandbox, model recovery, native crash,
  and idle-power gates passed.
- Real-state discovery found 9 providers and 14 projects in 0.143 seconds.
- No residual process or new native crash report remained after the audit.

The 503 responses in `requests.jsonl` are intentional failure-recovery evidence.
