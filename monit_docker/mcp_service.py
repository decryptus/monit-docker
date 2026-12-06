"""Read-only monitoring queries, independent of HTTP, CLI and Docker adapters."""
from monit_docker.audit_query import AuditQuery, FILTER_KEYS, validate_query
from monit_docker.domain.identifiers import CONTAINER_ID_RE

PAGE_LIMIT = 100
MAX_OFFSET = 1000000
MAX_SEARCH = 128
STATUS_FIELDS = ('ready', 'age_seconds', 'last_cycle_success', 'last_cycle_finished_at',
                 'last_success_at', 'last_error_code', 'cycles_total', 'errors_total', 'agent_version')
CONTAINER_FIELDS = ('id', 'name', 'status', 'health', 'cpu_percent', 'mem_percent', 'mem_usage', 'mem_limit',
                    'pids_current', 'pids_limit', 'oom_events', 'starts_recent', 'maintenance_active')
LIST_FIELDS = frozenset(('offset', 'limit', 'search'))
AUDIT_FIELDS = frozenset(('filters', 'cursor'))
TOOL_SCOPES = {'get_status': 'status:read', 'list_containers': 'status:read',
               'get_container': 'status:read', 'list_audit_events': 'audit:read'}


class ReadError(Exception):
    pass


class MonitoringReader:
    def __init__(self, snapshot, audit=None):
        self.snapshot = snapshot
        self.audit = audit

    def available(self, scopes):
        return [name for name, scope in TOOL_SCOPES.items() if scope in scopes
                and (name != 'list_audit_events' or self.audit is not None)]

    def call(self, name, arguments, principal, scopes):
        if name not in self.available(scopes):
            raise ReadError('tool_unavailable')
        if not isinstance(arguments, dict):
            raise ValueError('invalid_arguments')
        if name == 'list_audit_events':
            if set(arguments) - AUDIT_FIELDS:
                raise ValueError('invalid_arguments')
            query = AuditQuery(arguments.get('filters', {}), arguments.get('cursor'))
            validate_query(query)
            return self.audit.page(query, principal)
        if name == 'get_status':
            if arguments:
                raise ValueError('invalid_arguments')
        elif name == 'get_container':
            identifier = arguments.get('id')
            if (set(arguments) != {'id'} or not isinstance(identifier, str)
                    or not CONTAINER_ID_RE.fullmatch(identifier)):
                raise ValueError('invalid_container_id')
        else:
            offset, limit = arguments.get('offset', 0), arguments.get('limit', PAGE_LIMIT)
            search = arguments.get('search', '')
            if (set(arguments) - LIST_FIELDS or type(offset) is not int or not 0 <= offset <= MAX_OFFSET
                    or type(limit) is not int or not 1 <= limit <= PAGE_LIMIT
                    or not isinstance(search, str) or len(search) > MAX_SEARCH
                    or (search and not search.isprintable())):
                raise ValueError('invalid_arguments')
        snapshot = self.snapshot()
        status = {field: snapshot.get(field) for field in STATUS_FIELDS}
        # Never pass last_complete_snapshot off as a current observation.
        rows = snapshot.get('containers', []) if snapshot.get('ready') is True else []
        if name == 'get_status':
            return dict(status, container_count=len(rows))
        if name == 'get_container':
            if not snapshot.get('ready'):
                raise ReadError('snapshot_unavailable')
            row = next((row for row in rows if row.get('id') == identifier), None)
            if row is None:
                raise ReadError('container_not_found')
            return dict(status=status, container=self._container(row))
        rows = sorted((row for row in rows if search.casefold() in str(row.get('name', '')).casefold()
                       or search.casefold() in str(row.get('id', '')).casefold()),
                      key=lambda row: (str(row.get('name', '')), str(row.get('id', ''))))
        end = offset + limit
        return dict(status=status, containers=[self._container(row) for row in rows[offset:end]],
                    total=len(rows), next_offset=end if end < len(rows) else None)

    @staticmethod
    def _container(row):
        return {key: row.get(key) for key in CONTAINER_FIELDS}
