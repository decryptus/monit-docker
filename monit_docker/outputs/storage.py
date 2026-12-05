"""Human-readable presentation of the same storage snapshot exposed by HTTP."""
from monit_docker.domain.storage import STORAGE_CATEGORIES


def storage_text(data):
    def value(number):
        return 'unknown' if number is None else str(number)
    lines = ['Storage: %s' % data['state']]
    for row in data['filesystems']:
        lines.append('%s: %s; disk=%s%%; inodes=%s%%' % (
            row['name'], row['state'], value(row['disk_percent']), value(row['inode_percent'])))
    host = data.get('host', {})
    if host.get('state') != 'disabled':
        lines.append('Host: %s; cpu=%s%%; memory=%s%%' % (host.get('state'), value(host.get('cpu_percent')), value(host.get('memory_percent'))))
    lines.append('Docker: %s' % data['docker']['state'])
    for name in STORAGE_CATEGORIES:
        row = data['docker']['categories'].get(name)
        if row:
            lines.append('%s: %s; total_bytes=%s; active=%s; unused=%s; reclaimable_bytes=%s' % (
                name, row['state'], value(row['total_bytes']), value(row['active_count']),
                value(row['unused_count']), value(row['reclaimable_bytes'])))
    for alert in data['alerts']:
        lines.append('%s: %s %s=%s' % (alert['severity'], alert['filesystem'], alert['resource'], alert['value']))
    lines.append('Potentially reclaimable storage is not a deletion recommendation.')
    return '\n'.join(lines)
