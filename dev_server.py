"""Run the Lambda handler locally: uv run dev_server.py [--test-rates]"""

import base64
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

if "--test-rates" in sys.argv:
    os.environ["RATES_DIR"] = str(Path(__file__).parent / "tests/fixtures/rates")

from app.handler import handler  # RATES_DIR must be set first


class Local(BaseHTTPRequestHandler):
    """Turns a browser request into the event a Lambda function URL would send."""

    def _run(self):
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        reply = handler(
            {
                "rawPath": self.path.split("?")[0],
                "requestContext": {"http": {"method": self.command}},
                "body": base64.b64encode(body).decode(),
                "isBase64Encoded": True,
            }
        )
        self.send_response(reply["statusCode"])
        for name, value in reply["headers"].items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(reply["body"].encode())

    do_GET = do_POST = _run


if __name__ == "__main__":
    print("http://127.0.0.1:8000  (Ctrl+C to stop)", flush=True)
    HTTPServer(("127.0.0.1", 8000), Local).serve_forever()
