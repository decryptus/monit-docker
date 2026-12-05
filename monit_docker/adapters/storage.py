"""Read-only storage probes in one bounded, isolated subprocess per collection."""
import json
import os
import subprocess
import sys

from monit_docker.core.storage import docker_usage
from monit_docker.domain.storage import empty_sample, storage_options

MAX_WORKER_INPUT = 65536
MAX_WORKER_OUTPUT = 4 * 1024 * 1024
CHUNK_BYTES = 16384
WORKER_REAP_SECONDS = 1
STORAGE_DOCKER_PATH = '/system/df'
MAX_PROC_BYTES = 65536
PROC_MEMORY_FIELDS = frozenset(('MemTotal:', 'MemAvailable:'))


class StorageFailure(Exception):
    pass


def filesystem_usage(name, path, statvfs=os.statvfs):
    row = dict(name=name, state='ok', disk_total=None, disk_usage=None, disk_available=None,
               disk_percent=None, inode_total=None, inode_usage=None, inode_available=None, inode_percent=None)
    try:
        stat = statvfs(path)
        size = stat.f_frsize or stat.f_bsize
        used, available = max(0, stat.f_blocks - stat.f_bfree), max(0, stat.f_bavail)
        row.update(disk_total=stat.f_blocks * size, disk_usage=used * size,
                   disk_available=available * size,
                   disk_percent=100.0 * used / (used + available) if used + available else None)
        if stat.f_files > 0:
            used, available = max(0, stat.f_files - stat.f_ffree), max(0, stat.f_favail)
            row.update(inode_total=stat.f_files, inode_usage=used, inode_available=available,
                       inode_percent=100.0 * used / (used + available) if used + available else None)
    except PermissionError:
        row['state'] = 'permission_denied'
    except (OSError, ValueError):
        row['state'] = 'unavailable'
    return row


def read_usage(api, options):
    # The outer process deadline also bounds negotiation, headers and slowly arriving chunks.
    response = api._get(api._url(STORAGE_DOCKER_PATH), stream=True, timeout=options['timeout'])
    try:
        if response.status_code in (401, 403):
            raise StorageFailure('permission_denied')
        if response.status_code in (404, 501):
            raise StorageFailure('unsupported')
        if response.status_code != 200:
            raise StorageFailure('unavailable')
        data = bytearray()
        for chunk in response.iter_content(chunk_size=CHUNK_BYTES):
            if len(data) + len(chunk) > options['max_response_bytes']:
                raise StorageFailure('response_too_large')
            data.extend(chunk)
        try:
            return docker_usage(json.loads(data), options['max_records'])
        except ValueError as error:
            code = 'response_too_large' if error.args == ('response_too_large',) else 'invalid_response'
            raise StorageFailure(code) from None
        except (TypeError, RecursionError):
            raise StorageFailure('invalid_response') from None
    finally:
        response.close()


def host_usage():
    row = empty_sample('unsupported')['host']
    try:
        with open('/proc/stat') as stream:
            line = stream.readline(MAX_PROC_BYTES)
        fields = line.split()
        if fields[0] != 'cpu' or len(fields) < 5:
            return row
        # guest/guest_nice are already included in user/nice; do not count twice.
        values = [int(x) for x in fields[1:9]]
        if any(x < 0 for x in values):
            return row
        with open('/proc/meminfo') as stream:
            data = stream.read(MAX_PROC_BYTES + 1)
        if len(data) > MAX_PROC_BYTES:
            return row
        memory = {}
        for line in data.splitlines():
            parts = line.split()
            if parts and parts[0] in PROC_MEMORY_FIELDS and len(parts) == 3 and parts[2] == 'kB':
                memory[parts[0]] = int(parts[1]) * 1024
        total, available = memory.get('MemTotal:'), memory.get('MemAvailable:')
        if total is None or available is None or not 0 <= available <= total or total <= 0:
            return row
        row.update(state='ok', cpu_times=[sum(values), values[3] + (values[4] if len(values) > 4 else 0)],
                   memory_total_bytes=total, memory_available_bytes=available,
                   memory_percent=100.0 * (total - available) / total)
    except (OSError, ValueError, IndexError):
        return row
    return row


def collect_storage(config, client=None, from_env=False):
    from monit_docker.adapters.docker import client_factory
    from requests.exceptions import Timeout
    options = storage_options(config.get('storage'))
    result = empty_sample('ok')
    result['host'] = host_usage() if options['host_resources'] else empty_sample('disabled')['host']
    result['filesystems'] = [filesystem_usage(name, path) for name, path in options['filesystems'].items()]
    result['docker'] = dict(state='disabled', categories={}, containers=[])
    if options['docker']:
        connection = None
        try:
            connection = client_factory(config, client, from_env)()
            result['docker'] = read_usage(connection.api, options)
        except StorageFailure as error:
            result['docker']['state'] = str(error)
        except (Timeout, TimeoutError):
            result['docker']['state'] = 'timeout'
        except PermissionError:
            result['docker']['state'] = 'permission_denied'
        except Exception:
            result['docker']['state'] = 'unavailable'
        finally:
            if connection is not None:
                try:
                    connection.close()
                except Exception:
                    pass  # Preserve the observation, never publish transport diagnostics.
    states = [r['state'] for r in result['filesystems']]
    if options['host_resources']:
        states.append(result['host']['state'])
    if options['docker']:
        states.append(result['docker']['state'])
    result['state'] = 'ok' if all(s == 'ok' for s in states) else 'partial'
    return result


class StorageCollector:
    """One child maximum, including an unreaped process blocked in kernel I/O."""
    def __init__(self, config, client=None, from_env=False):
        self.options = storage_options(config.get('storage'))
        selected = config.get('clients', {})
        if selected and not from_env:
            name = client or next(iter(selected))
            selected = {name: selected[name]}
        else:
            selected = {}
        self.payload = json.dumps(dict(config={'storage': self.options, 'clients': selected},
                                       client=client, from_env=from_env)).encode()
        if len(self.payload) > MAX_WORKER_INPUT:
            raise ValueError('storage worker configuration exceeds size limit')
        self._process = None

    def collect(self):
        if self._process is not None:
            if self._process.poll() is None:
                return empty_sample('timeout')
            self.close()
        process = subprocess.Popen([sys.executable, '-m', 'monit_docker.adapters.storage_worker'],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self._process = process
        try:
            output, _ = process.communicate(self.payload, timeout=self.options['timeout'])
            if process.returncode or len(output) > MAX_WORKER_OUTPUT:
                return empty_sample('unavailable')
            return json.loads(output)
        except subprocess.TimeoutExpired:
            return empty_sample('timeout')
        except (OSError, ValueError):
            return empty_sample('unavailable')
        finally:
            self.close()

    def close(self):
        process = self._process
        if process is None:
            return
        if process.poll() is None:
            process.kill()
        try:
            process.wait(timeout=WORKER_REAP_SECONDS)
        except subprocess.TimeoutExpired:
            # Keep ownership: never start another child while this one still exists.
            return
        for stream in (process.stdin, process.stdout):
            if stream is not None:
                stream.close()
        self._process = None
