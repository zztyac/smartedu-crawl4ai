# Crawl4AI 使用指南

这份文档面向第一次使用 Crawl4AI 的开发者。目标是让你知道：

- Crawl4AI 适合解决什么问题
- 如何安装并跑通第一个爬取任务
- Python SDK、CLI、Docker API、MCP 分别怎么用
- Markdown、结构化抽取、深度爬取、批量爬取、动态页面、反爬、登录态分别怎么处理
- 什么时候该用 CSS/XPath/Regex，什么时候才需要 LLM

> 建议先从 Python SDK 开始。CLI 适合快速验证；Docker/API 适合服务化；MCP 适合把 Crawl4AI 接入 AI 编程工具。

---

## 1. Crawl4AI 是什么

Crawl4AI 是一个面向 AI/RAG/数据抽取场景的网页爬取与清洗工具。它不是只做 HTTP 请求的轻量爬虫，而是基于浏览器能力处理现代网页：

- 把网页转换成干净 Markdown
- 提取结构化 JSON
- 执行 JavaScript、点击、滚动、等待动态内容
- 批量爬取多个 URL
- 深度爬取整个站点的一部分
- 从 sitemap / Common Crawl 做 URL 发现
- 抓取链接、图片、截图、PDF、SSL 证书、网络请求、控制台日志
- 使用代理、持久登录态、stealth / undetected browser 应对复杂站点
- 通过 Docker 暴露本地 REST API 和 MCP 工具

官方文档入口：

- 文档首页：https://docs.crawl4ai.com/
- GitHub：https://github.com/unclecode/crawl4ai
- Quick Start：https://docs.crawl4ai.com/core/quickstart/
- API Reference：https://docs.crawl4ai.com/api/async-webcrawler/

---

## 2. 核心心智模型

Crawl4AI 的大部分用法围绕 4 类对象：

| 对象 | 作用 | 什么时候改 |
| --- | --- | --- |
| `AsyncWebCrawler` | 爬虫入口，管理浏览器和爬取生命周期 | 每个程序通常创建一个或少数几个 |
| `BrowserConfig` | 浏览器级配置，如 headless、浏览器类型、代理、UA、持久 profile | 需要改变浏览器环境时 |
| `CrawlerRunConfig` | 单次爬取配置，如缓存、JS、等待、抽取、截图、PDF | 每次爬不同页面或不同策略时 |
| `CrawlResult` | 单次结果，包含 HTML、Markdown、链接、媒体、抽取结果、错误信息等 | 读取结果和排错时 |

最常见模式：

```python
import asyncio
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode

async def main():
    browser_config = BrowserConfig(headless=True)
    run_config = CrawlerRunConfig(cache_mode=CacheMode.BYPASS)

    async with AsyncWebCrawler(config=browser_config) as crawler:
        result = await crawler.arun(
            url="https://example.com",
            config=run_config,
        )

        if result.success:
            print(result.markdown)
        else:
            print(result.error_message)

asyncio.run(main())
```

---

## 3. 安装

### 3.1 Windows PowerShell 推荐安装

```powershell
mkdir crawl4ai-demo
cd crawl4ai-demo

py -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install -U pip
pip install -U crawl4ai

crawl4ai-setup
crawl4ai-doctor
```

如果 PowerShell 不允许激活虚拟环境：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 3.2 macOS / Linux 推荐安装

```bash
mkdir crawl4ai-demo
cd crawl4ai-demo

python3 -m venv .venv
source .venv/bin/activate

python -m pip install -U pip
pip install -U crawl4ai

crawl4ai-setup
crawl4ai-doctor
```

### 3.3 可选安装项

只在你明确需要时安装这些额外依赖：

```bash
pip install "crawl4ai[torch]"
pip install "crawl4ai[transformer]"
pip install "crawl4ai[all]"
```

如果安装了模型相关能力，可以预下载模型：

```bash
crawl4ai-download-models
```

### 3.4 版本建议

官方 README 提到 `v0.8.6` 是安全修复版，替换了受供应链事件影响的 LLM 相关依赖。建议使用：

```bash
pip install -U crawl4ai
```

不要在新项目里固定旧版本，除非你有明确兼容性原因。

---

## 4. 第一个爬虫

创建 `quickstart.py`：

```python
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
```

运行：

```bash
python quickstart.py
```

如果能看到 `Example Domain` 的 Markdown，说明基础环境可用。

---

## 5. 读取 CrawlResult

`CrawlResult` 是你后续处理数据的主要入口。

常用字段：

| 字段 | 含义 |
| --- | --- |
| `result.success` | 是否成功 |
| `result.status_code` | HTTP 状态码 |
| `result.error_message` | 错误信息 |
| `result.html` | 原始 HTML |
| `result.cleaned_html` | 清洗后的 HTML |
| `result.markdown.raw_markdown` | 原始 Markdown |
| `result.markdown.fit_markdown` | 过滤后的核心 Markdown |
| `result.extracted_content` | 结构化抽取结果，通常是 JSON 字符串 |
| `result.links` | 内链/外链 |
| `result.media` | 图片、视频、音频等媒体 |
| `result.screenshot` | base64 截图 |
| `result.pdf` | PDF bytes |
| `result.downloaded_files` | 下载文件路径 |
| `result.ssl_certificate` | SSL 证书信息 |
| `result.network_requests` | 网络请求捕获结果 |
| `result.console_messages` | 浏览器 console 捕获结果 |

示例：

```python
if result.success:
    print("URL:", result.url)
    print("Status:", result.status_code)
    print("Raw HTML length:", len(result.html or ""))
    print("Cleaned HTML length:", len(result.cleaned_html or ""))
    print("Internal links:", len(result.links.get("internal", [])))
    print("External links:", len(result.links.get("external", [])))
else:
    print("Error:", result.error_message)
```

---

## 6. BrowserConfig 和 CrawlerRunConfig

### 6.1 BrowserConfig：浏览器怎么启动

适合配置：

