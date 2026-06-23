from __future__ import annotations

import argparse
import signal
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-host", default="127.0.0.1")
    parser.add_argument("--api-port", default="8710")
    parser.add_argument("--web-port", default="5173")
    args = parser.parse_args()

    commands = [
        [
            sys.executable,
            "services/api/app/server.py",
            "--host",
            args.api_host,
            "--port",
            args.api_port,
        ],
        [
            sys.executable,
            "scripts/web_server.py",
            "--host",
            args.api_host,
            "--port",
            args.web_port,
            "--api-host",
            args.api_host,
            "--api-port",
            args.api_port,
        ],
    ]
    processes = [subprocess.Popen(cmd, cwd=ROOT) for cmd in commands]

    print(f"API: http://{args.api_host}:{args.api_port}/health")
    print(f"Web: http://{args.api_host}:{args.web_port}")
    print("Press Ctrl+C to stop both servers.")

    def stop(_signum: int, _frame: object) -> None:
        for process in processes:
            process.terminate()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    try:
        return processes[0].wait()
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()


if __name__ == "__main__":
    raise SystemExit(main())
