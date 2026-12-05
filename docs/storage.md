# Read-only Docker storage monitoring

Pre-release feature for **2.2.0rc1**; not included in stable **2.1.1**.

The optional storage collector observes Docker disk usage and explicitly named
filesystems. It never cleans, deletes, prunes, executes commands in a container,
or enables remediation rules. An unused object may still be needed for a future
job, retained data or rollback.

## Configure and inspect

```yaml
storage:
  enabled: true
  docker: true
  host_resources: true
  filesystems:
    data: /var/lib/docker
    staging: /srv/staging
  interval: 300
  timeout: 10
  stale_after: 900
  max_response_bytes: 2097152
  max_records: 1000
  warning_percent: 85
  critical_percent: 95
```

```sh
monit-docker -c config.yml check-config
monit-docker -c config.yml storage --output json
monit-docker -c config.yml storage --output text
monit-docker -c config.yml serve
```

`storage` is an explicit one-shot read. Exit 0 means every requested source is
available; 115 means an incomplete observation (inspect the JSON states); 110
means invalid configuration. JSON is the default and uses bytes, seconds and
percentages. It shares the application service used by `serve` and named serve
scenarios. Existing `stats`, cron rules and directory-group checks are unchanged.
Storage is disabled by default, including in the default Compose installation.

Paths are an administrator-configured allow-list, not HTTP inputs. They refer to
the agent's mount namespace. For a containerized agent, explicitly mount only the
filesystems you want to observe, read-only, and use their container paths. A
remote Docker client does **not** make local paths describe the remote host.
The collector calls `statvfs`; it does not walk directories or inventory files.
Two paths on the same filesystem report the same capacity and are not added.
Avoid network filesystems and daemon storage directories requiring expensive
remote I/O. No mount, permission or proxy change is made automatically.

`host_resources` reads the Linux `/proc` view available to the agent. Memory
pressure uses MemAvailable; CPU uses the difference between two successful
samples (first sample is unknown, guest counters are not counted twice).
These host values are distinct from container/cgroup limits. Unsupported `/proc`
views are explicit. Both host and filesystem percentages use the configured
warning/critical thresholds. Existing per-container CPU/RAM checks remain useful.

## Docker accounting

The only extra Docker request is `GET /system/df`, through the selected existing
SDK client. API fields, not filesystem layouts, determine support: overlay2 and
containerd image stores can report different fields. Missing, negative or
unsupported values stay `null`; a known empty list has a zero count/size.
There is no physical grand total across categories.

| Category | Accounting and limitation |
| --- | --- |
| Images | `LayersSize` is Docker's deduplicated layer total. Unique active/unused bytes subtract `SharedSize` from each image. Shared layers cannot be reliably allocated between active and unused images from this endpoint; those totals and reclaimable bytes remain unknown. A stopped container still references its image. |
| Containers | Sum `SizeRw` only, never `SizeRootFs`. Running, paused and restarting containers are active; created, exited and dead containers are inactive. Creation time is **not** stopped-since time. Per-container details are bounded by the record cap; the web shows at most 50. |
| Volumes | Local-driver `UsageData.Size` and `RefCount`. External volume drivers and missing sizes remain unknown. Unreferenced local bytes are only potentially reclaimable, never safe-to-delete evidence. |
| Build cache | Docker's reported record sizes; shared cache may overlap images. Potentially reclaimable bytes include only explicitly unused, non-shared records. This is an estimate, not guaranteed filesystem space. |

Identical duplicate IDs are counted once. Conflicting duplicate observations are
rejected, not merged. Docker may change while computing its response; this is an
observation, not a transactional inventory or cleanup authorization. Partial
category measurements remain visible with their state.

The supplied socket proxy denies storage reads by default. After building a
proxy containing this feature, explicitly set `MONIT_PROXY_STORAGE_READ=1` for
the root Compose stack (or `STORAGE_READ=1` on the proxy). This permits only the
versioned GET endpoint without query parameters; prune, deletion, archive, exec
and lifecycle permissions are unaffected. No `/info` access is needed.

## Bounds, freshness and alerts

