# Storage collector development and qualification

## Scope and placement

The new product-specific accounting and pressure policy live in core/storage;
StorageService receives an injected collector and has no CLI, Docker or HTTP
imports. CLI and API share it; HTTPdis routes/security and Sonicprobe's bounded
HTTP worker pool remain unchanged. Configuration validation uses the existing
Sonicprobe schema integration. The web reuses i18next and existing catalogs.

Inspected installed shared components: DWho 0.3.70 (presentation), HTTPdis 0.7.2
(transport/authentication), Sonicprobe 0.3.66 (workers/schema). None provides Docker
layer accounting or cancellation of a blocking statvfs/Docker SDK call. The
standard-library subprocess isolates the product's combined collection budget;
no new dependency or shared-library change is required. The scheduler cannot
accumulate children if kernel I/O remains uninterruptible.

Docker accounting follows the Engine API v1.45 system/df schema. It avoids
SizeRootFs/image-layer double counting and never claims complete reclaimability
from insufficient shared-layer data. No mutation adapter is injected or invoked.

## Compatibility and release boundary

This is additive, opt-in development intended for **2.2.0**, with **2.2.0rc1** as
the first candidate. Development PR #173 keeps the maintenance version unchanged;
release PR #175 separately updates all coupled version declarations. Publication
of this candidate was authorized on 5 December 2026. Finish the separate 2.1.1
maintenance delivery before merging storage, and verify its immutable tag is an
ancestor so an ordinary development merge cannot overwrite the maintenance image.
Candidate publication and digest-bound qualification do not establish persistent
runner field acceptance or authorize a stable release or production deployment.

The existing mobile API contract is unchanged; the mobile delivery service's
existing generic episode mechanism includes storage pressure. No mobile build is
required by this additive status field. Physical push and real-model acceptance
remain separate and open.

The public website/manual and demo keep describing their published version.
Their storage guide/screenshots should be synchronized only with a qualified
release. No provisioning or production configuration changes are included.

## Qualification matrix

The 29 new Python tests (also run from an installed wheel outside the checkout),
four translation-contract checks and FR/EN browser
acceptance at 1440/390 px passed locally. Automated unit tests cover accounting (shared layers, unknowns, duplicates,
changing resources, local/external volume drivers), capacity/inodes, thresholds,
episode deduplication/recovery, subprocess timeout/reaping, service independence,
CLI reads, HTTP authorization, metric cardinality/freshness and architecture.
Browser acceptance covers FR/EN, desktop/phone widths, enlarged text, escaped
identifiers, unknown/stale/failed measurements and the absence of mutation calls.
The existing Docker/socket-proxy CI rehearsal also exercises opt-in /system/df
and keeps prune, deletion, archive and other forbidden routes denied.

Five disposable local-filesystem/host samples took 0.111–0.123 seconds each
with a child peak RSS of 25,276 KiB in the development environment. This only
measures subprocess startup and local probes, not Docker's daemon-side scan cost.
The wheel/sdist allow-list check passed. Browser captures in the guides are
labelled synthetic and do not claim live deployment acceptance.

The first Docker rehearsal caught a test setup defect: the root Compose example
still correctly pinned stable 2.1.0, while CI built 2.1.1rc1. The harness now uses
an explicit temporary candidate-image override rather than changing stable pins.

Local full-suite execution is distinct from CI: this environment cannot open
/sys with the existing filesystem-mode shell probe. Do not waive that regression;
require the unchanged test to pass on the Linux CI workers. Docker integration
requires a real daemon; the local environment has none.

Still required before stable publication: review current-head CI and actual
artifact inventories; run existing candidate/upgrade/published-acceptance gates
against exact digests; compare overlay2/containerd on representative engines;
measure daemon-side system/df cost under a large persistent-runner workload;
qualify runner restart/reboot and prolonged monitoring on a disposable durable
host. Fixture tests are not evidence of production runner or physical push
acceptance. Observe jobs completing between samples separately: sampled counts
cannot reconstruct every transient container or prove abandonment.
