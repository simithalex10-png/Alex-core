# ALEX CORE — Frontend interface audit

Date: 2026-12-22
Branch: `frontend/interface-audit-2026-12-22`
Base: `main` at `c9422c5fd4598f48bba7742eaec6d157734f1f19`

## Scope inspected

The main application shell in `index.html`, the visual layer in
`alex-core-redesign.css`, the Frieren 3D runtime, the private character editor
entry points, and the existing UI/browser regression tests were inspected.

| Page / area | Current navigation and access behavior | Browser coverage |
|---|---|---|
| Chat | Public page; quick prompts, send, clear, status refresh | Mobile and desktop smoke flow |
| Frieren companion | Public page; expressions, gesture, voice toggle and TTS controls | Mobile and desktop smoke flow |
| Characters | Public page; create, select, edit and reload persistence | Mobile smoke flow |
| Vision | Public page; character prompt, clear and generation access gate | Mobile smoke flow |
| Character Studio (`adultStudio`) | Redirects to admin login without an authenticated admin session | Gate and authenticated smoke flow |
| Admin | Redirects to admin login until server authentication succeeds | Login, admin navigation and logout smoke flow |
| Private 3D editor | Separate page; API/content is protected by server authentication | Unauthorized API check, authenticated GLB/GLTF import and material/preset smoke flow |

## Findings

- All six navigation targets inspected have corresponding page sections.
- Existing interaction-contract tests check duplicate DOM IDs, stable IDs on form
  controls, and event bindings for enabled buttons.
- The six wardrobe chips are intentionally disabled. Real outfit changes require
  compatible clothing assets/rigs; the interface must not imply that these are
  currently operational.
- The private editor is a separate authenticated experience. Its visible page
  shell is not equivalent to a successful authenticated editor session.
- Vision, neural voice, and GPU-backed generation have provider/credential
  readiness requirements. Browser tests use deterministic mocked responses for
  UI behavior and do not prove that external provider credentials are configured.
- The existing browser smoke suite checked desktop horizontal overflow but did
  not check it on the mobile viewport. This branch adds that missing assertion
  for Chat, Companion, Characters, and Vision.

## Files changed in this branch

- `tests/browser_smoke.mjs`: added mobile horizontal-overflow assertions to the
  existing mobile navigation pass.
- `docs/FRONTEND_INTERFACE_AUDIT.md`: records inspected page areas, access
  behavior, existing test coverage, and known asset/provider dependencies.

## Validation status

- Static repository inspection completed for the files listed above.
- The updated browser test is intended to run in the existing GitHub Actions
  validation workflow, which installs Playwright/Chromium and starts an isolated
  local server.
- CI/browser execution has not yet been run for this branch. Do not treat the
  interface as fully certified until the workflow passes and the real production
  browser flows are manually verified.
- No production files, Render configuration, or production deployment were
  changed by this branch.
