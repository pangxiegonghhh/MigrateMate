from __future__ import annotations

from collections import Counter, defaultdict
from difflib import SequenceMatcher
from itertools import combinations
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from storage import (
    duplicate_summary,
    get_scan_session,
    list_files,
    save_duplicate_analysis,
)


IMAGE_EXTENSIONS = [".svg", ".png", ".jpg", ".jpeg", ".webp", ".heic"]
NEAR_IMAGE_THRESHOLD = 0.82


def _role(index: int, duplicate_role: str) -> str:
    return "representative" if index == 0 else duplicate_role


def _group_items(items: list[dict], duplicate_role: str) -> list[dict]:
    ordered = sorted(items, key=lambda item: (item["path"], item["size_bytes"]))
    return [{**item, "role": _role(index, duplicate_role)} for index, item in enumerate(ordered)]


def _exact_groups(items: list[dict]) -> list[dict]:
    by_sha: dict[str, list[dict]] = defaultdict(list)
    for item in items:
        by_sha[item["sha256"]].append(item)

    groups = []
    for sha256, members in sorted(by_sha.items()):
        if len(members) < 2:
            continue
        group_items = _group_items(members, "duplicate")
        representative = group_items[0]
        duplicate_bytes = sum(item["size_bytes"] for item in group_items[1:])
        groups.append(
            {
                "group_id": f"exact:{sha256[:16]}",
                "group_type": "exact_sha256",
                "title": f"完全重复：{representative['name']} 等 {len(group_items)} 份",
                "reason": "sha256 完全一致，可确认内容级重复。",
                "representative_path": representative["path"],
                "member_count": len(group_items),
                "duplicate_bytes": duplicate_bytes,
                "similarity": 1.0,
                "threshold": 1.0,
                "items": group_items,
            }
        )
    return groups


