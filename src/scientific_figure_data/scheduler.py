from __future__ import annotations

import os
import shutil
import stat
import time
import json
import ntpath
import traceback
from collections import deque
from dataclasses import replace
import tempfile
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from multiprocessing import get_context
from pathlib import Path
from typing import Iterable

from .models import JobState, PaperSnapshot, utc_now
from .manifest import storage_paper_id
from .adapter import snapshot_paper, validate_disjoint_roots
from .storage import connect_catalog, Catalog
from .hashing import atomic_write_json, sha256_json


_WINDOWS_EXTENDED_PATH_THRESHOLD = 240


def _is_windows() -> bool:
    return os.name == "nt"


def _windows_extended_path(path: Path | str, *, force: bool = False) -> str:
    """Return a Windows extended-length path when needed (or explicitly requested).

    The extended-length prefix bypasses the legacy MAX_PATH limit even when
    the system-wide LongPathsEnabled policy is disabled, including for UNC paths.
    """
    raw_path = os.fspath(path)
    if not _is_windows():
        return raw_path
    if raw_path.startswith("\\\\?\\"):
        return raw_path
    absolute_path = ntpath.abspath(raw_path)
    if not force and len(absolute_path) < _WINDOWS_EXTENDED_PATH_THRESHOLD:
        return absolute_path
    if absolute_path.startswith("\\\\"):
        return "\\\\?\\UNC\\" + absolute_path[2:]
    return "\\\\?\\" + absolute_path


def _filesystem_path(path: Path | str, *, force: bool = False) -> Path:
    return Path(_windows_extended_path(path, force=force))


def _rmtree_readonly_onerror(function, path, exc_info):
    """Clear a read-only attribute and retry a failed recursive-delete operation."""
    try:
        os.chmod(path, stat.S_IWRITE)
        function(path)
    except OSError:
        error = exc_info[1] if exc_info and len(exc_info) > 1 else None
        if error is not None:
            raise error
        raise


def _rmtree_with_readonly_retry(path: Path | str, *, ignore_errors: bool = False) -> None:
    """Run rmtree with Windows read-only-file recovery while preserving ignore semantics."""
    try:
        shutil.rmtree(path, onerror=_rmtree_readonly_onerror)
    except OSError:
        if not ignore_errors:
            raise


def _worker_initializer(
    temp_directory: str | None = None,
    worker_log_directory: str | None = None,
):
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"
    os.environ["NUMEXPR_NUM_THREADS"] = "1"
    if temp_directory:
        for variable in ("TMP", "TEMP", "TMPDIR"):
            os.environ[variable] = temp_directory
        import tempfile
        tempfile.tempdir = temp_directory

    # A spawned worker must not keep the caller's stdout/stderr pipe open.
    # This is especially important on Windows, where a surviving child can
    # otherwise prevent PowerShell/Tee-Object from observing end-of-file after
    # an abnormal parent exit. Keep worker diagnostics in a per-run log instead.
    if worker_log_directory:
        from pathlib import Path
        Path(worker_log_directory).mkdir(parents=True, exist_ok=True)
        log_path = Path(worker_log_directory) / f"worker-{os.getpid()}.log"
        try:
            import sys
            for stream in (sys.stdout, sys.stderr):
                try:
                    stream.flush()
                except Exception:
                    pass
            log_handle = open(log_path, "a", encoding="utf-8", buffering=1)
            os.dup2(log_handle.fileno(), 1)
            os.dup2(log_handle.fileno(), 2)
            log_handle.close()
        except OSError:
            # Fall back to os.devnull so the worker still releases inherited
            # console/pipe handles even when the diagnostic directory is not writable.
            devnull = open(os.devnull, "w", encoding="utf-8")
            os.dup2(devnull.fileno(), 1)
            os.dup2(devnull.fileno(), 2)
            devnull.close()

    try:
        import cv2
        cv2.setNumThreads(1)
    except ImportError:
        pass

    # ProcessPoolExecutor workers may be executing native OCR/image code when
    # their parent disappears. The parent sentinel is more reliable than PID
    # polling (which can be confused by PID reuse); exit promptly if orphaned.
    try:
        from multiprocessing import parent_process
        from threading import Thread

        parent = parent_process()
        if parent is not None:
            def watch_parent():
                while True:
                    try:
                        if not parent.is_alive():
                            os._exit(0)
                    except Exception:
                        os._exit(0)
                    time.sleep(1.0)

            Thread(
                target=watch_parent,
                name="sfd-parent-liveness-guard",
                daemon=True,
            ).start()
    except Exception:
        # The bounded executor shutdown remains the fallback if a runtime does
        # not expose parent_process() as expected.
        pass


def _shutdown_executor_bounded(
    executor, grace_seconds: float = 8.0, graceful_wait: bool = False,
) -> dict:
    """Stop only this executor's children, with a bounded wait and escalation.

    ProcessPoolExecutor.shutdown(wait=True) can wait forever for a stuck native
    worker. Capture the executor-owned process handles, request normal shutdown,
    then terminate/kill only those exact children if they do not exit in time.
    """
    if executor is None:
        return {"status": "NOT_CREATED", "workers": []}

    processes = list((getattr(executor, "_processes", None) or {}).values())
    shutdown_error = None
    try:
        if graceful_wait:
            # Normal completion has no pending futures; wait for the manager thread
            # to exit cleanly instead of racing its process-replacement loop.
            executor.shutdown(wait=True, cancel_futures=False)
        else:
            executor.shutdown(wait=False, cancel_futures=True)
    except TypeError:
        try:
            executor.shutdown(wait=False)
        except Exception as exc:
            shutdown_error = f"{type(exc).__name__}: {exc}"
    except Exception as exc:
        shutdown_error = f"{type(exc).__name__}: {exc}"

    deadline = time.monotonic() + max(0.0, float(grace_seconds))
    for process in processes:
        try:
            process.join(timeout=max(0.0, deadline - time.monotonic()))
        except (AssertionError, OSError, ValueError):
            continue

    worker_reports = []
    for process in processes:
        try:
            alive = process.is_alive()
        except (AssertionError, OSError, ValueError):
            alive = False
        action = "EXITED_GRACEFULLY"
        if alive:
            action = "TERMINATE_SENT"
            try:
                process.terminate()
                process.join(timeout=2.0)
            except (AssertionError, OSError, ValueError):
                pass
            try:
                alive = process.is_alive()
            except (AssertionError, OSError, ValueError):
                alive = False
        if alive and callable(getattr(process, "kill", None)):
            action = "KILL_SENT"
            try:
                process.kill()
                process.join(timeout=2.0)
            except (AssertionError, OSError, ValueError):
                pass
            try:
                alive = process.is_alive()
            except (AssertionError, OSError, ValueError):
                alive = False
        worker_reports.append({
            "pid": getattr(process, "pid", None),
            "exitcode": getattr(process, "exitcode", None),
            "action": action,
            "still_alive": bool(alive),
        })

    return {
        "status": (
            "WORKERS_REAPED" if not any(item["still_alive"] for item in worker_reports)
            else "WORKER_REMAINS_AFTER_KILL"
        ),
        "shutdown_error": shutdown_error,
        "workers": worker_reports,
    }



def _profile_axis_hints(item: dict, inherited: dict | None = None) -> dict:
    hints = dict(inherited or {})
    supplied = item.get("axis_hints")
    if isinstance(supplied, dict):
        hints.update(supplied)
    axes = item.get("axes")
    if isinstance(axes, dict):
        hints.update(axes)
    for key in (
        "x_label", "x_axis_label", "x_axis_title", "x_axis",
        "y_label", "y_axis_label", "y_axis_title", "y_axis",
    ):
        if item.get(key) not in (None, ""):
            hints[key] = item[key]
    return hints


def _profile_figure_uses_si_pdf(source_figure: dict) -> bool:
    """Identify supplementary-document figures without relying on PDF file order."""
    figure_id = str(source_figure.get("figure_id") or source_figure.get("id") or "").strip().upper()
    if figure_id.startswith("SI_"):
        return True
    values = []
    for key in ("document_role", "source_document", "source_doc_type", "doc_type"):
        value = source_figure.get(key)
        if isinstance(value, dict):
            values.extend(value.get(name) for name in ("role", "document_role", "doc_type", "type", "path", "name"))
        elif value not in (None, ""):
            values.append(value)
    for value in values:
        text = str(value).strip().casefold().replace("_", " ").replace("-", " ")
        if text in {"si", "supplement", "supplementary", "supplementary information", "supporting information"} or "supplement" in text or text.endswith("/si.pdf") or text.endswith("\\si.pdf") or text.startswith("si "):
            return True
    return False


def _profile_vector_pdf_path(input_root: Path, paper_dir: Path, snapshot: PaperSnapshot, source_figure: dict) -> Path | None:
    """Resolve the exact Main or SI PDF for one inventory record; never cross roles."""
    root = input_root.resolve()
    package = paper_dir.resolve()
    is_si = _profile_figure_uses_si_pdf(source_figure)

    def accept(value, *, package_first=False):
        if not isinstance(value, (str, Path)) or not str(value).strip():
            return None
        raw = Path(value).expanduser()
        candidates = (raw,) if raw.is_absolute() else ((package / raw, root / raw) if package_first else (root / raw, package / raw))
        for candidate in candidates:
            try:
                resolved = candidate.resolve()
                resolved.relative_to(root)
                if resolved.is_file() and resolved.suffix.casefold() == ".pdf":
                    return resolved
            except (OSError, RuntimeError, TypeError, ValueError):
                continue
        return None

    explicit_fields = (
        ("si_pdf_path", "supplementary_pdf_path", "supplement_pdf_path", "source_pdf_path", "source_document_pdf_path", "document_pdf_path", "pdf_path", "pdf_file", "source_pdf", "supplementary_pdf", "pdf")
        if is_si else
        ("main_pdf_path", "source_pdf_path", "source_document_pdf_path", "document_pdf_path", "pdf_path", "pdf_file", "source_pdf", "pdf")
    )
    for field in explicit_fields:
        value = source_figure.get(field)
        if isinstance(value, dict):
            value = next((value.get(key) for key in ("path", "pdf_path", "file_path", "relative_path") if value.get(key)), None)
        candidate = accept(value, package_first=True)
        if candidate is not None:
            return candidate

    roles = {"si_pdf"} if is_si else {"main_pdf"}
    for artifact in sorted((item for item in snapshot.artifacts if str(item.role).casefold() in roles), key=lambda item: str(item.path).casefold()):
        candidate = accept(artifact.path)
        if candidate is not None:
            return candidate

    if is_si:
        for relative_directory in ("supplementary", "si", "preprocessed/supplementary", "preprocessed/si"):
            directory = package / relative_directory
            try:
                if directory.is_dir():
                    for candidate in sorted(directory.rglob("*.pdf"), key=lambda item: item.as_posix().casefold()):
                        resolved = accept(candidate, package_first=True)
                        if resolved is not None:
                            return resolved
            except OSError:
                continue
        return None

    resolved_main = accept(snapshot.resolved_main_pdf)
    if resolved_main is not None:
        return resolved_main
    try:
        from .adapter import locate_pdf
        return accept(locate_pdf(package, root, snapshot))
    except Exception:
        return None


