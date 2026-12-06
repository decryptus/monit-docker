"""HTTPdis transport and Sonicprobe workers for the cached monitoring service."""

import hmac
import json
import logging
import signal
from threading import Event, Lock, Thread, current_thread, main_thread
from urllib.parse import urlsplit

from monit_docker.adapters.http_security import HttpSecurity
from monit_docker.adapters.oauth_http import OAUTH_PATHS, MACHINE_PATHS

from httpdis import httpdis
from sonicprobe.libs.threading_tcp_server import KillableThreadingHTTPServer

from monit_docker.adapters.http_routes import (_AUDIT_READ_PATHS, _AI_PATHS, allowed_methods,
                                               json_response,
                                               register_routes)


LOG                    = logging.getLogger('monit-docker')
_MAX_LENGTH_DIGITS     = 5
_REQUEST_TIMEOUT       = 5
_READ_METHODS          = ('GET', 'HEAD')
_JSON_CONTENT_TYPES    = ('application/json',)
_FORM_CONTENT_TYPE     = 'application/x-www-form-urlencoded'
_SHUTDOWN_SIGNALS      = (signal.SIGINT, signal.SIGTERM)
_SERVER_OPTIONS        = {'max_workers':    8,
                          'max_body_size': 65536,
                          'max_requests':  0,
                          'max_life_time': 0}
_ERROR_MESSAGES        = {401: 'unauthorized', 503: 'authentication_unavailable', 400: 'invalid_request',
                          403: 'forbidden',
                          404: 'not_found',
                          405: 'method_not_allowed',
                          408: 'request_timeout',
                          413: 'request_too_large',
                          415: 'json_required',
                          429: 'rate_limited', 500: 'internal_error'}
_API_ERRORS            = frozenset(_ERROR_MESSAGES.values()) | frozenset((
                          'origin_rejected', 'invalid_length', 'invalid_json'))
_INITIALIZATION_LOCK   = Lock()
_INITIALIZED           = False


def _initialize_httpdis():
    # HTTPdis routes/options are process-global. Register stateless callbacks
    # once; each callback reads its service from the accepting server instance.
    global _INITIALIZED
    with _INITIALIZATION_LOCK:
        if not _INITIALIZED:
            register_routes()
            httpdis.init(_SERVER_OPTIONS.copy(), use_sigterm_handler = False)
            _INITIALIZED = True


