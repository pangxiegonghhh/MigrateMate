from __future__ import annotations

import ctypes
import os
import platform
import shutil
import string
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MANIFEST_PATH = ".sandisk_ai/manifest.json"
MACOS_SYSTEM_VOLUMES = {"Macintosh HD", "Recovery", "Preboot", "VM", "Update"}


def _slug(value: str) -> str:
    slug = "".join(char.lower() if char.isalnum() else "-" for char in value)
    return "-".join(part for part in slug.split("-") if part) or "device"


def _is_writable(path: Path) -> bool:
    return os.access(path, os.W_OK)


def _usage(path: Path) -> tuple[int, int]:
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return 0, 0
    return usage.total, usage.free


def _is_removable_windows(root: str) -> bool:
    try:
        drive_type = ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(root))  # type: ignore[attr-defined]
    except Exception:
        return False
    return drive_type == 2


def _device(root: Path, *, removable_hint: bool = False) -> dict:
    resolved = root.resolve()
    name = resolved.name or str(resolved)
    manifest = resolved / MANIFEST_PATH
    total, free = _usage(resolved)
    is_sandisk_name = "sandisk" in name.lower() or "闪迪" in name
    signals = {
        "name_contains_sandisk": is_sandisk_name,
        "has_manifest": manifest.exists(),
        "writable": _is_writable(resolved),
        "removable_hint": removable_hint,
    }
    return {
        "id": f"{platform.system().lower()}-{_slug(name)}",
        "name": name,
        "root_path": str(resolved),
        "platform": platform.system().lower() or "unknown",
        "is_sandisk_candidate": bool(is_sandisk_name or manifest.exists() or removable_hint),
        "has_manifest": signals["has_manifest"],
        "writable": signals["writable"],
        "total_bytes": total,
        "free_bytes": free,
        "signals": signals,
    }


def _macos_devices() -> list[dict]:
    volumes = Path("/Volumes")
    if not volumes.exists():
        return []
    devices = []
    for path in sorted(volumes.iterdir(), key=lambda item: item.name.lower()):
        if not path.is_dir():
            continue
        if path.name in MACOS_SYSTEM_VOLUMES:
            continue
        if path.resolve() == Path("/").resolve():
            continue
        devices.append(_device(path, removable_hint=True))
    return devices


def _windows_devices() -> list[dict]:
    devices = []
    for letter in string.ascii_uppercase:
        root = f"{letter}:\\"
        path = Path(root)
        if not path.exists():
            continue
        removable = _is_removable_windows(root)
        if removable or (path / MANIFEST_PATH).exists() or "sandisk" in letter.lower():
            devices.append(_device(path, removable_hint=removable))
    return devices


def _manifest_devices_under(paths: list[Path]) -> list[dict]:
    devices = []
    for root in paths:
        if not root.exists():
            continue
        for path in sorted(root.iterdir(), key=lambda item: item.name.lower()):
            if path.is_dir() and (path / MANIFEST_PATH).exists():
                devices.append(_device(path, removable_hint=True))
    return devices


def list_devices(extra_roots: list[str] | None = None) -> dict:
    system = platform.system().lower()
    if system == "darwin":
        devices = _macos_devices()
    elif system == "windows":
        devices = _windows_devices()
    else:
        candidates = [Path("/media"), Path("/mnt")]
        devices = _manifest_devices_under(candidates)

    for root in extra_roots or []:
        path = Path(root).expanduser()
        if path.exists() and path.is_dir():
            devices.append(_device(path, removable_hint=True))

    deduped = {}
    for device in devices:
        deduped[device["root_path"]] = device
    return {
        "status": "completed",
        "devices": sorted(deduped.values(), key=lambda item: (not item["is_sandisk_candidate"], item["name"])),
    }


def device_roots(extra_roots: list[str] | None = None) -> set[Path]:
    return {Path(device["root_path"]).resolve() for device in list_devices(extra_roots)["devices"]}
