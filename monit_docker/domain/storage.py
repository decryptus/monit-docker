"""Storage configuration and normalized value contracts (no infrastructure)."""
import math
import re

STORAGE_CATEGORIES = ('images', 'containers', 'volumes', 'build_cache')
STORAGE_STATES = ('disabled', 'pending', 'ok', 'partial', 'stale', 'permission_denied',
                  'unsupported', 'unavailable', 'timeout', 'response_too_large', 'invalid_response')
STORAGE_DEFAULTS = dict(enabled=False, docker=True, host_resources=False, filesystems={}, interval=300,
                        timeout=10, stale_after=900, max_response_bytes=2097152,
                        max_records=1000, warning_percent=85, critical_percent=95)
STORAGE_FIELDS = frozenset(STORAGE_DEFAULTS)
STORAGE_LIMITS = dict(interval=(60, 86400), timeout=(1, 30), stale_after=(60, 259200),
                      max_response_bytes=(4096, 8388608), max_records=(1, 5000),
                      warning_percent=(1, 100), critical_percent=(1, 100))
STORAGE_INTEGER_FIELDS = frozenset(('max_response_bytes', 'max_records'))
MAX_FILESYSTEMS = 16
MAX_PATH_LENGTH = 1024
STORAGE_NAME = re.compile(r'[a-zA-Z][a-zA-Z0-9_.-]{0,63}')


def storage_options(value=None):
    value = {} if value is None else value
    if not isinstance(value, dict) or set(value) - STORAGE_FIELDS:
        raise ValueError('storage: unknown field or expected a mapping')
    result = dict(STORAGE_DEFAULTS, **value)
    for key in ('enabled', 'docker', 'host_resources'):
        if type(result[key]) is not bool:
            raise ValueError('storage.%s must be a boolean' % key)
    for key, (low, high) in STORAGE_LIMITS.items():
        item = result[key]
        if (type(item) not in (int, float) or not math.isfinite(item) or not low <= item <= high
                or key in STORAGE_INTEGER_FIELDS and type(item) is not int):
            raise ValueError('storage.%s is outside its supported range' % key)
    if result['stale_after'] <= result['interval'] + result['timeout']:
        raise ValueError('storage.stale_after must exceed interval plus timeout')
    if result['warning_percent'] >= result['critical_percent']:
        raise ValueError('storage.warning_percent must be below critical_percent')
    paths = result['filesystems']
    if not isinstance(paths, dict) or len(paths) > MAX_FILESYSTEMS:
        raise ValueError('storage.filesystems must contain at most 16 named paths')
    for name, path in paths.items():
        if (not isinstance(name, str) or not STORAGE_NAME.fullmatch(name)
                or not isinstance(path, str) or not path.startswith('/')
                or len(path) > MAX_PATH_LENGTH or any(ord(c) < 32 or ord(c) == 127 for c in path)):
            raise ValueError('storage.filesystems requires bounded names and absolute paths')
    if result['enabled'] and not (result['docker'] or result['host_resources'] or paths):
        raise ValueError('storage requires at least one collection source')
    result['filesystems'] = dict(paths)
    return result


def empty_sample(state):
    return dict(state=state, host={'state': state, 'cpu_percent': None, 'memory_percent': None, 'memory_total_bytes': None, 'memory_available_bytes': None}, filesystems=[], docker={'state': state, 'categories': {}, 'containers': []})
