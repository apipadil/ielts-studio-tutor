"""Start with python -m web_studio. No third-party runtime dependencies."""
import argparse
from contextlib import closing
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
from typing import cast
import webbrowser

from .coach import DEMO_DATE
from .evaluation import LocalEvaluator, SIMULATED_SPEND_ERRORS
from .schema import SCHEMA_VERSION
from .store import Problem, Store

ASSETS = Path(__file__).with_name('static')
ROUTES = {'/': ('index.html', 'text/html'), '/styles.css': ('styles.css', 'text/css'),
          '/studio.js': ('studio.js', 'text/javascript'), '/mark.svg': ('mark.svg', 'image/svg+xml')}
ACTIONS = {'start', 'draft', 'submit', 'retry', 'edit', 'confirm', 'skip', 'preferences'}


class LocalServer(ThreadingHTTPServer):
    def __init__(self, port, store, demo=False):
        self.store = store
        self.demo = demo
        self.token = secrets.token_urlsafe(32)
        super().__init__(('127.0.0.1', port), Handler)
        self.host = f'127.0.0.1:{self.server_port}'
        self.url = f'http://{self.host}'

    def handle_error(self, request, client_address):
        # Avoid traceback/request dumps containing user data.
        pass


class Handler(BaseHTTPRequestHandler):
    @property
    def studio(self):
        return cast(LocalServer, self.server)

    def log_message(self, format, *args):
        pass

    def _send(self, code, kind, body, *, attachment=False):
        self.send_response(code)
        self.send_header('Content-Type', f'{kind}; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        if attachment:
            self.send_header('Content-Disposition', 'attachment; filename="ielts-studio-history.json"')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, value):
        self._send(code, 'application/json', json.dumps(value).encode('utf-8'))

    def _guard(self):
        if self.headers.get_all('Host') != [self.studio.host] or not ip_address(self.client_address[0]).is_loopback:
            raise Problem('Alamat lokal tidak diizinkan.', 403)
        if self.headers.get('Sec-Fetch-Site') == 'cross-site':
            raise Problem('Permintaan lintas situs tidak diizinkan.', 403)

    def _state(self):
        state = self.studio.store.overview()
        state.update(demo=self.studio.demo, token=self.studio.token)
        return state

    def do_GET(self):
        self._dispatch(write=False)

    def do_POST(self):
        self._dispatch(write=True)

    def _dispatch(self, *, write):
        try:
            self._guard()
            if write:
                action = self.path.removeprefix('/api/') if self.path.startswith('/api/') else ''
                if action not in ACTIONS:
                    raise Problem('Tidak ditemukan.', 404)
                if self.headers.get_all('Origin') != [self.studio.url] or self.headers.get('X-Studio-Token') != self.studio.token:
                    raise Problem('Sesi lokal berubah atau permintaan tidak diizinkan. Muat ulang halaman.', 403)
                if self.headers.get('Content-Type') != 'application/json' or self.headers.get('Transfer-Encoding'):
                    raise Problem('Gunakan JSON.', 415)
                lengths = self.headers.get_all('Content-Length') or []
                if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal() or len(lengths[0]) > 5 or not 0 < int(lengths[0]) <= 32768:
                    raise Problem('Ukuran data tidak valid (maks. 32 KiB).', 413)
                self.connection.settimeout(5)
                try:
                    raw = self.rfile.read(int(lengths[0]))
                    if len(raw) != int(lengths[0]):
                        raise Problem('Isi permintaan tidak lengkap.')
                    payload = json.loads(raw.decode('utf-8'))
                except (ValueError, RecursionError, socket.timeout):
                    raise Problem('JSON tidak valid.') from None
                if not isinstance(payload, dict):
                    raise Problem('JSON harus berupa objek.')
                if action == 'start':
                    self.studio.store.start()
                elif action == 'preferences':
                    self.studio.store.set_preferences(payload)
                elif action == 'draft':
                    self._json(200, {'active': self.studio.store.change('draft', payload)})
                    return
                else:
                    self.studio.store.change(action, payload)
                self._json(200, self._state())
            elif self.path == '/api/state':
                self._json(200, self._state())
            elif self.path == '/api/export':
                state = self.studio.store.overview()
                result = {'export_version': 1, 'study_date': state['coach']['date'], 'demo': self.studio.demo,
                          'preferences': state['preferences'], 'confirmed_attempts': state['history']}
                self._send(200, 'application/json', json.dumps(result, ensure_ascii=False, indent=2).encode('utf-8'), attachment=True)
            elif self.path in ROUTES:
                filename, kind = ROUTES[self.path]
                self._send(200, kind, (ASSETS / filename).read_bytes())
            else:
                raise Problem('Tidak ditemukan.', 404)
        except Problem as exc:
            self._json(exc.status, {'error': str(exc)})
        except sqlite3.Error:
            self._json(503, {'error': 'Penyimpanan lokal tidak tersedia. Coba lagi; jangan anggap catatan sudah tersimpan.'})


