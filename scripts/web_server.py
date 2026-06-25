from __future__ import annotations

import argparse
import http.client
import json
import socket
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "apps" / "web" / "src"
APP_SCRIPT_TAG = """    <script
      src="./app.js?v=20260624-deep-review-cost"
      onerror="window.__MIGRATEMATE_SET_BOOT_STATUS && window.__MIGRATEMATE_SET_BOOT_STATUS('app.js 加载失败，请确认 5173 Web 服务正在运行。', 'error')"
    ></script>"""


def render_index(inline_app_js: bool = False) -> bytes:
    html = (WEB_ROOT / "index.html").read_text(encoding="utf-8")
    if inline_app_js:
        app_js = (WEB_ROOT / "app.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
        inline_script = (
            "    <script>\n"
            "      window.__MIGRATEMATE_DESKTOP_INLINE_APP_JS = true;\n"
            "      window.__MIGRATEMATE_APP_JS_LOADED = true;\n"
            "    </script>\n"
            "    <script>\n"
            "try {\n"
            f"{app_js}\n"
            "} catch (error) {\n"
            "  const detail = [\n"
            "    error && (error.message || String(error)),\n"
            "    window.__MIGRATEMATE_BOOT_STEP ? '停在：' + window.__MIGRATEMATE_BOOT_STEP : '',\n"
            "    error && error.stack ? error.stack : '',\n"
            "  ].filter(Boolean).join(' | ');\n"
            "  window.__MIGRATEMATE_BOOT_ERROR = detail || '未知运行时错误';\n"
            "  if (window.__MIGRATEMATE_SET_BOOT_STATUS) {\n"
            "    window.__MIGRATEMATE_SET_BOOT_STATUS('前端启动失败：' + window.__MIGRATEMATE_BOOT_ERROR, 'error');\n"
            "  }\n"
            "  throw error;\n"
            "}\n"
            "    </script>"
        )
        if APP_SCRIPT_TAG not in html:
            raise RuntimeError("Cannot find app.js script tag for desktop inline rendering.")
        html = html.replace(APP_SCRIPT_TAG, inline_script, 1)
    return html.encode("utf-8")


class NoCacheHandler(SimpleHTTPRequestHandler):
    inline_app_js = False
    api_host = "127.0.0.1"
    api_port = 8710

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/") or parsed.path == "/api":
            self._proxy_api("GET")
            return
        if parsed.path in {"/", "/index.html"}:
            body = render_index(self.inline_app_js)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/") or parsed.path == "/api":
            self._proxy_api("POST")
            return
        self.send_error(404, "Not Found")

    def do_OPTIONS(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/") or parsed.path == "/api":
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            return
        self.send_error(404, "Not Found")

    def _proxy_api(self, method: str) -> None:
        parsed = urlparse(self.path)
        api_path = parsed.path.removeprefix("/api") or "/"
        if parsed.query:
            api_path = f"{api_path}?{parsed.query}"
        length = int(self.headers.get("Content-Length", "0") or "0")
        body = self.rfile.read(length) if length else None
        headers = {}
        content_type = self.headers.get("Content-Type")
        if content_type:
            headers["Content-Type"] = content_type

        connection = http.client.HTTPConnection(self.api_host, self.api_port, timeout=2 * 60 * 60)
        try:
            connection.request(method, api_path, body=body, headers=headers)
            response = connection.getresponse()
            response_body = response.read()
            self.send_response(response.status)
            self.send_header("Content-Type", response.getheader("Content-Type") or "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(response_body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(response_body)
        except (OSError, http.client.HTTPException, socket.timeout) as exc:
            response_body = json.dumps(
                {
                    "error": "backend_unavailable",
                    "error_message": f"API service is unavailable at {self.api_host}:{self.api_port}: {exc}",
                    "path": api_path,
                },
                ensure_ascii=False,
                indent=2,
            ).encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(response_body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(response_body)
        finally:
            connection.close()

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5173)
    parser.add_argument("--api-host", default="127.0.0.1")
    parser.add_argument("--api-port", type=int, default=8710)
    parser.add_argument("--inline-app-js", action="store_true")
    args = parser.parse_args()

    NoCacheHandler.inline_app_js = args.inline_app_js
    NoCacheHandler.api_host = args.api_host
    NoCacheHandler.api_port = args.api_port
    handler = lambda *handler_args, **handler_kwargs: NoCacheHandler(
        *handler_args,
        directory=str(WEB_ROOT),
        **handler_kwargs,
    )
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"Web ready at http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