- 是否 headless
- 浏览器类型
- 视口大小
- user agent
- 代理
- 持久浏览器 profile
- 是否接收下载
- stealth / undetected 相关能力

示例：

```python
from crawl4ai import BrowserConfig

browser_config = BrowserConfig(
    browser_type="chromium",
    headless=True,
    viewport_width=1280,
    viewport_height=720,
    user_agent="Mozilla/5.0 ...",
)
```

### 6.2 CrawlerRunConfig：这一次怎么爬

适合配置：

- 缓存策略
- CSS 选择范围
- JS 执行
- 等待条件
- 页面超时
- Markdown 生成器
- 抽取策略
- 截图/PDF
- robots.txt
- 链接和图片过滤

示例：

```python
from crawl4ai import CrawlerRunConfig, CacheMode

run_config = CrawlerRunConfig(
    cache_mode=CacheMode.BYPASS,
    wait_until="networkidle",
    page_timeout=30000,
    word_count_threshold=50,
    remove_overlay_elements=True,
)
```

---

## 7. 缓存策略

Crawl4AI 新版本推荐用 `CacheMode`，不要再用旧的 `bypass_cache` 等布尔参数。

| 模式 | 含义 |
| --- | --- |
| `CacheMode.ENABLED` | 正常读写缓存 |
| `CacheMode.DISABLED` | 完全不使用缓存 |
| `CacheMode.READ_ONLY` | 只读缓存，不写入 |
| `CacheMode.WRITE_ONLY` | 只写缓存，不读取 |
| `CacheMode.BYPASS` | 本次绕过缓存 |

常见选择：

```python
from crawl4ai import CrawlerRunConfig, CacheMode

# 开发调试：拿最新页面
fresh_config = CrawlerRunConfig(cache_mode=CacheMode.BYPASS)

# 大批量重复抓取：启用缓存
cached_config = CrawlerRunConfig(cache_mode=CacheMode.ENABLED)
```

---

## 8. CLI 用法

CLI 命令是 `crwl`，安装库后自动可用。

### 8.1 基础抓取

```bash
crwl https://example.com
```

### 8.2 输出 Markdown

```bash
crwl https://example.com -o markdown
```

### 8.3 输出 JSON 并绕过缓存

```bash
crwl https://example.com -o json -v --bypass-cache
```

### 8.4 查看示例

```bash
crwl --example
```

### 8.5 使用浏览器配置文件

`browser.yml`：

```yaml
headless: true
viewport_width: 1280
user_agent_mode: "random"
verbose: true
ignore_https_errors: true
```

运行：

```bash
crwl https://example.com -B browser.yml
```

### 8.6 使用爬取配置文件

`crawler.yml`：

```yaml
cache_mode: "bypass"
wait_until: "networkidle"
page_timeout: 30000
delay_before_return_html: 0.5
word_count_threshold: 100
scan_full_page: true
scroll_delay: 0.3
remove_overlay_elements: true
```

运行：

```bash
crwl https://example.com -C crawler.yml
```

### 8.7 CLI 适合什么

适合：

- 快速看某个页面能不能抓
- 快速调 Markdown 输出
- 用配置文件验证选择器和抽取策略

不适合：

- 复杂业务流程
- 大规模数据管道
- 需要复杂错误处理和重试的任务

这些场景用 Python SDK 更合适。

---

## 9. Markdown 生成

Crawl4AI 默认会把 HTML 转成 Markdown。AI/RAG 场景最常用。

### 9.1 原始 Markdown

```python
import asyncio
from crawl4ai import AsyncWebCrawler

async def main():
    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com")
        print(result.markdown.raw_markdown)

asyncio.run(main())
```

如果你的版本中 `result.markdown` 是字符串，可以用前面的 `markdown_text()` 兼容函数。

### 9.2 使用 DefaultMarkdownGenerator

```python
import asyncio
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig
from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator

async def main():
    config = CrawlerRunConfig(
        markdown_generator=DefaultMarkdownGenerator()
    )

    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com", config=config)
        print(result.markdown.raw_markdown)

asyncio.run(main())
```

### 9.3 Fit Markdown：只保留核心内容

Fit Markdown 是经过内容过滤后的 Markdown，适合 RAG、问答、总结。

常用过滤器：

- `PruningContentFilter`：按文本密度、链接密度、标签重要性裁剪
- `BM25ContentFilter`：按 query 相关性过滤

示例：

```python
import asyncio
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode
from crawl4ai.content_filter_strategy import PruningContentFilter
from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator

async def main():
    md_generator = DefaultMarkdownGenerator(
        content_filter=PruningContentFilter(
            threshold=0.45,
            threshold_type="fixed",
        )
    )

    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        markdown_generator=md_generator,
    )

    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://docs.python.org/3/", config=config)
        print(result.markdown.fit_markdown)

asyncio.run(main())
```

### 9.4 什么时候用 raw，什么时候用 fit

| 目标 | 推荐 |
| --- | --- |
| 存档完整页面 | `raw_markdown` |
| RAG 入库 | `fit_markdown` |
| 后续自己做清洗 | `raw_markdown` |
| 减少噪音和导航栏 | `fit_markdown` |
| 保留所有链接上下文 | `raw_markdown` 或 `markdown_with_citations` |

---

## 10. 内容选择

如果页面很大，或者你只关心一部分内容，优先限制抓取范围。

### 10.1 使用 css_selector

```python
import asyncio
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig

async def main():
    config = CrawlerRunConfig(
        css_selector="article"
    )

    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com/blog/post", config=config)
        print(result.cleaned_html)

asyncio.run(main())
```

### 10.2 使用 target_elements

`target_elements` 可以选择多个目标区域，同时保留页面上下文用于其他处理。

```python
config = CrawlerRunConfig(
    target_elements=["main", "article", ".content"]
)
```

### 10.3 排除不需要的内容

```python
config = CrawlerRunConfig(
    excluded_tags=["nav", "footer", "aside"],
    exclude_external_links=True,
    exclude_social_media_links=True,
    exclude_external_images=True,
)
```

### 10.4 处理 iframe 和 Shadow DOM

```python
config = CrawlerRunConfig(
    process_iframes=True,
    flatten_shadow_dom=True,
)
```

---

## 11. 结构化抽取：优先不用 LLM

如果页面结构稳定，比如商品卡片、文章列表、价格表、搜索结果，优先用 CSS/XPath/Regex。

原因：

- 快
- 便宜
- 可重复
- 不会“猜”
- 更适合大规模

---

## 12. CSS 抽取 JSON

适合 HTML 有稳定 class/id/结构的页面。

```python
import asyncio
import json
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode
from crawl4ai import JsonCssExtractionStrategy

async def main():
    schema = {
        "name": "ArticleList",
        "baseSelector": "article",
        "fields": [
            {
                "name": "title",
                "selector": "h2, h3",
                "type": "text",
            },
            {
                "name": "link",
                "selector": "a",
                "type": "attribute",
                "attribute": "href",
            },
            {
                "name": "summary",
                "selector": "p",
                "type": "text",
                "default": "",
            },
        ],
    }

    strategy = JsonCssExtractionStrategy(schema, verbose=True)
    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        extraction_strategy=strategy,
    )

    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com/blog", config=config)

        if not result.success:
            print(result.error_message)
            return

        data = json.loads(result.extracted_content)
        print(json.dumps(data, indent=2, ensure_ascii=False))

asyncio.run(main())
```

字段类型常用：

| type | 用途 |
| --- | --- |
| `text` | 提取文本 |
| `attribute` | 提取属性，如 `href`、`src` |
| `html` | 提取 HTML |
| `regex` | 从文本中按正则提取 |
| `list` | 提取列表 |
| `nested` | 提取单个嵌套对象 |
| `nested_list` | 提取多个嵌套对象 |

---

## 13. XPath 抽取 JSON

如果页面结构复杂，CSS selector 不方便表达，使用 XPath。

```python
import asyncio
import json
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig
from crawl4ai import JsonXPathExtractionStrategy

async def main():
    schema = {
        "name": "Rows",
        "baseSelector": "//tr",
        "fields": [
            {
                "name": "name",
                "selector": ".//td[1]",
                "type": "text",
            },
            {
                "name": "value",
                "selector": ".//td[2]",
                "type": "text",
            },
        ],
    }

    config = CrawlerRunConfig(
        extraction_strategy=JsonXPathExtractionStrategy(schema, verbose=True)
    )

    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com/table", config=config)
        data = json.loads(result.extracted_content)
        print(data)

asyncio.run(main())
```

---

## 14. Regex 抽取

适合从页面中提取邮箱、电话、URL、日期、价格、百分比、IP 等模式化文本。

```python
import asyncio
import json
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, RegexExtractionStrategy

async def main():
    strategy = RegexExtractionStrategy(
        pattern=(
            RegexExtractionStrategy.Email |
            RegexExtractionStrategy.PhoneUS |
            RegexExtractionStrategy.Url
        )
    )

    config = CrawlerRunConfig(extraction_strategy=strategy)

    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com/contact", config=config)

        if result.success:
            data = json.loads(result.extracted_content)
            print(json.dumps(data, indent=2, ensure_ascii=False))

asyncio.run(main())
```

自定义正则：

```python
strategy = RegexExtractionStrategy(
    custom={
        "usd_price": r"\$\s?\d{1,3}(?:,\d{3})*(?:\.\d{2})?"
    }
)
```

---

## 15. LLM 抽取

只有在这些情况考虑 LLM：

- 页面结构混乱
- 信息需要理解和重组
- 你要做摘要、分类、知识图谱
- CSS/XPath 无法稳定表达

不要把 LLM 当默认方案。大规模爬取时，LLM 成本和延迟会很明显。

### 15.1 LLM schema 抽取示例

```python
import asyncio
import json
import os
from pydantic import BaseModel, Field
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode, LLMConfig
from crawl4ai.extraction_strategy import LLMExtractionStrategy

class ProductInfo(BaseModel):
    name: str = Field(..., description="Product name")
    price: str | None = Field(None, description="Product price")
    features: list[str] = Field(default_factory=list)

async def main():
    llm_config = LLMConfig(
        provider="openai/gpt-4o-mini",
        api_token=os.getenv("OPENAI_API_KEY"),
    )

    strategy = LLMExtractionStrategy(
        llm_config=llm_config,
        schema=ProductInfo.model_json_schema(),
        extraction_type="schema",
        instruction="Extract product name, price, and key features from the page.",
    )

    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        extraction_strategy=strategy,
    )

    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com/product", config=config)
        print(result.extracted_content)

asyncio.run(main())
```

### 15.2 LLM provider

Crawl4AI 使用 provider 字符串配置模型，例如：

- `openai/gpt-4o-mini`
- `openai/gpt-4o`
- `anthropic/claude-...`
- `ollama/llama...`

不同版本对 LLM 依赖处理可能有差异，建议使用最新版并参考官方 LLM Strategies 文档。

### 15.3 LLM 抽取建议

- 先用 CSS/XPath/Regex 尝试
- LLM 用于低频、高价值、结构混乱页面
- 给 schema，不要只给自由文本 prompt
- 设置较低 temperature
- 对长页面启用 chunking
- 记录 token usage 和失败样本

---

## 16. 批量爬取 arun_many

适合你已经有一批 URL。

```python
import asyncio
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode

async def main():
    urls = [
        "https://example.com",
        "https://docs.crawl4ai.com",
        "https://github.com/unclecode/crawl4ai",
    ]

    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        stream=True,
    )

    async with AsyncWebCrawler() as crawler:
        async for result in await crawler.arun_many(urls, config=config):
            if result.success:
                print("[OK]", result.url)
            else:
                print("[ERR]", result.url, result.error_message)

asyncio.run(main())
```

