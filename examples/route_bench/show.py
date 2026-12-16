"""Loopback viewer. Only the reviewed HTML and the three published reports are visible."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PUBLIC = {'/':ROOT/'view.html',
          **{f'/{name}.json':ROOT/f'reports/{name}.json' for name in ['run','repeat','probe']}}


class View(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in PUBLIC:
            self.send_error(404)
            return
        path = PUBLIC[self.path]
        if not path.is_file() or path.is_symlink():
            self.send_error(404)
            return
        body = path.read_bytes()
        media = 'text/html' if self.path=='/' else 'application/json'
        self.send_response(200)
        self.send_header('Content-Type',media+'; charset=utf-8')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',4387),View) as http:
        print('Review http://127.0.0.1:4387/  -  Stop with Ctrl+C')
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
