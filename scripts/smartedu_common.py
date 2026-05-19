from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import mimetypes
import os
import random
import re
import string
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, AsyncIterator, Callable, Iterable
from urllib.parse import urlparse

import aiohttp
import yaml
from yarl import URL


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "smartedu.yaml"

TAG_DIMENSIONS = {
    "zxxxd": "stage",
    "zxxxk": "subject",
    "zxxbb": "edition",
    "zxxxjjc": "textbook_generation",
    "zxxnj": "grade",
    "zxxcc": "volume",
}

TAG_DEFAULTS = {
    "stage": "未知学段",
    "subject": "未知学科",
    "edition": "未知版本",
    "textbook_generation": "未标注新旧教材",
    "grade": "未知年级",
    "volume": "未知册次",
}

INVALID_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
URL_RE = re.compile(r"https?://[^\s\"'<>\\]+")
PRIVATE_NDR_RE = re.compile(r"https://r\d+-ndr-private\.ykt\.cbern\.com\.cn/", re.IGNORECASE)


@dataclass(frozen=True)
class SmartEduConfig:
    raw: dict[str, Any]
    path: Path

    @property
    def output_root(self) -> Path:
        return resolve_path(self.raw["output"]["root_dir"])

    @property
    def manifest_path(self) -> Path:
        return self.output_root / self.raw["output"]["manifest"]

    @property
    def preview_path(self) -> Path:
        return self.output_root / self.raw["output"].get("preview", "preview.jsonl")

    @property
    def errors_path(self) -> Path:
        return self.output_root / self.raw["output"]["errors"]

    @property
    def checkpoint_path(self) -> Path:
        return self.output_root / self.raw["output"]["checkpoint"]

    @property
    def probe_dir(self) -> Path:
        return self.output_root / self.raw["output"]["probe_dir"]

    @property
    def target_types(self) -> dict[str, str]:
        return dict(self.raw["resources"]["types"])

    @property
    def headers(self) -> dict[str, str]:
        return {
            "Accept": "application/json, text/plain, */*",
            "Origin": self.raw["site"]["base_url"],
            "Referer": self.raw["site"]["base_url"] + "/",
            "User-Agent": self.raw["crawler"]["user_agent"],
        }

    @property
    def app_id(self) -> str:
        return str(self.raw.get("auth", {}).get("sdp_app_id") or "e5649925-441d-4a53-b525-51a2f1c4e0a8")


@dataclass
class SmartEduAuth:
    access_token: str = ""
    mac_key: str = ""
    diff_ms: int = 0

    @property
    def enabled(self) -> bool:
        return bool(self.access_token and self.mac_key)

    def authorization(self, url: str, method: str = "GET") -> str:
        parsed = urlparse(url)
        request_uri = parsed.path + (f"?{parsed.query}" if parsed.query else "")
        nonce = f"{int(time.time() * 1000) + self.diff_ms}:{random_token(8)}"
        mac_payload = "\n".join([nonce, method.upper(), request_uri, parsed.netloc, ""])
        digest = hmac.new(self.mac_key.encode("utf-8"), mac_payload.encode("utf-8"), hashlib.sha256).digest()
        mac = base64.b64encode(digest).decode("ascii")
        return f'MAC id="{self.access_token}",nonce="{nonce}",mac="{mac}"'


class NonRetryableHTTPError(RuntimeError):
    def __init__(self, status: int, url: str):
        self.status = status
        self.url = url
        super().__init__(f"HTTP {status} for {url}")


def resolve_path(value: str | os.PathLike[str]) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def load_config(path: str | os.PathLike[str] | None = None) -> SmartEduConfig:
    config_path = resolve_path(path or DEFAULT_CONFIG_PATH)
    with config_path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    return SmartEduConfig(raw=raw, path=config_path)


def ensure_output_dirs(config: SmartEduConfig) -> None:
    config.output_root.mkdir(parents=True, exist_ok=True)
    config.probe_dir.mkdir(parents=True, exist_ok=True)
    resolve_path(config.raw["state"]["profile_dir"]).mkdir(parents=True, exist_ok=True)
    resolve_path(config.raw["state"]["storage_state"]).parent.mkdir(parents=True, exist_ok=True)


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime())


def random_token(length: int = 8) -> str:
    alphabet = string.digits + string.ascii_uppercase
    return "".join(random.choice(alphabet) for _ in range(length))


