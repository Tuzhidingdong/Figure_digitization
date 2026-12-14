from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Iterator

from .manifest import create_snapshot, storage_paper_id
from .models import PaperSnapshot
from .hashing import sha256_file

PAPER_MARKERS = {
    "paper_manifest.json",
    "figure_inventory.json",
    "figures.json",
    "figure_index.json",
    "main_analysis.md",
    "main_analysis.txt",
    "si_analysis.md",
    "si_analysis.txt",
}
ROOT_WEAK_MARKERS = {"manifest.json", "evidence_index.json"}


def discover_papers(input_root: Path) -> Iterator[Path]:
    """Yield paper directories lazily without mistaking a corpus root for one paper.

    A directory with an upstream manifest, Figure inventory, or extracted MAIN/SI
    analysis is a strong paper boundary. A nested PDF-only directory is still treated
    as an incomplete paper so the caller can report the missing upstream artifacts.
    The corpus root is only treated as one paper when it has no child directories.
    """
    root = input_root.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Input root does not exist or is not a directory: {root}")
    for directory, dirnames, filenames in os.walk(root):
        dirnames.sort()
        names = {name.casefold() for name in filenames}
        is_root = Path(directory).resolve() == root
        has_marker = bool(names.intersection(PAPER_MARKERS))
        has_weak_marker = bool(names.intersection(ROOT_WEAK_MARKERS))
        has_pdf = any(name.endswith(".pdf") for name in names)
        root_manifest_is_paper = is_root and has_weak_marker and not dirnames

        if (has_marker or (has_weak_marker and not is_root) or root_manifest_is_paper
                or (has_pdf and not is_root) or (has_pdf and is_root and not dirnames)):
            yield Path(directory)
            # Do not descend into an already identified paper's images/PDF/SI assets.
            dirnames[:] = []


def snapshot_paper(
    paper_dir: Path, input_root: Path, paper_id: str | None = None,
    external_path_root: Path | None = None,
) -> PaperSnapshot:
    relative_id = paper_id or paper_dir.resolve().relative_to(input_root.resolve()).as_posix()
    if relative_id == ".":
        relative_id = "root-paper"
    return create_snapshot(
        paper_dir, input_root, relative_id, external_path_root=external_path_root,
    )


def load_json_artifact(paper_dir: Path, relative_to_paper: str) -> dict | list | None:
    path = (paper_dir / relative_to_paper).resolve()
    try:
        path.relative_to(paper_dir.resolve())
    except ValueError as exc:
        raise ValueError("Artifact path escapes paper directory") from exc
    if not path.is_file():
        return None
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def locate_pdf(paper_dir: Path, input_root: Path, snapshot: PaperSnapshot) -> Path | None:
    """Return an indexed PDF or a hash-verified source PDF referenced by evidence_index."""
    root = input_root.resolve()
    for artifact in snapshot.artifacts:
        if artifact.role != "main_pdf":
            continue
        candidate = (root / artifact.path).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            continue
        if candidate.is_file() and candidate.suffix.lower() == ".pdf":
            try:
                if sha256_file(candidate) == artifact.sha256:
                    return candidate
            except OSError:
                pass
            return None
    candidate = snapshot.resolved_main_pdf
    if candidate and candidate.is_file() and candidate.suffix.lower() == ".pdf":
        expected = next(
            (str(source.get("sha256")) for source in snapshot.external_sources
             if source.get("status") in {"HASH_VERIFIED", "HASH_COMPUTED_NO_EXPECTED_SHA256"}
             and source.get("sha256")),
            None,
        )
        try:
            if expected and sha256_file(candidate) == expected:
                return candidate.resolve()
        except OSError:
            pass
    return None



def ensure_unique_paper_ids(papers: Iterator[Path], input_root: Path) -> Iterator[Path]:
    """Fail before writes if two source paths normalize to the same output paper ID."""
    seen: dict[str, str] = {}
    root = input_root.resolve()
    for paper in papers:
        relative = paper.resolve().relative_to(root).as_posix()
        paper_id = storage_paper_id("root-paper" if relative == "." else relative)
        previous = seen.get(paper_id)
        if previous is not None and previous != relative:
            raise ValueError(
                f"Paper ID normalization collision: {previous!r} and {relative!r} "
                f"both map to {paper_id!r}; rename or separate one source directory."
            )
        seen[paper_id] = relative
        yield paper



def validate_disjoint_roots(input_root: Path, output_root: Path) -> tuple[Path, Path]:
    """Require input and output roots to be disjoint trees."""
    source = input_root.resolve()
    destination = output_root.resolve()
    if (source == destination
            or source in destination.parents
            or destination in source.parents):
        raise ValueError(
            "Input and output roots must be separate, non-overlapping directory trees"
        )
    return source, destination

def build_raw_pdf_inventory(
    main_pdf: str | Path,
    si_pdfs: list[str | Path] | tuple[str | Path, ...] | None,
    output_dir: str | Path,
    backend: str | object = "auto",
    **options,
) -> dict:
    """Explicitly build a figure inventory from raw MAIN and SI PDF files.

    This opt-in entry point does not change discovery or loading of existing
    preprocessed paper packages.
    """
    from .pdf_layout_adapter import extract_figures_from_pdfs

    return extract_figures_from_pdfs(
        main_pdf=main_pdf,
        si_pdfs=si_pdfs,
        output_dir=output_dir,
        backend=backend,
        **options,
    )
