from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import Counter
from urllib.parse import urlparse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig

from smartedu_common import (
    SmartEduHttpClient,
    append_jsonl,
    download_record,
    ensure_output_dirs,
    enumerate_records,
    load_config,
    now_iso,
    resolve_path,
)


def save_network_probe(config, network_requests: list[dict]) -> None:
    requests_path = config.probe_dir / "network_requests.jsonl"
    candidates_path = config.probe_dir / "candidate_responses.jsonl"
    headers_path = config.probe_dir / "request_headers_by_host.json"
    for path in (requests_path, candidates_path):
        if path.exists():
            path.unlink()

    headers_by_host = {}
    keywords = ("national_lesson", "teachingmaterials", "prepare_sub_type", "resource", "download", "document")
    for event in network_requests:
        append_jsonl(requests_path, event)
        url = event.get("url") or ""
        host = urlparse(url).netloc
        if event.get("event_type") == "request" and host and host not in headers_by_host:
            headers_by_host[host] = event.get("headers") or {}
        if event.get("event_type") == "response" and any(k in url for k in keywords):
            body = (event.get("body") or {}).get("text")
            append_jsonl(
                candidates_path,
                {
                    "url": url,
                    "status": event.get("status"),
                    "content_type": (event.get("headers") or {}).get("content-type"),
                    "body_preview": (body or "")[:2000],
                    "captured_at": now_iso(),
                },
            )
    with headers_path.open("w", encoding="utf-8") as handle:
        json.dump(headers_by_host, handle, ensure_ascii=False, indent=2)


async def crawl_ui_probe(args: argparse.Namespace, config) -> None:
    browser_config = BrowserConfig(
        headless=args.headless,
        use_persistent_context=True,
        user_data_dir=str(resolve_path(config.raw["state"]["profile_dir"])),
        viewport_width=int(config.raw["browser"]["viewport_width"]),
        viewport_height=int(config.raw["browser"]["viewport_height"]),
        ignore_https_errors=True,
        verbose=False,
    )
    run_config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        wait_until="networkidle",
        page_timeout=int(config.raw["browser"]["page_timeout_ms"]),
        delay_before_return_html=float(config.raw["browser"]["delay_before_return_html"]),
        scan_full_page=True,
        scroll_delay=0.2,
        capture_network_requests=True,
        capture_console_messages=True,
        verbose=False,
    )
    async with AsyncWebCrawler(config=browser_config) as crawler:
        result = await crawler.arun(args.url or config.raw["site"]["start_url"], config=run_config)
    save_network_probe(config, result.network_requests or [])
    summary = {
        "url": result.url,
        "success": result.success,
        "status_code": result.status_code,
        "network_events": len(result.network_requests or []),
        "console_messages": len(result.console_messages or []),
        "captured_at": now_iso(),
    }
    with (config.probe_dir / "ui_probe_summary.json").open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


async def static_probe(args: argparse.Namespace, config) -> None:
    async with SmartEduHttpClient(config) as client:
        records = await enumerate_records(client, config, limit_materials=args.limit_materials)
        counts = Counter(record["resource_type_name"] for record in records)
        preview = records[: args.preview_records]
        with (config.probe_dir / "records_preview.json").open("w", encoding="utf-8") as handle:
            json.dump(preview, handle, ensure_ascii=False, indent=2)
        summary = {
            "limit_materials": args.limit_materials,
            "record_count": len(records),
            "resource_type_counts": dict(counts),
            "captured_at": now_iso(),
        }
        with (config.probe_dir / "static_probe_summary.json").open("w", encoding="utf-8") as handle:
            json.dump(summary, handle, ensure_ascii=False, indent=2)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        if args.download_samples:
            for record in records[: args.download_samples]:
                try:
                    result = await download_record(client, config, record)
                    append_jsonl(config.manifest_path, result)
                    print(f"[OK] {result['resource_type_name']} {result['resource_title']} -> {result.get('local_path')}")
                except Exception as exc:  # noqa: BLE001
                    error = {"record": record, "error": repr(exc), "captured_at": now_iso()}
                    append_jsonl(config.errors_path, error)
                    print(f"[ERR] {record['resource_title']}: {exc}")


async def run(args: argparse.Namespace) -> None:
    config = load_config(args.config)
    ensure_output_dirs(config)
    if not args.skip_ui:
        await crawl_ui_probe(args, config)
    await static_probe(args, config)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Probe SmartEdu UI/API shape and sample course-package records.")
    parser.add_argument("--config", default=None)
    parser.add_argument("--url", default=None)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--skip-ui", action="store_true")
    parser.add_argument("--limit-materials", type=int, default=10)
    parser.add_argument("--preview-records", type=int, default=20)
    parser.add_argument("--download-samples", type=int, default=0)
    return parser.parse_args()


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    asyncio.run(run(parse_args()))