def _profile_vector_axis_hints(pdf_path: Path | None, source_figure: dict, scan_cache: dict[Path, dict]) -> tuple[dict[str, list[str]], bool]:
    """Read one page from a per-PDF cached vector scan, failing closed on any defect."""
    import math
    if pdf_path is None:
        return {}, False
    page_value = source_figure.get("page") or source_figure.get("page_number")
    try:
        if isinstance(page_value, bool):
            return {}, False
        page_number = int(page_value)
        if page_number < 1 or float(page_value) != page_number:
            return {}, False
        resolved_pdf = Path(pdf_path).resolve()
        if not resolved_pdf.is_file():
            return {}, False
        if resolved_pdf not in scan_cache:
            from .vector_axis_scan import scan_pdf_vector_axes_by_page
            try:
                scan_cache[resolved_pdf] = scan_pdf_vector_axes_by_page(resolved_pdf)
            except Exception:
                scan_cache[resolved_pdf] = {}
        page_result = scan_cache[resolved_pdf].get(page_number)
        if not isinstance(page_result, dict):
            return {}, False
        hints: dict[str, list[str]] = {}
        raw_bbox = source_figure.get("bbox") or source_figure.get("bounding_box")
        bbox = None
        try:
            values = tuple(float(value) for value in raw_bbox)
            if len(values) == 4 and all(math.isfinite(value) for value in values) and values[2] > values[0] and values[3] > values[1]:
                bbox = values
        except (TypeError, ValueError, OverflowError):
            bbox = None
        if bbox is not None:
            x0, y0, x1, y1 = bbox
            expanded = (x0 - 24.0, y0 - 24.0, x1 + 24.0, y1 + 24.0)
            width = x1 - x0
            left, right = [], []
            for line in page_result.get("all_lines", []):
                if not isinstance(line, dict):
                    continue
                try:
                    line_bbox = tuple(float(value) for value in line.get("bbox", ()))
                    if len(line_bbox) != 4 or not all(math.isfinite(value) for value in line_bbox):
                        continue
                    center_x = (line_bbox[0] + line_bbox[2]) / 2.0
                    center_y = (line_bbox[1] + line_bbox[3]) / 2.0
                except (TypeError, ValueError, OverflowError):
                    continue
                if not (expanded[0] <= center_x <= expanded[2] and expanded[1] <= center_y <= expanded[3]):
                    continue
                label = str(line.get("text") or "").strip()
                if not label:
                    continue
                if center_x <= x0 + 0.45 * width:
                    left.append(label)
                elif center_x >= x0 + 0.55 * width:
                    right.append(label)
            if left:
                hints["vector_y_left"] = left
            if right:
                hints["vector_y_right"] = right
        else:
            for side in ("left", "right"):
                values = page_result.get(f"y_{side}")
                if isinstance(values, str):
                    values = [values]
                if isinstance(values, (list, tuple)):
                    labels = [str(value).strip() for value in values if str(value).strip()]
                    if labels:
                        hints[f"vector_y_{side}"] = labels
        return hints, True
    except (OSError, RuntimeError, TypeError, ValueError, OverflowError):
        return {}, False


def _append_vector_axis_page_fallbacks(
    figures: list,
    profile: dict,
    pdf_paths: dict[str, Path | list[Path] | tuple[Path, ...] | None],
    scan_cache: dict[Path, dict] | None = None,
) -> list:
    """Append profile-matched candidates for pages with rotated axis labels."""
    import math

    selection = profile.get("target_selection") if isinstance(profile, dict) else None
    if not isinstance(selection, dict) or selection.get("allow_axis_title_override") is not True:
        return figures

    from .profiles import match_target_figure

    cache = scan_cache if isinstance(scan_cache, dict) else {}
    existing_pages: set[tuple[str, int]] = set()
    existing_ids: set[str] = set()
    for figure in figures:
        if not isinstance(figure, dict):
            continue
        for key in ("figure_id", "id"):
            value = figure.get(key)
            if value not in (None, ""):
                existing_ids.add(str(value))
        raw_page = figure.get("page_number") or figure.get("page")
        try:
            if isinstance(raw_page, bool):
                continue
            page_number = int(raw_page)
            if page_number < 1 or float(raw_page) != page_number:
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        doc_role = "SI" if _profile_figure_uses_si_pdf(figure) else "MAIN"
        existing_pages.add((doc_role, page_number))

    for doc_role in ("MAIN", "SI"):
        raw_paths = pdf_paths.get(doc_role)
        paths = raw_paths if isinstance(raw_paths, (list, tuple)) else (raw_paths,)
        for raw_path in paths:
            if raw_path is None:
                continue
            try:
                pdf_path = Path(raw_path).resolve()
                if not pdf_path.is_file():
                    continue
                if pdf_path not in cache:
                    try:
                        from .vector_axis_scan import scan_pdf_vector_axes_by_page
                        cache[pdf_path] = scan_pdf_vector_axes_by_page(pdf_path)
                    except Exception:
                        cache[pdf_path] = {}
                page_results = cache.get(pdf_path)
                if not isinstance(page_results, dict):
                    continue
            except (OSError, RuntimeError, TypeError, ValueError):
                continue

            for raw_page_number, page_result in page_results.items():
                try:
                    if isinstance(raw_page_number, bool):
                        continue
                    page_number = int(raw_page_number)
                    if page_number < 1 or float(raw_page_number) != page_number:
                        continue
                except (TypeError, ValueError, OverflowError):
                    continue
                page_key = (doc_role, page_number)
                if page_key in existing_pages or not isinstance(page_result, dict):
                    continue

                region_bbox = page_result.get("region_bbox")
                if not isinstance(region_bbox, (list, tuple)):
                    continue
                try:
                    bbox_values = tuple(float(value) for value in region_bbox)
                    if (
                        len(bbox_values) != 4
                        or not all(math.isfinite(value) for value in bbox_values)
                        or bbox_values[2] <= bbox_values[0]
                        or bbox_values[3] <= bbox_values[1]
                    ):
                        continue
                except (TypeError, ValueError, OverflowError):
                    continue

                vector_y_left: list[str] = []
                vector_y_right: list[str] = []
                all_lines = page_result.get("all_lines", [])
                if not isinstance(all_lines, (list, tuple)):
                    continue
                for line in all_lines:
                    if not isinstance(line, dict) or line.get("rotated") is not True:
                        continue
                    raw_text = line.get("text")
                    if not isinstance(raw_text, str) or not 1 <= len(raw_text) <= 60:
                        continue
                    text = raw_text.strip()
                    if not text:
                        continue
                    side = line.get("side")
                    if side == "LEFT":
                        vector_y_left.append(text)
                    elif side == "RIGHT":
                        vector_y_right.append(text)

                hints: dict[str, list[str]] = {}
                if vector_y_left:
                    hints["vector_y_left"] = vector_y_left
                if vector_y_right:
                    hints["vector_y_right"] = vector_y_right
                if not hints:
                    continue

                try:
                    match = match_target_figure("", hints, profile)
                except Exception:
                    continue
                if not isinstance(match, dict) or match.get("status") != "MATCHED":
                    continue

                figure_id = f"VEC_{doc_role}_P{page_number}_01"
                if figure_id in existing_ids:
                    continue
                figures.append({
                    "figure_id": figure_id,
                    "id": figure_id,
                    "doc_type": doc_role,
                    "document_role": "si_pdf" if doc_role == "SI" else "main_pdf",
                    "page": page_number,
                    "page_number": page_number,
                    "bbox": list(region_bbox),
                    "caption": "",
                    "source": "VECTOR_AXIS_PAGE_FALLBACK",
                    "vector_axis_scan_used": True,
                    "profile_match_reason": match.get("reason"),
                    "target_y_axis_side": match.get("target_y_axis_side"),
                    "axis_hints": hints,
                })
                existing_pages.add(page_key)
                existing_ids.add(figure_id)

    return figures


def _profile_inventory_payload(data: object) -> tuple[list, tuple[str, ...] | None]:
    if isinstance(data, list):
        return data, None
    if isinstance(data, dict):
        for key in ("figures", "items", "figure_inventory", "figure_index"):
            value = data.get(key)
            if isinstance(value, list):
                return value, (key,)
            if isinstance(value, dict) and isinstance(value.get("figures"), list):
                return value["figures"], (key, "figures")
    raise ValueError("Task Profile pre-filter requires a readable Figure inventory array")


def _set_profile_inventory_payload(data: object, figures: list, container: tuple[str, ...] | None):
    if container is None:
        return figures
    result = dict(data)
    target = result
    for key in container[:-1]:
        target[key] = dict(target[key])
        target = target[key]
    target[container[-1]] = figures
    return result


def _profile_inventory_relative_path(snapshot: PaperSnapshot) -> Path:
    preferred = {"figure_inventory": 0, "evidence_index": 1}
    candidates = sorted(
        (
            artifact for artifact in snapshot.artifacts
            if artifact.role in preferred and Path(artifact.path).suffix.lower() == ".json"
        ),
        key=lambda item: (preferred[item.role], item.path.casefold()),
    )
    if not candidates:
        raise ValueError("Task Profile pre-filter cannot find a Figure inventory artifact")
    artifact_path = Path(candidates[0].path)
    try:
        return artifact_path.relative_to(Path(snapshot.source_dir))
    except ValueError:
        return Path(artifact_path.name)


def _profile_panel_label(panel: dict, panel_index: int, figure: dict) -> str | None:
    """Resolve a panel's caption-letter identity without guessing from geometry."""
    def normalize(value):
        if value in (None, ""):
            return None
        text = str(value).strip().replace("(", "").replace(")", "").strip()
        return text.upper() if len(text) == 1 and text.isalpha() else None

    for key in ("panel_label", "label", "letter"):
        label = normalize(panel.get(key))
        if label:
            return label

    segmentation = figure.get("panel_segmentation")
    labels = (
        segmentation.get("caption_panel_labels", [])
        if isinstance(segmentation, dict) else []
    )
    if isinstance(labels, list) and 0 < panel_index <= len(labels):
        label = normalize(labels[panel_index - 1])
        if label:
            return label

    # A single-letter panel ID is an explicit label; IDs such as "auto-01"
    # deliberately remain unresolved.
    for key in ("panel_id", "id"):
        label = normalize(panel.get(key))
        if label:
            return label
    return None


def _filter_inherited_panel_caption(
    panel_match: dict, panel_label: str | None, *, caption_inherited: bool,
) -> tuple[dict, str | None]:
    """Apply labelled sub-caption evidence to panels that inherit the figure caption.

    A figure-level lead-in match applies to the figure as a whole and therefore
    disables letter filtering. Otherwise, only labels with positive caption
    evidence are retained; excluded and unmentioned labelled panels stay out.
    Unknown panel labels preserve the original decision and are auditable.
    """
    if not caption_inherited:
        return panel_match, None

    matched = {
        str(value).upper()
        for value in panel_match.get("matched_panel_labels", [])
        if value not in (None, "")
    }
    excluded = {
        str(value).upper()
        for value in panel_match.get("excluded_panel_labels", [])
        if value not in (None, "")
    }
    if not matched and not excluded:
        return panel_match, None

    evidence = panel_match.get("evidence", [])
    has_figure_lead_in_match = any(
        isinstance(item, dict)
        and item.get("field") == "caption_include_patterns"
        and item.get("source") == "caption"
        and not item.get("panel_label")
        for item in evidence
    )
    if has_figure_lead_in_match:
        return panel_match, "UNLABELLED_FIGURE_LEAD_IN_MATCH"
    if panel_label is None:
        return panel_match, "SUBCAPTION_LABEL_UNRESOLVED"

    label = panel_label.upper()
    updated = dict(panel_match)
    if label in matched:
        updated["status"] = "MATCHED"
        updated["reason"] = "POSITIVE_SUBCAPTION_MATCH"
        return updated, "MATCHED_SUBCAPTION"
    updated["status"] = "SKIPPED_OUT_OF_PROFILE_SCOPE"
    if label in excluded:
        updated["reason"] = "EXCLUDED_BY_PROFILE_PATTERN"
        return updated, "EXCLUDED_SUBCAPTION"
    updated["reason"] = "NO_POSITIVE_SUBCAPTION_MATCH"
    return updated, "NO_POSITIVE_SUBCAPTION_MATCH"



def _profile_raster_axis_scan(
    source_paper: Path,
    figure: dict,
    *,
    max_recognition_calls: int = 160,
    resolved_image_path: Path | None = None,
) -> dict:
    """Run bounded, fail-closed raster axis-strip recognition for one figure.

    ``resolved_image_path`` is accepted only from the pipeline after its own
    local/layout-temp asset validation; ordinary scheduler calls remain rooted
    beneath ``source_paper``.
    """
    try:
        if resolved_image_path is not None:
            image_path = Path(resolved_image_path).resolve()
        else:
            raw_image = figure.get("image_path") or figure.get("source_image_asset_path")
            if not isinstance(raw_image, str) or not raw_image.strip():
                return {"status": "UNAVAILABLE", "reason": "NO_LOCAL_IMAGE"}
            image_path = (source_paper / raw_image).resolve()
            image_path.relative_to(source_paper.resolve())
        if not image_path.is_file():
            return {"status": "UNAVAILABLE", "reason": "IMAGE_NOT_FOUND"}
        expected_hash = str(figure.get("image_asset_sha256") or "").strip().lower()
        if expected_hash:
            from .hashing import sha256_file
            if sha256_file(image_path) != expected_hash:
                return {"status": "UNAVAILABLE", "reason": "IMAGE_HASH_MISMATCH"}
        from .axis_strip_ocr import _cached_recognizer, scan_figure_axis_strips
        if _cached_recognizer() is None:
            return {
                "status": "UNAVAILABLE",
                "reason": "RAPIDOCR_NOT_INSTALLED",
                "sided_y_texts": {"LEFT": [], "RIGHT": []},
                "records": [],
                "recognition_count": 0,
            }
        from .panel_segmentation import detect_panel_regions
        segmentation = detect_panel_regions(
            image_path,
            caption=str(figure.get("caption") or figure.get("title") or ""),
        )
        panels = segmentation.get("panels") if isinstance(segmentation, dict) else None
        if (
            isinstance(segmentation, dict)
            and segmentation.get("status") == "SINGLE_PLOT_FRAME_DETECTED"
            and isinstance(segmentation.get("plot_frame_bbox_pixels"), (list, tuple))
        ):
            from PIL import Image
            with Image.open(image_path) as image:
                image_width, image_height = image.size
            panels = [{
                "bbox": [0, 0, image_width, image_height],
                "plot_box": segmentation["plot_frame_bbox_pixels"],
                "plot_box_coordinate_space": "PANEL_IMAGE_PIXELS",
            }]
        scan_result = scan_figure_axis_strips(
            image_path,
            panels=panels if isinstance(panels, list) else None,
            max_recognition_calls=max_recognition_calls,
        )
        if isinstance(scan_result, dict):
            scan_result["panel_count"] = (
                len(panels) if isinstance(panels, list) else 0
            )
        return scan_result
    except Exception as exc:
        return {
            "status": "UNAVAILABLE",
            "reason": f"{type(exc).__name__}: {exc}",
            "sided_y_texts": {"LEFT": [], "RIGHT": []},
            "records": [],
            "recognition_count": 0,
        }


def _match_raster_axis_strip_profile(
    caption: str,
    axis_hints: dict,
    scan_result: dict,
    profile: dict,
):
    """Apply only profile-supplied axis title rules to sided raster OCR text."""
    from .profiles import match_target_figure

    selection = profile.get("target_selection") if isinstance(profile, dict) else None
    if (
        not isinstance(selection, dict)
        or selection.get("allow_axis_title_override") is not True
        or not selection.get("y_axis_title_patterns")
        or not isinstance(scan_result, dict)
    ):
        return dict(axis_hints or {}), None
    sided = scan_result.get("sided_y_texts")
    if not isinstance(sided, dict):
        return dict(axis_hints or {}), None
    merged = dict(axis_hints or {})
    for side in ("LEFT", "RIGHT"):
        values = sided.get(side)
        if isinstance(values, str):
            values = [values]
        if isinstance(values, (list, tuple)):
            labels = [str(value).strip() for value in values if str(value).strip()]
            if labels:
                merged[f"y_{side.lower()}"] = labels
    if not merged.get("y_left") and not merged.get("y_right"):
        return merged, None
    try:
        match = match_target_figure(
            caption, merged, profile, sided_y_texts=sided,
        )
    except Exception:
        return merged, None
    return merged, match

def _task_profile_pre_filter(
    input_root: Path,
    paper_relative: str,
    snapshot: PaperSnapshot,
    profile: dict,
    *,
    vector_scan_cache: dict[Path, dict] | None = None,
    vector_scan_pdf_paths: dict[str, Path] | None = None,
) -> tuple[Path, PaperSnapshot, dict]:
    """Build a read-only hardlink overlay with only in-scope Figures and Panels."""
    from .profiles import match_target_figure

    source_paper = _filesystem_path(input_root / paper_relative, force=True).resolve()
    inventory_relative = _profile_inventory_relative_path(snapshot)
    source_inventory = _filesystem_path(source_paper / inventory_relative, force=True).resolve()
    try:
        source_inventory.relative_to(source_paper)
    except ValueError as exc:
        raise ValueError("Task Profile inventory path escapes the source paper directory") from exc
    if not source_inventory.is_file():
        raise FileNotFoundError(f"Task Profile inventory artifact is missing: {source_inventory}")
    try:
        import json
        with source_inventory.open("r", encoding="utf-8-sig") as handle:
            original_payload = json.load(handle)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Unable to read Task Profile Figure inventory: {exc}") from exc

    figures, container = _profile_inventory_payload(original_payload)
    filtered_figures = []
    matched_figure_records = []
    skipped_figure_records = []
    matched_panel_records = []
    skipped_panel_records = []
    total_panels = 0
    vector_scan_cache = vector_scan_cache if isinstance(vector_scan_cache, dict) else {}
    target_selection = profile.get("target_selection") if isinstance(profile, dict) else {}
    allow_axis_title_override = bool(
        isinstance(target_selection, dict)
        and target_selection.get("allow_axis_title_override") is True
    )
    has_axis_title_patterns = bool(
        isinstance(target_selection, dict)
        and target_selection.get("y_axis_title_patterns")
    )
    remaining_raster_axis_ocr_calls = 600
    remaining_raster_axis_ocr_figures = 24
    if allow_axis_title_override:
        page_pdf_paths = {}
        for doc_role in ("MAIN", "SI"):
            try:
                page_pdf_paths[doc_role] = _profile_vector_pdf_path(
                    input_root, source_paper, snapshot, {"doc_type": doc_role},
                )
                if page_pdf_paths[doc_role] is not None and vector_scan_pdf_paths is not None:
                    vector_scan_pdf_paths[doc_role] = Path(page_pdf_paths[doc_role]).resolve()
            except Exception:
                page_pdf_paths[doc_role] = None
        _append_vector_axis_page_fallbacks(
            figures, profile, page_pdf_paths, vector_scan_cache,
        )

    for index, raw_figure in enumerate(figures, 1):
        if not isinstance(raw_figure, dict):
            skipped_figure_records.append({
                "figure_id": f"Figure{index}",
                "reason": "INVALID_FIGURE_RECORD",
                "evidence": [],
            })
            continue
        figure = dict(raw_figure)
        figure_id = str(figure.get("figure_id") or figure.get("id") or f"Figure{index}")
        figure_caption = figure.get("caption") or figure.get("title")
        figure_axes = _profile_axis_hints(figure)
        figure_match = match_target_figure(figure_caption, figure_axes, profile)
        vector_axis_scan_used = bool(figure.get("vector_axis_scan_used"))
        if allow_axis_title_override and figure_match.get("status") != "MATCHED":
            vector_pdf = _profile_vector_pdf_path(input_root, source_paper, snapshot, figure)
            vector_hints, vector_axis_scan_used = _profile_vector_axis_hints(
                vector_pdf, figure, vector_scan_cache,
            )
            if vector_hints:
                figure_axes.update(vector_hints)
                existing_axis_hints = figure.get("axis_hints")
                figure_axis_hints = (
                    dict(existing_axis_hints)
                    if isinstance(existing_axis_hints, dict) else {}
                )
                figure_axis_hints.update(vector_hints)
                figure["axis_hints"] = figure_axis_hints
                figure_match = match_target_figure(figure_caption, figure_axes, profile)

        raster_axis_title_match = False
        if (
            allow_axis_title_override
            and has_axis_title_patterns
            and figure_match.get("status") != "MATCHED"
            and remaining_raster_axis_ocr_calls > 0
            and remaining_raster_axis_ocr_figures > 0
        ):
            remaining_raster_axis_ocr_figures -= 1
            raster_scan = _profile_raster_axis_scan(
                source_paper,
                figure,
                max_recognition_calls=remaining_raster_axis_ocr_calls,
            )
            used_calls = int(raster_scan.get("recognition_count") or 0)
            remaining_raster_axis_ocr_calls = max(
                0, remaining_raster_axis_ocr_calls - max(0, used_calls),
            )
            raster_axes, raster_match = _match_raster_axis_strip_profile(
                figure_caption, figure_axes, raster_scan, profile,
            )
            if isinstance(raster_match, dict) and raster_match.get("status") == "MATCHED":
                figure_axes = raster_axes
                figure_axis_hints = (
                    dict(figure.get("axis_hints"))
                    if isinstance(figure.get("axis_hints"), dict) else {}
                )
                figure_axis_hints.update({
                    key: value for key, value in raster_axes.items()
                    if key in {"y_left", "y_right"}
                })
                figure["axis_hints"] = figure_axis_hints
                figure["axis_strip_ocr"] = {
                    "status": "MATCHED",
                    "method": "RAPIDOCR_REC_ONLY",
                    "recognition_count": used_calls,
                    "sided_y_texts": raster_scan.get("sided_y_texts", {}),
                }
                figure_match = raster_match
                raster_axis_title_match = True

        if figure_match.get("status") == "MATCHED":
            if figure_match.get("target_y_axis_side"):
                figure["target_y_axis_side"] = figure_match.get("target_y_axis_side")
            figure["profile_match_reason"] = (
                "RASTER_AXIS_TITLE_MATCH" if raster_axis_title_match
                else figure_match.get("reason")
            )
            if raster_axis_title_match:
                figure["profile_axis_match_reason"] = figure_match.get("reason")
            figure["vector_axis_scan_used"] = bool(vector_axis_scan_used)
        if figure_match.get("reason") == "EXCLUDED_BY_PROFILE_PATTERN":
            skipped_figure_records.append({
                "figure_id": figure_id,
                "reason": figure_match["reason"],
                "evidence": figure_match.get("evidence", []),
            })
            continue

        panels = figure.get("panels")
        if isinstance(panels, list) and panels:
            selected_panels = []
            for panel_index, raw_panel in enumerate(panels, 1):
                total_panels += 1
                panel = dict(raw_panel) if isinstance(raw_panel, dict) else {"label": str(raw_panel)}
                panel_id = str(panel.get("panel_id") or panel.get("id") or panel_index)
                explicit_panel_caption = panel.get("caption") or panel.get("title")
                caption_inherited = not bool(explicit_panel_caption)
                panel_caption = explicit_panel_caption or figure_caption
                panel_axes = _profile_axis_hints(panel, figure_axes)
                panel_match = match_target_figure(panel_caption, panel_axes, profile)
                panel_label = _profile_panel_label(panel, panel_index, figure)
                if panel_match.get("status") == "MATCHED" and panel_match.get("reason") in {
                    "VECTOR_AXIS_TITLE_MATCH", "AXIS_TITLE_SIDE_MATCH",
                }:
                    panel_filter_status = (
                        "RASTER_AXIS_TITLE_MATCH"
                        if raster_axis_title_match and panel_match.get("reason") == "AXIS_TITLE_SIDE_MATCH"
                        else panel_match.get("reason")
                    )
                else:
                    panel_match, panel_filter_status = _filter_inherited_panel_caption(
                        panel_match, panel_label, caption_inherited=caption_inherited,
                    )
                record = {
                    "figure_id": figure_id,
                    "panel_id": panel_id,
                    "panel_label": panel_label,
                    "panel_filter_status": panel_filter_status,
                    "matched_panel_labels": panel_match.get("matched_panel_labels", []),
                    "excluded_panel_labels": panel_match.get("excluded_panel_labels", []),
                    "reason": panel_match.get("reason"),
                    "target_y_axis_side": panel_match.get("target_y_axis_side"),
                    "evidence": panel_match.get("evidence", []),
                }
                if panel_match["status"] == "MATCHED":
                    selected_panels.append(panel)
                    matched_panel_records.append(record)
                else:
                    skipped_panel_records.append(record)
            if not selected_panels:
                skipped_figure_records.append({
                    "figure_id": figure_id,
                    "reason": "NO_PANELS_MATCHED",
                    "evidence": figure_match.get("evidence", []),
                })
                continue
            figure["panels"] = selected_panels
            filtered_figures.append(figure)
            matched_figure_records.append({
                "figure_id": figure_id,
                "reason": "PANEL_MATCH",
                "evidence": figure_match.get("evidence", []),
                "match_priority": figure_match.get("match_priority"),
                "match_priority_score": figure_match.get("match_priority_score", 0),
                "match_components": figure_match.get("match_components", []),
                "profile_match_reason": (
                    "RASTER_AXIS_TITLE_MATCH" if raster_axis_title_match
                    else figure_match.get("reason")
                ),
                "target_y_axis_side": figure_match.get("target_y_axis_side"),
                "vector_axis_scan_used": bool(vector_axis_scan_used),
                "matched_panel_ids": [
                    item["panel_id"] for item in matched_panel_records
                    if item["figure_id"] == figure_id
                ],
            })
            continue

        if figure_match["status"] == "MATCHED":
            filtered_figures.append(figure)
            matched_figure_records.append({
                "figure_id": figure_id,
                "reason": figure_match.get("reason"),
                "evidence": figure_match.get("evidence", []),
                "match_priority": figure_match.get("match_priority"),
                "match_priority_score": figure_match.get("match_priority_score", 0),
                "match_components": figure_match.get("match_components", []),
                "profile_match_reason": (
                    "RASTER_AXIS_TITLE_MATCH" if raster_axis_title_match
                    else figure_match.get("reason")
                ),
                "target_y_axis_side": figure_match.get("target_y_axis_side"),
                "vector_axis_scan_used": bool(vector_axis_scan_used),
                "matched_panel_ids": [],
            })
        else:
            skipped_figure_records.append({
                "figure_id": figure_id,
                "reason": figure_match.get("reason"),
                "evidence": figure_match.get("evidence", []),
            })


    filtered_payload = _set_profile_inventory_payload(
        original_payload, filtered_figures, container,
    )
    profile_id = str(profile.get("profile_id") or "unnamed")
    summary = {
        "total_figures": len(figures),
        "matched_figures": len(filtered_figures),
        "skipped_figures": len(skipped_figure_records),
        "total_panels": total_panels,
        "matched_panels": len(matched_panel_records),
        "skipped_panels": len(skipped_panel_records),
    }
    matched_figure_records.sort(
        key=lambda item: (
            -int(item.get("match_priority_score", 0)),
            str(item.get("figure_id", "")),
        )
    )
    for rank, record in enumerate(matched_figure_records, 1):
        record["match_rank"] = rank

    audit = {
        "schema_version": "1.0",
        "status": (
            "MATCHED" if filtered_figures else "SKIPPED_OUT_OF_PROFILE_SCOPE"
        ),
        "profile_id": profile_id,
        "profile_version": profile.get("version"),
        "summary": summary,
        "matched_figures": matched_figure_records,
        "skipped_figures": skipped_figure_records,
        "matched_panels": matched_panel_records,
        "skipped_panels": skipped_panel_records,
    }

    if not filtered_figures:
        fingerprint = __import__("hashlib").sha256(
            json.dumps({
                "base_input_fingerprint": snapshot.input_fingerprint,
                "task_profile": profile,
                "prefilter_audit": audit,
            }, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        filtered_snapshot = replace(
            snapshot,
            input_fingerprint=fingerprint,
            warnings=[*snapshot.warnings, f"TASK_PROFILE_PREFILTER_APPLIED:{profile_id}"],
        )
        return Path(), filtered_snapshot, audit

    overlay_key = sha256_json({
        "paper_relative": paper_relative,
        "profile_id": profile_id,
        "input_fingerprint": snapshot.input_fingerprint,
    })[:8]
    temp_directory = _windows_extended_path(tempfile.gettempdir(), force=True)
    overlay_root = Path(tempfile.mkdtemp(
        prefix=f"pf_{overlay_key}_",
        dir=temp_directory,
    ))
    overlay_root = _filesystem_path(overlay_root, force=True)
    overlay_paper = _filesystem_path(overlay_root / paper_relative, force=True)
    overlay_paper.mkdir(parents=True, exist_ok=True)

    def link_or_copy(source: Path, destination: Path) -> None:
        source_path = _filesystem_path(source, force=True)
        destination_path = _filesystem_path(destination, force=True)
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if source_path.is_symlink():
                raise OSError("source is a symbolic link")
            os.link(source_path, destination_path)
        except OSError:
            # Cross-volume links, permissions, and Windows filesystem limits all
            # fall back to a normal copy using the same extended-length paths.
            shutil.copy2(source_path, destination_path)

    try:
        for directory, dirnames, filenames in os.walk(
            _windows_extended_path(source_paper, force=True)
        ):
            dirnames.sort()
            source_directory = Path(directory)
            relative_directory = source_directory.relative_to(source_paper)
            target_directory = _filesystem_path(overlay_paper / relative_directory, force=True)
            target_directory.mkdir(parents=True, exist_ok=True)
            for filename in sorted(filenames):
                source_file = _filesystem_path(source_directory / filename, force=True)
                relative_file = source_file.relative_to(source_paper)
                target_file = _filesystem_path(overlay_paper / relative_file, force=True)
                if relative_file == inventory_relative:
                    target_file.parent.mkdir(parents=True, exist_ok=True)
                    target_file.write_text(
                        json.dumps(filtered_payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                else:
                    link_or_copy(source_file, target_file)

        # Preserve any manifest-referenced artifacts stored outside the paper folder.
        for artifact in snapshot.artifacts:
            relative_artifact = Path(artifact.path)
            if relative_artifact.is_absolute() or ".." in relative_artifact.parts:
                continue
            source_file = _filesystem_path(input_root / relative_artifact, force=True)
            target_file = _filesystem_path(overlay_root / relative_artifact, force=True)
            if source_file.is_file() and not target_file.exists():
                link_or_copy(source_file, target_file)

        filtered_snapshot = replace(
            snapshot,
            input_fingerprint=sha256_json({
                "base_input_fingerprint": snapshot.input_fingerprint,
                "task_profile": profile,
                "prefilter_audit": audit,
            }),
            warnings=[*snapshot.warnings, f"TASK_PROFILE_PREFILTER_APPLIED:{profile_id}"],
        )
    except Exception:
        _rmtree_with_readonly_retry(_filesystem_path(overlay_root, force=True), ignore_errors=True)
        raise
    return overlay_root, filtered_snapshot, audit


def _layout_requires_deferred_profile_filter(
    input_root: Path,
    paper_relative: str,
    snapshot: PaperSnapshot,
    options: dict,
    profile: dict | None = None,
) -> bool:
    """Defer pre-filtering when opt-in PDF layout can create or repair SI assets."""
    if options.get("layout_backend", "none") == "none":
        return False
    root = _filesystem_path(input_root, force=True).resolve()
    paper_dir = _filesystem_path(root / paper_relative, force=True).resolve()
    pdf_artifacts = [
        item for item in snapshot.artifacts
        if str(item.path).lower().endswith(".pdf")
    ]

    def artifact_path(value: str) -> Path | None:
        raw = Path(value)
        candidates = (raw,) if raw.is_absolute() else (root / raw, paper_dir / raw)
        for item in candidates:
            try:
                resolved = item.resolve()
                resolved.relative_to(root)
            except (OSError, RuntimeError, ValueError):
                continue
            if resolved.is_file() and resolved.suffix.lower() == ".pdf":
                return resolved
        return None

    target_selection = (
        profile.get("target_selection") if isinstance(profile, dict) else {}
    )
    raster_title_fallback_enabled = (
        isinstance(target_selection, dict)
        and target_selection.get("allow_axis_title_override") is True
        and bool(target_selection.get("y_axis_title_patterns"))
    )
    if raster_title_fallback_enabled:
        has_local_pdf = any(
            artifact_path(item.path) is not None for item in pdf_artifacts
        )
        if not has_local_pdf and snapshot.resolved_main_pdf:
            has_local_pdf = artifact_path(str(snapshot.resolved_main_pdf)) is not None
        if has_local_pdf:
            # Main-PDF figures do not have local PNGs until pipeline layout runs.
            return True

    si_pdf_paths = {
        resolved
        for item in pdf_artifacts
        if (
            item.role == "si_pdf"
            or Path(item.path).name.casefold().startswith(
                ("si.", "si_", "si-", "esi.", "esi_", "esi-",
                 "supporting", "supplement")
            )
            or "/si/" in item.path.replace("\\", "/").casefold()
        )
        for resolved in [artifact_path(item.path)]
        if resolved is not None
    }
    inventory_candidates = sorted(
        (
            item for item in snapshot.artifacts
            if item.role in {"figure_inventory", "evidence_index"}
            and Path(item.path).suffix.lower() == ".json"
        ),
        key=lambda item: (
            0 if item.role == "figure_inventory" else 1,
            item.path.casefold(),
        ),
    )
    if not inventory_candidates:
        # Any local PDF in a raw-PDF-only paper must be laid out before profile filtering.
        return bool(
            pdf_artifacts
            or (
                snapshot.resolved_main_pdf
                and Path(snapshot.resolved_main_pdf).is_file()
            )
        )

    inventory_item = inventory_candidates[0]
    raw_inventory_path = Path(inventory_item.path)
    try:
        relative = raw_inventory_path.relative_to(Path(snapshot.source_dir))
        inventory_path = paper_dir / relative
    except ValueError:
        inventory_path = paper_dir / raw_inventory_path.name
    try:
        with inventory_path.open("r", encoding="utf-8-sig") as stream:
            payload = json.load(stream)
    except (OSError, ValueError, TypeError):
        return True

    figures = payload if isinstance(payload, list) else None
    if isinstance(payload, dict):
        for key in ("figures", "items", "figure_inventory", "figure_index"):
            candidate = payload.get(key)
            if isinstance(candidate, list):
                figures = candidate
                break
            if isinstance(candidate, dict) and isinstance(candidate.get("figures"), list):
                figures = candidate["figures"]
                break
    if not isinstance(figures, list):
        return True

    explicit_pdf_fields = (
        "si_pdf_path", "supplementary_pdf_path", "supplement_pdf_path",
        "source_pdf_path", "source_document_pdf_path", "document_pdf_path",
        "pdf_path", "pdf_file", "source_pdf", "supplementary_pdf", "pdf",
    )

    def resolve_associated_pdf(value, *, assume_si: bool = False) -> Path | None:
        if isinstance(value, dict):
            values = [
                value.get(key) for key in (
                    "path", "pdf_path", "file_path", "relative_path", "source_path",
                )
            ]
        elif isinstance(value, (list, tuple)):
            values = list(value)
        else:
            values = [value]
        for raw_value in values:
            if not isinstance(raw_value, (str, Path)) or not str(raw_value).strip():
                continue
            raw = Path(raw_value).expanduser()
            if raw.suffix.lower() != ".pdf":
                continue
            candidates = (raw,) if raw.is_absolute() else (paper_dir / raw, root / raw)
            for candidate in candidates:
                try:
                    resolved = candidate.resolve()
                    resolved.relative_to(root)
                except (OSError, RuntimeError, ValueError):
                    continue
                if not resolved.is_file():
                    continue
                if resolved in si_pdf_paths:
                    return resolved
                if assume_si or (
                    str(raw_value).strip()
                    and any(
                        token in str(raw_value).replace("\\", "/").casefold()
                        for token in ("si", "supplement", "supporting")
                    )
                ):
                    return resolved
        return None

    for field in ("si_pdf_path", "supplementary_pdf_path", "supplement_pdf_path"):
        if isinstance(payload, dict):
            resolved = resolve_associated_pdf(payload.get(field), assume_si=True)
            if resolved is not None:
                si_pdf_paths.add(resolved)

    si_figures = [
        item for item in figures
        if isinstance(item, dict)
        and str(item.get("doc_type") or "MAIN").upper()
        in {"SI", "SUPPLEMENT", "SUPPLEMENTARY"}
    ]
    for figure in si_figures:
        for field in explicit_pdf_fields:
            resolved = resolve_associated_pdf(figure.get(field), assume_si=True)
            if resolved is not None:
                si_pdf_paths.add(resolved)

    # A generic local PDF referenced by an SI figure is authoritative even if the
    # manifest classified it as "other" and its filename is not conventional.
    if not si_pdf_paths:
        return False
    if not si_figures:
        return True

    media_assets = payload.get("media_assets", []) if isinstance(payload, dict) else []
    assets_by_figure: dict[tuple[str, str], list[dict]] = {}
    if isinstance(media_assets, list):
        for asset in media_assets:
            if not isinstance(asset, dict) or asset.get("asset_type") != "figure":
                continue
            key = (
                str(asset.get("figure_id") or "").strip(),
                str(asset.get("doc_type") or "MAIN").upper(),
            )
            assets_by_figure.setdefault(key, []).append(asset)

    from .hashing import sha256_file

    source_prefix = (
        "" if snapshot.source_dir in {"", ".", "root-paper"}
        else snapshot.source_dir.replace("\\", "/").strip("/")
    )
    artifacts_by_path = {item.path.replace("\\", "/"): item for item in snapshot.artifacts}
    for figure in si_figures:
        status = str(figure.get("image_asset_status") or "").upper()
        if status and status not in {
            "VERIFIED", "LOCAL_PATH_VERIFIED", "LOCAL_PATH_HASH_VERIFIED",
        }:
            return True
        figure_id = str(figure.get("figure_id") or figure.get("id") or "").strip()
        matching_assets = assets_by_figure.get((figure_id, "SI"), [])
        if len({
            (item.get("relative_path"), item.get("sha256"))
            for item in matching_assets
        }) > 1:
            return True
        asset = matching_assets[0] if matching_assets else {}
        raw_image = figure.get("image_path") or asset.get("relative_path")
        if not isinstance(raw_image, str) or not raw_image:
            return True
        image_path = Path(raw_image)
        if image_path.is_absolute():
            return True
        try:
            candidate = (paper_dir / image_path).resolve()
            candidate.relative_to(paper_dir)
        except (OSError, RuntimeError, ValueError):
            return True
        if not candidate.is_file():
            return True
        expected = str(
            figure.get("image_asset_sha256") or asset.get("sha256") or ""
        ).strip().lower()
        if not expected:
            source_relative = candidate.relative_to(paper_dir).as_posix()
            snapshot_path = "/".join(
                part for part in (source_prefix, source_relative) if part
            )
            artifact = artifacts_by_path.get(snapshot_path)
            expected = str(artifact.sha256 or "").strip().lower() if artifact else ""
        if not expected:
            return True
        try:
            if sha256_file(candidate) != expected:
                return True
        except OSError:
            return True
    return False


def _process_paper_task(input_root: str, paper_relative: str, output_root: str,
                        options: dict, input_snapshot: PaperSnapshot) -> dict:
    from .pipeline import process_paper
    cpu_started = time.process_time()
    profile = options.get("task_profile")
    defer_profile_filter = bool(profile) and _layout_requires_deferred_profile_filter(
        Path(input_root), paper_relative, input_snapshot, options, profile,
    )
    if not profile or defer_profile_filter:
        pipeline_options = dict(options)
        if defer_profile_filter:
            pipeline_options["_sfd_deferred_profile_filter"] = True
        result = process_paper(
            Path(input_root), Path(paper_relative), Path(output_root), pipeline_options,
            input_snapshot=input_snapshot,
        )
        if defer_profile_filter:
            result["profile_prefilter_audit"] = {
                "schema_version": "1.0",
                "status": "DEFERRED_UNTIL_PDF_LAYOUT_EXTRACTION",
                "profile_id": profile.get("profile_id"),
                "reason": "An SI PDF requires native figure extraction before the available figure set can be filtered.",
            }
    else:
        vector_scan_cache: dict[Path, dict] = {}
        vector_scan_pdf_paths: dict[str, Path] = {}
        overlay_root, filtered_snapshot, audit = _task_profile_pre_filter(
            Path(input_root), paper_relative, input_snapshot, profile,
            vector_scan_cache=vector_scan_cache,
            vector_scan_pdf_paths=vector_scan_pdf_paths,
        )
        if not audit["summary"]["matched_figures"]:
            result = {
                "snapshot": filtered_snapshot.to_dict(),
                "figures": [],
                "panels": [],
                "series": [],
                "status": "SKIPPED_OUT_OF_PROFILE_SCOPE",
                "job_state": JobState.COMPLETED.value,
                "profile_prefilter_audit": audit,
                "resource_usage": {},
            }
        else:
            try:
                pipeline_options = dict(options)
                pipeline_options["_sfd_vector_scan_cache"] = vector_scan_cache
                pipeline_options["_sfd_vector_scan_pdf_paths"] = vector_scan_pdf_paths
                pipeline_options["_sfd_vector_axis_page_fallbacks_prepared"] = True
                result = process_paper(
                    overlay_root, Path(paper_relative), Path(output_root), pipeline_options,
                    input_snapshot=filtered_snapshot,
                )
                result["profile_prefilter_audit"] = audit
            finally:
                _rmtree_with_readonly_retry(overlay_root, ignore_errors=True)
    result["_worker_pid"] = os.getpid()
    result["_worker_cpu_seconds"] = max(0.0, time.process_time() - cpu_started)
    result["_worker_temp_directory"] = tempfile.gettempdir()
    return result

def _free_disk_bytes(path: Path) -> int | None:
    try:
        return int(shutil.disk_usage(path).free)
    except OSError:
        return None


def _free_memory_bytes() -> int | None:
    try:
        import psutil
        return int(psutil.virtual_memory().available)
    except (ImportError, OSError):
        return None


def _directory_file_bytes(root: Path) -> int:
    """Measure regular-file bytes under an application-owned directory without following links."""
    if not root.is_dir():
        return 0
    total = 0
    pending = [root]
    while pending:
        current = pending.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            pending.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            total += int(entry.stat(follow_symlinks=False).st_size)
                    except OSError:
                        continue
        except OSError:
            continue
    return total


class JobLedger:
    def __init__(self, db_path: Path, lease_seconds: int = 180):
        self.con = connect_catalog(db_path)
        self.lease_seconds = lease_seconds

    def close(self):
        self.con.close()

    def event(self, paper_id: str, event_type: str, payload: dict):
        statement = (
            "INSERT INTO job_events(paper_id,event_type,created_at,payload_json) "
            "VALUES(?,?,?,?)"
        )
        parameters = (
            paper_id, event_type, utc_now(), json.dumps(payload, ensure_ascii=False),
        )
        if self.con.in_transaction:
            self.con.execute(statement, parameters)
        else:
            with self.con:
                self.con.execute(statement, parameters)

    def prepare(self, paper_id: str) -> bool:
        with self.con:
            row = self.con.execute("SELECT state,lease_expires_at FROM jobs WHERE paper_id=?",
                                   (paper_id,)).fetchone()
            if row and row["state"] == JobState.RUNNING.value:
                if row["lease_expires_at"] is not None and row["lease_expires_at"] >= time.time():
                    return False
                self.event(paper_id, "INTERRUPTED_RECOVERY", {"previous_state": "RUNNING"})
                self.con.execute(
                    "UPDATE jobs SET state=?,lease_expires_at=NULL,updated_at=? WHERE paper_id=?",
                    (JobState.RETRY_WAIT.value, utc_now(), paper_id))
            self.con.execute(
                """INSERT INTO jobs(paper_id,state,updated_at) VALUES(?,?,?)
                   ON CONFLICT(paper_id) DO NOTHING""",
                (paper_id, JobState.PENDING.value, utc_now()),
            )
        return True

    def start(self, paper_id: str, worker_id: str | None = None,
              input_fingerprint: str | None = None):
        now = time.time()
        with self.con:
            self.con.execute(
                """UPDATE jobs SET state=?,attempt_count=attempt_count+1,worker_id=?,worker_pid=NULL,
                   started_at=?,input_fingerprint=?,heartbeat_at=?,lease_expires_at=?,
                   current_stage=?,last_error=NULL,updated_at=? WHERE paper_id=?""",
                (JobState.RUNNING.value, worker_id or f"scheduler-{os.getpid()}",
                 utc_now(), input_fingerprint, now, now + self.lease_seconds,
                 "PAPER_PROCESSING", utc_now(), paper_id),
            )
            self.event(paper_id, "JOB_STARTED", {
                "worker_id": worker_id or f"scheduler-{os.getpid()}",
                "input_fingerprint": input_fingerprint,
            })

    def heartbeat(self, paper_id: str):
        now = time.time()
        with self.con:
            self.con.execute(
                "UPDATE jobs SET heartbeat_at=?,lease_expires_at=?,updated_at=? WHERE paper_id=?",
                (now, now + self.lease_seconds, utc_now(), paper_id))

    def finish(self, paper_id: str, state: str, error: str | None = None,
               worker_pid: int | None = None):
        with self.con:
            self.con.execute(
                """UPDATE jobs SET state=?,worker_pid=COALESCE(?,worker_pid),
                   lease_expires_at=NULL,updated_at=?,last_error=? WHERE paper_id=?""",
                (state, worker_pid, utc_now(), error, paper_id))
            payload = {"error": error} if error else {}
            if worker_pid is not None:
                payload["worker_pid"] = worker_pid
            self.event(paper_id, state, payload)

    def attempt_count(self, paper_id: str) -> int:
        row = self.con.execute("SELECT attempt_count FROM jobs WHERE paper_id=?", (paper_id,)).fetchone()
        return int(row["attempt_count"]) if row else 0

    def status(self):
        return [dict(row) for row in self.con.execute(
            "SELECT state,COUNT(*) AS count FROM jobs GROUP BY state ORDER BY state"
        )]


def run_corpus(input_root: Path, output_root: Path, paper_paths: Iterable[Path],
               workers: int = 1, max_attempts: int = 2, lease_seconds: int = 180,
               dry_run: bool = False, options: dict | None = None) -> dict:
    if workers < 0 or workers > 4:
        raise ValueError("workers must be between 0 and 4; use 0 for in-process execution")
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")
    requested_workers = workers
    options = options or {}
    in_process_mode = requested_workers == 0 or options.get("in_process") is True
    worker_capacity = max(1, workers)
    max_open_pdfs = int(options.get("max_open_pdfs", worker_capacity))
    if max_open_pdfs < 1:
        raise ValueError("max_open_pdfs must be at least 1")
    workers = min(worker_capacity, max_open_pdfs)
    if in_process_mode:
        workers = 1
    input_root, output_root = validate_disjoint_roots(input_root, output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    started_at = time.perf_counter()
    parent_cpu_started = time.process_time()
    completed_worker_cpu_seconds = 0.0
    total_paper_evidence_bytes = 0
    peak_paper_evidence_bytes = 0
    total_context_index_bytes = 0
    peak_context_index_bytes = 0
    peak_budgeted_paper_storage_bytes = 0
    total_returned_paper_output_bytes = 0
    peak_single_paper_output_bytes = 0
    peak_rss_bytes = 0
    min_free_disk_mb = max(0, int(options.get("min_free_disk_mb", 256)))
    min_free_memory_mb = max(0, int(options.get("min_free_memory_mb", 512)))
    free_disk_start = _free_disk_bytes(output_root)
    minimum_free_disk_bytes_observed = free_disk_start
    free_memory_start = _free_memory_bytes()
    minimum_free_memory_bytes_observed = free_memory_start
    resource_paused = False
    resource_pause_reason = None
    if dry_run:
        count = sum(1 for _ in paper_paths)
        already_cached = int((options or {}).get("resume_cached_skipped", 0))
        return {
            "planned_papers": count,
            "resume_cached_skipped": already_cached,
            "papers_seen": count + already_cached,
            "dry_run": True,
            "workers": workers,
            "discovered_papers": int((options or {}).get("discovered_papers", count + already_cached)),
            "eligible_papers": int((options or {}).get("eligible_papers", count)),
            "skipped_by_selection": int((options or {}).get("skipped_by_selection", 0)),
            "skipped_papers": int((options or {}).get("skipped_by_selection", 0)) + already_cached,
        }
    import tempfile
    temp_parent = output_root / ".sfd-runtime-tmp"
    temp_parent.mkdir(parents=True, exist_ok=True)
    run_temp_directory = Path(tempfile.mkdtemp(prefix=f"run-{os.getpid()}-", dir=temp_parent))
    worker_log_directory = (
        output_root / "logs" / f"workers-run-{os.getpid()}-{time.time_ns()}"
    )
    worker_log_directory.mkdir(parents=True, exist_ok=False)
    original_tempdir = tempfile.tempdir
    original_temp_env = {name: os.environ.get(name) for name in ("TMP", "TEMP", "TMPDIR")}
    for name in ("TMP", "TEMP", "TMPDIR"):
        os.environ[name] = str(run_temp_directory)
    tempfile.tempdir = str(run_temp_directory)
    temp_limit_mb = max(0, int(options.get("temp_disk_limit_mb", 2048)))
    temp_limit_bytes = temp_limit_mb * 1024 * 1024
    peak_sfd_temp_bytes = 0
    sfd_temp_bytes_before_cleanup = 0
    sfd_temp_cleanup_succeeded = False
    sfd_worker_temp_isolation_verified = None
    executor_shutdown_reports = []
    run_temp_relative = run_temp_directory.relative_to(output_root).as_posix()

    ledger = JobLedger(output_root / "catalog.sqlite", lease_seconds)
    catalog = Catalog(output_root / "catalog.sqlite")
    results = {"completed": 0, "completed_with_review": 0, "blocked_review_locked": 0,
               "failed": 0, "retried": 0, "cached": 0, "active_jobs_skipped": 0}
    profile_prefilter_totals = {
        "papers": 0, "matched_figures": 0, "skipped_figures": 0,
        "matched_panels": 0, "skipped_panels": 0, "fully_skipped_papers": 0,
    }
    source = iter(paper_paths)
    retry_queue = deque()
    source_exhausted = False
    total_seen = 0
    context = get_context("spawn")

    def new_executor():
        return ProcessPoolExecutor(
            max_workers=workers, mp_context=context,
            initializer=_worker_initializer,
            initargs=(str(run_temp_directory), str(worker_log_directory)),
            max_tasks_per_child=1,
        )

    executor_generation = 1
    executor = None
    running = {}
    broken_pool_retry_ids = set()

    def queue_broken_pool_task(paper, paper_id: str, error: str) -> None:
        attempt = ledger.attempt_count(paper_id)
        if paper_id not in broken_pool_retry_ids and attempt < max_attempts:
            broken_pool_retry_ids.add(paper_id)
            ledger.finish(paper_id, JobState.RETRY_WAIT.value, error)
            retry_queue.append((paper, paper_id))
            results["retried"] += 1
        else:
            ledger.finish(
                paper_id, JobState.FAILED_PERMANENT.value,
                f"{error}: BrokenProcessPool retry limit reached",
            )
            results["failed"] += 1

    def recover_broken_pool(
        paper=None,
        paper_id: str | None = None,
        error: str = "WORKER_POOL_BROKEN",
    ) -> None:
        nonlocal executor, executor_generation
        if paper is not None and paper_id is not None:
            queue_broken_pool_task(paper, paper_id, error)
        for pending_future, (pending_paper, pending_id, _) in tuple(running.items()):
            pending_future.cancel()
            queue_broken_pool_task(
                pending_paper, pending_id, "WORKER_POOL_BROKEN",
            )
            running.pop(pending_future, None)
        if executor is not None:
            executor_shutdown_reports.append(
                _shutdown_executor_bounded(executor, grace_seconds=1.0)
            )
        executor_generation += 1
        executor = new_executor()

    try:
        if not in_process_mode:
            executor = new_executor()
        while running or retry_queue or not source_exhausted:
            if resource_paused and not running:
                break
            while len(running) < workers:
                temp_bytes_now = _directory_file_bytes(run_temp_directory)
                peak_sfd_temp_bytes = max(peak_sfd_temp_bytes, temp_bytes_now)
                if temp_limit_bytes and temp_bytes_now > temp_limit_bytes:
                    resource_paused = True
                    source_exhausted = True
                    resource_pause_reason = f"SFD_TEMP_DISK_LIMIT_EXCEEDED_{temp_limit_mb}_MB"
                    break
                if min_free_memory_mb > 0:
                    available_memory = _free_memory_bytes()
                    if available_memory is not None:
                        minimum_free_memory_bytes_observed = (
                            available_memory if minimum_free_memory_bytes_observed is None
                            else min(minimum_free_memory_bytes_observed, available_memory)
                        )
                    memory_threshold = min_free_memory_mb * 1024 * 1024
                    if available_memory is None or available_memory < memory_threshold:
                        resource_paused = True
                        source_exhausted = True
                        resource_pause_reason = (
                            "MEMORY_USAGE_UNAVAILABLE" if available_memory is None
                            else f"FREE_MEMORY_BELOW_{min_free_memory_mb}_MB"
                        )
                        break
                if min_free_disk_mb > 0:
                    free_bytes = _free_disk_bytes(output_root)
                    if free_bytes is not None:
                        minimum_free_disk_bytes_observed = (
                            free_bytes if minimum_free_disk_bytes_observed is None
                            else min(minimum_free_disk_bytes_observed, free_bytes)
                        )
                    threshold_bytes = min_free_disk_mb * 1024 * 1024
                    if free_bytes is None or free_bytes < threshold_bytes:
                        resource_paused = True
                        source_exhausted = True
                        resource_pause_reason = (
                            "DISK_USAGE_UNAVAILABLE" if free_bytes is None
                            else f"FREE_DISK_BELOW_{min_free_disk_mb}_MB"
                        )
                        break
                if retry_queue:
                    paper, paper_id = retry_queue.popleft()
                    try:
                        if options.get("corpus_root"):
                            input_snapshot = snapshot_paper(
                                paper, input_root,
                                paper_id=(options.get("upstream_paper_ids") or {}).get(str(paper.resolve())),
                                external_path_root=Path(options["corpus_root"]),
                            )
                        else:
                            input_snapshot = snapshot_paper(paper, input_root)
                        paper_relative = paper.relative_to(input_root).as_posix()
                    except Exception as exc:
                        ledger.finish(
                            paper_id,
                            JobState.FAILED_PERMANENT.value,
                            f"INPUT_SNAPSHOT_FAILED_ON_RETRY: {type(exc).__name__}: {exc}",
                        )
                        results["failed"] += 1
                        continue
                elif not source_exhausted:
                    try:
                        candidate = next(source)
                    except StopIteration:
                        source_exhausted = True
                        break
                    paper = candidate[0] if (
                        isinstance(candidate, tuple) and len(candidate) == 2
                        and isinstance(candidate[1], PaperSnapshot)
                    ) else candidate
                    total_seen += 1
                    try:
                        paper_relative = paper.relative_to(input_root).as_posix()
                        if (
                            isinstance(candidate, tuple) and len(candidate) == 2
                            and isinstance(candidate[1], PaperSnapshot)
                        ):
                            input_snapshot = candidate[1]
                        else:
                            if options.get("corpus_root"):
                                input_snapshot = snapshot_paper(
                                    paper, input_root,
                                    paper_id=(options.get("upstream_paper_ids") or {}).get(str(paper.resolve())),
                                    external_path_root=Path(options["corpus_root"]),
                                )
                            else:
                                input_snapshot = snapshot_paper(paper, input_root)
                        paper_id = input_snapshot.paper_id
                    except Exception as exc:
                        fallback_relative = (
                            paper.relative_to(input_root).as_posix()
                            if paper.is_relative_to(input_root)
                            else paper.resolve().as_posix()
                        )
                        fallback_id = storage_paper_id(fallback_relative)
                        if ledger.prepare(fallback_id):
                            ledger.start(
                                fallback_id,
                                worker_id=f"scheduler-preflight-{os.getpid()}",
                                input_fingerprint=None,
                            )
                            ledger.finish(
                                fallback_id,
                                JobState.FAILED_PERMANENT.value,
                                f"INPUT_SNAPSHOT_FAILED: {type(exc).__name__}: {exc}",
                            )
                            results["failed"] += 1
                        else:
                            results["active_jobs_skipped"] += 1
                        continue
                    if not ledger.prepare(paper_id):
                        results["active_jobs_skipped"] += 1
                        continue
                else:
                    break
                paper_relative = paper.relative_to(input_root).as_posix()
                occupied_slots = {slot for _, _, slot in running.values()}
                worker_slot = next(slot for slot in range(workers) if slot not in occupied_slots)
                worker_id = (
                    f"in-process-{os.getpid()}"
                    if executor is None else
                    f"pool-{executor_generation}-slot-{worker_slot + 1}"
                )
                ledger.start(paper_id, worker_id, input_snapshot.input_fingerprint)
                try:
                    if executor is None:
                        future = Future()
                        try:
                            future.set_result(_process_paper_task(
                                str(input_root), paper_relative, str(output_root),
                                options, input_snapshot,
                            ))
                        except Exception as exc:
                            future.set_exception(exc)
                    else:
                        future = executor.submit(
                            _process_paper_task, str(input_root), paper_relative,
                            str(output_root), options, input_snapshot,
                        )
                except BrokenProcessPool as exc:
                    error = f"WORKER_POOL_SUBMIT_FAILED: {type(exc).__name__}: {exc}"
                    if executor is not None:
                        recover_broken_pool(paper, paper_id, error)
                        continue
                    queue_broken_pool_task(paper, paper_id, error)
                    break
                except Exception as exc:
                    ledger.finish(
                        paper_id,
                        JobState.FAILED_PERMANENT.value,
                        f"WORKER_SUBMIT_FAILED: {type(exc).__name__}: {exc}",
                    )
                    results["failed"] += 1
                    continue
                running[future] = (paper, paper_id, worker_slot)
            if not running:
                continue

            done, _ = wait(tuple(running), timeout=3, return_when=FIRST_COMPLETED)
            for future in tuple(done):
                if future not in running:
                    continue
                paper, paper_id, worker_slot = running.pop(future)
                try:
                    result = future.result()
                    profile_audit = result.get("profile_prefilter_audit")
                    if isinstance(profile_audit, dict):
                        snapshot_record = result.get("snapshot") or {}
                        audit_paper_id = str(snapshot_record.get("paper_id") or paper_id)
                        audit_path = output_root / "papers" / audit_paper_id / "profile_prefilter_audit.json"
                        atomic_write_json(audit_path, profile_audit)
                        summary = profile_audit.get("summary") or {}
                        profile_prefilter_totals["papers"] += 1
                        for key in (
                            "matched_figures", "skipped_figures", "matched_panels",
                            "skipped_panels",
                        ):
                            profile_prefilter_totals[key] += int(summary.get(key, 0))
                        if profile_audit.get("status") == "SKIPPED_OUT_OF_PROFILE_SCOPE":
                            profile_prefilter_totals["fully_skipped_papers"] += 1
                        ledger.event(paper_id, "PROFILE_PREFILTER", {
                            "profile_id": profile_audit.get("profile_id"),
                            "status": profile_audit.get("status"),
                            "summary": summary,
                            "audit_path": audit_path.relative_to(output_root).as_posix(),
                        })
                    worker_temp = result.get("_worker_temp_directory")
                    if worker_temp:
                        matched = Path(worker_temp).resolve() == run_temp_directory.resolve()
                        sfd_worker_temp_isolation_verified = (
                            matched if sfd_worker_temp_isolation_verified is None
                            else sfd_worker_temp_isolation_verified and matched
                        )
                    completed_worker_cpu_seconds += max(0.0, float(result.get("_worker_cpu_seconds", 0.0)))
                    usage = result.get("resource_usage") or {}
                    evidence_bytes = max(0, int(usage.get("evidence_bytes", 0)))
                    context_bytes = max(0, int(usage.get("context_index_bytes", 0)))
                    budgeted_bytes = max(0, int(usage.get("budgeted_storage_bytes", evidence_bytes + context_bytes)))
                    paper_output_bytes = max(0, int(usage.get("paper_output_bytes", 0)))
                    total_returned_paper_output_bytes += paper_output_bytes
                    peak_single_paper_output_bytes = max(peak_single_paper_output_bytes, paper_output_bytes)
                    total_paper_evidence_bytes += evidence_bytes
                    peak_paper_evidence_bytes = max(peak_paper_evidence_bytes, evidence_bytes)
                    total_context_index_bytes += context_bytes
                    peak_context_index_bytes = max(peak_context_index_bytes, context_bytes)
                    peak_budgeted_paper_storage_bytes = max(peak_budgeted_paper_storage_bytes, budgeted_bytes)
                    if result.get("cached"):
                        results["cached"] += 1
                    if result.get("job_state") != JobState.BLOCKED.value:
                        from .models import InputArtifact, SeriesRecord, SeriesPoint
                        snapshot_data = result["snapshot"]
                        snapshot = PaperSnapshot(
                            paper_id=snapshot_data["paper_id"], source_dir=snapshot_data["source_dir"],
                            detected_upstream_version=snapshot_data.get("detected_upstream_version"),
                            adapter_version=snapshot_data["adapter_version"], created_at=snapshot_data["created_at"],
                            artifacts=[InputArtifact(**a) for a in snapshot_data.get("artifacts", [])],
                            missing_roles=snapshot_data.get("missing_roles", []),
                            warnings=snapshot_data.get("warnings", []),
                            input_fingerprint=snapshot_data["input_fingerprint"],
                            external_sources=snapshot_data.get("external_sources", []),
                        )
                        series = []
                        for item in result.get("series", []):
                            series.append(SeriesRecord(**{
                                **item, "points": [SeriesPoint(**p) for p in item.get("points", [])]
                            }))
                        catalog.index_paper(snapshot, result.get("figures", []), result.get("panels", []),
                                            series, result["status"], result.get("artifact_paths"),
                                            paper_root=output_root / "papers" / snapshot.paper_id,
                                            batch_size=int(options.get("batch_size", 1000)))
                    state = result.get("job_state", JobState.COMPLETED.value)
                    ledger.finish(paper_id, state, worker_pid=result.get("_worker_pid"))
                    if state == JobState.BLOCKED.value:
                        results["blocked_review_locked"] += 1
                    elif state in {JobState.NEEDS_REVIEW.value, JobState.COMPLETED_WITH_REVIEW.value}:
                        results["completed_with_review"] += 1
                    else:
                        results["completed"] += 1
                except BrokenProcessPool as exc:
                    error = f"BROKEN_PROCESS_POOL: {type(exc).__name__}: {exc}"
                    if executor is not None:
                        recover_broken_pool(paper, paper_id, error)
                    else:
                        queue_broken_pool_task(paper, paper_id, error)
                except Exception as exc:
                    error = f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=5)}"
                    attempt = ledger.attempt_count(paper_id)
                    retryable = isinstance(exc, (OSError, TimeoutError, MemoryError))
                    if retryable and attempt < max_attempts:
                        ledger.finish(paper_id, JobState.RETRY_WAIT.value, error)
                        retry_queue.append((paper, paper_id))
                        results["retried"] += 1
                    else:
                        ledger.finish(paper_id, JobState.FAILED_PERMANENT.value, error)
                        results["failed"] += 1
            for _, paper_id, _ in running.values():
                ledger.heartbeat(paper_id)
            peak_sfd_temp_bytes = max(
                peak_sfd_temp_bytes, _directory_file_bytes(run_temp_directory)
            )
            try:
                import psutil
                process = psutil.Process()
                current_rss = process.memory_info().rss
                for child in process.children(recursive=True):
                    try:
                        current_rss += child.memory_info().rss
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
                peak_rss_bytes = max(peak_rss_bytes, current_rss)
            except ImportError:
                pass
    finally:
        try:
            if executor is not None:
                executor_shutdown_reports.append(
                    _shutdown_executor_bounded(
                        executor, grace_seconds=8.0, graceful_wait=True,
                    )
                )
        finally:
            sfd_temp_bytes_before_cleanup = _directory_file_bytes(run_temp_directory)
            peak_sfd_temp_bytes = max(peak_sfd_temp_bytes, sfd_temp_bytes_before_cleanup)
            try:
                _rmtree_with_readonly_retry(run_temp_directory)
                sfd_temp_cleanup_succeeded = True
            except OSError:
                sfd_temp_cleanup_succeeded = not run_temp_directory.exists()
            try:
                temp_parent.rmdir()
            except OSError:
                pass
            for name, value in original_temp_env.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
            tempfile.tempdir = original_tempdir
            ledger.close()
            catalog.close()
    elapsed = max(0.0, time.perf_counter() - started_at)
    resume_cached_skipped = int(options.get("resume_cached_skipped", 0))
    from .pipeline import ALGORITHM_VERSION, algorithm_implementation_fingerprint
    from .profiles import profile_registry_fingerprint
    from .qc import load_thresholds

    qc_threshold_path = Path(options["qc_thresholds"]) if options.get("qc_thresholds") else None
    qc_thresholds = load_thresholds(qc_threshold_path)
    parent_cpu_seconds = max(0.0, time.process_time() - parent_cpu_started)
    combined_cpu_seconds = parent_cpu_seconds + completed_worker_cpu_seconds
    report = {
        **results,
        "completed_papers": results["completed"],
        "review_required_papers": results["completed_with_review"],
        "permanently_failed_papers": results["failed"],
        "blocked_review_locked_papers": results["blocked_review_locked"],
        "retried_papers": results["retried"],
        "parent_cpu_seconds": round(parent_cpu_seconds, 3),
        "completed_worker_cpu_seconds": round(completed_worker_cpu_seconds, 3),
        "combined_cpu_seconds": round(combined_cpu_seconds, 3),
        "average_cpu_cores": round(combined_cpu_seconds / elapsed, 4) if elapsed else 0.0,
        "average_cpu_percent_of_worker_capacity": (
            round(combined_cpu_seconds / (elapsed * max(1, workers)) * 100, 2) if elapsed else 0.0
        ),
        "total_paper_evidence_bytes": total_paper_evidence_bytes,
        "peak_paper_evidence_bytes": peak_paper_evidence_bytes,
        "total_context_index_bytes": total_context_index_bytes,
        "peak_context_index_bytes": peak_context_index_bytes,
        "peak_budgeted_paper_storage_bytes": peak_budgeted_paper_storage_bytes,
        "total_returned_paper_output_bytes": total_returned_paper_output_bytes,
        "peak_single_paper_output_bytes": peak_single_paper_output_bytes,
        "disk_usage_measurement_scope": (
            "Paper-output footprint is measured after each returned paper and includes its "
            "canonical JSON, series CSVs, evidence, context index and version directories. "
            "Evidence/context subtotals are reported separately. The peak SFD run-scoped "
            "TEMP/TMP/TMPDIR footprint is measured separately; this is not OS temporary-directory "
            "peak usage for unrelated applications and excludes transient renderer/native-library memory."
        ),
        "sfd_temp_directory_relative": run_temp_relative,
        "sfd_temp_peak_bytes": peak_sfd_temp_bytes,
        "sfd_temp_bytes_before_cleanup": sfd_temp_bytes_before_cleanup,
        "sfd_temp_limit_mb": temp_limit_mb,
        "sfd_temp_cleanup_succeeded": sfd_temp_cleanup_succeeded,
        "sfd_worker_temp_isolation_verified": sfd_worker_temp_isolation_verified,
        "sfd_temp_measurement_scope": (
            "Run-local scratch directory supplied as TMP, TEMP and TMPDIR to the scheduler and "
            "spawned workers. File-byte peak sampled during scheduling and before cleanup; "
            "other applications' global temporary folders are excluded."
        ),
        "cached": results["cached"] + resume_cached_skipped,
        "resume_cached_skipped": resume_cached_skipped,
        "papers_seen": total_seen + results["active_jobs_skipped"] + resume_cached_skipped,
        "discovered_papers": int(options.get("discovered_papers", total_seen + results["active_jobs_skipped"] + resume_cached_skipped)),
        "eligible_papers": int(options.get("eligible_papers", total_seen + results["active_jobs_skipped"] + resume_cached_skipped)),
        "skipped_by_selection": int(options.get("skipped_by_selection", 0)),
        "skipped_cached_unchanged": resume_cached_skipped,
        "skipped_active_lease": results["active_jobs_skipped"],
        "selection_scan_complete": not resource_paused,
        "unexamined_due_to_resource_pressure": (
            max(0, int(options.get("discovered_papers", total_seen + results["active_jobs_skipped"] + resume_cached_skipped))
                - int(options.get("eligible_papers", total_seen + results["active_jobs_skipped"] + resume_cached_skipped))
                - int(options.get("skipped_by_selection", 0)))
            if resource_paused else 0
        ),
        "skipped_unstarted_resource_pressure": (
            max(0, int(options.get("discovered_papers", total_seen + results["active_jobs_skipped"] + resume_cached_skipped))
                - int(options.get("eligible_papers", total_seen + results["active_jobs_skipped"] + resume_cached_skipped))
                - int(options.get("skipped_by_selection", 0)))
            if resource_paused else 0
        ),
        "skipped_papers": (
            int(options.get("skipped_by_selection", 0))
            + resume_cached_skipped
            + results["active_jobs_skipped"]
            + (
                max(0, int(options.get("discovered_papers", total_seen + results["active_jobs_skipped"] + resume_cached_skipped))
                    - int(options.get("eligible_papers", total_seen + results["active_jobs_skipped"] + resume_cached_skipped))
                    - int(options.get("skipped_by_selection", 0)))
                if resource_paused else 0
            )
        ),
        "workers": workers,
        "requested_workers": requested_workers,
        "max_open_pdfs": max_open_pdfs,
        "worker_log_directory": worker_log_directory.as_posix(),
        "worker_shutdown": executor_shutdown_reports,
        "elapsed_seconds": round(elapsed, 3),
        "throughput_papers_per_minute": round((total_seen / elapsed) * 60, 3) if elapsed else 0.0,
        "peak_parent_and_worker_rss_bytes": peak_rss_bytes or None,
        "min_free_disk_mb": min_free_disk_mb,
        "min_free_memory_mb": min_free_memory_mb,
        "free_memory_bytes_at_start": free_memory_start,
        "minimum_free_memory_bytes_observed": minimum_free_memory_bytes_observed,
        "free_memory_bytes_at_end": _free_memory_bytes(),
        "free_disk_bytes_at_start": free_disk_start,
        "minimum_free_disk_bytes_observed": minimum_free_disk_bytes_observed,
        "free_disk_bytes_at_end": _free_disk_bytes(output_root),
        "paused_for_resource_pressure": resource_paused,
        "resource_pressure_reason": resource_pause_reason,
        "default_llm_tokens": 0,
        "algorithm_version": ALGORITHM_VERSION,
        "algorithm_implementation_fingerprint": algorithm_implementation_fingerprint(),
        "profile_config_fingerprint": profile_registry_fingerprint(),
        "qc_threshold_source": str(qc_threshold_path) if qc_threshold_path else "BUILTIN_PROVISIONAL",
        "qc_threshold_fingerprint": sha256_json(qc_thresholds),
        "qc_threshold_status": qc_thresholds.get("status", "UNKNOWN"),
    }
    report_con = connect_catalog(output_root / "catalog.sqlite")
    try:
        rows = report_con.execute(
            "SELECT last_error FROM jobs WHERE state='FAILED_PERMANENT' AND last_error IS NOT NULL"
        ).fetchall()
        categories = {}
        for row in rows:
            first_line = str(row["last_error"]).splitlines()[0]
            category = first_line.split(":", 1)[0]
            categories[category] = categories.get(category, 0) + 1
        report["failure_reason_distribution"] = categories
        report["job_state_counts"] = [
            dict(row) for row in report_con.execute(
                "SELECT state,COUNT(*) AS count FROM jobs GROUP BY state ORDER BY state"
            ).fetchall()
        ]
    finally:
        report_con.close()
    if options.get("task_profile"):
        report["task_profile"] = {
            "profile_id": options["task_profile"].get("profile_id"),
            "version": options["task_profile"].get("version"),
            "fingerprint": sha256_json(options["task_profile"]),
        }
        report["profile_prefilter"] = {
            **profile_prefilter_totals,
            "audit_artifact": "papers/<paper_id>/profile_prefilter_audit.json",
            "decision_mode": "DETERMINISTIC_REGEX_NO_LLM",
        }
    atomic_write_json(output_root / "run_report.json", report)
    return report
