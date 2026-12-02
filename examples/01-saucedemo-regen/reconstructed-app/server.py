import argparse
import functools
import http.server
import socketserver
import urllib.parse
from pathlib import Path


def _index_static_files(base_dir: Path) -> set[str]:
    base = base_dir.resolve()
    return {
        p.relative_to(base).as_posix()
        for p in base.rglob("*")
        if p.is_file()
    }


class SpaHandler(http.server.SimpleHTTPRequestHandler):
    known_files: set[str] = set()

    def do_GET(self):
        raw_path = urllib.parse.unquote(self.path.split("?", 1)[0]).lstrip("/")
        if raw_path == "" or (raw_path not in self.known_files and "." not in raw_path.rsplit("/", 1)[-1]):
            self.path = "/index.html"
        elif raw_path not in self.known_files and raw_path.endswith(".html"):
            self.path = "/index.html"
        return super().do_GET()

    def log_message(self, format, *args):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4183)
    args = parser.parse_args()

    root_path = Path(__file__).resolve().parent
    SpaHandler.known_files = _index_static_files(root_path)
    handler = functools.partial(SpaHandler, directory=str(root_path))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer((args.host, args.port), handler) as httpd:
        print(f"Serving reconstructed-app at http://{args.host}:{args.port}", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
