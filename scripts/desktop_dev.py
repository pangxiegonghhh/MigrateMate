from __future__ import annotations

import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _command_exists(command: str) -> bool:
    return shutil.which(command) is not None


def main() -> int:
    if not _command_exists("npm"):
        print("npm is required for Day17 Tauri desktop dev mode.")
        print("Install Node.js, then run: cd apps/desktop && npm install")
        return 1
    if not _command_exists("cargo"):
        print("cargo is required for Day17 Tauri desktop dev mode.")
        print("Install Rust first:")
        print("  xcode-select --install")
        print("  curl --proto '=https' --tlsv1.2 https://sh.rustup.rs -sSf | sh")
        print("Then restart your terminal, run `cargo --version`, and retry `make desktop-dev`.")
        return 1

    desktop_dir = ROOT / "apps" / "desktop"
    if not (desktop_dir / "node_modules").exists():
        print("apps/desktop/node_modules is missing.")
        print("Run: cd apps/desktop && npm install")
        return 1

    commands = [
        ("API", [sys.executable, "services/api/app/server.py", "--host", "127.0.0.1", "--port", "8710"]),
        (
            "Web",
            [
                sys.executable,
                "scripts/web_server.py",
                "--host",
                "127.0.0.1",
                "--port",
                "5173",
                "--api-host",
                "127.0.0.1",
                "--api-port",
                "8710",
                "--inline-app-js",
            ],
        ),
        ("Tauri", ["npm", "run", "dev"]),
    ]
    cwd = [ROOT, ROOT, desktop_dir]
    process_specs = [
        (name, command, workdir)
        for (name, command), workdir in zip(commands, cwd)
    ]
    processes = [
        (name, subprocess.Popen(command, cwd=workdir), command, workdir)
        for name, command, workdir in process_specs
    ]

    print("API: http://127.0.0.1:8710/health")
    print("Web: http://127.0.0.1:5173")
    print("Tauri desktop shell: apps/desktop")
    print("Press Ctrl+C to stop all processes.")

    def stop(_signum: int, _frame: object) -> None:
        for _name, process, _command, _workdir in processes:
            process.terminate()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    try:
        while True:
            for index, (name, process, command, workdir) in enumerate(processes):
                return_code = process.poll()
                if return_code is None:
                    continue
                if name == "Tauri":
                    return return_code or 0
                print(f"{name} process exited unexpectedly with code {return_code}; restarting...")
                time.sleep(1)
                processes[index] = (name, subprocess.Popen(command, cwd=workdir), command, workdir)
            time.sleep(0.5)
    finally:
        for _name, process, _command, _workdir in processes:
            if process.poll() is None:
                process.terminate()


if __name__ == "__main__":
    raise SystemExit(main())