### 16.1 非 streaming 模式

```python
config = CrawlerRunConfig(stream=False)
results = await crawler.arun_many(urls, config=config)

for result in results:
    print(result.url, result.success)
```

### 16.2 什么时候用 arun_many

用：

- URL 列表已知
- 想并发抓多个页面
- 每个 URL 独立

不用：

- 需要从一个入口递归发现 URL：用 deep crawling
- 需要先从 sitemap 找 URL：用 URL seeding
- 需要登录后一步步操作：用 session，通常不要并行

---

## 17. Deep Crawling 深度爬取

适合从一个入口开始，自动跟随页面链接。

### 17.1 BFS 示例

```python
import asyncio
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig
from crawl4ai.deep_crawling import BFSDeepCrawlStrategy
from crawl4ai.content_scraping_strategy import LXMLWebScrapingStrategy

async def main():
    config = CrawlerRunConfig(
        deep_crawl_strategy=BFSDeepCrawlStrategy(
            max_depth=2,
            max_pages=50,
            include_external=False,
        ),
        scraping_strategy=LXMLWebScrapingStrategy(),
        stream=False,
        verbose=True,
    )

    async with AsyncWebCrawler() as crawler:
        results = await crawler.arun("https://example.com", config=config)

        print(f"Crawled {len(results)} pages")
        for result in results[:10]:
            print(result.metadata.get("depth", 0), result.url)

asyncio.run(main())
```

### 17.2 策略选择

| 策略 | 适合 |
| --- | --- |
| `BFSDeepCrawlStrategy` | 广度优先，适合文档站、分类结构 |
| `DFSDeepCrawlStrategy` | 深度优先，适合沿路径探索 |
| `BestFirstCrawlingStrategy` | 按相关性优先，适合目标明确的主题爬取 |

### 17.3 限制爬取规模

一定设置：

```python
BFSDeepCrawlStrategy(
    max_depth=2,
    max_pages=100,
    include_external=False,
)
```

不要一开始就无限深度爬全站。

### 17.4 streaming 深度爬取

```python
config = CrawlerRunConfig(
    deep_crawl_strategy=BFSDeepCrawlStrategy(max_depth=2, max_pages=50),
    stream=True,
)

async with AsyncWebCrawler() as crawler:
    async for result in await crawler.arun("https://example.com", config=config):
        print(result.url)
```

---

## 18. Adaptive Crawling 自适应爬取

适合围绕一个问题收集足够信息，而不是盲目爬完整站。

```python
import asyncio
from crawl4ai import AsyncWebCrawler, AdaptiveCrawler

async def main():
    async with AsyncWebCrawler() as crawler:
        adaptive = AdaptiveCrawler(crawler)

        result = await adaptive.digest(
            start_url="https://docs.python.org/3/",
            query="async context managers",
        )

        adaptive.print_stats()

        pages = adaptive.get_relevant_content(top_k=5)
        for page in pages:
            print(page["score"], page["url"])

asyncio.run(main())
```

适合：

- 调研某个问题
- 从文档站找答案
- 想自动停止，减少无效爬取

不适合：

- 必须完整归档一个站
- 必须抓所有列表页
- 有严格 URL 清单

---

## 19. URL Seeding

URL Seeding 是“先发现 URL，再决定爬哪些”。它从 sitemap 和 Common Crawl 找 URL。

适合：

- 大站点
- 文档站
- 新闻站
- 电商站
- 想先按 URL / metadata 筛选

### 19.1 sitemap 发现 URL

```python
import asyncio
from crawl4ai import AsyncUrlSeeder, SeedingConfig

async def main():
    config = SeedingConfig(
        source="sitemap",
        pattern="*/docs/*",
        max_urls=100,
        extract_head=True,
    )

    async with AsyncUrlSeeder() as seeder:
        urls = await seeder.urls("example.com", config)

    for item in urls[:10]:
        print(item["url"])
        print(item.get("head_data", {}).get("title"))

asyncio.run(main())
```

### 19.2 sitemap + Common Crawl

```python
config = SeedingConfig(
    source="sitemap+cc",
    pattern="*/blog/*",
    max_urls=500,
)
```

### 19.3 按相关性筛选

```python
config = SeedingConfig(
    source="sitemap",
    extract_head=True,
    query="python async tutorial",
    scoring_method="bm25",
    score_threshold=0.3,
    max_urls=50,
)
```

### 19.4 Seeding + arun_many

```python
import asyncio
from crawl4ai import AsyncUrlSeeder, AsyncWebCrawler, SeedingConfig, CrawlerRunConfig

async def main():
    seed_config = SeedingConfig(
        source="sitemap",
        pattern="*/docs/*",
        max_urls=50,
    )

    async with AsyncUrlSeeder() as seeder:
        items = await seeder.urls("docs.example.com", seed_config)

    urls = [item["url"] for item in items if item["status"] in ("valid", "unknown")]

    run_config = CrawlerRunConfig(stream=True, only_text=True)

    async with AsyncWebCrawler() as crawler:
        async for result in await crawler.arun_many(urls, config=run_config):
            print(result.success, result.url)

asyncio.run(main())
```

---

## 20. 动态页面交互

现代网页常见问题：

- 首屏 HTML 没有数据
- 需要滚动触发加载
- 需要点击 Load More
- 需要等待接口返回
- 需要填表或搜索

### 20.1 执行 JavaScript

```python
config = CrawlerRunConfig(
    js_code="window.scrollTo(0, document.body.scrollHeight);"
)
```

多个 JS：

```python
config = CrawlerRunConfig(
    js_code=[
        "window.scrollTo(0, document.body.scrollHeight);",
        "document.querySelector('button.load-more')?.click();",
    ]
)
```

### 20.2 等待元素

```python
config = CrawlerRunConfig(
    wait_for="css:.results",
    page_timeout=60000,
)
```

### 20.3 滚动整页

```python
config = CrawlerRunConfig(
    scan_full_page=True,
    scroll_delay=0.3,
)
```

