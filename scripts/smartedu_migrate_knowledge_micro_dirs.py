from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

from smartedu_common import (
    classified_dir,
    load_checkpoint,
    load_config,
    now_iso,
    safe_name,
    save_checkpoint,
)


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
    backup_path = path.with_suffix(path.suffix + f".knowledge-migration-{now_iso().replace(':', '')}")
    shutil.copy2(path, backup_path)
    return backup_path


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


def read_detail(path_value: str | None) -> dict[str, Any] | None:
    if not path_value:
        return None
    path = Path(path_value)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None


def split_chapter(value: Any) -> list[str]:
    if isinstance(value, list):
        return [safe_name(part, "未分章节") for part in value if str(part or "").strip()]
    text = str(value or "")
    return [safe_name(part, "未分章节") for part in text.split(" / ") if part.strip()]


def knowledge_update_from_detail(row: dict[str, Any]) -> dict[str, Any] | None:
    detail = read_detail(row.get("detail_json_path"))
    if not detail:
        return None
    custom = detail.get("custom_properties") or {}
    lesson_info = custom.get("lesson_info") or {}
    is_knowledge = (
        custom.get("knowledge_mark") is True
        or lesson_info.get("resource_type_code") == "knowledge_micro_lesson_package"
        or any(
            tag.get("tag_dimension_id") == "bklx" and tag.get("tag_name") == "知识点微课"
            for tag in lesson_info.get("tag_list") or []
        )
    )
    if not is_knowledge:
        return None

    chapter_parts = split_chapter(row.get("chapter_parts") or row.get("chapter"))
    if chapter_parts == ["未分章节"] and row.get("lesson"):
        chapter_parts = [safe_name(row["lesson"], "未分章节")]
    lesson_title = safe_name(lesson_info.get("title") or row.get("resource_title") or row.get("lesson"), "未命名课时")
    return {
        "chapter": " / ".join(chapter_parts),
        "chapter_parts": chapter_parts,
        "lesson": lesson_title,
        "package_type": "知识点微课包",
    }


def run(args: argparse.Namespace) -> None:
    config = load_config(args.config)
    rows = read_jsonl(config.manifest_path)
    checkpoint = load_checkpoint(config.checkpoint_path)
    latest_by_key: dict[str, dict[str, Any]] = {}
    stats: dict[str, Any] = {
        "manifest_rows": len(rows),
        "knowledge_rows": 0,
        "updated_rows": 0,
        "local_path_planned_or_moved": 0,
        "detail_path_planned_or_moved": 0,
    }

    migrated_rows: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        if args.limit and index > args.limit:
            migrated_rows.append(row)
            continue
        updated = dict(row)
        knowledge = knowledge_update_from_detail(updated)
        if not knowledge:
            migrated_rows.append(updated)
            key = str(updated.get("key") or "")
            if key:
                latest_by_key[key] = updated
            continue

        stats["knowledge_rows"] += 1
        updated.update(knowledge)
        if updated != row:
            stats["updated_rows"] += 1

        local_destination = str(classified_dir(config.output_root, updated) / Path(str(updated.get("local_path"))).name)
        moved, status = migrate_file(updated.get("local_path"), local_destination, args.dry_run)
        stats[status] = stats.get(status, 0) + 1
        if status in {"planned", "moved", "destination_exists"}:
            updated["local_path"] = local_destination
        if moved:
            stats["local_path_planned_or_moved"] += 1

        detail_path = updated.get("detail_json_path")
        detail_destination = str(classified_dir(config.output_root, updated) / Path(str(detail_path)).name) if detail_path else None
        detail_moved, detail_status = migrate_file(detail_path, detail_destination, args.dry_run)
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
            for field in ("local_path", "package_type", "chapter", "chapter_parts", "lesson"):
                if latest.get(field):
                    completed[field] = latest[field]
        save_checkpoint(config.checkpoint_path, checkpoint)
        stats["removed_empty_dirs"] = prune_empty_dirs(config.output_root)
        stats["manifest_backup"] = str(manifest_backup) if manifest_backup else ""
        stats["checkpoint_backup"] = str(checkpoint_backup) if checkpoint_backup else ""
    else:
        stats["dry_run"] = True

    print(json.dumps(stats, ensure_ascii=False, indent=2))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Move SmartEdu knowledge micro package records under 知识点微课包 directories."
    )
    parser.add_argument("--config", default=None)
    parser.add_argument("--apply", action="store_true", help="Actually move files and rewrite manifest/checkpoint.")
    parser.add_argument("--limit", type=int, default=None, help="Limit manifest rows for a small migration test.")
    args = parser.parse_args()
    args.dry_run = not args.apply
    return args


if __name__ == "__main__":
    run(parse_args())