def safe_name(value: Any, fallback: str = "未命名", max_length: int = 120) -> str:
    text = str(value or "").strip() or fallback
    text = INVALID_FILENAME_RE.sub("_", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    if not text:
        text = fallback
    return text[:max_length].rstrip(" .") or fallback


def title_of(item: dict[str, Any] | None, fallback: str = "未命名") -> str:
    if not item:
        return fallback
    global_title = item.get("global_title")
    if isinstance(global_title, dict):
        for key in ("zh-CN", "zh_CN", "zh", "en-US"):
            if global_title.get(key):
                return str(global_title[key])
    return str(item.get("title") or item.get("rich_title") or item.get("name") or fallback)


def tags_by_dimension(item: dict[str, Any]) -> dict[str, str]:
    tags = dict(TAG_DEFAULTS)
    for tag in item.get("tag_list") or []:
        dim = TAG_DIMENSIONS.get(tag.get("tag_dimension_id"))
        if dim and tag.get("tag_name"):
            tags[dim] = str(tag["tag_name"])
    return tags


def flatten_tree(nodes: list[dict[str, Any]] | None) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}

    def walk(node: dict[str, Any], ancestors: list[str]) -> None:
        node_id = str(node.get("id") or "")
        title = title_of(node)
        path_titles = ancestors + ([title] if title else [])
        node_path = str(node.get("node_path") or "")
        if node_id:
            index[node_id] = {"title": title, "path_titles": path_titles, "node_path": node_path}
        if node_path:
            index[node_path] = {"title": title, "path_titles": path_titles, "node_path": node_path}
        for child in node.get("child_nodes") or []:
            walk(child, path_titles)

    for root in nodes or []:
        walk(root, [])
    return index


def resource_type_name(resource: dict[str, Any]) -> str:
    custom = resource.get("custom_properties") or {}
    return str(
        resource.get("resource_type_code_name")
        or custom.get("alias_name")
        or custom.get("file_type")
        or resource.get("resource_type_code")
        or ""
    )


def normalize_target_type(resource: dict[str, Any], target_types: dict[str, str]) -> tuple[str, str] | None:
    code = str(resource.get("resource_type_code") or "")
    name = resource_type_name(resource)
    if code in target_types:
        return code, target_types[code]
    for target_code, target_name in target_types.items():
        if name == target_name:
            return target_code, target_name
    return None


def iter_relation_resources(lesson: dict[str, Any]) -> Iterable[dict[str, Any]]:
    for values in (lesson.get("relations") or {}).values():
        if isinstance(values, list):
            yield from values
        elif isinstance(values, dict):
            yield values


def unique_key(record: dict[str, Any]) -> str:
    return "|".join(
        [
            str(record.get("material_id") or ""),
            str(record.get("lesson_id") or ""),
            str(record.get("resource_id") or ""),
            str(record.get("resource_type_code") or ""),
        ]
    )


def chapter_titles(lesson: dict[str, Any], tree_index: dict[str, dict[str, Any]]) -> list[str]:
    chapter_paths = lesson.get("chapter_paths") or []
    chapter_ids = lesson.get("chapter_ids") or []
    if chapter_paths:
        path = str(chapter_paths[0])
        if path in tree_index:
            return list(tree_index[path]["path_titles"])
        parts = [p for p in path.split("/") if p]
        titles = [tree_index[p]["title"] for p in parts if p in tree_index]
        if titles:
            return titles
    titles = [tree_index[str(p)]["title"] for p in chapter_ids if str(p) in tree_index]
    if titles:
        return titles
    return [title_of(lesson)]


def chapter_path_parts(titles: list[str], fallback_lesson: str = "未命名课时") -> tuple[str, list[str], str]:
    cleaned = [safe_name(title, "未分章节") for title in titles if str(title or "").strip()]
    if len(cleaned) >= 2:
        chapter_parts = cleaned[:-1]
        return " / ".join(chapter_parts), chapter_parts, cleaned[-1]
    if len(cleaned) == 1:
        return "未分章节", ["未分章节"], cleaned[0]
    return "未分章节", ["未分章节"], safe_name(fallback_lesson, "未命名课时")


def is_knowledge_micro_package(lesson: dict[str, Any]) -> bool:
    custom = lesson.get("custom_properties") or {}
    if custom.get("knowledge_mark") is True:
        return True
    for resource in iter_relation_resources(lesson):
        if resource.get("resource_type_code") == "micro_lesson_video":
            return True
        resource_custom = resource.get("custom_properties") or {}
        if resource_custom.get("knowledge_mark") is True:
            return True
    return False


