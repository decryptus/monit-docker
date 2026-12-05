# Monit-Docker

Open-source Docker monitoring with a standalone local YAML configuration,
scheduled checks or a continuous agent, Prometheus metrics and optional actions.

The optional [web interface](https://hub.docker.com/r/decryptus/monit-docker-ui)
provides a complete French/English dashboard and journal with a persistent
language choice. Optional SQLite accounts and read-only incident assistance are
available; AI never executes commands. Model quality must be evaluated for your
deployment.

Use matching versioned agent and UI images. The 2.1.0 release adds the complete
bilingual interface without changing API v1, accounts or storage formats.
Preserve configuration, accounts, sessions, audit and state volumes when upgrading.

- [Installation and Compose examples](https://monit-docker.com/docs/en/installation.html)
- [French installation guide](https://monit-docker.com/docs/fr/installation.html)
- [Web interface guide](https://monit-docker.com/docs/en/interface.html)
- [Source and release notes](https://github.com/decryptus/monit-docker/releases)
- [Public read-only demo](https://demo.monit-docker.com/)

GPL-3.0. Use explicit version tags or immutable digests for reproducible deployments.

Version 2.1.1 adds alternating container rows, refreshed UI/proxy build inputs
and consistent installation examples. Use matching 2.1.1 agent/UI images.
