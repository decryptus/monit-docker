# Engineering requirements

These are maintainer requirements, not optional preferences. Existing violations
are debt to remove, not examples to copy. See
[the architecture review](docs/architecture-review-2026-09-27.md) and
[the architecture contract](docs/architecture.md).

## Dependencies and responsibilities

- Domain and core must remain independent of CLI, HTTP, visual interfaces,
  formatting and Docker SDK objects. Application services must also be callable
  without CLI argument parsing or CLI command classes.
- CLI and HTTP are peer interfaces over the same application services. The web UI
  consumes the API. Business behavior must not import `cli`, build artificial
  command-line arguments, call CLI entry points or rely on CLI-owned callbacks.
- A neutral composition module wires collectors, executors, state, policies,
  scheduler and transport. The CLI parses arguments and presents results; it
  must not own maintenance, restart-budget or action execution semantics.
- Inject adapters through explicit contracts. HTTP origins, proxy secrets,
  headers, URL query parsing and status codes belong to transport/auth adapters,
  not monitoring/action/journal services. Services receive validated requests and
  identity/policy data; they return domain results and errors.
- UI checks can improve feedback but are not authorization or business policy.
  The server must independently validate and enforce operations.
- Review lazy imports, callback ownership and package initializers. An import-only
  scan is insufficient; moving code without separating responsibilities is too.

## Style and validation

- Reuse DWho, HTTPdis and Sonicprobe capabilities where applicable. Keep the
  existing HTTPdis routes and Sonicprobe worker infrastructure.
- Declare fixed routes, registries, schemas, enum choices, field sets, limits and
  regexes as named uppercase module constants; use a leading underscore for
  private constants. Dynamic result dictionaries remain local.
- Centralize each identifier/grammar contract in a neutral module, compile fixed
  regexes once, and use full matching for identifier validation. Do not change
  existing public selector semantics as an incidental style cleanup.
- Treat exact identifiers, globs and regexes separately. Bound dynamic regex work
  and reject invalid/pathological input explicitly; never turn a rejected filter
  into an unrestricted action. Preserve documented selection semantics.
- Generated `reason`, `message` and other product text must be English, with
  stable machine-readable codes. Keep presentation separate from raw values.

## Product constraints

- Keep the standalone local YAML configuration model. Do not introduce Redis or
  Centrex dependencies into the local agent without an explicit product change.
- Preserve the common engine for cron and serve and the optional separate web UI.
- Respect documented CLI/API contracts and state behavior. Preview status is not
  a reason to invent another API version or an unnecessary migration.
- Avoid needless disk writes and repeated production logs; retain the configured
  state/audit durability guarantees.

## Review and verification

- Check architecture independently of functional test results. Existing core
  import isolation coverage must be extended to application services and scenario
  validation/execution when these are extracted from the CLI.
- Exercise service initialization and callbacks with CLI/visual imports blocked.
  Test parity between CLI and direct service use with fake adapters, without
  Docker actions. Keep transport contract tests for the HTTP boundary.
- Cover identifier newline/Unicode/length cases and bounded dynamic regex behavior
  when changing validation. Do not impose another project's naming grammar here.
- Report confirmed violations and remaining limits; documentation alone is not
  an automated architecture gate.

## Test discovery and execution

- Verify the actual runner and every discovery root before adding or changing
  tests. A green command does not prove that all test declarations were loaded.
  Do not put standalone pytest functions into a suite run only by unittest.
- Run `.github/scripts/check-test-collection.py` with Python, the same
  interpreter/environment as the tests, and the declared runner. Pass separately
  discovered directories together when they are nested. The guard compares
  declarations in `test*.py` files with actual collection; it does not run tests.
- Reject empty suites, import/collection errors, duplicate definitions and
  declarations omitted by the runner. Keep test helpers out of the `test*`
  namespace. Explain intentional skips and separate integration prerequisites;
  never hide failures with `continue-on-error` or `|| true`.