def knowledge_chapter_lesson_parts(
    titles: list[str],
    fallback_chapter: str,
    fallback_lesson: str,
) -> tuple[str, list[str], str]:
    cleaned = [safe_name(title, "未分章节") for title in titles if str(title or "").strip()]
    if not cleaned:
        cleaned = [safe_name(fallback_chapter, "未分章节")]
    return " / ".join(cleaned), cleaned, safe_name(fallback_lesson, "未命名课时")


def build_resource_record(
    material: dict[str, Any],
    lesson: dict[str, Any],
    resource: dict[str, Any],
    tree_index: dict[str, dict[str, Any]],
    config: SmartEduConfig,
) -> dict[str, Any] | None:
    normalized = normalize_target_type(resource, config.target_types)
    if not normalized:
        return None
    resource_code, resource_name = normalized
    tags = tags_by_dimension(material)
    package_type = "知识点微课包" if is_knowledge_micro_package(lesson) else "课程包"
    if package_type == "知识点微课包":
        chapter, chapter_parts, lesson_title = knowledge_chapter_lesson_parts(
            chapter_titles(lesson, tree_index),
            title_of(lesson),
            title_of(lesson),
        )
    else:
        chapter, chapter_parts, lesson_title = chapter_path_parts(chapter_titles(lesson, tree_index), title_of(lesson))

    custom = resource.get("custom_properties") or {}
    detail_url = (
        f"{config.raw['site']['resource_detail_hosts'][0]}"
        f"/zxx/ndrv2/prepare_sub_type/resources/details/{resource.get('id')}.json"
    )
    return {
        "key": "",
        "stage": tags["stage"],
        "subject": tags["subject"],
        "edition": tags["edition"],
        "textbook_generation": tags["textbook_generation"],
        "grade": tags["grade"],
        "volume": tags["volume"],
        "chapter": chapter,
        "chapter_parts": chapter_parts,
        "lesson": lesson_title,
        "package_type": package_type,
        "material_id": material.get("id"),
        "material_title": title_of(material),
        "lesson_id": lesson.get("id"),
        "lesson_title": title_of(lesson),
        "resource_id": resource.get("id"),
        "resource_title": title_of(resource),
        "resource_type_code": resource_code,
        "resource_type_name": resource_name,
        "resource_format": custom.get("format"),
        "expected_size": custom.get("size") or custom.get("sys_resource_space"),
        "source_page_url": (
            f"{config.raw['site']['base_url']}/syncClassroom/prepare/detail"
            f"?resourceId={resource.get('id')}"
        ),
        "detail_url": detail_url,
        "detail": resource,
    }


def chapter_dirs(record: dict[str, Any]) -> list[str]:
    parts = record.get("chapter_parts")
    if isinstance(parts, list):
        cleaned = [safe_name(part, "未分章节", max_length=120) for part in parts if str(part or "").strip()]
        if cleaned:
            return cleaned
    chapter = str(record.get("chapter") or "")
    cleaned = [safe_name(part, "未分章节", max_length=120) for part in chapter.split(" / ") if part.strip()]
    return cleaned or ["未分章节"]


def classified_dir(root: Path, record: dict[str, Any]) -> Path:
    parts = [
        safe_name(record["stage"]),
        safe_name(record["subject"]),
        safe_name(record["edition"]),
        safe_name(record.get("textbook_generation") or "未标注新旧教材"),
        safe_name(record["grade"]),
        safe_name(record["volume"]),
        *chapter_dirs(record),
    ]
    if record.get("package_type") == "知识点微课包":
        parts.append("知识点微课包")
    parts.extend(
        [
            safe_name(record["lesson"], max_length=160),
            safe_name(record["resource_type_name"]),
        ]
    )
    return root.joinpath(*parts)