def _strip_namespace(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _numeric(value: str | None) -> float | None:
    if not value:
        return None
    match = re.search(r"\d+(?:\.\d+)?", value)
    return float(match.group(0)) if match else None


def _normalize_text(value: str) -> str:
    value = re.sub(r"\d+", "#", value.lower())
    value = re.sub(r"[\s_\-]+", " ", value)
    return value.strip()


def _style_colors(value: str | None) -> list[str]:
    if not value:
        return []
    return re.findall(r"(?:fill|stroke)\s*:\s*([^;]+)", value, flags=re.IGNORECASE)


def _svg_features(item: dict, dataset_root: str) -> dict | None:
    path = Path(dataset_root) / item["path"]
    try:
        root = ET.fromstring(path.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, ET.ParseError):
        return None

    tags: Counter[str] = Counter()
    colors: set[str] = set()
    texts: list[str] = []

    for element in root.iter():
        tag = _strip_namespace(element.tag)
        tags[tag] += 1
        for attribute in ("fill", "stroke"):
            color = element.attrib.get(attribute)
            if color and color.lower() != "none":
                colors.add(color.strip().lower())
        for color in _style_colors(element.attrib.get("style")):
            if color and color.lower() != "none":
                colors.add(color.strip().lower())
        if element.text and element.text.strip():
            texts.append(_normalize_text(element.text))

    width = _numeric(root.attrib.get("width"))
    height = _numeric(root.attrib.get("height"))
    view_box = root.attrib.get("viewBox") or root.attrib.get("viewbox")
    if (width is None or height is None) and view_box:
        values = [_numeric(part) for part in view_box.split()]
        values = [value for value in values if value is not None]
        if len(values) == 4:
            width = width or values[2]
            height = height or values[3]

    return {
        "path": item["path"],
        "width": width or 0,
        "height": height or 0,
        "tags": tags,
        "colors": colors,
        "text": " ".join(texts),
        "name": _normalize_text(item["name"]),
    }


def _counter_similarity(left: Counter[str], right: Counter[str]) -> float:
    keys = set(left) | set(right)
    if not keys:
        return 1.0
    shared = sum(min(left[key], right[key]) for key in keys)
    total = sum(max(left[key], right[key]) for key in keys)
    return shared / total if total else 0.0


def _set_similarity(left: set[str], right: set[str]) -> float:
    if not left and not right:
        return 1.0
    return len(left & right) / len(left | right) if left or right else 0.0


def _dimension_similarity(left: dict, right: dict) -> float:
    if not left["width"] or not left["height"] or not right["width"] or not right["height"]:
        return 0.0
    width_delta = abs(left["width"] - right["width"]) / max(left["width"], right["width"])
    height_delta = abs(left["height"] - right["height"]) / max(left["height"], right["height"])
    return max(0.0, 1.0 - ((width_delta + height_delta) / 2 * 4))


def _text_similarity(left: str, right: str) -> float:
    if not left and not right:
        return 1.0
    return SequenceMatcher(None, left, right).ratio()


def _image_similarity(left: dict, right: dict) -> float:
    return round(
        (
            _dimension_similarity(left, right) * 0.20
            + _counter_similarity(left["tags"], right["tags"]) * 0.20
            + _set_similarity(left["colors"], right["colors"]) * 0.20
            + _text_similarity(left["text"], right["text"]) * 0.25
            + _text_similarity(left["name"], right["name"]) * 0.15
        ),
        4,
    )


def _connected_components(paths: list[str], pairs: list[tuple[str, str, float]]) -> list[list[str]]:
    parent = {path: path for path in paths}

    def find(path: str) -> str:
        while parent[path] != path:
            parent[path] = parent[parent[path]]
            path = parent[path]
        return path

    def union(left: str, right: str) -> None:
        left_root = find(left)
        right_root = find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for left, right, _score in pairs:
        union(left, right)

    grouped: dict[str, list[str]] = defaultdict(list)
    for path in paths:
        grouped[find(path)].append(path)
    return [sorted(component) for component in grouped.values() if len(component) > 1]


def _near_image_groups(items: list[dict], dataset_root: str) -> tuple[list[dict], int]:
    image_items = [item for item in items if item["extension"] in IMAGE_EXTENSIONS]
    features: dict[str, dict] = {}
    unsupported = 0

    for item in image_items:
        if item["extension"] != ".svg":
            unsupported += 1
            continue
        feature = _svg_features(item, dataset_root)
        if feature:
            features[item["path"]] = feature
        else:
            unsupported += 1

    pairs = []
    for left_path, right_path in combinations(sorted(features), 2):
        score = _image_similarity(features[left_path], features[right_path])
        if score >= NEAR_IMAGE_THRESHOLD:
            pairs.append((left_path, right_path, score))

    item_by_path = {item["path"]: item for item in image_items}
    groups = []
    for index, component in enumerate(_connected_components(list(features), pairs), start=1):
        component_scores = [
            score for left, right, score in pairs if left in component and right in component
        ]
        similarity = max(component_scores) if component_scores else NEAR_IMAGE_THRESHOLD
        group_items = _group_items([item_by_path[path] for path in component], "near_duplicate")
        representative = group_items[0]
        groups.append(
            {
                "group_id": f"near-image:{index:03d}",
                "group_type": "near_image",
                "title": f"近重图片：{representative['name']} 等 {len(group_items)} 张",
                "reason": "SVG 尺寸、图形结构、颜色和文本指纹高度相似。",
                "representative_path": representative["path"],
                "member_count": len(group_items),
                "duplicate_bytes": 0,
                "similarity": similarity,
                "threshold": NEAR_IMAGE_THRESHOLD,
                "items": group_items,
            }
        )

    return groups, unsupported


def analyze_duplicates(session_id: str | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return duplicate_summary(session_id)

    items = list_files(session["session_id"])
    exact_groups = _exact_groups(items)
    near_groups, unsupported_image_count = _near_image_groups(items, session["dataset_root"])
    policy = {
        "exact_strategy": "sha256",
        "near_image_strategy": "svg_structural_fingerprint",
        "near_image_threshold": NEAR_IMAGE_THRESHOLD,
        "image_extensions": IMAGE_EXTENSIONS,
    }
    analysis = {
        "session_id": session["session_id"],
        "status": "completed",
        "policy": policy,
        "unsupported_image_count": unsupported_image_count,
        "groups": exact_groups + near_groups,
    }
    return save_duplicate_analysis(session["session_id"], analysis)
