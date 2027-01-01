from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from .hashing import atomic_write_json, sha256_file, sha256_json
from .taxonomy import load_domain_taxonomy

ERROR_RE = re.compile(r"\b(?:mean\s*[±+/-]\s*(?:SD|SEM)|standard deviation|standard error|95%\s*(?:CI|confidence interval)|n\s*=\s*\d+)\b", re.IGNORECASE)
FIGURE_ANCHOR_RE = re.compile(r"\b(?:fig(?:ure)?s?\.?)\s*(?:no\.?\s*)?(\d{1,4})\b", re.IGNORECASE)
PANEL_LABEL_RE = re.compile(r"(?<![A-Za-z0-9])(?:\(\s*([A-H])\s*\)|\[\s*([A-H])\s*\])", re.IGNORECASE)
PANEL_RANGE_RE = re.compile(r"(?<![A-Z0-9])\(?\s*([A-H])\s*(?:[-–—]|\bto\b)\s*([A-H])\s*\)?(?![A-Z0-9])", re.IGNORECASE)
PANEL_LIST_RE = re.compile(r"\(\s*([A-H](?:\s*,\s*[A-H]){1,7})\s*\)", re.IGNORECASE)
TEXT_SUFFIXES = {".md", ".txt", ".csv"}
LOGGER = logging.getLogger(__name__)


def extract_figure_caption_evidence(text: str | None) -> dict:
    """Extract conservative figure-number and panel-letter priors from caption-like text."""
    value = str(text or "")
    figure_numbers = list(dict.fromkeys(FIGURE_ANCHOR_RE.findall(value)))
    panel_labels: set[str] = set()
    for match in PANEL_LABEL_RE.finditer(value):
        panel_labels.add((match.group(1) or match.group(2)).upper())
    for match in PANEL_RANGE_RE.finditer(value):
        first, last = match.group(1).upper(), match.group(2).upper()
        start, end = ord(first), ord(last)
        if start <= end:
            panel_labels.update(chr(code) for code in range(start, end + 1))
    for match in PANEL_LIST_RE.finditer(value):
        panel_labels.update(re.findall(r"[A-H]", match.group(1).upper()))
    return {
        "has_figure_anchor": bool(figure_numbers),
        "figure_numbers": figure_numbers,
        "panel_labels": sorted(panel_labels),
    }


@dataclass
class ContextEntry:
    kind: str
    value: str
    source_path: str
    line_number: int
    snippet: str


def _iter_context_sources(paper_dir: Path):
    """Yield eligible MAIN/SI/table text artifacts in deterministic order."""
    for directory, dirnames, names in os.walk(paper_dir):
        dirnames.sort()
        for name in sorted(names):
            path = Path(directory) / name
            relative = path.relative_to(paper_dir).as_posix()
            lowered = relative.lower()
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            if ("main_analysis" in lowered or "si_analysis" in lowered
                    or "extracted_tables" in lowered or "tables/" in lowered):
                yield path, relative


def _source_fingerprint(sources: list[tuple[str, str]]) -> str:
    return sha256_json(sources)


def _cached_index(index_path: Path, db_path: Path, fingerprint: str,
                  memory_budget_bytes: int) -> PaperContextIndex | None:
    try:
        metadata = json.loads(index_path.read_text(encoding="utf-8"))
        if metadata.get("schema_version") != "1.2" or metadata.get("fingerprint") != fingerprint:
            return None
        storage = metadata.get("storage")
        if storage == "sqlite":
            if not db_path.is_file():
                return None
            connection = sqlite3.connect(db_path)
            try:
                check = connection.execute("PRAGMA quick_check").fetchone()
            finally:
                connection.close()
            if not check or check[0] != "ok":
                return None
            return PaperContextIndex([], fingerprint, db_path)
        if storage == "json":
            if int(metadata.get("estimated_memory_bytes", 0)) > memory_budget_bytes:
                return None
            entries = [ContextEntry(**item) for item in metadata.get("entries", [])]
            return PaperContextIndex(entries, fingerprint, None)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        return None
    return None


