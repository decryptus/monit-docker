"""Independent storage application service; all collection is injected."""
import copy
import time
from threading import Lock
from monit_docker.core.storage import pressure_alerts
from monit_docker.domain.storage import empty_sample, storage_options


class StorageService:
    def __init__(self, collector, options=None, clock=time.time, monotonic=time.monotonic):
        self.options = storage_options(options)
        self.collector, self.clock, self.monotonic = collector, clock, monotonic
        self._lock, self._operation = Lock(), Lock()
        self._tick = None
        self._sample = empty_sample('pending' if self.options['enabled'] else 'disabled')
        self._sample.update(collected_at=None, alerts=[], episodes_total=0, trends={})
        self._episodes = set()
        self._cpu = None

    def refresh(self):
        if not self.options['enabled'] or not self._operation.acquire(False):
            return
        try:
            try:
                sample = self.collector.collect()
            except Exception:
                # Adapter diagnostics/credentials never enter the public snapshot.
                sample = empty_sample('unavailable')
            tick = self.monotonic()
            cpu = sample.get('host', {}).pop('cpu_times', None)
            if cpu is not None and self._cpu is not None:
                total, idle = cpu[0] - self._cpu[0], cpu[1] - self._cpu[1]
                if total > 0 and 0 <= idle <= total:
                    sample['host']['cpu_percent'] = 100.0 * (total - idle) / total
            self._cpu = cpu
            alerts = pressure_alerts(sample, self.options['warning_percent'], self.options['critical_percent'])
            episodes = {(a['filesystem'], a['resource'], a['severity']) for a in alerts}
            with self._lock:
                previous, elapsed = self._sample, None if self._tick is None else tick - self._tick
                trends = {}
                if (elapsed is not None and 0 < elapsed <= self.options['stale_after']
                        and previous['state'] in ('ok', 'partial') and sample['state'] in ('ok', 'partial')):
                    for category, row in sample['docker']['categories'].items():
                        value, old = row.get('total_bytes'), previous['docker']['categories'].get(category, {}).get('total_bytes')
                        if value is not None and old is not None:
                            trends[category] = dict(delta_bytes=value - old, elapsed_seconds=elapsed)
                sample.update(collected_at=self.clock(), alerts=alerts, trends=trends,
                              episodes_total=previous['episodes_total'] + len(episodes - self._episodes))
                # Only a successfully observed resource can close its old episode.
                observed = {(row['name'], key) for row in sample['filesystems'] if row['state'] == 'ok'
                            for key in ('disk_percent', 'inode_percent') if row.get(key) is not None}
                host = sample.get('host', {})
                if host.get('state') == 'ok':
                    observed |= {('host', key) for key in ('cpu_percent', 'memory_percent') if host.get(key) is not None}
                self._episodes = episodes | {item for item in self._episodes if item[:2] not in observed}
                self._sample, self._tick = sample, tick
        finally:
            self._operation.release()

    def status(self):
        with self._lock:
            sample = copy.deepcopy(self._sample)
            age = None if self._tick is None else max(0, self.monotonic() - self._tick)
        sample.update(enabled=self.options['enabled'], age_seconds=age, stale_after=self.options['stale_after'])
        if age is not None and age > self.options['stale_after']:
            sample.update(state='stale', alerts=[], trends={})
        return sample

    def run(self, stop):
        try:
            while not stop.is_set():
                self.refresh()
                if stop.wait(self.options['interval']):
                    break
        finally:
            self.collector.close()