### 20.4 等待图片懒加载

```python
config = CrawlerRunConfig(
    wait_for_images=True,
    scan_full_page=True,
    scroll_delay=0.3,
)
```

---

## 21. Session Management

Session 用来复用同一个页面/上下文，适合多步流程。

注意：session 适合顺序流程，不适合并行任务。

```python
import asyncio
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig

async def main():
    session_id = "my-session"

    async with AsyncWebCrawler() as crawler:
        first = await crawler.arun(
            "https://example.com",
            config=CrawlerRunConfig(
                session_id=session_id,
                js_code="window.scrollTo(0, document.body.scrollHeight);",
            ),
        )

        second = await crawler.arun(
            "https://example.com/next",
            config=CrawlerRunConfig(
                session_id=session_id,
            ),
        )

        print(first.success, second.success)

asyncio.run(main())
```

---

## 22. 登录态和持久身份

有些站点需要登录，或者会根据浏览器身份判断是否真人。

常见方案：

1. `storage_state`：复用 cookies 和 localStorage
2. `use_persistent_context`：使用持久浏览器 profile
3. Managed Browser / BrowserProfiler：保留真实浏览器身份
4. hooks：在页面创建后执行登录流程

### 22.1 使用 storage_state 文件

```python
from crawl4ai import BrowserConfig

browser_config = BrowserConfig(
    headless=True,
    storage_state="my_storage.json",
)
```

### 22.2 使用持久 profile

```python
browser_config = BrowserConfig(
    use_persistent_context=True,
    user_data_dir="./browser-profile",
    headless=False,
)
```

第一次可用可视浏览器手动登录，之后复用 profile。

---

## 23. Hooks

Hooks 用于在爬取生命周期里插入自定义逻辑。

常见 hook：

- `on_browser_created`
- `on_page_context_created`
- `before_goto`
- `after_goto`
- `on_execution_started`
- `before_retrieve_html`
- `before_return_html`

适合：

- 登录
- 设置路由拦截
- 阻止图片/字体加载
- 注入 cookies/localStorage
- 设置 viewport

示例思路：

```python
async def on_page_context_created(page, context, **kwargs):
    await page.set_viewport_size({"width": 1440, "height": 900})
    await context.route("**/*.{png,jpg,jpeg,gif,webp}", lambda route: route.abort())
    return page
```

具体 hook 注册方式请以当前版本 API 为准；Docker API 出于安全原因默认限制用户提供 hooks。

---

## 24. C4A-Script

C4A-Script 是 Crawl4AI 提供的网页自动化 DSL。适合把交互流程写成更易读的脚本。

示例：

```text
GO https://duckduckgo.com
WAIT `input[name="q"]` 10
TYPE "Crawl4AI"
PRESS Enter
WAIT `.results` 5
```

适合：

- 非复杂逻辑的 UI 自动化
- 表单填写
- 点击流程
- 可视化编辑器生成脚本

如果你已经熟悉 Playwright/JavaScript，直接用 `js_code` 和 hooks 也可以。

---

## 25. 链接和媒体

### 25.1 读取链接

```python
if result.success:
    internal_links = result.links.get("internal", [])
    external_links = result.links.get("external", [])

    for link in internal_links[:10]:
        print(link.get("href"), link.get("text"))
```

### 25.2 过滤外部链接和社交链接

```python
config = CrawlerRunConfig(
    exclude_external_links=True,
    exclude_social_media_links=True,
)
```

### 25.3 读取媒体

```python
images = result.media.get("images", [])
for image in images[:10]:
    print(image.get("src"), image.get("alt"))
```

### 25.4 排除图片

```python
config = CrawlerRunConfig(
    exclude_external_images=True,
)
```

完全排除所有图片：

```python
config = CrawlerRunConfig(
    exclude_all_images=True,
)
```

---

## 26. 截图和 PDF

```python
import asyncio
from base64 import b64decode
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode

async def main():
    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        screenshot=True,
        pdf=True,
    )

    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com", config=config)

        if not result.success:
            print(result.error_message)
            return

        if result.screenshot:
            with open("page.png", "wb") as f:
                f.write(b64decode(result.screenshot))

        if result.pdf:
            with open("page.pdf", "wb") as f:
                f.write(result.pdf)

asyncio.run(main())
```

适合：

- 取证
- 调试页面实际渲染
- 归档页面视觉状态
- 处理长页面时导出 PDF

---

## 27. 文件下载

启用下载：

```python
from crawl4ai import BrowserConfig

browser_config = BrowserConfig(
    accept_downloads=True,
    downloads_path="./downloads",
)
```

触发下载通常需要 `js_code` 点击下载按钮：

```python
config = CrawlerRunConfig(
    js_code="document.querySelector('a.download')?.click();"
)
```

读取结果：

```python
print(result.downloaded_files)
```

---

## 28. 网络请求和 Console 捕获

适合调试 SPA、找 API、分析页面行为。

```python
import asyncio
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig

async def main():
    config = CrawlerRunConfig(
        capture_network_requests=True,
        capture_console_messages=True,
    )

    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com", config=config)

        for req in result.network_requests or []:
            print(req)

        for msg in result.console_messages or []:
            print(msg)

asyncio.run(main())
```

---

## 29. SSL 证书

```python
import asyncio
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode

async def main():
    config = CrawlerRunConfig(
        fetch_ssl_certificate=True,
        cache_mode=CacheMode.BYPASS,
    )

    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com", config=config)

        cert = result.ssl_certificate
        if cert:
            print(cert.issuer)
            print(cert.valid_until)
            print(cert.fingerprint)
            cert.to_json("certificate.json")
            cert.to_pem("certificate.pem")
            cert.to_der("certificate.der")

asyncio.run(main())
```

---

## 30. 本地 HTML、Raw HTML、PDF

### 30.1 本地文件

