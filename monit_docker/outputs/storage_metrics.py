"""Bounded metric labels for storage; no per-image, volume or job identifiers."""
from monit_docker.domain.storage import STORAGE_CATEGORIES

FILESYSTEM_METRICS = (
    ('disk_total', 'filesystem_total_bytes'), ('disk_usage', 'filesystem_used_bytes'),
    ('disk_available', 'filesystem_available_bytes'), ('disk_percent', 'filesystem_usage_percent'),
    ('inode_total', 'filesystem_inodes'), ('inode_usage', 'filesystem_used_inodes'),
    ('inode_available', 'filesystem_available_inodes'), ('inode_percent', 'filesystem_inode_usage_percent'))
HOST_METRICS = ('cpu_percent', 'memory_percent', 'memory_total_bytes', 'memory_available_bytes')
CATEGORY_METRICS = ('total_bytes', 'active_bytes', 'unused_bytes', 'reclaimable_bytes',
                    'unique_active_bytes', 'unique_unused_bytes', 'shared_bytes',
                    'count', 'active_count', 'unused_count', 'unsupported_driver_count')


def storage_metrics(data, metric):
    if not data or not data.get('enabled'):
        return
    state = data['state']
    metric('storage_collection_info', 'gauge', 'Storage collection state.', [((('state', state),), 1)])
    metric('storage_alert_episodes_total', 'counter', 'Storage pressure episodes since process start.',
           [((), data['episodes_total'])])
    if data['collected_at'] is not None:
        metric('storage_collection_timestamp_seconds', 'gauge', 'Time of last storage collection attempt.',
               [((), data['collected_at'])])
    if state not in ('ok', 'partial'):
        return
    metric('storage_docker_collection_info', 'gauge', 'Docker storage collection state.',
           [((('state', data['docker']['state']),), 1)])
    metric('storage_filesystem_collection_info', 'gauge', 'Filesystem collection state.',
           [((('filesystem', row['name']), ('state', row['state'])), 1) for row in data['filesystems']])
    for field, name in FILESYSTEM_METRICS:
        metric('storage_' + name, 'gauge', 'Storage filesystem ' + name.replace('_', ' ') + '.',
               [((('filesystem', row['name']),), row[field]) for row in data['filesystems']
                if row['state'] == 'ok' and row.get(field) is not None])
    host = data.get('host', {})
    for field in HOST_METRICS:
        if host.get('state') == 'ok' and host.get(field) is not None:
            metric('storage_host_' + field, 'gauge', 'Agent host ' + field.replace('_', ' ') + '.', [((), host[field])])
    categories = data['docker']['categories']
    for field in CATEGORY_METRICS:
        metric('storage_docker_' + field, 'gauge', 'Docker storage ' + field.replace('_', ' ') + '; categories may overlap.',
               [((('category', name),), categories[name][field]) for name in STORAGE_CATEGORIES
                if categories.get(name, {}).get(field) is not None])
    metric('storage_pressure', 'gauge', 'Fresh pressure threshold exceeded.',
           [((('filesystem', a['filesystem']), ('resource', a['resource']), ('severity', a['severity'])), 1)
            for a in data['alerts']])