- Run the normal test command after the guard. Report collected/executed/skipped
  counts and investigate unexpected changes; collection alone is not a passing
  test run. Parameterization may produce several cases per declaration.
- Check test paths, naming patterns, selection filters and CI commands together.
  A new test directory or non-Python test harness needs an explicit CI entry;
  this guard only covers the directories and Python naming pattern passed to it.
- Verify installed-package tests outside the source checkout where applicable.
  Architecture scans must resolve the package under test and reject empty scans.
- Preserve supported interpreter matrices. Changing runners requires an explicit
  decision and collection parity; this Python 3.8+ CI helper does not replace
  legacy-interpreter execution or integration/system acceptance tests.

Current project runner: `unittest` for `tests`. CI helper tests use
`unittest` in `.github/tests`.

## Copyright review

- Review project-owned copyright notices and packaging/documentation metadata
  when preparing a release. Keep the original start year and attribution, and
  update the end year for maintained material to reflect actual project work.
- Keep the setup metadata and generated documentation consistent. Do not alter
  third-party copyright notices or the dates in the standard license text.

## Separate user and contributor documentation

- Maintain two distinct entry points and tables of contents: user documentation
  for installation, configuration, operation, public APIs and troubleshooting;
  contributor documentation for architecture, internals, tests, benchmarks,
  release engineering and development plans.
- Keep README and package descriptions focused on users. Link to the contributor
  guide instead of embedding maintainer procedures. Library API examples belong
  in the user guide when they are needed to integrate the library.
- Keep registry publishing, CI setup, repository secrets and maintainer account
  configuration out of user guides, website manuals and package descriptions.
  Never include credential values or private infrastructure evidence in either guide.
- Put implementation reviews and acceptance records under the contributor
  navigation. Preserve user-facing compatibility limits, migration instructions,
  security requirements and failure semantics in the user documentation.
- Apply this separation to generated documentation and FR/EN website content.
  Update source content and generators together; do not patch only generated HTML.
- Before delivery, inspect both entry points, check links and build documentation
  with warnings treated as errors where supported. Review README/package text and
  the deployed manual for accidental maintainer content. Preserve private-project
  visibility and existing review/publication approval requirements.

## Optional Textual presentation

- Reuse `dwho.tui.textual` for shared layout, widgets and visual states. Keep
  collection, permissions, rules and execution in application/client services.
- Maintain the separate `textual_tests` unittest discovery root and optional CI
  job. Base commands must work without Textual/Rich imports.
- Generate candidate captures with `scripts/capture_textual.py`; keep synthetic
  fixtures labelled and record source hashes. Publish shared website captures
  only after the corresponding interface and source revision are accepted.

## Development, qualification and release

- Keep merging, building a release candidate, operational qualification and
  stable publication as separate steps. A merge never authorizes a publication
  or a deployment.
- Merge authorized development PRs under the "Merging authorized work"
  policy below. Operational qualification, where the project defines one, protects
  stable publication; it does not gate ordinary merges.
- Publish release candidates (`X.Y.ZrcN` or the platform's pre-release
  equivalent) from the exact tested CI artifacts, never rebuilt, and only to
  pre-release channels. Publishing a candidate requires applicable explicit owner authorization;
  an automatic merge alone does not grant it.
- Bind every qualification result to the digest of the exact candidate artifact.
  Never fabricate, hand-edit or reuse evidence produced for a different artifact.
- Publish a stable release only from a reviewed final build that is equivalent to
  the qualified candidate except for its version identity, after the required
  checks pass. Never overwrite tags, releases or registry versions.
- In CI, read release versions from the project metadata; do not hard-code them
  for each release.
- Server operations go through the closed commands of `decryptus/deploy`
  (application deployment) and `decryptus/si` (system maintenance). Application and
  website repositories build and test artifacts; they do not administer servers or
  hold server credentials.