```python
result = await crawler.arun(
    url="file:///absolute/path/to/page.html",
    config=CrawlerRunConfig(cache_mode=CacheMode.BYPASS),
)
```

Windows 示例：

```python
result = await crawler.arun(
    url="file:///C:/Users/Administrator/Desktop/page.html",
    config=config,
)
```

### 30.2 Raw HTML

适合测试抽取 schema，不需要访问网络。

```python
html = """
<html>
  <body>
    <div class="item"><h2>Hello</h2></div>
  </body>
</html>
"""

result = await crawler.arun(
    url=f"raw://{html}",
    config=config,
)
```

### 30.3 PDF

Crawl4AI 有 PDF 专用策略，可处理在线或本地 PDF。适合把 PDF 内容并入同一套爬取/抽取管道。

---

## 31. 代理

官方文档推荐在 `CrawlerRunConfig.proxy_config` 中按请求配置代理，便于轮换。

```python
from crawl4ai import CrawlerRunConfig, ProxyConfig

config = CrawlerRunConfig(
    proxy_config=ProxyConfig(
        server="http://proxy.example.com:8080",
        username="user",
        password="pass",
    )
)
```

也可以用字符串：

```python
config = CrawlerRunConfig(
    proxy_config="http://user:pass@proxy.example.com:8080"
)
```

代理使用建议：

- 先确认普通网络能抓
- 再加代理
- 记录每个代理的失败率
- 遇到 403/429 做退避
- 不要无节制打目标站点

---

## 32. 反爬和 fallback

Crawl4AI 支持多层反爬处理：

- 普通 browser
- stealth mode
- undetected browser
- proxy escalation
- fallback fetch function

### 32.1 Stealth mode

```python
browser_config = BrowserConfig(
    enable_stealth=True,
    headless=False,
)
```

### 32.2 Undetected browser

适合 Cloudflare、DataDome、Akamai、PerimeterX 等更强检测场景。它比普通浏览器更慢，不建议默认启用。

### 32.3 选择顺序

| 保护强度 | 建议 |
| --- | --- |
| 无保护 | 普通 browser |
| 基础 webdriver 检测 | stealth |
| 强反爬 | undetected browser |
| IP 风控 | proxy + retry |
| CAPTCHA | 合规前提下人工/第三方处理 |

重要：不要把反爬能力用于违反目标网站条款或法律的采集。

---

## 33. Robots.txt 和合规

启用 robots.txt 检查：

```python
config = CrawlerRunConfig(
    check_robots_txt=True
)
```

合规建议：

- 遵守目标网站 Terms of Service
- 控制并发和频率
- 尊重 robots.txt
- 不抓取敏感个人信息
- 不绕过访问控制
- 不把登录后私有内容当公共数据
- 记录数据来源和抓取时间

---

## 34. Docker 自托管 API

如果你想把 Crawl4AI 当本地服务给其他程序调用，可以用 Docker。

### 34.1 启动

```bash
docker pull unclecode/crawl4ai:latest
docker run -d \
  -p 11235:11235 \
  --name crawl4ai \
  --shm-size=1g \
  unclecode/crawl4ai:latest
```

Windows PowerShell 单行：

```powershell
docker pull unclecode/crawl4ai:latest
docker run -d -p 11235:11235 --name crawl4ai --shm-size=1g unclecode/crawl4ai:latest
```

访问：

- Playground: http://localhost:11235/playground
- Dashboard: http://localhost:11235/dashboard
- MCP schema: http://localhost:11235/mcp/schema

停止：

```bash
docker stop crawl4ai
docker rm crawl4ai
```

### 34.2 带 LLM API Key

创建 `.llm.env`：

```env
OPENAI_API_KEY=sk-your-key
ANTHROPIC_API_KEY=your-anthropic-key
LLM_PROVIDER=openai/gpt-4o-mini
LLM_TEMPERATURE=0.2
```

启动：

```bash
docker run -d \
  -p 11235:11235 \
  --name crawl4ai \
  --env-file .llm.env \
  --shm-size=1g \
  unclecode/crawl4ai:latest
```

不要提交 `.llm.env` 到 git。

### 34.3 REST API 示例

```python
import requests

response = requests.post(
    "http://localhost:11235/crawl",
    json={
        "urls": ["https://example.com"],
        "priority": 10,
    },
    timeout=60,
)

print(response.status_code)
print(response.json())
```

常见 endpoint：

| Endpoint | 用途 |
| --- | --- |
| `POST /crawl` | 爬取 URL |
| `POST /crawl/stream` | streaming 爬取 |
| `POST /html` | 返回预处理 HTML |
| `POST /screenshot` | 截图 |
| `POST /pdf` | 导出 PDF |
| `POST /execute_js` | 执行 JS |
| `GET /health` | 健康检查 |
| `GET /schema` | 配置 schema |

---

## 35. MCP 集成

Docker 服务提供 MCP endpoint：

- SSE: `http://localhost:11235/mcp/sse`
- WebSocket: `ws://localhost:11235/mcp/ws`

可用工具包括：

- `md`
- `html`
- `screenshot`
- `pdf`
- `execute_js`
- `crawl`
- `ask`

Claude Code 示例：

```bash
claude mcp add --transport sse c4ai-sse http://localhost:11235/mcp/sse
claude mcp list
```

适合：

- 让 AI 编程助手直接抓网页文档
- 生成截图/PDF
- 调试网页内容
- 给 agent 提供实时外部网页上下文

---

## 36. 推荐项目结构

小项目：

```text
crawl4ai-demo/
  .venv/
  scripts/
    crawl_one.py
    crawl_many.py
    extract_articles.py
  outputs/
    markdown/
    json/
    screenshots/
  configs/
    browser.yml
    crawler.yml
  .env
```

生产项目：

```text
scraper/
  app/
    crawlers/
    extractors/
    pipelines/
    storage/
    config.py
  tests/
    fixtures/
    test_extractors.py
  outputs/
  logs/
  pyproject.toml
  README.md
```

建议：