class StatusHandler(httpdis.HttpReqHandler):
    server_version         = 'monit-docker'
    sys_version            = ''
    timeout                = _REQUEST_TIMEOUT
    _ALLOWED_CONTENT_TYPES = _JSON_CONTENT_TYPES + (_FORM_CONTENT_TYPE,)
    _ALLOWED_MULTIPART_FORM = False
    _FUNC_SEND_ERROR       = 'send_api_error'

    def send_api_error(self, code, message, headers = None):
        error = message if message in _API_ERRORS else _ERROR_MESSAGES.get(code, 'request_failed')
        response = json_response(dict(error = error), code)
        if code == 401:
            oauth = self.server.auth.oauth if self.server.auth else None
            challenge = oauth.service.challenge if oauth else 'Bearer'
            response.add_header('WWW-Authenticate', challenge if urlsplit(self.path).path == '/mcp' else 'Session')
        if code == 429:
            response.add_header('Retry-After', '60')
        if (code == 403 and message == 'forbidden' and urlsplit(self.path).path == '/mcp'
                and self.server.auth and self.server.auth.oauth):
            response.add_header('WWW-Authenticate', self.server.auth.oauth.service.challenge + ', error="insufficient_scope"')
        if code == 405:
            response.add_header('Allow', allowed_methods(urlsplit(self.path).path))
        self.end_response(response)

    def authenticate(self, auth_users = None):
        path = self._path
        if self.server.auth is not None:
            from httpdis.authentication import AuthenticationDenied
            try:
                if path in OAUTH_PATHS:
                    return self.server.auth.oauth.authenticate(self)
                return (self.server.mcp.authenticate(self) if path == '/mcp'
                        else self.server.auth.authenticate(self))
            except AuthenticationDenied:
                raise self.req_error(401, 'unauthorized')
            except httpdis.HttpReqError:
                raise
            except Exception:
                raise self.req_error(503, 'authentication_unavailable')
        if path.startswith('/v1/auth/'):
            return
        security = self.server.security
        if path in ('/metrics', '/v1/status'):
            token = security.metrics_token if path == '/metrics' else security.status_token
            if token:
                tokens = self.headers.get_all('Authorization') or []
                expected = ('Bearer ' + token).encode('ascii')
                if len(tokens) != 1 or not hmac.compare_digest(tokens[0].encode('utf-8'), expected):
                    raise self.req_error(403, 'forbidden')
            return
        if path in _AI_PATHS:
            tokens = self.headers.get_all('X-Monit-AI-Token') or []
            origins = self.headers.get_all('Origin') or []
            if (not security.ai_token or len(tokens) != 1
                    or not hmac.compare_digest(tokens[0].encode('utf-8'), security.ai_token.encode('ascii'))):
                raise self.req_error(403, 'forbidden')
            if len(origins) != 1 or not security.ai_origin or origins[0] != security.ai_origin:
                raise self.req_error(403, 'origin_rejected')
            self.audit_actor = self._proxy_actor()
            return
        if path in _AUDIT_READ_PATHS:
            reader = self.server.monitor.audit_reader
            if reader is None:
                raise self.req_error(404)
            tokens = self.headers.get_all('X-Monit-Audit-Token')
            if (not security.audit_token or not tokens or len(tokens) != 1
                    or not hmac.compare_digest(tokens[0].encode('utf-8'), security.audit_token.encode('ascii'))):
                raise self.req_error(403, 'forbidden')
            self.audit_actor = self._proxy_actor()
            return
        if path == '/v1/notifications':
            receiver = self.server.monitor.notification_audit
            if receiver is None:
                raise self.req_error(405)
            tokens = self.headers.get_all('Authorization')
            if not security.notification_token or not tokens or len(tokens) != 1 or not hmac.compare_digest(tokens[0].encode('utf-8'), ('Bearer ' + security.notification_token).encode('ascii')):
                raise self.req_error(403, 'forbidden')
            return
        actions = self.server.monitor.manual_actions
        if actions is None:
            raise self.req_error(405)
        tokens  = self.headers.get_all('X-Monit-Action-Token')
        origins = self.headers.get_all('Origin')
        if (not security.action_token or not tokens or len(tokens) != 1
                or not hmac.compare_digest(tokens[0].encode('utf-8'), security.action_token.encode('ascii'))):
            raise self.req_error(403, 'forbidden')
        if not origins or len(origins) != 1 or origins[0] != security.action_origin:
            raise self.req_error(403, 'origin_rejected')
        self.audit_actor = self._proxy_actor()

    def _proxy_actor(self):
        if not self.server.security.trust_actor:
            return 'anonymous'
        actors = self.headers.get_all('X-Monit-Actor')
        if (not actors or len(actors) != 1 or not actors[0].strip() or len(actors[0]) > 128
                or any(ord(c) < 32 or ord(c) == 127 for c in actors[0])):
            raise self.req_error(403, 'forbidden')
        return actors[0]

    def data_from_payload(self, cmd):
        # Tighten HTTPdis's general-purpose parser for this small JSON API.
        # Routing, per-route body limits, authentication and parsing remain in HTTPdis.
        if self.command != 'POST':
            raise self.req_error(405)
        content_types = self.headers.get_all('Content-Type') or []
        if len(content_types) != 1:
            raise self.req_error(415)
        content_type = content_types[0].lower().split(';', 1)[0].strip()
        accepted = (_FORM_CONTENT_TYPE,) if self._path in MACHINE_PATHS else _JSON_CONTENT_TYPES
        if content_type not in accepted:
            raise self.req_error(415)
        # HTTPdis expects a normalized media type and decodes JSON as UTF-8.
        self.headers.replace_header('Content-Type', content_type)
        lengths = self.headers.get_all('Content-Length')
        if (self.headers.get('Transfer-Encoding') is not None
                or not lengths or len(lengths) != 1
                or len(lengths[0]) > _MAX_LENGTH_DIGITS
                or not lengths[0].isascii() or not lengths[0].isdigit()):
            raise self.req_error(400, 'invalid_length')
        if int(lengths[0]) == 0:
            raise self.req_error(413)
        try:
            return super(StatusHandler, self).data_from_payload(cmd)
        except OSError:
            raise self.req_error(408)

    def parse_payload(self, data, charset):
        try:
            if self._path == '/mcp' or self._path in OAUTH_PATHS:
                from monit_docker.adapters.mcp_http import strict_json
                return strict_json(data.decode(charset))
            return json.loads(data.decode(charset))
        except (ValueError, UnicodeError, RecursionError):
            raise httpdis.HttpReqError(400, 'invalid_json')

    def common_req(self, execute, send_body=True):
        path = urlsplit(self.path).path
        methods = allowed_methods(path)
        monitor = self.server.monitor
        hidden = ((path == '/mcp' and self.server.mcp is None)
                  or (path in OAUTH_PATHS and (self.server.auth is None or self.server.auth.oauth is None))
                  or (path.startswith('/v1/auth/') and path != '/v1/auth/info' and self.server.auth is None)
                  or (path in _AI_PATHS and monitor.incident_assistant is None)
                  or (path in _AUDIT_READ_PATHS and monitor.audit_reader is None)
                  or (path == '/v1/actions' and monitor.manual_actions is None)
                  or (path == '/v1/notifications' and monitor.notification_audit is None))
        if methods is None or hidden:
            self.send_api_error(404, 'not_found')
            return
        if self.command not in methods.split(', '):
            self.send_api_error(405, 'method_not_allowed')
            return
        super(StatusHandler, self).common_req(execute, send_body=send_body)

    def do_OPTIONS(self):
        # The route guard rejects OPTIONS; no CORS endpoint is exposed.
        self.common_req(self.data_from_query)

    def end_response(self, response):
        if self.command == 'HEAD':
            # Preserve the representation length advertised by this API.
            body = response.data
            self._head_length = len(body.encode('utf-8') if isinstance(body, str) else body or b'')
        super(StatusHandler, self).end_response(response)

    def send_header(self, keyword, value):
        if self.command == 'HEAD' and keyword.lower() == 'content-length':
            value = str(getattr(self, '_head_length', 0))
        super(StatusHandler, self).send_header(keyword, value)

    def log_request(self, code = '-', size = '-'):
        LOG.debug('HTTP %s %s %s', self.command, code, size)


