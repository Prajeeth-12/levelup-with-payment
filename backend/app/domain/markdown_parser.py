import hashlib
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import List, Optional

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
_WIKILINK_RE = re.compile(r"\[\[([^\]]+)\]\]")
_TAG_RE = re.compile(r"(?:^|\s)#([A-Za-z][A-Za-z0-9_/-]*)")
_HEADING_RE = re.compile(r"^#\s+(.+)$", re.MULTILINE)
_TASK_RE = re.compile(r"^\s*-\s+\[\s\]\s+(.+)$", re.MULTILINE)


@dataclass(frozen=True)
class ParsedMarkdown:
    file_path: str
    title: str
    skill_name: Optional[str]
    tags: List[str]
    wikilinks: List[str]
    open_tasks: List[str]
    excerpt: str
    content_hash: str


def normalize_vault_path(raw_path: str) -> str:
    cleaned = raw_path.replace("\\", "/").strip().lstrip("/")
    if not cleaned or ".." in cleaned.split("/"):
        raise ValueError(f"Invalid vault file path: {raw_path}")
    return cleaned


def _parse_frontmatter(raw_text: str) -> tuple[dict[str, str], str]:
    match = _FRONTMATTER_RE.match(raw_text)
    if not match:
        return {}, raw_text
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip()
    return meta, raw_text[match.end():]


def parse_markdown(file_path: str, content: str) -> ParsedMarkdown:
    norm_path = normalize_vault_path(file_path)
    meta, body = _parse_frontmatter(content or "")

    tags_set: set[str] = set()
    raw_tags = meta.get("tags", "")
    if raw_tags:
        for t in re.split(r"[,\[\]\s]+", raw_tags):
            t_clean = t.strip().lstrip("#").lower()
            if t_clean:
                tags_set.add(t_clean)
    for t in _TAG_RE.findall(body):
        tags_set.add(t.lower())

    wikilinks: List[str] = []
    seen_links: set[str] = set()
    for raw_link in _WIKILINK_RE.findall(body):
        target = raw_link.split("|", 1)[0].split("#", 1)[0].strip()
        if target and target not in seen_links:
            seen_links.add(target)
            wikilinks.append(target)

    heading = _HEADING_RE.search(body)
    fallback_title = PurePosixPath(norm_path).stem
    title = meta.get("title") or (heading.group(1).strip() if heading else fallback_title)
    open_tasks = [t.strip() for t in _TASK_RE.findall(body) if t.strip()]

    plain_body = re.sub(r"\s+", " ", body).strip()
    excerpt = plain_body[:600]
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()

    return ParsedMarkdown(
        file_path=norm_path,
        title=title[:200],
        skill_name=meta.get("skill") or None,
        tags=sorted(tags_set),
        wikilinks=wikilinks,
        open_tasks=open_tasks,
        excerpt=excerpt,
        content_hash=digest,
    )