class PaperContextIndex:
    """Compact cross-page text index with fingerprinted, reusable JSON/SQLite storage."""

    def __init__(self, entries: list[ContextEntry], fingerprint: str, db_path: Path | None = None):
        self.entries = entries
        self.fingerprint = fingerprint
        self.db_path = db_path

    @classmethod
    def build(
        cls, paper_dir: Path, output_dir: Path,
        memory_budget_bytes: int = 500_000, taxonomy=None,
    ):
        output_dir.mkdir(parents=True, exist_ok=True)
        taxonomy_config = load_domain_taxonomy(taxonomy)
        pattern_specs = taxonomy_config.get("context_index", {}).get("patterns", {})
        compiled_patterns = []
        for pattern_name, spec in pattern_specs.items():
            if not isinstance(spec, dict) or not spec.get("kind") or not spec.get("pattern"):
                raise ValueError(f"Invalid external context pattern definition: {pattern_name}")
            compiled_patterns.append((
                str(spec["kind"]), re.compile(str(spec["pattern"]), re.IGNORECASE),
            ))
        index_path = output_dir / "paper_context_index.json"
        db_path = output_dir / "paper_context.sqlite"
        sources = list(_iter_context_sources(paper_dir))
        fitz_module = None
        pdf_backend_version = "NOT_USED"
        if not sources:
            pdf_paths = [
                path for path in paper_dir.iterdir()
                if path.is_file() and path.suffix.lower() == ".pdf"
            ] if paper_dir.is_dir() else []
            pdf_paths.sort(key=lambda path: (
                bool(re.search(
                    r"(?:^|[._\-\s])(?:si|supp|supplement(?:ary)?)(?:[._\-\s]|$)",
                    path.stem,
                    re.IGNORECASE,
                )),
                path.name.casefold(),
            ))
            sources = [
                (path, path.relative_to(paper_dir).as_posix())
                for path in pdf_paths
            ]
            if sources:
                try:
                    import fitz as fitz_module
                except (ImportError, OSError):
                    fitz_module = None
                    pdf_backend_version = "UNAVAILABLE"
                else:
                    pdf_backend_version = str(
                        getattr(fitz_module, "VersionBind", None)
                        or getattr(fitz_module, "__version__", "UNKNOWN")
                    )
        source_fingerprints = []
        for path, relative in sources:
            try:
                source_fingerprints.append((relative, sha256_file(path)))
            except OSError as exc:
                source_fingerprints.append((relative, f"UNREADABLE:{type(exc).__name__}"))
        source_fingerprints.append(("__context_pattern_registry__", sha256_json(pattern_specs)))
        if any(path.suffix.lower() == ".pdf" for path, _ in sources):
            source_fingerprints.append(("__pdf_text_backend__", pdf_backend_version))
        fingerprint = _source_fingerprint(source_fingerprints)

        cached = _cached_index(index_path, db_path, fingerprint, memory_budget_bytes)
        if cached is not None:
            return cached

        entries: list[ContextEntry] = []
        estimated = 0
        connection = None
        temporary_db = None

        def persist(entry: ContextEntry):
            nonlocal connection, temporary_db, entries, estimated
            size = len(json.dumps(asdict(entry), ensure_ascii=False).encode("utf-8"))
            if connection is None and estimated + size <= memory_budget_bytes:
                entries.append(entry)
                estimated += size
                return
            if connection is None:
                fd, name = tempfile.mkstemp(prefix=".paper_context.", suffix=".sqlite", dir=output_dir)
                os.close(fd)
                temporary_db = Path(name)
                connection = sqlite3.connect(temporary_db)
                connection.execute(
                    "CREATE TABLE entries(kind TEXT, value TEXT, source_path TEXT, line_number INTEGER, snippet TEXT)"
                )
                connection.execute("CREATE INDEX idx_context_kind ON entries(kind)")
                if entries:
                    connection.executemany(
                        "INSERT INTO entries VALUES(?,?,?,?,?)",
                        [(item.kind, item.value, item.source_path, item.line_number, item.snippet)
                         for item in entries],
                    )
                    entries = []
            connection.execute(
                "INSERT INTO entries VALUES(?,?,?,?,?)",
                (entry.kind, entry.value, entry.source_path, entry.line_number, entry.snippet),
            )

        def persist_context_line(line: str, relative: str, line_number: int):
            text = " ".join(str(line).strip().split())
            if not text:
                return
            found = [("statement", text)]
            caption_evidence = extract_figure_caption_evidence(text)
            starts_with_figure_anchor = bool(FIGURE_ANCHOR_RE.match(text))
            if caption_evidence["has_figure_anchor"] and (
                starts_with_figure_anchor or caption_evidence["panel_labels"]
            ):
                found.append(("figure_caption_anchor", text[:500]))
                found.extend(
                    ("figure_panel_label", label)
                    for label in caption_evidence["panel_labels"]
                )
            for kind, pattern in compiled_patterns:
                found.extend(
                    (kind, match.group(0)) for match in pattern.finditer(text)
                )
            found.extend(
                ("statistics", match.group(0)) for match in ERROR_RE.finditer(text)
            )
            for kind, value in found:
                persist(ContextEntry(kind, value, relative, line_number, text[:500]))

        try:
            for path, relative in sources:
                if path.suffix.lower() == ".pdf":
                    if fitz_module is None:
                        continue
                    try:
                        with fitz_module.open(str(path)) as document:
                            try:
                                page_count = int(document.page_count)
                            except (AttributeError, TypeError, ValueError, RuntimeError):
                                LOGGER.debug(
                                    "Skipping unreadable PDF page count: %s",
                                    path,
                                    exc_info=True,
                                )
                                page_count = 0
                            line_number = 0
                            for page_index in range(page_count):
                                try:
                                    page = document.load_page(page_index)
                                    lines = page.get_text("text").splitlines()
                                except (
                                    AttributeError, OSError, TypeError, ValueError,
                                    RuntimeError,
                                ):
                                    LOGGER.debug(
                                        "Skipping unreadable PDF page %s:%s",
                                        path,
                                        page_index + 1,
                                        exc_info=True,
                                    )
                                    lines = []
                                for line in lines:
                                    line_number += 1
                                    persist_context_line(line, relative, line_number)
                    except (AttributeError, OSError, TypeError, ValueError, RuntimeError):
                        LOGGER.debug(
                            "Skipping unreadable PDF: %s", path, exc_info=True
                        )
                    continue

                try:
                    with path.open("r", encoding="utf-8-sig", errors="replace") as stream:
                        for line_number, line in enumerate(stream, 1):
                            persist_context_line(line, relative, line_number)
                except OSError:
                    continue

            if connection is not None:
                connection.commit()
                connection.close()
                connection = None
                os.replace(temporary_db, db_path)
                temporary_db = None
                storage = "sqlite"
                stored_entries = []
                estimated_size = memory_budget_bytes
            else:
                storage = "json"
                stored_entries = [asdict(entry) for entry in entries]
                estimated_size = estimated

            atomic_write_json(index_path, {
                "schema_version": "1.2",
                "fingerprint": fingerprint,
                "storage": storage,
                "estimated_memory_bytes": estimated_size,
                "entries": stored_entries,
            })
            if storage == "json" and db_path.exists():
                db_path.unlink()
        except Exception:
            if connection is not None:
                connection.close()
            if temporary_db is not None:
                try:
                    temporary_db.unlink()
                except FileNotFoundError:
                    pass
            raise

        return cls(entries, fingerprint, db_path if storage == "sqlite" else None)

    def search(self, kind: str, text: str = "", limit: int = 100) -> list[dict]:
        bounded_limit = max(1, int(limit))
        if self.db_path and self.db_path.exists():
            connection = sqlite3.connect(self.db_path)
            try:
                rows = connection.execute(
                    """SELECT kind,value,source_path,line_number,snippet
                       FROM entries WHERE kind=? AND value LIKE ?
                       ORDER BY rowid LIMIT ?""",
                    (kind, f"%{text}%", bounded_limit),
                ).fetchall()
            finally:
                connection.close()
            return [dict(zip(("kind", "value", "source_path", "line_number", "snippet"), row))
                    for row in rows]
        return [
            asdict(entry) for entry in self.entries
            if entry.kind == kind and text.casefold() in entry.value.casefold()
        ][:bounded_limit]