- infra-console ne sert que lorsque l'administrateur doit intervenir lui-même dans la
  console (décision du 2 décembre 2026) : saisir un secret sans écho, répondre à une invite
  (phrase de passe, confirmation) ou valider une opération importante (sécurité, système,
  action de production irréversible). Dans ces cas seulement, livrer un lot fusionné dans
  decryptus/si (`batches/AAAA-MM-JJ-sujet.yaml`, voir docs/CONSOLE.md) qui appelle des
  scripts relus ; jamais de commandes à copier-coller.
- Tout le reste (mise à jour de code, déploiement, relance d'un service, lecture d'état),
  l'assistant le fait lui-même avec les workflows qu'il peut lancer (`gh workflow run`, entrée
  `author` à son nom) : il fusionne, déploie, vérifie et rend compte, sans demander de fusion
  ni de lot à l'administrateur. Si un composant n'a pas encore de workflow, proposer une seule
  fois le lot qui en crée un, pour ne plus dépendre de la console.
- Un secret n'apparaît jamais dans le chat, un lot, Git ou les logs.

## Complete delivery and release synchronization

- Treat every delivery as a consistency check across the roadmap, PyPI packages,
  Docker Hub images and registry descriptions, repository/user/contributor
  documentation, demos, and existing product websites. Update every affected
  surface; a merged PR alone does not establish a completed delivery.
- Reconcile roadmap items with actual implementation and verified delivery.
  Distinguish planned, implemented, validated and published/deployed work; keep
  remaining limits and next steps explicit. Do not leave completed releases
  listed as pending or mark unverified work complete.
- For a release, publish the validated packages and images through the existing
  release gates, verify their versions/artifacts in the registries, and align
  installation commands, Compose examples, release notes and supported versions.
  Never overwrite an immutable published version to update its contents.
- Update affected documentation in every maintained language, including README,
  guides, examples, screenshots and diagrams. Keep user and contributor material
  separate and regenerate derived assets from the accepted source.
- Update existing demos and websites when affected, including source/image pins,
  visible versions, shared captures and release metadata. Validate the deployed
  result, links and relevant desktop/mobile flows; preserve private/public
  boundaries, credentials, data and the existing approval scope.
- Inspect applicability on every change. A documentation-only change does not
  require an artificial package/image release; a project without a registry,
  demo or website does not require inventing one. Record why a surface is
  unchanged, not applicable, blocked or explicitly deferred.
- Complete the authorized delivery work before reporting success. In the final
  handoff, distinguish merged code from registry publication and deployment,
  report checks performed, and list any required surface still not updated with
  its concrete blocker. Never imply that a planned publication already happened.

## Shared component placement

- Before adding a dependency, implementing a local component or preparing a release, inspect the current capabilities of DWho, HTTPdis and Sonicprobe and reuse applicable functionality.
- For a new generic capability, assess whether it belongs in one of these shared libraries and record the placement decision in the contribution. Keep product-specific business rules in this repository.
- When a shared-library change is needed, validate it in its own repository against its contracts, supported versions and existing consumers. Then update this project's dependency and verify the integration before delivery. Follow each repository's release procedures and existing authorization scope.

## Internationalization of user interfaces

- All user-facing interfaces, including the Android application, must use a
  maintained internationalization mechanism appropriate to their framework.
  Reuse the existing mechanism where available; do not implement ad hoc language
  conditionals or inline translation dictionaries in application code.
- Reference stable translation keys or resource identifiers from code. Keep
  translated user-facing strings in separate locale resource/catalog files.
  French and English are required initially; adding a language must not require
  rewriting business or presentation logic.
- Use the internationalization mechanism for plural forms, named interpolation,
  locale-aware dates and numbers, and a documented fallback language. Do not
  build translated sentences by concatenating fragments.
- Cover menus, account screens, authentication, validation errors, confirmations,
  accessibility labels, alerts and phone notifications. Preserve container names,
  technical identifiers, raw logs and other original operational data.