def append_jsonl(path: Path, item: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    items = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def load_checkpoint(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"completed": {}, "failed": {}}
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    data.setdefault("completed", {})
    data.setdefault("failed", {})
    return data


def save_checkpoint(path: Path, checkpoint: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(checkpoint, handle, ensure_ascii=False, indent=2, sort_keys=True)
    tmp.replace(path)


def extract_urls(value: Any) -> list[str]:
    urls: list[str] = []
    if isinstance(value, str):
        urls.extend(URL_RE.findall(value))
    elif isinstance(value, dict):
        for child in value.values():
            urls.extend(extract_urls(child))
    elif isinstance(value, list):
        for child in value:
            urls.extend(extract_urls(child))
    deduped = []
    seen = set()
    for url in urls:
        clean = url.rstrip(".,;)")
        if clean not in seen:
            seen.add(clean)
            deduped.append(clean)
    return deduped


def download_url_candidates(detail: dict[str, Any], prefer_pdf: bool = True) -> list[str]:
    urls = extract_urls(detail)
    ranked: list[tuple[int, str]] = []
    file_exts = (".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".zip", ".superboard")
    image_exts = (".jpg", ".jpeg", ".png", ".webp")
    for index, url in enumerate(urls):
        path = urlparse(url).path.lower()
        rank: int | None = None
        if "/pdf.pdf" in path or path.endswith(".pdf"):
            rank = 10 if prefer_pdf else 40
        elif "document.superboard" in path or path.endswith(".superboard"):
            rank = 20
        elif path.endswith((".ppt", ".pptx", ".doc", ".docx", ".xls", ".xlsx", ".zip")):
            rank = 30
        elif path.endswith(".json") and "/transcode/" in path:
            rank = 50
        elif "/image/" in path and path.endswith(image_exts):
            rank = 90
        elif path.endswith(file_exts):
            rank = 60
        if rank is not None:
            ranked.append((rank * 100000 + index, url))
    return [url for _, url in sorted(ranked, key=lambda item: item[0])]


def select_download_url(detail: dict[str, Any], prefer_pdf: bool = True) -> str | None:
    candidates = download_url_candidates(detail, prefer_pdf=prefer_pdf)
    if candidates:
        return candidates[0]
    urls = extract_urls(detail)
    if prefer_pdf:
        for url in urls:
            if "/pdf.pdf" in url or urlparse(url).path.lower().endswith(".pdf"):
                return url
    file_exts = (".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".zip")
    for url in urls:
        path = urlparse(url).path.lower()
        if path.endswith(file_exts) or ".pkg/" in path:
            return url
    return None


def representation_type_for_url(url: str) -> str:
    path = urlparse(url).path.lower()
    if "/pdf.pdf" in path or path.endswith(".pdf"):
        return "pdf_render"
    if "document.superboard" in path or path.endswith(".superboard"):
        return "superboard"
    if path.endswith((".ppt", ".pptx", ".doc", ".docx", ".xls", ".xlsx", ".zip")):
        return "original_or_package"
    if path.endswith(".json") and "/transcode/" in path:
        return "transcode_manifest"
    if "/image/" in path and path.endswith((".jpg", ".jpeg", ".png", ".webp")):
        return "image_fallback"
    return "unknown"


def filename_for(record: dict[str, Any], url: str | None) -> str:
    title = safe_name(record["resource_title"], fallback=record["resource_type_name"], max_length=140)
    ext = ""
    if url:
        ext = Path(urlparse(url).path).suffix
    if not ext:
        fmt = record.get("resource_format")
        if fmt:
            ext = "." + str(fmt).lstrip(".")
    if not ext:
        ext = ".pdf"
    return safe_name(f"{title}_{record['resource_id']}{ext}", max_length=190)


class SmartEduHttpClient:
    def __init__(self, config: SmartEduConfig):
        self.config = config
        self.session: aiohttp.ClientSession | None = None
        self.auth = SmartEduAuth()

    async def __aenter__(self) -> "SmartEduHttpClient":
        timeout = aiohttp.ClientTimeout(total=self.config.raw["crawler"]["timeout_seconds"])
        cookie_jar = aiohttp.CookieJar(unsafe=True)
        self.session = aiohttp.ClientSession(timeout=timeout, headers=self.config.headers, cookie_jar=cookie_jar)
        self._load_storage_state()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self.session:
            await self.session.close()

    def _load_storage_state(self) -> None:
        if not self.session:
            return
        storage_state = resolve_path(self.config.raw["state"]["storage_state"])
        state = {}
        if storage_state.exists():
            try:
                with storage_state.open("r", encoding="utf-8") as handle:
                    state = json.load(handle)
            except Exception:
                state = {}
        for cookie in state.get("cookies", []):
            name = cookie.get("name")
            value = cookie.get("value")
            domain = str(cookie.get("domain") or "").lstrip(".")
            if not name or value is None or not domain:
                continue
            self.session.cookie_jar.update_cookies({name: value}, response_url=URL(f"https://{domain}/"))
        self.auth = self._load_auth(state)

    def _load_auth(self, state: dict[str, Any]) -> SmartEduAuth:
        auth = SmartEduAuth()
        for origin in state.get("origins", []):
            for item in origin.get("localStorage", []):
                name = str(item.get("name") or "")
                if "ND_UC_AUTH" not in name or not name.endswith("&token"):
                    continue
                try:
                    outer = json.loads(item.get("value") or "{}")
                    inner = json.loads(outer.get("value") or "{}")
                except Exception:
                    continue
                auth.access_token = str(inner.get("access_token") or auth.access_token or "")
                auth.mac_key = str(inner.get("mac_key") or auth.mac_key or "")
                try:
                    auth.diff_ms = int(inner.get("diff") or auth.diff_ms or 0)
                except (TypeError, ValueError):
                    auth.diff_ms = 0
                if auth.enabled:
                    break
            if auth.enabled:
                break
        auth.access_token = os.environ.get("SMARTEDU_ACCESS_TOKEN") or auth.access_token
        auth.mac_key = os.environ.get("SMARTEDU_MAC_KEY") or auth.mac_key
        if os.environ.get("SMARTEDU_TOKEN_DIFF_MS"):
            try:
                auth.diff_ms = int(os.environ["SMARTEDU_TOKEN_DIFF_MS"])
            except ValueError:
                pass
        return auth

    async def sleep_jitter(self) -> None:
        low = float(self.config.raw["crawler"]["request_delay_min"])
        high = float(self.config.raw["crawler"]["request_delay_max"])
        await asyncio.sleep(random.uniform(low, high))

    def request_headers(self, url: str, method: str = "GET", *, private_download: bool = False) -> dict[str, str]:
        headers: dict[str, str] = {}
        if private_download and self.auth.enabled:
            headers["X-ND-AUTH"] = self.auth.authorization(url, method)
            headers["Referer"] = self.config.raw["site"]["base_url"] + "/"
        elif self.auth.enabled and "ykt.eduyun.cn" in urlparse(url).netloc:
            headers["Authorization"] = self.auth.authorization(url, method)
            headers["sdp-app-id"] = self.config.app_id
        return headers

    @property
    def download_chunk_bytes(self) -> int:
        return int(self.config.raw["crawler"].get("download_chunk_bytes") or 1024 * 1024)

    async def request_bytes(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        *,
        private_download: bool = False,
    ) -> tuple[bytes, dict[str, str]]:
        assert self.session is not None
        retries = int(self.config.raw["crawler"]["retries"])
        last_exc: Exception | None = None
        for attempt in range(retries + 1):
            try:
                await self.sleep_jitter()
                request_headers = dict(headers or {})
                request_headers.update(self.request_headers(url, "GET", private_download=private_download))
                async with self.session.get(url, headers=request_headers) as response:
                    if response.status in {401, 403, 404}:
                        raise NonRetryableHTTPError(response.status, url)
                    if response.status in {403, 429} or response.status >= 500:
                        raise RuntimeError(f"HTTP {response.status} for {url}")
                    response.raise_for_status()
                    data = await response.read()
                    return data, dict(response.headers)
            except NonRetryableHTTPError:
                raise
            except Exception as exc:  # noqa: BLE001 - preserve retry reason in errors.jsonl
                last_exc = exc
                await asyncio.sleep(min(30, 2 ** attempt))
        raise RuntimeError(str(last_exc))

    async def download_to_file(
        self,
        url: str,
        destination: Path,
        *,
        private_download: bool = False,
    ) -> tuple[int, str, dict[str, str]]:
        assert self.session is not None
        retries = int(self.config.raw["crawler"]["retries"])
        last_exc: Exception | None = None
        tmp = destination.with_suffix(destination.suffix + ".part")
        for attempt in range(retries + 1):
            if tmp.exists():
                tmp.unlink()
            try:
                await self.sleep_jitter()
                request_headers = self.request_headers(url, "GET", private_download=private_download)
                async with self.session.get(url, headers=request_headers) as response:
                    if response.status in {401, 403, 404}:
                        raise NonRetryableHTTPError(response.status, url)
                    if response.status == 429 or response.status >= 500:
                        raise RuntimeError(f"HTTP {response.status} for {url}")
                    response.raise_for_status()
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    sha256 = hashlib.sha256()
                    size = 0
                    with tmp.open("wb") as handle:
                        async for chunk in response.content.iter_chunked(self.download_chunk_bytes):
                            if not chunk:
                                continue
                            handle.write(chunk)
                            sha256.update(chunk)
                            size += len(chunk)
                    tmp.replace(destination)
                    return size, sha256.hexdigest(), dict(response.headers)
            except NonRetryableHTTPError:
                if tmp.exists():
                    tmp.unlink()
                raise
            except Exception as exc:  # noqa: BLE001 - preserve retry reason in errors.jsonl
                last_exc = exc
                if tmp.exists():
                    tmp.unlink()
                await asyncio.sleep(min(30, 2 ** attempt))
        raise RuntimeError(str(last_exc))

    async def get_json(self, url: str) -> Any:
        data, _ = await self.request_bytes(url)
        return json.loads(data.decode("utf-8-sig"))


async def fetch_first_json(client: SmartEduHttpClient, urls: Iterable[str]) -> tuple[str, Any]:
    errors = []
    for url in urls:
        try:
            return url, await client.get_json(url)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{url}: {exc}")
    raise RuntimeError("; ".join(errors))


async def load_materials(client: SmartEduHttpClient, config: SmartEduConfig) -> list[dict[str, Any]]:
    version = await client.get_json(config.raw["site"]["material_version_url"])
    materials: list[dict[str, Any]] = []
    for url in version.get("urls", []):
        part = await client.get_json(url)
        if isinstance(part, list):
            materials.extend(part)
    return materials


async def load_tree(client: SmartEduHttpClient, config: SmartEduConfig, material_id: str) -> dict[str, dict[str, Any]]:
    urls = [
        f"{host}/zxx/ndrv2/national_lesson/trees/{material_id}.json"
        for host in config.raw["site"]["material_tree_hosts"]
    ]
    try:
        _, data = await fetch_first_json(client, urls)
        return flatten_tree(data if isinstance(data, list) else [])
    except Exception:
        return {}


async def load_resource_parts(client: SmartEduHttpClient, config: SmartEduConfig, material_id: str) -> list[dict[str, Any]]:
    part_urls_candidates = [
        f"{host}/zxx/ndrs/national_lesson/teachingmaterials/{material_id}/resources/parts.json"
        for host in config.raw["site"]["material_tree_hosts"]
    ]
    _, part_urls = await fetch_first_json(client, part_urls_candidates)
    resources: list[dict[str, Any]] = []
    for part_url in part_urls:
        part = await client.get_json(part_url)
        if isinstance(part, list):
            resources.extend(part)
    return resources


async def load_detail(client: SmartEduHttpClient, config: SmartEduConfig, resource_id: str) -> tuple[str, dict[str, Any]]:
    urls = [
        f"{host}/zxx/ndrv2/prepare_sub_type/resources/details/{resource_id}.json"
        for host in config.raw["site"]["resource_detail_hosts"]
    ]
    return await fetch_first_json(client, urls)


async def enumerate_material_records(
    client: SmartEduHttpClient,
    config: SmartEduConfig,
    index: int,
    material: dict[str, Any],
) -> list[dict[str, Any]]:
    material_id = material.get("id")
    if not material_id:
        return []
    tree_index = await load_tree(client, config, str(material_id))
    lessons = await load_resource_parts(client, config, str(material_id))
    material_records: list[dict[str, Any]] = []
    for lesson in lessons:
        for resource in iter_relation_resources(lesson):
            record = build_resource_record(material, lesson, resource, tree_index, config)
            if record:
                record["material_index"] = index
                record["key"] = unique_key(record)
                material_records.append(record)
    return material_records


async def enumerate_record_batches(
    client: SmartEduHttpClient,
    config: SmartEduConfig,
    limit_materials: int | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> AsyncIterator[list[dict[str, Any]]]:
    if progress_callback:
        progress_callback({"stage": "loading_materials"})
    materials = await load_materials(client, config)
    if limit_materials:
        materials = materials[:limit_materials]
    total_materials = len(materials)
    if progress_callback:
        progress_callback({"stage": "materials_loaded", "total_materials": total_materials})

    semaphore = asyncio.Semaphore(int(config.raw["crawler"]["page_concurrency"]))
    completed_materials = 0
    found_records = 0

    async def enumerate_one(index: int, material: dict[str, Any]) -> list[dict[str, Any]]:
        nonlocal completed_materials, found_records
        material_id = material.get("id")
        try:
            async with semaphore:
                records = await enumerate_material_records(client, config, index, material)
        except Exception as exc:  # noqa: BLE001 - continue other materials and report progress
            completed_materials += 1
            if progress_callback:
                progress_callback(
                    {
                        "stage": "material_error",
                        "completed": completed_materials,
                        "total": total_materials,
                        "material_index": index,
                        "material_id": material_id,
                        "material_title": title_of(material),
                        "error": repr(exc),
                        "found_records": found_records,
                    }
                )
            return []

        completed_materials += 1
        found_records += len(records)
        if progress_callback:
            progress_callback(
                {
                    "stage": "material_done",
                    "completed": completed_materials,
                    "total": total_materials,
                    "material_index": index,
                    "material_id": material_id,
                    "material_title": title_of(material),
                    "records": len(records),
                    "found_records": found_records,
                }
            )
        return records

    tasks = [
        asyncio.create_task(enumerate_one(index, material))
        for index, material in enumerate(materials, start=1)
    ]
    try:
        for completed in asyncio.as_completed(tasks):
            yield await completed
    finally:
        pending = [task for task in tasks if not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)


async def enumerate_records(
    client: SmartEduHttpClient,
    config: SmartEduConfig,
    limit_materials: int | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    async for batch in enumerate_record_batches(client, config, limit_materials, progress_callback):
        records.extend(batch)
    return records


async def download_record(
    client: SmartEduHttpClient,
    config: SmartEduConfig,
    record: dict[str, Any],
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    output_dir = classified_dir(config.output_root, record)
    output_dir.mkdir(parents=True, exist_ok=True)
    detail_url, detail = await load_detail(client, config, str(record["resource_id"]))
    record["detail_url"] = detail_url

    if config.raw["resources"].get("save_detail_json", True):
        detail_path = output_dir / f"{safe_name(record['resource_title'], max_length=120)}_{record['resource_id']}.detail.json"
        with detail_path.open("w", encoding="utf-8") as handle:
            json.dump(detail, handle, ensure_ascii=False, indent=2)
        record["detail_json_path"] = str(detail_path)

    candidates = download_url_candidates(detail, prefer_pdf=bool(config.raw["resources"].get("prefer_pdf", True)))
    record["download_candidates"] = candidates[:20]
    if not candidates:
        if config.raw["resources"].get("save_metadata_when_no_download", True):
            metadata_path = output_dir / f"{safe_name(record['resource_title'], max_length=120)}_{record['resource_id']}.metadata.json"
            with metadata_path.open("w", encoding="utf-8") as handle:
                json.dump(record, handle, ensure_ascii=False, indent=2)
            record.update({"status": "download_unavailable", "local_path": str(metadata_path)})
            return record
        raise RuntimeError("no downloadable url found in detail JSON")

    free = shutil.disk_usage(config.output_root).free
    expected_size = int(record.get("expected_size") or 0)
    if expected_size and free < expected_size + 200 * 1024 * 1024:
        raise RuntimeError(f"insufficient disk space: free={free}, expected={expected_size}")

    errors: list[str] = []
    for download_url in candidates:
        filename = filename_for(record, download_url)
        destination = output_dir / filename
        record["download_url"] = download_url
        record["representation_type"] = representation_type_for_url(download_url)
        if destination.exists() and destination.stat().st_size > 0 and not overwrite:
            record.update(
                {
                    "status": "skipped_existing",
                    "local_path": str(destination),
                    "downloaded_size": destination.stat().st_size,
                    "representation_type": representation_type_for_url(download_url),
                }
            )
            return record
        try:
            size, sha256, headers = await client.download_to_file(
                download_url,
                destination,
                private_download=bool(PRIVATE_NDR_RE.match(download_url)),
            )
        except Exception as exc:  # noqa: BLE001 - try the next representation/host
            errors.append(f"{download_url}: {exc}")
            continue
        record.update(
            {
                "status": "downloaded",
                "local_path": str(destination),
                "downloaded_size": size,
                "sha256": sha256,
                "content_type": headers.get("Content-Type") or mimetypes.guess_type(destination.name)[0],
                "representation_type": representation_type_for_url(download_url),
            }
        )
        return record
    raise RuntimeError("all download candidates failed: " + " | ".join(errors[:8]))
