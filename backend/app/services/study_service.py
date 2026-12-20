"""学习专区同步：把截图整理稿抓取到 SQLite，并把原始截图保存到本地。"""

from __future__ import annotations

import hashlib
import html
import logging
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup, Comment, Tag
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.study import StudyNote, StudyNoteImage

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[3]
STUDY_ROOT = ROOT / "data" / "study"
MAX_PAGE_BYTES = 6 * 1024 * 1024
MAX_IMAGE_BYTES = 30 * 1024 * 1024
REQUEST_TIMEOUT = (5, 30)
USER_AGENT = "quantop-study-sync/1.0"

ALLOWED_TAGS = {
    "a",
    "b",
    "blockquote",
    "br",
    "code",
    "em",
    "h2",
    "h3",
    "h4",
    "hr",
    "i",
    "img",
    "li",
    "ol",
    "p",
    "pre",
    "s",
    "strong",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "u",
    "ul",
}
DROP_TAGS = {
    "base",
    "button",
    "embed",
    "form",
    "iframe",
    "input",
    "link",
    "math",
    "meta",
    "noscript",
    "object",
    "option",
    "script",
    "select",
    "style",
    "svg",
    "template",
    "textarea",
}


class StudySyncError(RuntimeError):
    """学习专区同步失败，消息可以直接展示给用户。"""


