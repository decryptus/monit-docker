"""Optional HTTPdis OAuth adapter; product grants are strictly MCP read-only."""
import json
import logging
from threading import Lock
import time
from urllib.parse import urlsplit

from httpdis import httpdis
from httpdis.authentication import AuthenticationDenied
from monit_docker.adapters.auth_http import auth_request

METADATA_PATHS = ('/.well-known/oauth-authorization-server', '/.well-known/oauth-protected-resource',
                  '/.well-known/oauth-protected-resource/mcp')
MACHINE_PATHS = ('/oauth/token', '/oauth/revoke')
SESSION_PATHS = ('/v1/auth/oauth/prepare', '/v1/auth/oauth/consent', '/v1/auth/oauth/grants')
OAUTH_PATHS = METADATA_PATHS + MACHINE_PATHS + SESSION_PATHS
READ_SCOPES = ('status:read', 'audit:read')
MAX_BODY = 8192
MAX_CONFIG = 65536
_WINDOW = 60
_LIMIT = 120
_HEADERS = ('host', 'origin', 'authorization', 'cookie', 'content-type', 'sec-fetch-site')
_PREPARE_FIELDS = frozenset(('query',))
_CONSENT_FIELDS = frozenset(('request_id', 'approved'))
_REVOKE_FIELDS = frozenset(('id',))
_CONFIG_FIELDS = frozenset(('clients',))


class OAuthTransport:
    def __init__(self, auth, clients, clock=time.monotonic):
        # Optional module: ordinary installations keep their existing auth path.
        from httpdis.oauth import OAuthServer
        self.auth = auth
        self.service = OAuthServer(auth.accounts.store, auth.origin, auth.origin + '/mcp', READ_SCOPES, clients)
        self.clock, self.lock, self.window, self.count = clock, Lock(), clock(), 0

    @property
    def challenge(self):
        # MCP clients prefer challenge scopes to their own configured defaults.
        # Ask only for the baseline read; audit is an explicit additional grant.
        return 'Bearer resource_metadata="%s/.well-known/oauth-protected-resource", scope="status:read"' % self.auth.origin

    def authenticate(self, handler):
        request = auth_request(handler)
        for header in _HEADERS:
            request.header(header)
        if request.header('host') != urlsplit(self.auth.origin).netloc:
            raise AuthenticationDenied()
        if urlsplit(handler.path).query:
            raise AuthenticationDenied()
        if handler._path in SESSION_PATHS:
            # Consent management is browser-only, authenticated and CSRF protected.
            if request.header('authorization') is not None:
                raise AuthenticationDenied()
            self.auth.authenticate(handler)
            if handler.auth_identity.method != 'session':
                raise AuthenticationDenied()
        else:
            if request.header('authorization') is not None or request.header('cookie') is not None:
                raise AuthenticationDenied()
            if request.header('origin') not in (None, self.auth.origin):
                raise AuthenticationDenied()
            if request.header('sec-fetch-site') not in (None, 'same-origin', 'none'):
                raise AuthenticationDenied()
        with self.lock:
            now = self.clock()
            if now - self.window >= _WINDOW:
                self.window, self.count = now, 0
            if self.count >= _LIMIT:
                raise handler.req_error(429)
            self.count += 1

    def respond(self, handler):
        from httpdis.oauth import OAuthError
        from monit_docker.adapters.http_routes import json_response
        path = handler._path
        try:
            if path in METADATA_PATHS:
                return json_response(self.service.metadata() if path == METADATA_PATHS[0]
                                     else self.service.resource_metadata())
            data = handler.payload_params() if handler.command == 'POST' else None
            if path in MACHINE_PATHS:
                # HTTPdis's generic form parser discards blank fields. Preserve
                # the bounded raw body so OAuthlib can reject ambiguity itself.
                data = handler._payload.getvalue().decode('utf-8')
                headers, body, status = (self.service.token(data) if path == MACHINE_PATHS[0]
                                         else self.service.revoke(data))
                response = json_response(json.loads(body) if body else {}, status)
                for key, value in headers.items():
                    response.add_header(key, value)
                return response
            identity = handler.auth_identity
            if path == SESSION_PATHS[0] and isinstance(data, dict) and set(data) == _PREPARE_FIELDS:
                return json_response(self.service.prepare(data['query'], identity))
            if path == SESSION_PATHS[1] and isinstance(data, dict) and set(data) == _CONSENT_FIELDS:
                return json_response({'redirect_uri': self.service.consent(data['request_id'], identity, data['approved'])})
            if path == SESSION_PATHS[2]:
                if handler.command in ('GET', 'HEAD'):
                    return json_response({'grants': self.service.grants(identity.principal)})
                if isinstance(data, dict) and set(data) == _REVOKE_FIELDS and isinstance(data['id'], str) and len(data['id']) <= 128:
                    self.service.revoke_grant(identity.principal, data['id'])
                    return json_response({'revoked': True})
            return json_response({'error': 'invalid_request'}, 400)
        except OAuthError as error:
            return json_response({'error': str(error)}, 400)
        except (ValueError, TypeError, AuthenticationDenied):
            return json_response({'error': 'invalid_request'}, 400)
        except Exception:
            return json_response({'error': 'authentication_unavailable'}, 503)


def build_oauth(auth, filename):
    import yaml
    from monit_docker.domain.errors import MonitoringError
    try:
        with open(filename, encoding='utf-8') as stream:
            raw = stream.read(MAX_CONFIG + 1)
        if len(raw) > MAX_CONFIG:
            raise ValueError()
        data = yaml.safe_load(raw)
        if not isinstance(data, dict) or set(data) != _CONFIG_FIELDS:
            raise ValueError()
        # OAuthlib debug diagnostics contain credentials. Application logging
        # policy explicitly suppresses them, including with --loglevel debug.
        logging.getLogger('oauthlib').setLevel(logging.WARNING)
        return OAuthTransport(auth, data['clients'])
    except Exception:
        raise MonitoringError(110, 'OAuth unavailable; install the HTTPdis OAuth candidate and verify HTTPS/client configuration') from None


def oauth_endpoint(handler):
    return handler.server.auth.oauth.respond(handler)