- 把 URL 发现、爬取、抽取、保存分开
- 抽取 schema 放在独立文件
- 对抽取逻辑写测试
- 保存原始 HTML 或 Markdown 方便复查
- 失败样本单独记录

---

## 37. 常见任务方案

### 37.1 抓一个网页给 RAG

用：

- `arun()`
- `DefaultMarkdownGenerator`
- `PruningContentFilter` 或 `BM25ContentFilter`
- 保存 `fit_markdown`

### 37.2 抓一个文档站

用：

- URL Seeding 从 sitemap 找 URL
- `arun_many()` 批量抓
- `fit_markdown`
- 控制并发和缓存

### 37.3 抓商品列表

用：

- CSS/XPath schema
- `JsonCssExtractionStrategy`
- 必要时 `js_code` 等待动态内容
- 不建议一开始用 LLM

### 37.4 抓搜索结果或无限滚动页面

用：

- `js_code`
- `wait_for`
- `scan_full_page`
- virtual scroll 文档中的策略

### 37.5 登录后抓数据

用：

- 持久 profile
- `storage_state`
- session
- hooks

不要：

- 把账号密码硬编码
- 并行复用同一个 session

### 37.6 大规模抓取

用：

- URL Seeding 先筛 URL
- `arun_many(stream=True)`
- Dispatcher / rate limiting
- 缓存
- 分批保存
- 错误重试和断点续跑

---

## 38. 错误处理模板

```python
import asyncio
import json
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode

async def crawl_safe(crawler, url):
    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        page_timeout=60000,
        wait_until="networkidle",
    )

    try:
        result = await crawler.arun(url, config=config)
    except Exception as exc:
        return {
            "url": url,
            "success": False,
            "error": repr(exc),
        }

    if not result.success:
        return {
            "url": url,
            "success": False,
            "status_code": result.status_code,
            "error": result.error_message,
        }

    md = getattr(result.markdown, "raw_markdown", result.markdown)

    return {
        "url": result.url,
        "success": True,
        "status_code": result.status_code,
        "markdown": md,
    }

async def main():
    urls = ["https://example.com"]

    async with AsyncWebCrawler() as crawler:
        for url in urls:
            data = await crawl_safe(crawler, url)
            print(json.dumps(data, ensure_ascii=False)[:1000])

asyncio.run(main())
```

---

## 39. 排错清单

### 39.1 安装后运行失败

检查：

```bash
crawl4ai-doctor
crawl4ai-setup
```

常见原因：

- Playwright 浏览器没装好
- Python 版本太旧
- 系统缺依赖
- 虚拟环境没激活

### 39.2 页面为空

尝试：

```python
config = CrawlerRunConfig(
    wait_until="networkidle",
    wait_for="css:main",
    delay_before_return_html=2,
)
```

或者执行滚动：

```python
config = CrawlerRunConfig(
    scan_full_page=True,
    scroll_delay=0.5,
)
```

### 39.3 抽取结果为空

检查：

- `baseSelector` 是否能匹配
- 目标内容是否在 iframe 或 shadow DOM
- 页面是否需要 JS 渲染
- 是否需要等待元素
- 是否先用 `result.cleaned_html` 看实际 HTML

### 39.4 403 / 429

可能原因：

- robots.txt 或 ToS 不允许
- 请求太频繁
- IP 被限速
- 反爬挑战

可尝试：

- 降低并发
- 增加延迟
- 使用 `check_robots_txt=True`
- 使用代理
- 使用 stealth / undetected browser
- 确认你的采集合规

### 39.5 图片不完整

尝试：

```python
config = CrawlerRunConfig(
    wait_for_images=True,
    scan_full_page=True,
    scroll_delay=0.3,
)
```

### 39.6 PDF 或截图失败

尝试：

- 增加 `page_timeout`
- 使用 `scan_full_page`
- 增加 `scroll_delay`
- 先确认普通 HTML 能抓
- 对超长页面优先导出 PDF

---

## 40. 最佳实践

### 40.1 技术实践

- 先用最小脚本跑通 URL
- 先看 `cleaned_html` 再写 selector
- 结构化页面优先 CSS/XPath/Regex
- LLM 只用于语义复杂任务
- 大规模任务先 URL Seeding，再批量爬
- 一定设置 `max_pages`、`max_depth`
- 把失败 URL 和错误信息保存下来
- 保存原始结果，方便复查抽取 bug
- 对抽取 schema 写 fixture 测试
- 生产环境不要无限并发

### 40.2 数据质量实践

- 记录来源 URL
- 记录抓取时间
- 保存状态码
- 保存原始 Markdown 或 HTML
- 对 JSON 输出做 schema 校验
- 对 LLM 输出做二次校验
- 去重 URL 和内容 hash

### 40.3 合规实践

- 尊重 robots.txt
- 遵守网站条款
- 避免采集敏感个人信息
- 不绕过访问控制
- 控制速率
- 明确数据用途和保存期限

---

## 41. 决策表

| 任务 | 首选方案 |
| --- | --- |
| 抓单页 Markdown | `arun()` |
| 抓一批已知 URL | `arun_many()` |
| 从首页递归找页面 | Deep Crawling |
| 从 sitemap 找 URL | URL Seeding |
| 围绕问题找资料 | Adaptive Crawling |
| 抽商品/文章列表 | CSS/XPath extraction |
| 抽邮箱/电话/日期 | RegexExtractionStrategy |
| 抽语义复杂信息 | LLMExtractionStrategy |
| 页面需要点击/滚动 | `js_code` / C4A-Script |
| 登录后抓取 | persistent context / storage_state |
| 遇到基础反爬 | stealth mode |
| 遇到强反爬 | undetected browser + proxy |
| 给其他系统调用 | Docker REST API |
| 给 AI 工具调用 | MCP |

---

## 42. 完整示例：抓文档站并保存 Markdown

