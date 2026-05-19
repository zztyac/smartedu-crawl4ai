from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import Counter

from smartedu_common import (
    SmartEduHttpClient,
    append_jsonl,
    download_record,
    ensure_output_dirs,
    enumerate_record_batches,
    load_checkpoint,
    load_config,
    now_iso,
    save_checkpoint,
)


def log(args: argparse.Namespace, message: str) -> None:
    if not args.quiet:
        print(f"[{now_iso()}] {message}", flush=True)


async def process_record(args, config, client, checkpoint, lock, record):
    key = record["key"]
    if args.dry_run:
        result = {k: v for k, v in record.items() if k != "detail"}
        result.update({"status": "indexed", "captured_at": now_iso()})
        async with lock:
            append_jsonl(config.preview_path, result)
        return "indexed"
    if key in checkpoint["completed"] and not args.force:
        return "skipped_checkpoint"
    try:
        result = await download_record(client, config, record, overwrite=args.force)
        result["captured_at"] = now_iso()
        result_for_manifest = {k: v for k, v in result.items() if k != "detail"}
        async with lock:
            append_jsonl(config.manifest_path, result_for_manifest)
            checkpoint["completed"][key] = {
                "status": result.get("status"),
                "local_path": result.get("local_path"),
                "at": now_iso(),
                "representation_type": result.get("representation_type"),
            }
            checkpoint["failed"].pop(key, None)
            save_checkpoint(config.checkpoint_path, checkpoint)
        return result.get("status", "completed")
    except Exception as exc:  # noqa: BLE001
        error_text = repr(exc)
        error = {
            "key": key,
            "resource_id": record.get("resource_id"),
            "resource_title": record.get("resource_title"),
            "resource_type_name": record.get("resource_type_name"),
            "error": error_text,
            "hint": "auth_expired_or_missing" if "HTTP 401" in error_text else "",
            "captured_at": now_iso(),
        }
        async with lock:
            if key in checkpoint["completed"]:
                return "skipped_after_success"
            append_jsonl(config.errors_path, error)
            checkpoint["failed"][key] = error
            save_checkpoint(config.checkpoint_path, checkpoint)
        return "failed"