class StatusServer(KillableThreadingHTTPServer):
    def __init__(self, address, monitor, security=None, auth=None, mcp=None):
        _initialize_httpdis()
        if mcp is not None and auth is None:
            raise ValueError('MCP requires SQLite authentication')
        self.mcp = mcp
        self.auth = auth
        self.monitor = monitor
        self.security = security or HttpSecurity()
        super(StatusServer, self).__init__(_SERVER_OPTIONS.copy(), address,
                                           StatusHandler, name = 'monit-docker-http')

    def serve_forever(self, poll_interval = 0.5):
        # Use Sonicprobe's bounded worker queue, not ThreadingMixIn dispatch.
        self.serve_until_killed()

    def shutdown(self):
        self.kill()

    def server_close(self):
        if hasattr(self, '_request_lock'):
            self.kill()
        super(StatusServer, self).server_close()


def run_server(monitor, bind, port, stop = None, security=None, auth=None, mcp=None):
    stop     = stop or Event()
    server   = StatusServer((bind, port), monitor, security, auth, mcp)
    thread   = Thread(target = server.serve_forever, name = 'monit-docker-http')
    previous = {}
    push_thread = None
    if auth is not None and auth.mobile_push:
        from monit_docker.mobile_notifications import MobileNotifications
        from monit_docker.adapters.mobile_push import ExpoSender
        delivery = MobileNotifications(auth.devices, ExpoSender(), monitor.status, auth.origin)
        push_thread = Thread(target=delivery.run, args=(stop,), name='monit-docker-push', daemon=True)
    thread.daemon = True
    try:
        if current_thread() is main_thread():
            for number in _SHUTDOWN_SIGNALS:
                previous[number] = signal.signal(number, lambda *_: stop.set())
        thread.start()
        if push_thread is not None:
            push_thread.start()
        LOG.info('listening on http://%s:%s', *server.server_address)
        monitor.run(stop)
    finally:
        stop.set()
        server.shutdown()
        if thread.is_alive():
            thread.join()
        server.server_close()
        if push_thread is not None and push_thread.is_alive():
            push_thread.join()
        for number, handler in previous.items():
            signal.signal(number, handler)