def data_dir():
    if os.name == 'nt':
        return Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local') / 'IELTS Studio Tutor'
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / 'ielts-studio-tutor'


def main():
    parser = argparse.ArgumentParser(description='IELTS Studio Web — loopback only')
    parser.add_argument('--port', type=int, default=8765, help='Use 0 for an available port (default 8765)')
    parser.add_argument('--data-dir', type=Path, default=data_dir())
    parser.add_argument('--demo', action='store_true', help='Fixed demo date and separate local database')
    parser.add_argument('--demo-day', type=date.fromisoformat, help='Override the date in synthetic demo mode')
    faults = parser.add_mutually_exclusive_group()
    faults.add_argument('--demo-reject-evaluation', action='store_true', help='Offline QW1 validator failure for demo smoke tests')
    faults.add_argument('--demo-stall-evaluation', action='store_true', help='Offline QW1 watchdog test')
    faults.add_argument('--demo-spend-error', choices=tuple(SIMULATED_SPEND_ERRORS), help='Synthetic evaluation hold, no network')
    parser.add_argument('--open', action='store_true', dest='open_browser')
    args = parser.parse_args()
    if (args.demo_reject_evaluation or args.demo_stall_evaluation or args.demo_spend_error) and not args.demo:
        parser.error('Synthetic evaluation faults require --demo.')
    if args.demo_day and not args.demo:
        parser.error('--demo-day requires --demo.')
    if not 0 <= args.port <= 65535 or args.port == 9119:
        parser.error('Choose port 0 or an available port other than 9119.')
    db_path = args.data_dir / ('demo.sqlite3' if args.demo else 'studio.sqlite3')
    if db_path.exists():
        try:
            with closing(sqlite3.connect(db_path.resolve().as_uri() + '?mode=ro', uri=True)) as conn:
                if conn.execute('PRAGMA user_version').fetchone()[0] != SCHEMA_VERSION:
                    parser.error('This candidate does not migrate older databases. Choose a new data directory.')
        except sqlite3.Error:
            parser.error('Could not read the existing database. Choose a new data directory.')
    mode = args.demo_spend_error or ('reject' if args.demo_reject_evaluation else 'stall' if args.demo_stall_evaluation else 'local')
    study_clock = (lambda: args.demo_day or DEMO_DATE) if args.demo else date.today
    store = Store(db_path, study_clock, evaluator=LocalEvaluator(mode), default_focus='Writing' if args.demo else 'Guided')
    try:
        server = LocalServer(args.port, store, args.demo)
    except OSError as exc:
        if args.port != 8765 or exc.errno not in (98, 10048, 48):
            raise
        server = LocalServer(0, store, args.demo)
    with server:
        print(f'IELTS Studio Web: {server.url}  |  Ctrl+C untuk berhenti', flush=True)
        if args.open_browser:
            webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