- Support the device language by default and a persisted explicit language
  selection, available before login and in account settings.
- Keep API machine-readable codes stable and backend diagnostic text in English
  as required above; translate their user-facing presentation through catalogs.
- Check French/English key parity, missing-key fallback, interpolation and plural
  behavior, and verify language switching across the affected screens.

## Deliverable and deployment contents

- Every deliverable and deployment ships only what the product needs to install,
  run and meet its legal obligations. This covers source tarballs and sdists,
  wheels, Docker images, Debian packages, GitHub release assets, browser
  extensions, mobile packages (APK/AAB/IPA), Claude skills and plugins, ChatGPT
  apps and instructions, and published websites.
- Never ship repository or maintainer material: `AGENTS.md`, `CLAUDE.md` and
  other agent instructions, roadmaps, contribution guides, reviews and acceptance
  records, CI configuration (`.github/`), tests and fixtures, development
  scripts, Dockerfiles and build tooling, editor/VCS files, local configuration,
  secrets or credentials.
- Keep what is required: runtime code and assets, the default configuration and
  examples the product loads or documents for installation, `LICENSE` and
  required notices, and the README or metadata a registry needs to describe the
  package. Ship user documentation only in deliverables meant to carry it.
- Select contents with explicit allow-lists: a `.dockerignore` starting with `*`,
  a `MANIFEST.in` without broad `graft`, explicit package data, a dedicated build
  directory for sites and plugins, and `export-ignore` in `.gitattributes` for
  GitHub source archives. Never publish a repository root or `COPY . .` into a
  final image.
- Before each release or deployment, list the actual artifact contents (sdist and
  wheel listings, image filesystem, archive listing, deployed URLs) and remove
  any non-essential file before publishing. Report this check in the handoff.

## Configuration file format

- Prefer YAML (`.yaml` / `.yml`) over JSON for project configuration files: it is
  easier to read, supports comments and produces clearer diffs.
- JSON remains acceptable when a tool or ecosystem requires it or does not support
  YAML (for example `package.json`, `tsconfig.json`, `composer.json`). Converting
  existing JSON files is not required.
- When a tool accepts both formats, use YAML for new configuration.
- In YAML, quote ambiguous scalars (`"yes"`, `"no"`, `"on"`, `"off"`, versions such
  as `"1.10"`) to avoid implicit type conversion.

## Brand assets placement

- `ui/branding/` remains the brand source of truth: SVG sources, the
  `build.py`/`build-vectors.py` generators and the generated `icons/` and
  `logos/` used by the web interface, the README and CI. Do not move it to
  `assets/brand/`; regenerate exports with its scripts instead of editing them.
- Keep the GitHub social preview and Open Graph images under
  `assets/brand/social/`, with the GitHub preview at
  `assets/brand/social/social-preview-1280x640.png` (1280×640, under 1 MB),
  derived from the existing logo. Do not redesign the brand.
- Name new exports without the project prefix and, for raster files, with the
  pixel width (`logo-horizontal-1024.png`). Existing `monit-docker-*` names stay
  until a deliberate rename.
- Do not move or rename an existing asset without updating every reference
  (README, HTML, packaging, CI, build scripts) in the same change.

## Commit authorship

Write every commit as `decryptus <decryptus@users.noreply.github.com>`, as both author and committer (run `git config user.name decryptus` and `git config user.email decryptus@users.noreply.github.com` before committing, including when rebasing). Do not add `Co-Authored-By` lines, session links or any mention of an assistant or tool in commit messages. Do not rewrite history already published on the default branch to fix older commits.

## Mobile and mobile web interfaces (where applicable)

- On native mobile apps and mobile web layouts, prefer compact icon buttons over
  text buttons. Use familiar, consistent icons; retain visible text when an icon
  alone would make the action ambiguous.
- Prefer a hamburger menu for navigation instead of a permanently visible row
  of text menu items. Keep clear labels inside the expanded menu.