| Setting | Default | Accepted values |
| --- | --- | --- |
| `interval` | 300 s | 60–86400 s, delayed after each completion |
| `timeout` | 10 s | 1–30 s for the entire worker, including startup and all sources |
| `stale_after` | 900 s | Greater than interval + timeout, at most 259200 s |
| `max_response_bytes` | 2 MiB | 4096 bytes–8 MiB streamed Docker response |
| `max_records` | 1000 | 1–5000 records across all Docker lists before deduplication |
| `filesystems` | empty | At most 16 names and bounded absolute paths |
| `warning_percent` / `critical_percent` | 85 / 95 | 1–100, warning strictly below critical |

Storage runs independently from normal monitoring and HTTP workers. One isolated
child is allowed at a time; it is killed on deadline, with a bounded reap wait.
An uninterruptible kernel operation retains that slot rather than spawning
more children. A daemon can continue expensive work after a client disconnects;
choose a conservative interval and cap. The agent cannot impose a server-side
scan budget on Docker. There are no recursive scans in the agent, per-object
Prometheus labels, permanent inventories or new database dependencies.

`/v1/status.storage` has its own `state`, `age_seconds`, `stale_after`,
`collected_at`, `filesystems`, `host`, `docker`, `alerts` and `trends`.
It is additive to API v1 and uses the existing status authorization. Enabling
storage exposes aggregate daemon data and bounded container IDs to status
readers, independently of normal container selectors. Use it only where that
visibility is intended. Filesystem paths, image tags, volume names and labels
are not exposed. The web panel follows the existing persisted FR/EN setting.

States include `pending`, `ok`, `partial`, `permission_denied`, `unsupported`,
`unavailable`, `timeout`, `response_too_large`, `invalid_response` and `stale`.
After staleness the API retains the explicitly stale observation, but the web
hides its values/alerts and Prometheus omits measurement samples. Normal
container readiness is independent of storage readiness.

Threshold episodes deduplicate by source/resource/severity. A failed measurement
does not mean recovery. Episode counters reset on restart. The existing optional
mobile worker includes fresh storage pressure in its generic incident delivery;
this does not certify physical-phone receipt. Prometheus/Alertmanager can use
[the supplied storage rules](../examples/monitoring/storage-alerts.yml), with
existing notification routing and journal receivers.

Metric names start with `monit_docker_storage_`: collection state/time,
filesystem capacity/inodes/percentages, host CPU/RAM, Docker bytes/counts by
category and pressure by configured source/resource/severity. Missing values
are absent, not zero. Object names/IDs are never metric labels. `trends` holds
only byte differences and elapsed time between adjacent fresh observations;
there is no persisted trend history. Use the existing Prometheus retention and
Grafana queries for longer periods, for example:

```promql
delta(monit_docker_storage_docker_total_bytes{category="build_cache"}[6h])
```

## Persistent CI/CD hosts

Install one agent on the persistent runner host, not in each ephemeral job.
GitLab Runner and GitHub Actions self-hosted runners need no cloud token or
platform API. Enable the storage configuration above and the existing runtime
resources (`cpu_percent`, `mem_percent`, `starts_recent`, `oom_events`). Keep the
agent's state/configuration durable and start it through the host's normal
service manager. Runner restart/reboot must not remove the agent or its config.

Compare cache/image growth, writable layers and host pressure. A stopped
container is not evidence that a job was abandoned. Job identity and legitimate
activity require the runner's own metadata; this module does not infer a job's
success or authorize stopping it. Independently inspect deployment staging and
backup paths through host-maintenance procedures; this module reports the
containing filesystem's capacity, not stale directory candidates.

Qualify on a disposable persistent host before provisioning: concurrent jobs
sharing an image/cache, completed and failed job containers, a runner restart,
agent restart, daemon denial/outage/recovery, and simulated disk/inode pressure.
Confirm the same API/CLI results, alerts, bounded response time and no Docker
mutations. Never fill a production disk to test an alert. Real provisioning
changes belong to the separate SI/Deploy workflow and its authorization.

## Interface example

Synthetic observations from the browser acceptance fixture (not a live host).

![English storage panel on desktop](images/storage-en-desktop.png)
