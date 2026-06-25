from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from mock_data import (
    ai_providers,
    ai_reviews_summary,
    analyze_risks,
    build_search_index,
    create_scan_session,
    analyze_duplicates,
    analyze_versions,
    dataset_summary,
    deep_review_preview,
    deep_reviews_summary,
    directory_plan_preview,
    directory_plan_summary,
    directory_locate,
    devices,
    duplicates_summary,
    extract_document_texts,
    export_plan,
    health,
    performance_summary,
    persistence_summary,
    persisted_files,
    preflight_search,
    prewarm_caches,
    recommendations,
    risks_summary,
    scan_session,
    search_results,
    search_summary,
    run_ai_reviews,
    run_deep_reviews,
    run_directory_plans,
    test_ai_provider,
    versions_summary,
)
from storage import text_summary


def _json_bytes(payload: object) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, payload: object, status: int = 200) -> None:
        body = _json_bytes(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self._send_json({"ok": True})

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        body = self.rfile.read(length)
        try:
            payload = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError:
            return {}
        return payload if isinstance(payload, dict) else {}

    def do_GET(self) -> None:
        try:
            self._do_GET()
        except Exception as exc:  # noqa: BLE001 - API should report recoverable diagnostics.
            self._send_json(
                {
                    "error": "internal_error",
                    "error_message": str(exc),
                    "path": urlparse(self.path).path,
                },
                status=500,
            )

    def _do_GET(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)

        if parsed.path == "/health":
            self._send_json(health())
        elif parsed.path == "/dataset/summary":
            self._send_json(dataset_summary())
        elif parsed.path == "/devices":
            extra_roots = query.get("root")
            self._send_json(devices(extra_roots))
        elif parsed.path == "/storage/summary":
            self._send_json(persistence_summary())
        elif parsed.path == "/performance/summary":
            session_id = query.get("session_id", [None])[0]
            self._send_json(performance_summary(session_id))
        elif parsed.path == "/texts/summary":
            session_id = query.get("session_id", [None])[0]
            if query.get("refresh") == ["1"]:
                self._send_json(extract_document_texts(session_id))
            else:
                self._send_json(text_summary(session_id))
        elif parsed.path == "/duplicates/summary":
            session_id = query.get("session_id", [None])[0]
            self._send_json(duplicates_summary(session_id))
        elif parsed.path == "/versions/summary":
            session_id = query.get("session_id", [None])[0]
            self._send_json(versions_summary(session_id))
        elif parsed.path == "/search/summary":
            session_id = query.get("session_id", [None])[0]
            self._send_json(search_summary(session_id))
        elif parsed.path == "/risks/summary":
            session_id = query.get("session_id", [None])[0]
            self._send_json(risks_summary(session_id))
        elif parsed.path.startswith("/scan/"):
            session_id = parsed.path.rsplit("/", 1)[-1]
            self._send_json(scan_session(session_id))
        elif parsed.path == "/files":
            session_id = query.get("session_id", [None])[0]
            self._send_json({"files": persisted_files(session_id)})
        elif parsed.path == "/search":
            q = query.get("q", [""])[0]
            session_id = query.get("session_id", [None])[0]
            top_k = int(query.get("top_k", ["5"])[0])
            self._send_json(search_results(q, session_id, top_k))
        elif parsed.path == "/preflight/search":
            q = query.get("q", [""])[0]
            root_path = query.get("root_path", [None])[0]
            top_k = int(query.get("top_k", ["10"])[0])
            self._send_json(preflight_search(root_path, q, top_k))
        elif parsed.path == "/recommendations":
            session_id = query.get("session_id", [None])[0]
            self._send_json(recommendations(session_id))
        elif parsed.path == "/ai/providers":
            self._send_json(ai_providers())
        elif parsed.path == "/ai/reviews/summary":
            session_id = query.get("session_id", [None])[0]
            self._send_json(ai_reviews_summary(session_id))
        elif parsed.path == "/ai/reviews/deep/preview":
            session_id = query.get("session_id", [None])[0]
            recommendation_id = query.get("recommendation_id", [None])[0]
            provider_id = query.get("provider_id", [None])[0]
            requested_file_count = query.get("requested_file_count", ["10"])[0]
            self._send_json(
                deep_review_preview(
                    session_id,
                    recommendation_id,
                    provider_id,
                    requested_file_count,
                )
            )
        elif parsed.path == "/ai/reviews/deep/summary":
            session_id = query.get("session_id", [None])[0]
            recommendation_id = query.get("recommendation_id", [None])[0]
            self._send_json(deep_reviews_summary(session_id, recommendation_id))
        elif parsed.path == "/directory/plan/preview":
            session_id = query.get("session_id", [None])[0]
            provider_id = query.get("provider_id", [None])[0]
            self._send_json(directory_plan_preview(session_id, provider_id))
        elif parsed.path == "/directory/plan/summary":
            session_id = query.get("session_id", [None])[0]
            self._send_json(directory_plan_summary(session_id))
        elif parsed.path == "/directory/locate":
            session_id = query.get("session_id", [None])[0]
            q = query.get("q", [""])[0]
            top_k = int(query.get("top_k", ["10"])[0])
            self._send_json(directory_locate(session_id, q, top_k))
        else:
            self._send_json({"error": "not_found", "path": parsed.path}, status=404)

    def do_POST(self) -> None:
        try:
            self._do_POST()
        except Exception as exc:  # noqa: BLE001 - API should report recoverable diagnostics.
            self._send_json(
                {
                    "error": "internal_error",
                    "error_message": str(exc),
                    "path": urlparse(self.path).path,
                },
                status=500,
            )

    def _do_POST(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/scan/start":
            self._send_json(create_scan_session(self._read_json_body()), status=201)
        elif parsed.path == "/cache/prewarm":
            session_id = query.get("session_id", [None])[0]
            self._send_json(prewarm_caches(session_id), status=201)
        elif parsed.path == "/text/extract":
            self._send_json(extract_document_texts(), status=201)
        elif parsed.path == "/duplicates/analyze":
            session_id = query.get("session_id", [None])[0]
            self._send_json(analyze_duplicates(session_id), status=201)
        elif parsed.path == "/versions/analyze":
            session_id = query.get("session_id", [None])[0]
            self._send_json(analyze_versions(session_id), status=201)
        elif parsed.path == "/search/index":
            session_id = query.get("session_id", [None])[0]
            self._send_json(build_search_index(session_id), status=201)
        elif parsed.path == "/risks/analyze":
            session_id = query.get("session_id", [None])[0]
            self._send_json(analyze_risks(session_id), status=201)
        elif parsed.path == "/export":
            body = self._read_json_body()
            session_id = query.get("session_id", [None])[0] or body.get("session_id")
            accepted_ids = body.get("accepted_recommendation_ids")
            if accepted_ids is not None and not isinstance(accepted_ids, list):
                accepted_ids = []
            self._send_json(
                export_plan(
                    session_id,
                    accepted_ids,
                    body.get("export_mode") or "local_preview",
                    body.get("export_target_path"),
                ),
                status=201,
            )
        elif parsed.path == "/ai/providers/test":
            body = self._read_json_body()
            self._send_json(test_ai_provider(body.get("provider_id")), status=201)
        elif parsed.path == "/ai/reviews/run":
            body = self._read_json_body()
            session_id = query.get("session_id", [None])[0] or body.get("session_id")
            self._send_json(
                run_ai_reviews(
                    session_id,
                    body.get("provider_id"),
                    bool(body.get("allow_paid")),
                ),
                status=201,
            )
        elif parsed.path == "/ai/reviews/deep/run":
            body = self._read_json_body()
            session_id = query.get("session_id", [None])[0] or body.get("session_id")
            recommendation_id = query.get("recommendation_id", [None])[0] or body.get("recommendation_id")
            self._send_json(
                run_deep_reviews(
                    session_id,
                    recommendation_id,
                    body.get("provider_id"),
                    bool(body.get("allow_paid")),
                    bool(body.get("confirmed")),
                    body.get("requested_file_count", 10),
                ),
                status=201,
            )
        elif parsed.path == "/directory/plan/run":
            body = self._read_json_body()
            session_id = query.get("session_id", [None])[0] or body.get("session_id")
            self._send_json(
                run_directory_plans(
                    session_id,
                    body.get("provider_id"),
                    bool(body.get("allow_paid")),
                    bool(body.get("confirmed")),
                ),
                status=201,
            )
        else:
            self._send_json({"error": "not_found", "path": parsed.path}, status=404)

    def log_message(self, format: str, *args: object) -> None:
        print("[api]", format % args)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8710)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"API ready at http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
