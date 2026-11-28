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

Delivery is source-only pending review and release qualification. Package/image
versions, Compose pins, website captures and the deployed demo remain on their
published release. Updating those surfaces belongs to the approved release and
Deploy/SI workflow. This change does not claim a stable publication.
