# Web localization implementation

The dashboard and journal reuse the self-hosted i18next engine introduced with
authentication and incident assistance. The existing `ai-en.json`/`ai-fr.json`
paths and preference key are retained for compatibility. New `web`, `states` and
`fields` sections own presentation text. API enum values, raw event values and
exports remain unchanged. English is the fallback; a failed French catalog load
falls back to the available English catalog.

The existing shared-component reviews in `authentication-review.md` and
`incident-ai-review.md` establish HTTPdis/Sonicprobe authentication and transport
reuse. This change adds no dependency or generic component: i18next already owns
browser translation, and product-specific labels remain in this UI. No shared
library or backend behavior change is required.

`ui/tests/localization.cjs` is registered alongside the existing browser suites.
It verifies key/interpolation parity, locale detection/fallback, plural rendering,
desktop/mobile language changes, persisted selection, confirmation text, journal
filters and unchanged raw values. Language switching submits no action requests.
Existing browser/authentication/incident/journal suites remain mandatory.

Implementation PR #162 is merged and all five browser suites passed in CI.
Candidate 2.1.0rc1 uses the same application code with release metadata and
candidate-capable packaging. Publication consumes the tested CI image archives
and Python distributions. A separate post-publication job pulls the published
images, records their registry digests and exercises real Docker operations plus
FR/EN desktop/mobile selection and persistence. Stable publication must follow
successful qualification of those exact images and review of the final build.

The release pipeline changes are repository-specific orchestration. DWho,
HTTPdis and Sonicprobe continue to supply their existing application roles;
no shared capability or dependency is introduced. Copyright metadata retains
2019–2026 and the original author. Docker build contexts use explicit allow-lists.
Stable 2.1.0 passed published-image acceptance in run 46182253904. The demo
remains on 2.0.3 because the rollout failed its disk-space prerequisite; the
Deploy/SI upgrade remains pending. Website documentation is updated separately.
