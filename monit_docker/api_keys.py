"""Named, owner-scoped API credentials using the existing durable auth service."""
import hashlib

from monit_docker.domain.identifiers import API_KEY_ID_RE

READ_SCOPES = frozenset(('status:read', 'audit:read'))
DEFAULT_TTL = 86400
MAX_TTL = 2592000
MAX_NAME = 80
MAX_KEYS = 50
CREATE_FIELDS = frozenset(('operation', 'name', 'scopes', 'ttl'))
REVOKE_FIELDS = frozenset(('operation', 'id'))


def public_id(credential_id):
    # Never disclose the stored verifier in key inventories.
    return hashlib.sha256(('monit-api-key-id:' + credential_id).encode('ascii')).hexdigest()[:32]


class ApiKeys:
    def __init__(self, accounts):
        self.accounts = accounts

    def list(self, principal):
        now = self.accounts.service.clock()
        with self.accounts.store.transaction() as tx:
            account = tx.get('accounts', principal)
            if not account or not account['enabled']:
                raise ValueError('account_unavailable')
            keys = [dict(id=public_id(key), name=record.get('name', ''),
                         scopes=sorted(record['scopes']), created_at=record.get('created_at'),
                         expires_at=record['expires'])
                    for key, record in tx.items('tokens')
                    if record['principal'] == principal and record['expires'] > now
                    and record['revision'] == account['revision']]
            return dict(keys=sorted(keys, key=lambda item: (item['name'], item['id'])),
                        available_scopes=sorted(READ_SCOPES.intersection(account['scopes'])))

    def create(self, principal, name, scopes, ttl=DEFAULT_TTL, *, read_only=True):
        if (not isinstance(name, str) or not name.strip() or len(name) > MAX_NAME
                or not name.isprintable() or type(ttl) is not int or not 1 <= ttl <= MAX_TTL
                or not isinstance(scopes, (list, tuple)) or not scopes
                or any(not isinstance(scope, str) for scope in scopes)
                or len(scopes) != len(set(scopes))
                or (read_only and not set(scopes).issubset(READ_SCOPES))):
            raise ValueError('invalid API key parameters')
        grant = self.accounts.service.issue_token(principal, scopes, ttl)
        try:
            with self.accounts.store.transaction() as tx:
                record = tx.get('tokens', grant.credential_id)
                if record is None:
                    raise ValueError('account_unavailable')
                now = self.accounts.service.clock()
                count = sum(item['principal'] == principal and item['expires'] > now
                            for _, item in tx.items('tokens'))
                if count > MAX_KEYS:
                    raise ValueError('API key limit reached')
                record.update(name=name.strip(), created_at=now)
                tx.put('tokens', grant.credential_id, record)
        except Exception:
            self.accounts.service.revoke_token(grant.credential_id)
            raise
        return grant

    def revoke(self, principal, key_id):
        if not isinstance(key_id, str) or not API_KEY_ID_RE.fullmatch(key_id):
            raise ValueError('invalid API key identifier')
        with self.accounts.store.transaction() as tx:
            for key, record in tx.items('tokens'):
                if record['principal'] == principal and public_id(key) == key_id:
                    tx.delete('tokens', key)
                    return
        raise ValueError('unknown API key')

    def manage(self, principal, data):
        if not isinstance(data, dict):
            raise ValueError('invalid API key request')
        if data.get('operation') == 'create' and set(data) == CREATE_FIELDS:
            grant = self.create(principal, data['name'], data['scopes'], data['ttl'])
            return dict(id=public_id(grant.credential_id), secret=grant.secret, expires_at=grant.expires_at)
        if data.get('operation') == 'revoke' and set(data) == REVOKE_FIELDS:
            self.revoke(principal, data['id'])
            return {'revoked': True}
        raise ValueError('invalid API key request')