async def run(args: argparse.Namespace) -> None:
    args.log_every = max(1, int(args.log_every))
    config = load_config(args.config)
    ensure_output_dirs(config)
    if args.dry_run and not args.append_preview and config.preview_path.exists():
        config.preview_path.unlink()
    checkpoint = load_checkpoint(config.checkpoint_path)
    lock = asyncio.Lock()
    material_errors: list[dict] = []
    checkpoint_dirty = False
    log(args, f"SmartEdu crawl started. output={config.output_root}")
    log(
        args,
        "Checkpoint loaded: "
        f"completed={len(checkpoint.get('completed', {}))}, failed={len(checkpoint.get('failed', {}))}",
    )

    def progress(event: dict) -> None:
        nonlocal checkpoint_dirty
        stage = event.get("stage")
        if stage == "loading_materials":
            log(args, "Loading teaching material index...")
            return
        if stage == "materials_loaded":
            log(args, f"Teaching materials queued: {event.get('total_materials', 0)}")
            return
        if stage == "material_error":
            error = {
                "key": f"material:{event.get('material_id')}",
                "error_type": "material_enumeration",
                "material_id": event.get("material_id"),
                "material_title": event.get("material_title"),
                "material_index": event.get("material_index"),
                "error": event.get("error"),
                "captured_at": now_iso(),
            }
            material_errors.append(error)
            if not args.dry_run:
                checkpoint["failed"][error["key"]] = error
                checkpoint_dirty = True
            log(
                args,
                "Material enumerate failed "
                f"{event.get('completed')}/{event.get('total')} "
                f"id={event.get('material_id')} title={event.get('material_title')} "
                f"error={event.get('error')}",
            )
            return
        if stage == "material_done":
            if not args.dry_run and checkpoint["failed"].pop(f"material:{event.get('material_id')}", None):
                checkpoint_dirty = True
            completed = int(event.get("completed") or 0)
            total = int(event.get("total") or 0)
            if completed == 1 or completed == total or completed % args.log_every == 0:
                log(
                    args,
                    "Enumerated materials "
                    f"{completed}/{total}; target resources found={event.get('found_records', 0)}",
                )

    async with SmartEduHttpClient(config) as client:
        log(
            args,
            "Auth loaded: "
            f"access_token={'yes' if client.auth.access_token else 'no'}, "
            f"mac_key={'yes' if client.auth.mac_key else 'no'}",
        )
        allowed_types = {item.strip() for item in args.types.split(",") if item.strip()} if args.types else None
        if allowed_types:
            log(args, f"Type filter enabled: {sorted(allowed_types)}")
        if args.pending_only:
            log(args, "Pending-only mode: completed checkpoint records will be ignored before limits are applied.")
        if args.dry_run:
            preview_mode = "appending" if args.append_preview else "writing"
            log(
                args,
                f"Dry-run mode: {preview_mode} index records to {config.preview_path}; "
                "checkpoint will not be updated.",
            )
        else:
            log(args, f"Download concurrency={config.raw['crawler']['download_concurrency']}")
        semaphore = asyncio.Semaphore(int(config.raw["crawler"]["download_concurrency"]))
        counts: dict[str, int] = {}
        type_counts: Counter[str] = Counter()
        selected_total = 0
        seen_keys: set[str] = set()

        async def guarded(record):
            async with semaphore:
                status = await process_record(args, config, client, checkpoint, lock, record)
                counts[status] = counts.get(status, 0) + 1
                processed = sum(counts.values())
                if processed == 1 or processed % args.log_every == 0:
                    log(
                        args,
                        f"Processed resources {processed}/{selected_total} "
                        f"{json.dumps(counts, ensure_ascii=False)}",
                    )

        async for batch in enumerate_record_batches(
            client,
            config,
            limit_materials=args.limit_materials,
            progress_callback=progress,
        ):
            if allowed_types:
                batch = [
                    record
                    for record in batch
                    if record["resource_type_code"] in allowed_types or record["resource_type_name"] in allowed_types
                ]
            if args.pending_only and not args.force:
                completed = checkpoint.get("completed") or {}
                batch = [record for record in batch if record["key"] not in completed]
            deduped_batch = []
            for record in batch:
                key = record["key"]
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                deduped_batch.append(record)
            batch = deduped_batch
            if args.limit_resources:
                remaining = args.limit_resources - selected_total
                if remaining <= 0:
                    break
                batch = batch[:remaining]
            if not batch:
                continue
            selected_total += len(batch)
            type_counts.update(record["resource_type_name"] for record in batch)
            log(
                args,
                f"Selected batch resources={len(batch)} total_selected={selected_total} "
                f"{json.dumps(dict(type_counts), ensure_ascii=False)}",
            )
            await asyncio.gather(*(guarded(record) for record in batch))

        if material_errors or checkpoint_dirty:
            async with lock:
                for error in material_errors:
                    append_jsonl(config.errors_path, error)
                save_checkpoint(config.checkpoint_path, checkpoint)
            if material_errors:
                log(args, f"Material enumeration errors recorded: {len(material_errors)}")
        log(args, "SmartEdu crawl finished.")
        print(
            json.dumps(
                {
                    "total": selected_total,
                    "counts": counts,
                    "resource_type_counts": dict(type_counts),
                },
                ensure_ascii=False,
                indent=2,
            )
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Crawl and download SmartEdu course package resources.")
    parser.add_argument("--config", default=None)
    parser.add_argument("--limit-materials", type=int, default=None)
    parser.add_argument("--limit-resources", type=int, default=None)
    parser.add_argument("--types", default=None, help="Comma-separated resource code/name filter.")
    parser.add_argument("--dry-run", action="store_true", help="Index resources without downloading files.")
    parser.add_argument("--append-preview", action="store_true", help="Append dry-run records instead of replacing preview.jsonl.")
    parser.add_argument("--force", action="store_true", help="Ignore checkpoint and retry existing records.")
    parser.add_argument("--pending-only", action="store_true", help="Apply limits after removing completed checkpoint records.")
    parser.add_argument("--log-every", type=int, default=20, help="Print progress every N materials/resources.")
    parser.add_argument("--quiet", action="store_true", help="Only print final JSON summary.")
    return parser.parse_args()


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    asyncio.run(run(parse_args()))
