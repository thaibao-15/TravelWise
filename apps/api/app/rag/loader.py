"""
RAG Loader — loads knowledge records from SQL Server.
Converts records into LangChain Document objects joined with place details.
"""

import hashlib
import json
import os
from pathlib import Path
from typing import List, Optional

from langchain_core.documents import Document
from sqlmodel import Session, col, select

from app.models.knowledge import Knowledge
from app.models.place import Place


def load_knowledge_documents(
    session: Session,
    place_id: Optional[int] = None,
) -> List[Document]:
    """Read knowledge articles from SQL Server and convert to LangChain Documents.

    Joins with the `places` table to enrich metadata with the place name.

    Args:
        session: Active SQLModel database session.
        place_id: Optional filter for a specific place.

    Returns:
        List of LangChain Document objects ready for splitting and embedding.
    """
    statement = (
        select(Knowledge, Place)
        .join(Place, col(Knowledge.place_id) == col(Place.id), isouter=True)
    )

    if place_id is not None:
        statement = statement.where(Knowledge.place_id == place_id)

    results = session.exec(statement).all()
    documents: List[Document] = []

    for knowledge, place in results:
        if place and place.is_deleted:
            continue

        content = (knowledge.content or "").strip()
        if not content:
            continue

        # Enrich page_content with place name, address, and knowledge title
        header_parts = []
        if place and place.name:
            header_parts.append(f"Địa điểm: {place.name}")
        if place and place.address:
            header_parts.append(f"Địa chỉ: {place.address}")
        if knowledge.title:
            header_parts.append(f"Chủ đề: {knowledge.title}")

        header_str = " | ".join(header_parts)
        if header_str:
            page_content = f"[{header_str}]\n{content}".strip()
        else:
            page_content = content

        metadata: dict[str, str | int | float] = {
            "knowledge_id": knowledge.id or 0,
            "place_id": knowledge.place_id or 0,
            "place_name": place.name if place else "",
            "place_address": place.address if (place and place.address) else "",
            "title": knowledge.title or "",
            "source": knowledge.source or "",
        }

        # Add optional location coordinates if available
        if place and place.latitude is not None:
            metadata["latitude"] = float(place.latitude)
        if place and place.longitude is not None:
            metadata["longitude"] = float(place.longitude)

        documents.append(
            Document(
                page_content=page_content,
                metadata=metadata,
            )
        )

    return documents


def load_crawled_documents(
    file_path: Optional[str] = None,
    min_length: int = 150,
) -> List[Document]:
    """Read crawled articles from a JSONL file and convert to LangChain Documents.

    Args:
        file_path: Optional path to the JSONL file. Defaults to `apps/api/data/crawled_pages.jsonl`.
        min_length: Minimum character length for article content to filter out trivial pages.

    Returns:
        List of LangChain Document objects.
    """
    if file_path:
        target_path = Path(file_path)
    else:
        # Check environment variable first
        env_path = os.getenv("CRAWLED_PAGES_PATH")
        if env_path and Path(env_path).exists():
            target_path = Path(env_path)
        else:
            # Default to apps/api/data/crawled_pages.jsonl
            base_dir = Path(__file__).resolve().parent.parent.parent
            target_path = base_dir / "data" / "crawled_pages.jsonl"

    if not target_path.exists():
        return []

    documents: List[Document] = []

    with target_path.open("r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue

            if not isinstance(record, dict):
                continue

            raw_content = record.get("content")
            content = raw_content.strip() if isinstance(raw_content, str) else ""
            if len(content) < min_length:
                continue

            raw_url = record.get("url")
            url = raw_url.strip() if isinstance(raw_url, str) else ""
            raw_title = record.get("title")
            title = raw_title.strip() if isinstance(raw_title, str) else ""

            header_parts = []
            if title:
                header_parts.append(f"Chủ đề: {title}")
            if url:
                header_parts.append(f"Nguồn: {url}")

            header_str = " | ".join(header_parts)
            if header_str:
                page_content = f"[{header_str}]\n{content}".strip()
            else:
                page_content = content

            url_hash = (
                hashlib.md5(url.encode("utf-8"), usedforsecurity=False).hexdigest()[:10]
                if url
                else f"line_{line_num}"
            )

            raw_date = record.get("date")
            raw_description = record.get("description")
            raw_crawled_at = record.get("crawled_at")
            metadata: dict[str, str] = {
                "source_type": "crawl4ai",
                "doc_id": f"crawl_{url_hash}",
                "title": title,
                "source": url,
                "date": raw_date if isinstance(raw_date, str) else "",
                "description": raw_description if isinstance(raw_description, str) else "",
                "crawled_at": raw_crawled_at if isinstance(raw_crawled_at, str) else "",
            }

            documents.append(
                Document(
                    page_content=page_content,
                    metadata=metadata,
                )
            )

    return documents
