# Monit-Docker web interface

Optional lightweight French/English interface for the
[Monit-Docker agent](https://hub.docker.com/r/decryptus/monit-docker).
Nginx serves the dashboard and proxies the agent API. This image does not run an
agent and must not receive the Docker socket.

Version 2.1.0 translates the dashboard, container details, journal, filters,
controls, confirmations, errors and accessibility labels. Language selection
follows the browser initially and persists after an explicit choice. Dates and
numbers are localized; identifiers, raw logs and API codes remain unchanged.

Use matching agent/UI versions and the documented HTTPS/Compose setup.
Authentication and server-side action permissions remain required. Keep existing
configuration, accounts, sessions and data volumes during upgrades.

- [English interface guide](https://monit-docker.com/docs/en/interface.html)
- [Guide de l’interface en français](https://monit-docker.com/docs/fr/interface.html)
- [Source and release notes](https://github.com/decryptus/monit-docker/releases)
- [Public read-only demo](https://demo.monit-docker.com/)

GPL-3.0; third-party notices are included in the image.

Version 2.1.1 adds alternating container rows, refreshed UI/proxy build inputs
and consistent installation examples. Use matching 2.1.1 agent/UI images.
