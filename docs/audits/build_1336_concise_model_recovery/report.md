# Build 1336 Concise Model Recovery

- Date: 2026-07-27
- Git commit: `90dae87`
- Installed app: `/Applications/debrief.app`
- Build: `1336`

## Physical click-through

1. Resumed the persisted `debrief` course from the Agent homepage.
2. Confirmed the course map exposed `查看第 1 关`.
3. Opened the first quest without an automatic model picker.
4. Confirmed the top learning signal now uses one concise recovery sentence.
5. Confirmed the lesson panel retains the complete API Key recovery explanation
   and the explicit `重新验证 API Key` action.

No credential was entered and no project content was sent to an external service.

## Evidence

- `01-concise-recovery-signal.jpeg`

## Gates

- Focused curriculum, controller, shell and product-flow suite: `236 passed`
- Full source suite: `1173 passed`
- Package source matched Git HEAD.
- Product flow, quest motion and live model gates passed.
- Course refresh retained progress and history.
- Cross-build Keychain identity gate passed.
- Native crash gate passed.
- Idle power gate passed: `4.511%` of one core, `0.016 MB` RSS growth.
