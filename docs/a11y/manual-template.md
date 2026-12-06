# Manual accessibility run — YYYY-MM-DD

Protocol: [`manual-protocol.md`](manual-protocol.md). Copy this file to
`docs/a11y/manual-YYYY-MM-DD.md` and fill it in.

- Tester:
- Site: deployed (`uscode.linkedlegislation.org`) / local (`make dev-all`, commit `…`)
- Commit or deploy tag tested:

## Pairings

| Assistive technology and version | Browser and version | Platform and version | Device |
|---|---|---|---|
| VoiceOver | Safari | macOS | |
| JAWS | Chrome | Windows | |
| NVDA | Edge | Windows | |

## Results

One row per task per pairing. Outcome is `pass`, `pass with workaround` or `fail`.

| Pairing | Task | Outcome | Notes | Issue |
|---|---|---|---|---|
| VoiceOver + Safari | 1. Open a citation | | | |
| VoiceOver + Safari | 2. Read a section and its notes | | | |
| VoiceOver + Safari | 3. Switch release point | | | |
| VoiceOver + Safari | 4. Compare two versions | | | |
| VoiceOver + Safari | 5. Copy a citation | | | |
| JAWS + Chrome | 1. Open a citation | | | |
| JAWS + Chrome | 2. Read a section and its notes | | | |
| JAWS + Chrome | 3. Switch release point | | | |
| JAWS + Chrome | 4. Compare two versions | | | |
| JAWS + Chrome | 5. Copy a citation | | | |
| NVDA + Edge | 1. Open a citation | | | |
| NVDA + Edge | 2. Read a section and its notes | | | |
| NVDA + Edge | 3. Switch release point | | | |
| NVDA + Edge | 4. Compare two versions | | | |
| NVDA + Edge | 5. Copy a citation | | | |

## Checks by pairing

Voice control, magnification, keyboard alone, motion and forced colours, from the protocol's
"Checks by pairing": one line each, `pass` or `fail` with the issue.

## Defects

| Issue | Page | Pairing | WCAG criterion | Summary | Status |
|---|---|---|---|---|---|

## Outcome

Passed / failed. Changes to `/app/accessibility` made as a result:
