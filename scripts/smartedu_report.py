from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

from smartedu_common import load_checkpoint, load_config, read_jsonl, representation_type_for_url, save_checkpoint


def latest_by_key(items: list[dict]) -> dict[str, dict]:
    latest: dict[str, dict] = {}
    for item in items:
        key = str(item.get("key") or item.get("resource_id") or "")
        if key:
            latest[key] = item
    return latest


def run(args: argparse.Namespace) -> None:
    config = load_config(args.config)
    manifest_events = read_jsonl(config.manifest_path)
    preview_events = read_jsonl(config.preview_path)
    error_events = read_jsonl(config.errors_path)
    checkpoint = load_checkpoint(config.checkpoint_path)
    legacy_indexed_events = [item for item in manifest_events if item.get("status") == "indexed"]
    indexed_events = legacy_indexed_events + preview_events
    real_manifest_events = [item for item in manifest_events if item.get("status") != "indexed"]
    manifest = list(latest_by_key(real_manifest_events).values())
    errors_by_key = latest_by_key(error_events)
    successful_keys = {
        str(item.get("key") or item.get("resource_id") or "")
        for item in manifest
        if item.get("status") != "failed"
    }
    checkpoint_failed = checkpoint.get("failed") or {}
    checkpoint_completed = checkpoint.get("completed") or {}
    checkpoint_has_state = config.checkpoint_path.exists() or bool(checkpoint.get("completed") or checkpoint_failed)
    if checkpoint_has_state:
        errors = [item for key, item in checkpoint_failed.items() if key not in checkpoint_completed]
    else:
        errors = [item for key, item in errors_by_key.items() if key not in successful_keys]
    status_counts = Counter(item.get("status", "unknown") for item in manifest)
    type_counts = Counter(item.get("resource_type_name", "unknown") for item in manifest)
    representation_counts = Counter(
        item.get("representation_type") or representation_type_for_url(str(item.get("download_url") or ""))
        for item in manifest
    )
    downloaded_size = sum(int(item.get("downloaded_size") or 0) for item in manifest)
    local_paths = [item.get("local_path") for item in manifest if item.get("local_path")]
    duplicate_paths = [path for path, count in Counter(local_paths).items() if count > 1]

    lesson_types: dict[str, set[str]] = defaultdict(set)
    for item in manifest:
        lesson_key = "|".join(
            [
                str(item.get("stage") or ""),
                str(item.get("subject") or ""),
                str(item.get("edition") or ""),
                str(item.get("textbook_generation") or ""),
                str(item.get("grade") or ""),
                str(item.get("volume") or ""),
                str(item.get("chapter") or ""),
                str(item.get("lesson") or ""),
            ]
        )
        lesson_types[lesson_key].add(str(item.get("resource_type_name") or ""))
    target_names = set(config.target_types.values())
    missing = {
        lesson: sorted(target_names - present)
        for lesson, present in lesson_types.items()
        if target_names - present
    }

    report = {
        "manifest_path": str(config.manifest_path),
        "preview_path": str(config.preview_path),
        "errors_path": str(config.errors_path),
        "manifest_events": len(manifest_events),
        "preview_events": len(preview_events),
        "legacy_indexed_events": len(legacy_indexed_events),
        "indexed_events": len(indexed_events),
        "error_events": len(error_events),
        "checkpoint_completed": len(checkpoint_completed),
        "checkpoint_failed": len(checkpoint_failed),
        "checkpoint_failed_unresolved": len(errors),
        "records": len(manifest),
        "errors": len(errors),
        "status_counts": dict(status_counts),
        "resource_type_counts": dict(type_counts),
        "representation_type_counts": dict(representation_counts),
        "downloaded_size_bytes": downloaded_size,
        "downloaded_size_mb": round(downloaded_size / 1024 / 1024, 2),
        "duplicate_local_paths": duplicate_paths[:50],
        "lessons_with_missing_resource_types": len(missing),
        "missing_examples": dict(list(missing.items())[:50]),
        "top_error_messages": dict(Counter(item.get("error", "") for item in errors).most_common(20)),
    }

    output_path = Path(args.output) if args.output else config.output_root / "report.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    if args.compact_errors:
        compact_errors(config.errors_path, errors)
        prune_resolved_checkpoint_failures(config.checkpoint_path, checkpoint)
    print(json.dumps(report, ensure_ascii=False, indent=2))


def compact_errors(path: Path, unresolved_errors: list[dict]) -> None:
    if not path.exists():
        return
    timestamp = time.strftime("%Y%m%d-%H%M%S", time.localtime())
    backup_path = path.with_suffix(path.suffix + f".bak-{timestamp}")
    path.replace(backup_path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for item in unresolved_errors:
            handle.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")
    tmp.replace(path)


def prune_resolved_checkpoint_failures(path: Path, checkpoint: dict) -> None:
    completed = checkpoint.get("completed") or {}
    failed = checkpoint.get("failed") or {}
    resolved = [key for key in failed if key in completed]
    if not resolved:
        return
    for key in resolved:
        failed.pop(key, None)
    checkpoint["failed"] = failed
    save_checkpoint(path, checkpoint)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Summarize SmartEdu crawl manifest and errors.")
    parser.add_argument("--config", default=None)
    parser.add_argument("--output", default=None)
    parser.add_argument("--compact-errors", action="store_true", help="Rewrite errors.jsonl with unresolved latest errors only.")
    return parser.parse_args()


if __name__ == "__main__":
    run(parse_args())
