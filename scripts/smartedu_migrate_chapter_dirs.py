from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

from smartedu_common import classified_dir, load_checkpoint, load_config, now_iso, save_checkpoint


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    tmp.replace(path)


def backup(path: Path) -> Path | None:
    if not path.exists():
        return None
    backup_path = path.with_suffix(path.suffix + f".chapter-migration-{now_iso().replace(':', '')}")
    shutil.copy2(path, backup_path)
    return backup_path


def split_path_text(value: str) -> list[str]:
    return [part.strip() for part in value.split(" / ") if part.strip()]


def normalize_chapter(record: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    chapter = str(record.get("chapter") or "")
    parts = split_path_text(chapter) or ["未分章节"]
    lesson_group = str(record.get("lesson_group") or "").strip()
    if lesson_group:
        parts.extend(split_path_text(lesson_group))
    updated = dict(record)
    updated["chapter"] = " / ".join(parts)
    updated["chapter_parts"] = parts
    updated.pop("lesson_group", None)
    return updated, updated != record


def planned_path(record: dict[str, Any], path_value: str | None, output_root: Path) -> str | None:
    if not path_value:
        return None
    source = Path(path_value)
    return str(classified_dir(output_root, record) / source.name)


def migrate_file(source_value: str | None, destination_value: str | None, dry_run: bool) -> tuple[bool, str]:
    if not source_value or not destination_value:
        return False, "empty"
    source = Path(source_value)
    destination = Path(destination_value)
    if source == destination:
        return False, "already_correct"
    if destination.exists() and destination.stat().st_size > 0:
        return False, "destination_exists"
    if not source.exists():
        return False, "source_missing"
    if dry_run:
        return True, "planned"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(destination))
    return True, "moved"


def prune_empty_dirs(root: Path) -> int:
    removed = 0
    for _ in range(10):
        batch = 0
        dirs = [path for path in root.rglob("*") if path.is_dir()]
        for path in sorted(dirs, key=lambda item: len(item.parts), reverse=True):
            try:
                if not any(path.iterdir()):
                    path.rmdir()
                    removed += 1
                    batch += 1
            except OSError:
                continue
        if batch == 0:
            break
    return removed


def run(args: argparse.Namespace) -> None:
    config = load_config(args.config)
    rows = read_jsonl(config.manifest_path)
    checkpoint = load_checkpoint(config.checkpoint_path)
    latest_by_key: dict[str, dict[str, Any]] = {}
    stats: dict[str, Any] = {
        "manifest_rows": len(rows),
        "normalized_rows": 0,
        "local_path_planned_or_moved": 0,
        "detail_path_planned_or_moved": 0,
    }

    migrated_rows: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        if args.limit and index > args.limit:
            migrated_rows.append(row)
            continue
        updated, changed = normalize_chapter(row)
        if changed:
            stats["normalized_rows"] += 1

        local_destination = planned_path(updated, updated.get("local_path"), config.output_root)
        moved, status = migrate_file(updated.get("local_path"), local_destination, args.dry_run)
        stats[status] = stats.get(status, 0) + 1
        if local_destination and status in {"planned", "moved", "destination_exists"}:
            updated["local_path"] = local_destination
        if moved:
            stats["local_path_planned_or_moved"] += 1

        detail_destination = planned_path(updated, updated.get("detail_json_path"), config.output_root)
        detail_moved, detail_status = migrate_file(updated.get("detail_json_path"), detail_destination, args.dry_run)
        stats[f"detail_{detail_status}"] = stats.get(f"detail_{detail_status}", 0) + 1
        if detail_destination and detail_status in {"planned", "moved", "destination_exists"}:
            updated["detail_json_path"] = detail_destination
        if detail_moved:
            stats["detail_path_planned_or_moved"] += 1

        key = str(updated.get("key") or "")
        if key:
            latest_by_key[key] = updated
        migrated_rows.append(updated)

    if not args.dry_run:
        manifest_backup = backup(config.manifest_path)
        checkpoint_backup = backup(config.checkpoint_path)
        write_jsonl(config.manifest_path, migrated_rows)
        for key, completed in (checkpoint.get("completed") or {}).items():
            latest = latest_by_key.get(key)
            if not latest:
                continue
            if latest.get("local_path"):
                completed["local_path"] = latest["local_path"]
            if latest.get("lesson_group"):
                completed["lesson_group"] = latest["lesson_group"]
        save_checkpoint(config.checkpoint_path, checkpoint)
        stats["removed_empty_dirs"] = prune_empty_dirs(config.output_root)
        stats["manifest_backup"] = str(manifest_backup) if manifest_backup else ""
        stats["checkpoint_backup"] = str(checkpoint_backup) if checkpoint_backup else ""
    else:
        stats["dry_run"] = True

    print(json.dumps(stats, ensure_ascii=False, indent=2))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Split combined SmartEdu chapter names into nested chapter directories."
    )
    parser.add_argument("--config", default=None)
    parser.add_argument("--apply", action="store_true", help="Actually move files and rewrite manifest/checkpoint.")
    parser.add_argument("--limit", type=int, default=None, help="Limit manifest rows for a small migration test.")
    args = parser.parse_args()
    args.dry_run = not args.apply
    return args


if __name__ == "__main__":
    run(parse_args())