def _download(url: str, *, max_bytes: int) -> bytes:
    try:
        with requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
            stream=True,
        ) as response:
            response.raise_for_status()
            declared = response.headers.get("Content-Length")
            if declared and declared.isdigit() and int(declared) > max_bytes:
                raise StudySyncError("学习专区返回的文件太大")
            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_content(64 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise StudySyncError("学习专区返回的文件太大")
                chunks.append(chunk)
            return b"".join(chunks)
    except StudySyncError:
        raise
    except requests.RequestException as exc:
        raise StudySyncError(f"访问学习专区失败：{exc}") from exc


def _decode_page(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("gb18030", "replace")


def _absolute_url(base: str, href: str | None) -> str | None:
    value = str(href or "").strip()
    if not value or value.startswith(("javascript:", "mailto:", "tel:", "data:")):
        return None
    absolute, _fragment = urldefrag(urljoin(base, value))
    if urlsplit(absolute).scheme not in ("http", "https"):
        return None
    return absolute


def _within_source(base: str, url: str) -> bool:
    base_parts = urlsplit(base)
    url_parts = urlsplit(url)
    return (
        url_parts.scheme == base_parts.scheme
        and url_parts.netloc == base_parts.netloc
        and url_parts.path.startswith(base_parts.path)
    )


def _discover_notes(home_html: str, base_url: str) -> tuple[str, list[str]]:
    soup = BeautifulSoup(home_html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    links: list[str] = []
    base_path = urlsplit(base_url).path.lower()
    for anchor in soup.find_all("a", href=True):
        absolute = _absolute_url(base_url, anchor.get("href"))
        if not absolute or not _within_source(base_url, absolute):
            continue
        path = urlsplit(absolute).path.lower()
        if not path.endswith((".html", ".htm")):
            continue
        if path.endswith("/index.html") or path == base_path:
            continue
        if absolute not in links:
            links.append(absolute)
    return title or "学习资料专区", links


def _text(node: Tag | None) -> str:
    if node is None:
        return ""
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def _plain_text(fragment: str | None) -> str:
    if not fragment:
        return ""
    soup = BeautifulSoup(fragment, "html.parser")
    text = soup.get_text("\n", strip=True)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def _section_html(card: Tag, needle: str) -> str:
    for heading in card.find_all(["h2", "h3"]):
        if needle not in heading.get_text(" ", strip=True):
            continue
        pieces: list[str] = []
        for sibling in heading.next_siblings:
            if isinstance(sibling, Tag) and sibling.name in ("h2", "h3"):
                break
            pieces.append(str(sibling))
        return "".join(pieces).strip()
    return ""


def _raw_content_html(card: Tag) -> str:
    clone_soup = BeautifulSoup(str(card), "html.parser")
    clone = clone_soup.find()
    if clone is None:
        return ""
    # 详情页外层已有标题，卡片内重复的那个 h1 不再重复展示。
    for duplicate in clone.find_all("h1"):
        duplicate.decompose()
    return clone.decode_contents().strip()


def _extract_date(page_text: str, images: list[dict[str, str]]) -> date:
    pattern = re.compile(r"(20\d{2})[-_.](\d{1,2})[-_.](\d{1,2})")
    for image in images:
        filename = unquote(urlsplit(image["remote_url"]).path.rsplit("/", 1)[-1])
        for candidate in (image["alt"], filename):
            match = pattern.search(candidate)
            if not match:
                continue
            try:
                return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            except ValueError:
                pass
    match = re.search(r"(20\d{2})-(\d{1,2})-(\d{1,2})[^\d]{0,16}\d{1,2}:\d{2}", page_text)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            pass
    return date.today()


def _parse_note(page_html: str, url: str, source_site: str) -> dict:
    soup = BeautifulSoup(page_html, "html.parser")
    wrap = soup.select_one(".wrap") or soup.body or soup
    title_node = wrap.find("h1")
    title = _text(title_node) or _text(soup.title) or "未命名学习资料"
    muted = wrap.select_one("p.muted")
    category = ""
    if muted:
        match = re.search(r"分类[:：]\s*([^·•|]+)", _text(muted))
        if match:
            category = match.group(1).strip()
    if not category:
        path_parts = [part for part in unquote(urlsplit(url).path).split("/") if part]
        if len(path_parts) >= 2 and path_parts[-1].lower().endswith((".html", ".htm")):
            category = path_parts[-2]

    card = wrap.select_one(".card") or wrap
    images: list[dict[str, str]] = []
    seen: set[str] = set()
    for image in wrap.find_all("img"):
        raw_src = str(image.get("src") or image.get("data-src") or "").strip()
        absolute = _absolute_url(url, raw_src)
        if not absolute or absolute in seen:
            continue
        seen.add(absolute)
        filename = unquote(urlsplit(absolute).path.rsplit("/", 1)[-1])
        alt = str(image.get("alt") or "").strip() or filename
        images.append({"remote_url": absolute, "raw_src": raw_src, "alt": alt[:300]})

    note_date = _extract_date(_text(wrap), images)
    summary_raw = _section_html(card, "要点提炼")
    content_raw = _raw_content_html(card)
    semantic = "\n".join(
        [
            title,
            category,
            note_date.isoformat(),
            content_raw,
            summary_raw,
            "|".join(item["remote_url"] for item in images),
        ]
    )
    content_hash = hashlib.sha256(semantic.encode("utf-8")).hexdigest()
    return {
        "title": title[:300],
        "category": category[:128] or None,
        "note_date": note_date,
        "source_site": source_site[:128],
        "summary_raw": summary_raw,
        "content_raw": content_raw,
        "images": images,
        "content_hash": content_hash,
    }


def _clean_html(
    fragment: str | None,
    image_map: dict[str, str],
    *,
    base_url: str,
) -> str:
    """只保留排版标签，去掉脚本、样式和未知属性，图片改成本地地址。"""
    if not fragment:
        return ""
    soup = BeautifulSoup(fragment, "html.parser")
    for comment in soup.find_all(string=lambda value: isinstance(value, Comment)):
        comment.extract()
    for dropped in soup.find_all(lambda tag: tag.name in DROP_TAGS):
        dropped.decompose()
    for tag in list(soup.find_all(True)):
        name = tag.name.lower()
        if name not in ALLOWED_TAGS:
            tag.unwrap()
            continue
        if name == "img":
            raw_src = str(tag.get("src") or "").strip()
            absolute = _absolute_url(base_url, raw_src)
            mapped = image_map.get(raw_src) or image_map.get(absolute or "")
            if not mapped:
                tag.decompose()
                continue
            alt = str(tag.get("alt") or "")[:300]
            tag.attrs = {"src": mapped, "alt": alt, "loading": "lazy"}
            continue
        attrs: dict[str, str] = {}
        if name == "a":
            href = str(tag.get("href") or "").strip()
            if href.startswith("#"):
                attrs = {"href": href}
            else:
                absolute = _absolute_url(base_url, href)
                if absolute:
                    attrs = {"href": absolute, "target": "_blank", "rel": "noopener noreferrer"}
        tag.attrs = attrs
    return "".join(str(child) for child in soup.contents).strip()


def _image_extension(data: bytes) -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    raise StudySyncError("学习专区截图格式无法识别")


def _image_file(local_path: str) -> Path:
    return (STUDY_ROOT / local_path).resolve()


def _remove_image_file(local_path: str | None) -> None:
    if not local_path:
        return
    candidate = _image_file(local_path)
    try:
        candidate.relative_to(STUDY_ROOT.resolve())
    except ValueError:
        return
    try:
        candidate.unlink(missing_ok=True)
    except OSError:
        logger.warning("could not remove old study image %s", candidate)


def _images_intact(db: Session, note: StudyNote, expected: list[dict[str, str]]) -> bool:
    rows = db.scalars(
        select(StudyNoteImage).where(StudyNoteImage.note_id == note.id).order_by(StudyNoteImage.position)
    ).all()
    if len(rows) != len(expected):
        return False
    for index, (row, item) in enumerate(zip(rows, expected)):
        if row.position != index or row.remote_url != item["remote_url"]:
            return False
        if not _image_file(row.local_path).is_file():
            return False
    return True


def _store_images(
    db: Session,
    note: StudyNote,
    images: list[dict[str, str]],
) -> tuple[dict[str, str], int]:
    existing = {
        row.position: row
        for row in db.scalars(select(StudyNoteImage).where(StudyNoteImage.note_id == note.id)).all()
    }
    image_map: dict[str, str] = {}
    downloaded = 0
    api_prefix = get_settings().api_prefix.rstrip("/")
    for index, item in enumerate(images):
        row = existing.pop(index, None)
        if (
            row is not None
            and row.remote_url == item["remote_url"]
            and _image_file(row.local_path).is_file()
        ):
            row.alt = item["alt"]
            db.add(row)
            db.flush()
        else:
            data = _download(item["remote_url"], max_bytes=MAX_IMAGE_BYTES)
            extension = _image_extension(data)
            digest = hashlib.sha256(data).hexdigest()
            local_path = f"images/{note.id}/{index:02d}_{digest[:16]}{extension}"
            target = _image_file(local_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            downloaded += 1
            if row is None:
                row = StudyNoteImage(note_id=note.id, position=index)
                db.add(row)
            old_path = row.local_path
            row.remote_url = item["remote_url"]
            row.local_path = local_path
            row.alt = item["alt"]
            row.content_hash = digest
            row.byte_size = len(data)
            db.flush()
            if old_path and old_path != local_path:
                _remove_image_file(old_path)
        image_map[item["raw_src"]] = f"{api_prefix}/study/images/{row.id}"
        image_map[item["remote_url"]] = f"{api_prefix}/study/images/{row.id}"
    for stale in existing.values():
        old_path = stale.local_path
        db.delete(stale)
        _remove_image_file(old_path)
    db.flush()
    return image_map, downloaded


def _import_note(db: Session, url: str, source_site: str) -> tuple[str, int]:
    raw = _download(url, max_bytes=MAX_PAGE_BYTES)
    parsed = _parse_note(_decode_page(raw), url, source_site)
    existing = db.scalar(select(StudyNote).where(StudyNote.source_url == url))
    now = datetime.utcnow()
    if (
        existing is not None
        and existing.content_hash == parsed["content_hash"]
        and _images_intact(db, existing, parsed["images"])
    ):
        existing.last_synced_at = now
        db.commit()
        return "unchanged", 0

    is_new = existing is None
    note = existing or StudyNote(
        note_date=parsed["note_date"],
        title=parsed["title"],
        source_url=url,
        content_hash=parsed["content_hash"],
    )
    note.note_date = parsed["note_date"]
    note.title = parsed["title"]
    note.category = parsed["category"]
    note.source_site = parsed["source_site"]
    note.content_hash = parsed["content_hash"]
    note.last_synced_at = now
    if is_new:
        db.add(note)
    db.flush()

    image_map, downloaded = _store_images(db, note, parsed["images"])
    content_html = _clean_html(parsed["content_raw"], image_map, base_url=url)
    summary_html = _clean_html(parsed["summary_raw"], image_map, base_url=url)
    content_text = _plain_text(content_html)
    summary_text = _plain_text(summary_html)
    if not summary_html:
        fallback = (summary_text or content_text)[:240].strip()
        summary_text = fallback
        summary_html = f"<p>{html.escape(fallback)}</p>" if fallback else ""
    note.content_html = content_html
    note.summary_html = summary_html
    note.summary_text = summary_text
    note.content_text = content_text
    note.screenshot_count = len(parsed["images"])
    note.word_count = len(re.sub(r"\s+", "", content_text))
    db.commit()
    return ("added" if is_new else "updated"), downloaded


def _utc_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat(timespec="seconds") + "Z"


def sync_study_notes(db: Session) -> dict:
    """抓取学习专区首页里的所有资料稿；已有内容按 source_url 幂等更新。"""
    base_url = get_settings().study_source_url.strip()
    if not base_url:
        raise StudySyncError("还没有配置学习专区地址")
    if not base_url.endswith("/"):
        base_url += "/"
    home_html = _decode_page(_download(base_url, max_bytes=MAX_PAGE_BYTES))
    source_name, links = _discover_notes(home_html, base_url)
    if not links:
        raise StudySyncError("学习专区首页没有找到学习资料链接")

    counts = {"added": 0, "updated": 0, "unchanged": 0}
    errors: list[str] = []
    downloaded = 0
    for link in links:
        try:
            status, image_count = _import_note(db, link, source_name)
            counts[status] += 1
            downloaded += image_count
        except StudySyncError as exc:
            db.rollback()
            errors.append(f"{link}：{exc}")
        except Exception as exc:  # 单篇失败不拖累其它资料
            db.rollback()
            logger.exception("failed to import study note %s", link)
            errors.append(f"{link}：{exc}")

    now = datetime.utcnow()
    return {
        "source_url": base_url,
        "source_name": source_name,
        "added": counts["added"],
        "updated": counts["updated"],
        "unchanged": counts["unchanged"],
        "downloaded_images": downloaded,
        "errors": errors,
        "total_notes": db.scalar(select(func.count()).select_from(StudyNote)) or 0,
        "total_days": db.scalar(select(func.count(func.distinct(StudyNote.note_date)))) or 0,
        "synced_at": _utc_iso(now),
    }


def _serialize_image(row: StudyNoteImage, api_prefix: str) -> dict:
    return {
        "id": row.id,
        "url": f"{api_prefix}/study/images/{row.id}",
        "alt": row.alt or "",
        "position": row.position,
    }


def _serialize_note(note: StudyNote, images: list[StudyNoteImage], api_prefix: str) -> dict:
    return {
        "id": note.id,
        "note_date": note.note_date.isoformat(),
        "title": note.title,
        "category": note.category,
        "source_url": note.source_url,
        "source_site": note.source_site,
        "summary_html": note.summary_html or "",
        "summary_text": note.summary_text or "",
        "content_html": note.content_html or "",
        "screenshot_count": note.screenshot_count,
        "word_count": note.word_count,
        "images": [_serialize_image(image, api_prefix) for image in images],
        "last_synced_at": _utc_iso(note.last_synced_at),
        "updated_at": _utc_iso(note.updated_at),
    }


def get_study_overview(db: Session) -> dict:
    api_prefix = get_settings().api_prefix.rstrip("/")
    notes = db.scalars(
        select(StudyNote).order_by(StudyNote.note_date.desc(), StudyNote.id.desc())
    ).all()
    images = db.scalars(
        select(StudyNoteImage).order_by(StudyNoteImage.note_id, StudyNoteImage.position)
    ).all()
    images_by_note: dict[int, list[StudyNoteImage]] = {}
    for image in images:
        images_by_note.setdefault(image.note_id, []).append(image)

    days: dict[str, dict] = {}
    for note in notes:
        day_key = note.note_date.isoformat()
        day = days.setdefault(
            day_key,
            {
                "date": day_key,
                "note_count": 0,
                "screenshot_count": 0,
                "categories": [],
                "notes": [],
            },
        )
        payload = _serialize_note(note, images_by_note.get(note.id, []), api_prefix)
        day["notes"].append(payload)
        day["note_count"] += 1
        day["screenshot_count"] += len(payload["images"])
        if note.category and note.category not in day["categories"]:
            day["categories"].append(note.category)

    last_synced = max((note.last_synced_at for note in notes if note.last_synced_at), default=None)
    settings = get_settings()
    return {
        "source_url": settings.study_source_url,
        "source_name": next((note.source_site for note in notes if note.source_site), "学习资料专区"),
        "total_days": len(days),
        "total_notes": len(notes),
        "total_images": len(images),
        "last_synced_at": _utc_iso(last_synced),
        "days": list(days.values()),
    }


def get_study_note(db: Session, note_id: int) -> dict | None:
    note = db.get(StudyNote, note_id)
    if note is None:
        return None
    images = db.scalars(
        select(StudyNoteImage)
        .where(StudyNoteImage.note_id == note.id)
        .order_by(StudyNoteImage.position)
    ).all()
    payload = _serialize_note(note, images, get_settings().api_prefix.rstrip("/"))
    payload["content_text"] = note.content_text or ""
    return payload
