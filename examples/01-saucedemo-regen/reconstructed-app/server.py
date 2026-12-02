import argparse
import functools
import http.server
import socketserver
from pathlib import Path


class SpaHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        rel = self.path.split("?", 1)[0].lstrip("/")
        target = Path(self.directory) / rel
        if rel == "" or (not target.exists() and "." not in Path(rel).name):
            self.path = "/index.html"
        elif not target.exists() and rel.endswith(".html"):
            self.path = "/index.html"
        return super().do_GET()

    def log_message(self, format, *args):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4183)
    args = parser.parse_args()

    root = str(Path(__file__).resolve().parent)
    handler = functools.partial(SpaHandler, directory=root)
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer((args.host, args.port), handler) as httpd:
        print(f"Serving reconstructed-app at http://{args.host}:{args.port}", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
