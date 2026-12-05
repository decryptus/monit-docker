"""Pure accounting of Docker disk-usage observations; never a cleanup policy."""
from monit_docker.domain.storage import STORAGE_CATEGORIES

_DOCKER_LISTS = ('Images', 'Containers', 'Volumes', 'BuildCache')
_ACTIVE_STATES = frozenset(('running', 'paused', 'restarting'))
_INACTIVE_STATES = frozenset(('created', 'exited', 'dead'))


def quantity(value):
    return value if type(value) is int and value >= 0 else None


def _sum(values):
    values = list(values)
    return None if any(v is None for v in values) else sum(values)


def _records(value, key, limit):
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError('invalid_response')
    result = {}
    for item in value:
        if not isinstance(item, dict):
            raise ValueError('invalid_response')
        identifier = item.get(key)
        if not isinstance(identifier, str) or not 1 <= len(identifier) <= 256:
            raise ValueError('invalid_response')
        if identifier in result and result[identifier] != item:
            # Conflicting observations must not be added together or silently replaced.
            raise ValueError('invalid_response')
        result[identifier] = item
    return list(result.values())


def _category(rows, sizes, active, reclaimable=None, total=None):
    if rows is None:
        return dict(state='unavailable', count=None, active_count=None, unused_count=None,
                    total_bytes=None, active_bytes=None, unused_bytes=None, reclaimable_bytes=None)
    known = all(a is not None for a in active)
    return dict(state='ok' if known and all(s is not None for s in sizes) else 'partial',
                count=len(rows), active_count=sum(active) if known else None,
                unused_count=len(rows) - sum(active) if known else None,
                total_bytes=_sum(sizes) if total is None else total,
                active_bytes=_sum(s for s, a in zip(sizes, active) if a) if known else None,
                unused_bytes=_sum(s for s, a in zip(sizes, active) if a is False) if known else None,
                reclaimable_bytes=reclaimable)


def docker_usage(data, max_records=1000):
    if not isinstance(data, dict):
        raise ValueError('invalid_response')
    if sum(len(data.get(k) or []) for k in _DOCKER_LISTS) > max_records:
        raise ValueError('response_too_large')
    images, containers, volumes, cache = (
        _records(data.get(k), key, max_records) for k, key in
        zip(_DOCKER_LISTS, ('Id', 'Id', 'Name', 'ID')))
    categories = {}
    # LayersSize is already deduplicated by Docker. Summing image Size double-counts layers.
    unique = [None if quantity(r.get('Size')) is None or quantity(r.get('SharedSize')) is None
              or r['SharedSize'] > r['Size'] else r['Size'] - r['SharedSize'] for r in images or []]
    active = [None if quantity(r.get('Containers')) is None else r['Containers'] > 0 for r in images or []]
    image = _category(images, unique, active)
    image['total_bytes'] = quantity(data.get('LayersSize'))
    if images is None and image['total_bytes'] is not None:
        image['state'] = 'partial'
    image['unique_active_bytes'] = image.pop('active_bytes')
    image['unique_unused_bytes'] = image.pop('unused_bytes')
    image.update(active_bytes=None, unused_bytes=None, reclaimable_bytes=None)
    if image['total_bytes'] is None and images is not None:
        image['state'] = 'partial'
    categories['images'] = image

    sizes = [quantity(r.get('SizeRw')) for r in containers or []]
    active = [True if r.get('State') in _ACTIVE_STATES else False
              if r.get('State') in _INACTIVE_STATES else None for r in containers or []]
    categories['containers'] = _category(containers, sizes, active)
    # Stopped writable layers are observable, but not a promise of removable bytes.
    details = [dict(id=r['Id'], state=r.get('State') if r.get('State') in _ACTIVE_STATES | _INACTIVE_STATES else 'unknown',
                    writable_bytes=size, created_at=quantity(r.get('Created')))
               for r, size in zip(containers or [], sizes)]

    usage = [r.get('UsageData') if isinstance(r.get('UsageData'), dict) else {} for r in volumes or []]
    sizes = [quantity(u.get('Size')) if r.get('Driver') == 'local' else None
             for r, u in zip(volumes or [], usage)]
    active = [None if quantity(u.get('RefCount')) is None else u['RefCount'] > 0 for u in usage]
    unsupported_volumes = sum(r.get('Driver') != 'local' for r in volumes or [])
    categories['volumes'] = _category(volumes, sizes, active,
        _sum(s for s, a in zip(sizes, active) if a is False) if all(a is not None for a in active) and volumes is not None else None)

    categories['volumes']['unsupported_driver_count'] = unsupported_volumes if volumes is not None else None

    sizes = [quantity(r.get('Size')) for r in cache or []]
    active = [r.get('InUse') if type(r.get('InUse')) is bool else None for r in cache or []]
    shared = [r.get('Shared') if type(r.get('Shared')) is bool else None for r in cache or []]
    # Only unused, explicitly non-shared cache is potentially reclaimable.
    reclaimable = (_sum(s for s, a, sh in zip(sizes, active, shared) if a is False and sh is False)
                   if cache is not None and all(a is not None for a in active + shared) else None)
    categories['build_cache'] = _category(cache, sizes, active, reclaimable)
    if cache is not None and any(sh is None for sh in shared):
        categories['build_cache']['state'] = 'partial'
    categories['build_cache']['shared_bytes'] = (_sum(s for s, sh in zip(sizes, shared) if sh)
                                                 if cache is not None and all(sh is not None for sh in shared) else None)
    return dict(state='ok' if all(categories[k]['state'] == 'ok' for k in STORAGE_CATEGORIES) else 'partial',
                categories=categories, containers=details)


def pressure_alerts(sample, warning, critical):
    alerts = []
    for row in sample.get('filesystems', []):
        if row['state'] != 'ok':
            continue
        for resource in ('disk_percent', 'inode_percent'):
            value = row.get(resource)
            if value is not None and value >= warning:
                alerts.append(dict(code='storage_pressure', filesystem=row['name'], resource=resource,
                                   severity='critical' if value >= critical else 'warning', value=value))
    host = sample.get('host', {})
    if host.get('state') == 'ok':
        for resource in ('cpu_percent', 'memory_percent'):
            value = host.get(resource)
            if value is not None and value >= warning:
                alerts.append(dict(code='host_pressure', filesystem='host', resource=resource,
                                   severity='critical' if value >= critical else 'warning', value=value))
    return alerts
