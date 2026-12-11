"""JSON interface shared by a producer desk and a detached scoring reader."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import unquote, urlsplit

from . import dispatch, intake, lookup, revoke, weigh
from .vault import Invalid, canonical

GET = {'pool': intake.inspect, 'preview': weigh.pool_report, 'read': lookup.current,
       'export': dispatch.export, 'history': revoke.history}
POST = {'score': lookup.score, 'load': dispatch.load_package, 'notice': revoke.apply_notice,
        'rank': lookup.rank, 'add': intake.ingest}
MAX_BODY = 8 * 1024 * 1024


def listener(vault, host, port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send_json(self, status, body):
            encoded = canonical(body).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def read_json(self):
            size = int(self.headers.get('Content-Length', '0'))
            if not 1 <= size <= MAX_BODY:
                raise Invalid('request body length is outside the limit')
            result = json.loads(self.rfile.read(size))
            if not isinstance(result, dict) or 'name' in result or 'vault' in result:
                raise Invalid('request needs a JSON object containing command fields')
            return result

        def handle_route(self, routes, payload):
            path = urlsplit(self.path).path
            if path == '/healthz' and not payload:
                self.send_json(200, {'service': 'keystill', 'ready': True})
                return
            route = unquote(path).strip('/').split('/')
            if len(route) != 2 or route[0] not in routes:
                self.send_json(404, {'error': 'unknown route'})
                return
            try:
                kwargs = self.read_json() if payload else {}
                result = routes[route[0]](vault, route[1], **kwargs)
            except (Invalid, TypeError, OSError, ValueError) as exc:
                self.send_json(400, {'error': str(exc)})
            else:
                self.send_json(200, result)

        def do_GET(self):
            self.handle_route(GET, False)

        def do_POST(self):
            self.handle_route(POST, True)

    return ThreadingHTTPServer((host, port), Handler)


def serve(vault, host='0.0.0.0', port=8080):
    with listener(vault, host, port) as server:
        server.serve_forever()
