import asyncio
from crawl4ai import AsyncWebCrawler

def markdown_text(result):
    """兼容不同版本中 result.markdown 的字符串/对象形式。"""
    md = result.markdown
    return getattr(md, "raw_markdown", md)

async def main():
    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com")

        if result.success:
            print(markdown_text(result)[:1000])
        else:
            print("Crawl failed:", result.error_message)

if __name__ == "__main__":
    asyncio.run(main())