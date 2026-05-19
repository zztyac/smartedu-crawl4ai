from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path

from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig

from smartedu_common import ensure_output_dirs, load_config, resolve_path


async def run(args: argparse.Namespace) -> None:
    config = load_config(args.config)
    ensure_output_dirs(config)
    profile_dir = resolve_path(args.profile_dir or config.raw["state"]["profile_dir"])
    storage_state = resolve_path(args.storage_state or config.raw["state"]["storage_state"])
    page_holder = {}

    async def capture_page(page, context, **_kwargs):
        page_holder["page"] = page
        page_holder["context"] = context
        return page

    browser_config = BrowserConfig(
        headless=args.headless,
        use_persistent_context=True,
        user_data_dir=str(profile_dir),
        viewport_width=int(config.raw["browser"]["viewport_width"]),
        viewport_height=int(config.raw["browser"]["viewport_height"]),
        ignore_https_errors=True,
        verbose=True,
    )
    run_config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        wait_until="networkidle",
        page_timeout=int(config.raw["browser"]["page_timeout_ms"]),
        delay_before_return_html=float(config.raw["browser"]["delay_before_return_html"]),
        capture_network_requests=False,
        capture_console_messages=False,
        verbose=True,
    )

    async with AsyncWebCrawler(config=browser_config) as crawler:
        crawler.crawler_strategy.set_hook("on_page_context_created", capture_page)
        result = await crawler.arun(args.url or config.raw["site"]["start_url"], config=run_config)
        print(f"Opened: {result.url} success={result.success} status={result.status_code}")
        print("请在打开的浏览器里完成登录，并进入课程教学页。完成后回到终端按 Enter。")
        if not args.no_input:
            await asyncio.to_thread(input)
        context = page_holder.get("context")
        if context:
            storage_state.parent.mkdir(parents=True, exist_ok=True)
            await context.storage_state(path=str(storage_state))
            print(f"Saved storage state: {storage_state}")
        else:
            print("Warning: did not capture browser context; persistent profile is still kept on disk.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Open SmartEdu with a persistent Crawl4AI browser profile.")
    parser.add_argument("--config", default=None)
    parser.add_argument("--url", default=None)
    parser.add_argument("--profile-dir", default=None)
    parser.add_argument("--storage-state", default=None)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--no-input", action="store_true", help="Do not wait for Enter after opening the page.")
    return parser.parse_args()


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    asyncio.run(run(parse_args()))