- Prefer a small, consistent icon before the text of each hamburger-menu item;
  keep the text label visible and avoid redundant screen-reader announcements
  from decorative icons.
- Give icon buttons and the menu toggle localized accessible names
  (`aria-label` on the web or the platform equivalent). Expose the menu's
  expanded/collapsed state and preserve keyboard and screen-reader navigation.
- Preserve adequate touch targets, contrast and visible focus. Check the
  resulting buttons and menu at phone widths and with enlarged text.

## English source language and translation gates (where applicable)

- English is the authoritative source language for interface messages, keys,
  message structure and interpolation parameters. Define new messages in the
  English catalog first. French and every other supported language override that
  base; English must never derive its keys or types from a translated catalog.
- Reuse the project's internationalization library. Keep translations in locale
  resources, including errors, progress messages, plurals and accessible names.
  Select the user's language independently of the source language. Preserve
  existing localized URLs, user preferences and untranslated operational data.
- English is the runtime fallback when a translation cannot be loaded. Validate
  the raw locale resources before fallback or merging, so this safety mechanism
  cannot hide missing translations in tests.
- In every existing CI for a localized interface, run a blocking translation
  check against the English source and every supported locale. Reject missing
  or unknown keys, empty/whitespace-only values, invalid message structures,
  missing required plural forms and mismatched interpolation parameters.
  Check referenced interface keys against the source catalog as well.
- Test the actual English fallback and locale override behavior. Prove the gate
  fails by removing a translation in a disposable test fixture. Warnings alone,
  ignored exit codes and checks that silently skip a supported locale are not
  sufficient. Keep the gate in the normal pull-request CI path.
- When adding a locale, register it with the runtime and the same completeness
  checks. Shared brand names and identical legitimate translations are allowed;
  copying English into a missing translation merely to pass CI is not a fix.
- Projects without localized interfaces do not need artificial catalogs or CI
  jobs. Apply this policy when such an interface is introduced.

## Merging authorized work

- Owner decision, November 30, 2026: for work the user requested or already
  authorized, review the final diff and merge once the required CI checks pass,
  without asking the user to say "merge" again. The agent performs the code review;
  a separate owner review is not required by these instructions.
- Verify checks against the current PR head. If a change legitimately has no CI
  checks, perform the relevant validation and merge without inventing a CI gate.
  Missing expected checks, pending or failed checks are not a passing result.
- Respect GitHub branch protections, required external reviews, merge queues and
  the repository's merge strategy. Never bypass them, dismiss a blocking review
  or disable checks to obtain a merge.
- Fix routine failures within the authorized scope and rerun affected checks.
  Ask for a decision only for an unresolved blocker, a scope change or a material
  risk that is not already covered by the user's authorization. Respect an
  explicit request to pause or to obtain approval before merging.
- After merging, report the PR/commit and validation result in the conversation;
  do not send an extra approval request for the completed merge.
- This permission covers merging only. Releases (including candidates), store
  submissions, deployments and infrastructure-batch execution remain subject to
  their existing authorization and qualification requirements. Reuse applicable
  authorization already given; do not request it again. An automatic merge is
  not a new authorization for these operations. Before merging, account for
  automatic publication/deployment triggers and obtain any missing authorization.

## Complete version updates in every pull request

- A dependency, base-image or release-version PR must update every coupled source
  declaration, lock, checksum, expected environment and maintained example in the
  same PR. This applies to automated dependency PRs too; bots do not complete the
  maintainer review. Inspect the final diff against these instructions before merge.
- Derive digests and archive checksums from the exact upstream artifacts. Keep
  intentionally independent or previously qualified component pins unchanged and
  explain that boundary in the PR. Never rewrite historical release evidence.
- Run the source-coherence checks before the expensive build and keep them blocking
  in PR CI. An incomplete update must be completed and retested, not merged with
  a promise to synchronize its files later.
