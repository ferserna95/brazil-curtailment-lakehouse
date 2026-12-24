"""Open the dashboard on this computer, with the real API code and the exported file. Needs no AWS.

python dbt/export.py --duckdb local.duckdb --out site/data/summary.json
python scripts/serve.py
"""

import base64
import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))

from api.handler import lambda_handler  # noqa: E402

PORT = 8765


def load() -> dict:
    return json.loads((ROOT / "site/data/summary.json").read_text(encoding="utf-8"))


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if not url.path.startswith("/v1/"):
            return super().do_GET()
        event = {"rawPath": url.path, "queryStringParameters": dict(parse_qsl(url.query))}
        answer = lambda_handler(event, None, load=load)
        body = base64.b64decode(answer["body"])
        self.send_response(answer["statusCode"])
        for name, value in answer["headers"].items():
            self.send_header(name, value)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print(f"http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), partial(Handler, directory=ROOT / "site")).serve_forever()
