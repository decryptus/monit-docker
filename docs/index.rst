monit-docker user documentation
===============================

Monitor Docker containers and optionally execute rules when conditions match.
Both modes use the same selectors and rule syntax.

* **Simple mode:** run a check, read statistics or execute a rule, then exit.
  Optionally schedule it with cron. No HTTP server or monitoring stack is needed.
* **Serve mode:** keep monitoring and expose cached status and metrics over HTTP.
  Optionally add Prometheus for history and Grafana for charts.

For installation and the command reference, see the
`project README <https://github.com/decryptus/monit-docker#installation>`_.

.. toctree::
   :maxdepth: 2
   :caption: Simple mode

   simple
   scenarios
   cron
   trigger-delay
   filesystems
   storage
   storage-fr
   access-checks
   healthchecks
   runtime-checks
   restart-limit
   maintenance

.. toctree::
   :maxdepth: 2
   :caption: Serve mode

   compose-quickstart
   compose-quickstart-fr
   tutorial-memory
   serve
   http-api-contract
   authentication
   authentication-fr
   mcp
   mcp-fr
   mobile-accounts
   mobile-accounts-fr
   ui
   ui-fr
   compose
   metrics
   alerts
   notifications
   audit
   journal-compatibility
   audit-migration
   redis-notifications
   dwho-http-notifications
   grafana

.. toctree::
   :maxdepth: 1
   :caption: Reference, upgrades and troubleshooting

   check-config
   configuration-validation
   textual
   release-2.2.0rc1
   release-2.2.0rc2
   release-2.1.1
   release-2.1.1rc1
   release-2.1.0
   release-2.1.0rc1
   release-2.0.3
   release-2.0.2
   release-2.0.1
   release-2.0.0
   release-1.3.3
   release-1.3.2
   release-1.3.1
   release-1.3.0
   release-1.2.0
   release-1.1.4
   release-1.1.3
   release-1.1.2
   release-1.1.1
   release-1.1.0
   config-cli-contract
   terminal
   incident-ai
   incident-ai-fr
   supported-environments
   installation-upgrades
   deprecation-policy
   troubleshooting
   release-1.0.1
   release-1.0.0

Contributor documentation
-------------------------

Changing the project? Use the separate :doc:`contributors` guide.

.. toctree::
   :maxdepth: 1
   :caption: For contributors

   contributors