```python
import asyncio
import re
from pathlib import Path
from crawl4ai import AsyncUrlSeeder, AsyncWebCrawler
from crawl4ai import SeedingConfig, CrawlerRunConfig, CacheMode
from crawl4ai.content_filter_strategy import PruningContentFilter
from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator

OUTPUT_DIR = Path("outputs/docs")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def safe_filename(url: str) -> str:
    name = re.sub(r"^https?://", "", url)
    name = re.sub(r"[^a-zA-Z0-9._-]+", "_", name)
    return name[:180] + ".md"

def get_markdown(result):
    md = result.markdown
    if hasattr(md, "fit_markdown") and md.fit_markdown:
        return md.fit_markdown
    if hasattr(md, "raw_markdown"):
        return md.raw_markdown
    return md or ""

async def discover_urls(domain: str):
    seed_config = SeedingConfig(
        source="sitemap",
        pattern="*/docs/*",
        extract_head=True,
        max_urls=100,
    )

    async with AsyncUrlSeeder() as seeder:
        items = await seeder.urls(domain, seed_config)

    return [
        item["url"]
        for item in items
        if item.get("status") in ("valid", "unknown")
    ]

async def crawl_docs(urls: list[str]):
    md_generator = DefaultMarkdownGenerator(
        content_filter=PruningContentFilter(threshold=0.45)
    )

    run_config = CrawlerRunConfig(
        cache_mode=CacheMode.ENABLED,
        markdown_generator=md_generator,
        stream=True,
        page_timeout=60000,
        remove_overlay_elements=True,
    )

    async with AsyncWebCrawler() as crawler:
        async for result in await crawler.arun_many(urls, config=run_config):
            if not result.success:
                print("[ERR]", result.url, result.error_message)
                continue

            content = get_markdown(result)
            path = OUTPUT_DIR / safe_filename(result.url)
            path.write_text(content, encoding="utf-8")
            print("[OK]", result.url, "->", path)

async def main():
    urls = await discover_urls("docs.crawl4ai.com")
    print("Discovered:", len(urls))
    await crawl_docs(urls)

if __name__ == "__main__":
    asyncio.run(main())
```

---

## 43. 完整示例：抽取文章列表为 JSON

```python
import asyncio
import json
from pathlib import Path
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode, JsonCssExtractionStrategy

async def main():
    schema = {
        "name": "Articles",
        "baseSelector": "article",
        "fields": [
            {"name": "title", "selector": "h1,h2,h3", "type": "text"},
            {"name": "url", "selector": "a", "type": "attribute", "attribute": "href"},
            {"name": "summary", "selector": "p", "type": "text", "default": ""},
        ],
    }

    strategy = JsonCssExtractionStrategy(schema, verbose=True)

    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        wait_until="networkidle",
        extraction_strategy=strategy,
    )

    async with AsyncWebCrawler() as crawler:
        result = await crawler.arun("https://example.com/blog", config=config)

    if not result.success:
        raise RuntimeError(result.error_message)

    data = json.loads(result.extracted_content)

    Path("outputs").mkdir(exist_ok=True)
    Path("outputs/articles.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Saved {len(data)} articles")

if __name__ == "__main__":
    asyncio.run(main())
```

---

## 44. 学习路线

第一阶段：

1. 安装
2. 跑通 `arun()`
3. 读取 Markdown
4. 读取 links/media

第二阶段：

1. 学 `CrawlerRunConfig`
2. 学缓存
3. 学 CSS 选择器
4. 学 Markdown filter

第三阶段：

1. CSS/XPath 抽取
2. Regex 抽取
3. `arun_many()`
4. 错误处理和保存结果

第四阶段：

1. Deep Crawling
2. URL Seeding
3. Adaptive Crawling
4. Dispatcher / rate limit

第五阶段：

1. 登录态
2. hooks
3. C4A-Script
4. proxy / stealth / undetected
5. Docker API / MCP

---

## 45. 参考链接

- 官方首页：https://docs.crawl4ai.com/
- 安装：https://docs.crawl4ai.com/core/installation/
- Quick Start：https://docs.crawl4ai.com/core/quickstart/
- CLI：https://docs.crawl4ai.com/core/cli/
- Simple Crawling：https://docs.crawl4ai.com/core/simple-crawling/
- Deep Crawling：https://docs.crawl4ai.com/core/deep-crawling/
- Adaptive Crawling：https://docs.crawl4ai.com/core/adaptive-crawling/
- URL Seeding：https://docs.crawl4ai.com/core/url-seeding/
- Markdown：https://docs.crawl4ai.com/core/markdown-generation/
- Fit Markdown：https://docs.crawl4ai.com/core/fit-markdown/
- Page Interaction：https://docs.crawl4ai.com/core/page-interaction/
- Content Selection：https://docs.crawl4ai.com/core/content-selection/
- Cache Modes：https://docs.crawl4ai.com/core/cache-modes/
- Link & Media：https://docs.crawl4ai.com/core/link-media/
- Advanced Features：https://docs.crawl4ai.com/advanced/advanced-features/
- Proxy & Security：https://docs.crawl4ai.com/advanced/proxy-security/
- Anti-Bot & Fallback：https://docs.crawl4ai.com/advanced/anti-bot-and-fallback/
- Session Management：https://docs.crawl4ai.com/advanced/session-management/
- Multi-URL Crawling：https://docs.crawl4ai.com/advanced/multi-url-crawling/
- LLM-Free Extraction：https://docs.crawl4ai.com/extraction/no-llm-strategies/
- LLM Extraction：https://docs.crawl4ai.com/extraction/llm-strategies/
- API: AsyncWebCrawler：https://docs.crawl4ai.com/api/async-webcrawler/
- API: arun：https://docs.crawl4ai.com/api/arun/
- API: arun_many：https://docs.crawl4ai.com/api/arun_many/
- API: CrawlResult：https://docs.crawl4ai.com/api/crawl-result/
- Self Hosting：https://docs.crawl4ai.com/core/self-hosting/
- GitHub：https://github.com/unclecode/crawl4ai

