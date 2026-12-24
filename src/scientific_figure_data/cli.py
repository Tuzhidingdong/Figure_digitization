from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .adapter import (
    discover_papers, ensure_unique_paper_ids, snapshot_paper, validate_disjoint_roots,
)
from .exporter import export_causal_ready_bundle, export_dataset
from .hashing import atomic_write_json, sha256_file
from .manifest import storage_paper_id
from .pipeline import bundle_is_intact, processing_stage_state
from .review import apply_review_patch
from .scheduler import JobLedger, run_corpus
from .storage import Catalog, connect_catalog
from .upstream_contract import (
    UPSTREAM_COMMIT, UPSTREAM_SCHEMA_PATH, UPSTREAM_SCHEMA_SHA256,
    SUPPORTED_PACKAGE_VERSION, load_corpus_packages,
)


def _roots(parser):
    parser.add_argument("--input-root", type=Path)
    parser.add_argument("--output-root", type=Path, required=True)


def _filters(args) -> dict:
    return {key: getattr(args, key, None) for key in (
        "paper_id", "entity_id", "entity", "condition", "analyte", "technique", "domain",
        "series_role", "qc_status", "review_state"
    )}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sfd", description="Scientific Figure Data")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="discover upstream paper outputs and snapshot them")
    _roots(scan)
    scan.add_argument("--corpus-csv", type=Path,
                      help="Authoritative Chem-Literature research_corpus_paired.csv")
    scan.add_argument("--corpus-root", type=Path,
                      help="Directory from which upstream run_workflow.py was executed; resolves CSV paths")

    run = sub.add_parser("run", help="process papers incrementally")
    _roots(run)
    run.add_argument("--corpus-csv", type=Path,
                     help="Authoritative Chem-Literature research_corpus_paired.csv")
    run.add_argument("--corpus-root", type=Path,
                     help="Upstream run_workflow.py working directory; resolves CSV and source-PDF paths")
    selection = run.add_mutually_exclusive_group(required=True)
    selection.add_argument("--all", action="store_true")
    selection.add_argument("--resume", action="store_true")
    selection.add_argument("--failed-only", action="store_true")
    selection.add_argument("--paper-id")
    run.add_argument("--workers", type=int, default=1)
    run.add_argument("--max-attempts", type=int, default=2)
    run.add_argument("--lease-seconds", type=int, default=180)
    run.add_argument("--memory-soft-limit", type=int, default=1434,
                     help="worker RSS soft limit in MiB; triggers best-effort GC and process recycle")
    run.add_argument("--memory-limit", type=int, default=1843,
                     help="worker RSS hard limit in MiB; legacy option name retained")
    run.add_argument("--render-scale", type=float, default=1.5)
    run.add_argument("--temp-disk-limit", type=int, default=2048,
                     help="per-paper evidence + context-index disk budget in MiB; 0 disables the budget")
    run.add_argument("--min-free-disk-mb", type=int, default=256,
                     help="pause new paper dispatch when free disk space falls below this threshold; 0 disables the guard")
    run.add_argument("--min-free-memory-mb", type=int, default=512,
                     help="pause new paper dispatch when available system memory falls below this threshold; 0 disables the guard")
    run.add_argument("--context-memory-budget", type=int, default=500000)
    run.add_argument("--max-render-pixels", type=int, default=10240000)
    run.add_argument("--max-render-long-edge", type=int, default=3200)
    run.add_argument("--max-open-pdfs", type=int, default=1)
    run.add_argument("--batch-size", type=int, default=1000)
    run.add_argument("--profile", type=str, default=None,
                     help="external YAML/JSON Task Profile path or bundled profile name")
    run.add_argument("--layout-backend", choices=("none", "auto", "yolo", "docling"),
                     default="none",
                     help="optional native PDF layout extraction; disabled by default")
    run.add_argument("--layout-dpi", type=int, default=200,
                     help="render resolution for the optional PDF layout backend")
    run.add_argument("--semantic-provider", choices=("none", "openai-compatible", "opencode-cli"),
                     default="none",
                     help="optional semantic figure and condition provider; disabled by default")
    run.add_argument("--semantic-model", type=str, default=None,
                     help="optional model override; otherwise uses SFD_SEMANTIC_MODEL")
    run.add_argument("--semantic-base-url", type=str, default=None,
                     help="optional OpenAI-compatible endpoint override")
    run.add_argument("--semantic-timeout-s", type=float, default=None,
                     help="optional semantic request timeout in seconds")
    run.add_argument(
        "--semantic-max-figure-calls-per-paper", type=int, default=8,
        help="maximum semantic figure assessments per paper; 0 disables the limit",
    )
    run.add_argument(
        "--semantic-max-panel-calls", type=int, default=30,
        help="maximum semantic Panel image reads per paper; 0 disables Panel reads",
    )
    run.add_argument(
        "--semantic-figure-fallback-policy",
        choices=("zero-match-only", "always"),
        default="zero-match-only",
        help=(
            "run figure-level semantic fallback only when deterministic matching "
            "finds no target, or always"
        ),
    )
    run.add_argument("--qc-thresholds", type=Path,
                     help="Optional JSON/YAML QC thresholds; calibrated values must be evidence-backed")
    run.add_argument("--ocr", action="store_true")
    run.add_argument("--force-recompute-reviewed", action="store_true")
    run.add_argument("--dry-run", action="store_true")

    for command in ("status", "report"):
        item = sub.add_parser(command)
        item.add_argument("--output-root", type=Path, required=True)

    query = sub.add_parser("query", help="query extracted scientific series")
    query.add_argument("--output-root", type=Path, required=True)
    query.add_argument("--paper-id")
    query.add_argument("--entity-id")
    query.add_argument("--entity")
    query.add_argument("--analyte")
    query.add_argument("--condition")
    query.add_argument("--technique")
    query.add_argument("--domain")
    query.add_argument("--series-role")
    query.add_argument("--qc-status")
    query.add_argument("--review-state")
    query.add_argument("--limit", type=int, default=500)
    query.add_argument("--format", choices=("json",), default="json")

    export = sub.add_parser("export", help="export filtered ML-oriented point data")
    export.add_argument("--output-root", type=Path, required=True)
    export.add_argument("--out", type=Path, required=True)
    export.add_argument("--paper-id")
    export.add_argument("--entity-id")
    export.add_argument("--entity")
    export.add_argument("--analyte")
    export.add_argument("--condition")
    export.add_argument("--technique")
    export.add_argument("--domain")
    export.add_argument("--series-role")
    export.add_argument("--qc-status")
    export.add_argument("--review-state")
    export.add_argument("--format", choices=("csv", "json"), default="csv")
    export.add_argument("--reviewed-only", action="store_true")

    review = sub.add_parser("review", help="review queue and patch operations")
    review_sub = review.add_subparsers(dest="review_command", required=True)
    review_list = review_sub.add_parser("list")
    review_list.add_argument("--output-root", type=Path, required=True)
    apply = review_sub.add_parser("apply")
    apply.add_argument("--output-root", type=Path, required=True)
    apply.add_argument("--patch", type=Path, required=True)
    apply.add_argument("--dry-run", action="store_true")

    index = sub.add_parser("index")
    index_sub = index.add_subparsers(dest="index_command", required=True)
    rebuild = index_sub.add_parser("rebuild")
    rebuild.add_argument("--output-root", type=Path, required=True)

    validate = sub.add_parser("validate")
    validate.add_argument("--output-root", type=Path, required=True)
    validate.add_argument("--input-root", type=Path)

    benchmark = sub.add_parser("benchmark", help="evaluate frozen V2.1 Gold Benchmark metrics")
    benchmark.add_argument("--manifest", type=Path, required=True)
    benchmark.add_argument("--predictions", type=Path, required=True)
    benchmark.add_argument("--output", type=Path, required=True)

    probe = sub.add_parser("backend-probe", help="run PDF backend measurements on supplied PDFs")
    probe.add_argument("pdfs", nargs="*", type=Path)
    probe.add_argument("--out", type=Path, default=Path("backend_probe_report.json"))
    probe.add_argument("--render-scale", type=float, default=1.0)

    trace = sub.add_parser(
        "trace-image", help="experimental source-pixel raster trajectory discovery"
    )
    trace.add_argument("image", type=Path)
    trace.add_argument("--plot-box", type=float, nargs=4, required=True,
                       metavar=("X0", "Y0", "X1", "Y1"))
    trace.add_argument("--out", type=Path, required=True)
    trace.add_argument("--max-tracks", type=int, default=12)
    trace.add_argument("--max-gap-columns", type=int, default=12)
    trace.add_argument("--max-abs-slope", type=float, default=6.0)
    trace.add_argument("--max-slope-change", type=float, default=1.5)
    trace.add_argument("--min-contrast", type=float, default=12.0)
    trace.add_argument("--min-x-coverage", type=float, default=0.25)
    trace.add_argument("--min-active-columns", type=int, default=48)
    return parser


def _scan(args) -> int:
    if not args.input_root:
        raise ValueError("--input-root is required")
    input_root, output_root = validate_disjoint_roots(args.input_root, args.output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    jsonl_path = output_root / "corpus_manifest.jsonl"
    temporary = jsonl_path.with_suffix(".jsonl.tmp")
    count = 0
    skipped: list[dict] = []
    upstream_contract = None
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            if args.corpus_csv:
                if not args.corpus_root:
                    raise ValueError("--corpus-root is required with --corpus-csv")
                corpus_root = args.corpus_root.resolve()
                try:
                    input_root.relative_to(corpus_root)
                except ValueError as exc:
                    raise ValueError("--input-root must be inside --corpus-root") from exc
                try:
                    output_root.relative_to(corpus_root)
                except ValueError:
                    pass
                else:
                    raise ValueError("--output-root must be outside --corpus-root")
                packages, skipped = load_corpus_packages(
                    args.corpus_csv, corpus_root, input_root,
                )
                seen_ids: set[str] = set()
                for package in packages:
                    snapshot = snapshot_paper(
                        package.paper_dir, input_root, paper_id=package.paper_id,
                        external_path_root=corpus_root,
                    )
                    if snapshot.paper_id in seen_ids:
                        raise ValueError(
                            f"Duplicate normalized upstream paper_id: {snapshot.paper_id!r}"
                        )
                    seen_ids.add(snapshot.paper_id)
                    stream.write(json.dumps(snapshot.to_dict(), ensure_ascii=False) + "\n")
                    count += 1
                upstream_contract = {
                    "repository": "Tuzhidingdong/chem-literature",
                    "commit": UPSTREAM_COMMIT,
                    "schema_path": UPSTREAM_SCHEMA_PATH,
                    "schema_sha256": UPSTREAM_SCHEMA_SHA256,
                    "supported_package_version": SUPPORTED_PACKAGE_VERSION,
                    "csv": str(args.corpus_csv),
                    "corpus_root_name": corpus_root.name,
                }
            else:
                for paper_dir in ensure_unique_paper_ids(discover_papers(input_root), input_root):
                    snapshot = snapshot_paper(paper_dir, input_root)
                    stream.write(json.dumps(snapshot.to_dict(), ensure_ascii=False) + "\n")
                    count += 1
        temporary.replace(jsonl_path)
    except Exception:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
        raise
    atomic_write_json(output_root / "corpus_manifest.json", {
        "schema_version": "1.1", "input_root_name": input_root.name,
        "paper_count": count, "paper_manifest_stream": "corpus_manifest.jsonl",
        "upstream_contract": upstream_contract, "skipped_rows": skipped,
    })
    print(json.dumps({"discovered": count, "manifest": str(output_root / "corpus_manifest.json"),
                      "paper_stream": str(jsonl_path)}, indent=2))
    return 0


def _run(args) -> int:
    if not args.input_root:
        raise ValueError("--input-root is required")
    input_root = args.input_root.resolve()
    output_root = args.output_root.resolve()
    if output_root == input_root or input_root in output_root.parents:
        raise ValueError("Output root must be separate from, and outside, the upstream input root")

    corpus_root = args.corpus_root.resolve() if args.corpus_root else None
    package_by_path = {}
    skipped_upstream_rows = []
    if args.corpus_csv:
        if corpus_root is None:
            raise ValueError("--corpus-root is required with --corpus-csv")
        try:
            input_root.relative_to(corpus_root)
        except ValueError as exc:
            raise ValueError("--input-root must be inside --corpus-root") from exc
        try:
            output_root.relative_to(corpus_root)
        except ValueError:
            pass
        else:
            raise ValueError("--output-root must be outside --corpus-root")
        packages, skipped_upstream_rows = load_corpus_packages(
            args.corpus_csv, corpus_root, input_root,
        )
        package_by_path = {item.paper_dir.resolve(): item for item in packages}
        source_papers = [item.paper_dir for item in packages]
    else:
        source_papers = list(ensure_unique_paper_ids(discover_papers(input_root), input_root))

    def make_snapshot(paper: Path):
        package = package_by_path.get(paper.resolve())
        return snapshot_paper(
            paper, input_root,
            paper_id=package.paper_id if package else None,
            external_path_root=corpus_root,
        )

    task_profile = None
    if args.profile:
        from .profiles import load_task_profile
        task_profile = load_task_profile(args.profile)
    if args.semantic_provider != "none" and task_profile is None:
        raise ValueError("--semantic-provider requires --profile with an external or bundled Task Profile")

    options = {
        "memory_soft_limit_mb": args.memory_soft_limit,
        "memory_hard_limit_mb": args.memory_limit,
        "render_scale": args.render_scale,
        "temp_disk_limit_mb": args.temp_disk_limit,
        "min_free_disk_mb": args.min_free_disk_mb,
        "min_free_memory_mb": args.min_free_memory_mb,
        "context_memory_budget": args.context_memory_budget,
        "max_render_pixels": args.max_render_pixels,
        "max_render_long_edge": args.max_render_long_edge,
        "max_open_pdfs": args.max_open_pdfs,
        "batch_size": args.batch_size,
        "qc_thresholds": str(args.qc_thresholds) if args.qc_thresholds else None,
        "ocr": args.ocr,
        "layout_backend": args.layout_backend,
        "layout_dpi": args.layout_dpi,
        "semantic_provider": args.semantic_provider,
        "semantic_model": args.semantic_model,
        "semantic_base_url": args.semantic_base_url,
        "semantic_timeout_s": args.semantic_timeout_s,
        "semantic_max_figure_calls_per_paper": args.semantic_max_figure_calls_per_paper,
        "semantic_max_panel_calls": args.semantic_max_panel_calls,
        "semantic_figure_fallback_policy": args.semantic_figure_fallback_policy,
        "force_recompute_reviewed": args.force_recompute_reviewed,
        "resume_cached_skipped": 0,
        "discovered_papers": len(source_papers),
        "eligible_papers": 0,
        "skipped_by_selection": 0,
        "upstream_skipped_rows": skipped_upstream_rows,
    }
    if task_profile is not None:
        options["task_profile"] = task_profile
    if corpus_root is not None:
        options["corpus_root"] = str(corpus_root)
        options["upstream_paper_ids"] = {
            str(path): package.paper_id for path, package in package_by_path.items()
        }
    selected_states = None
    prior_fingerprints: dict[str, str] = {}
    prior_job_states: dict[str, str] = {}
    if args.failed_only or args.resume:
        db = output_root / "catalog.sqlite"
        if db.is_file():
            con = connect_catalog(db)
            prior_fingerprints = {
                row["paper_id"]: row["input_fingerprint"]
                for row in con.execute("SELECT paper_id,input_fingerprint FROM papers")
            }
            prior_job_states = {
                row["paper_id"]: row["state"]
                for row in con.execute("SELECT paper_id,state FROM jobs")
            }
            if args.resume:
                states = ("PENDING", "RETRY_WAIT")
                placeholders = ",".join("?" for _ in states)
                selected_states = {row["paper_id"] for row in con.execute(
                    f"SELECT paper_id FROM jobs WHERE state IN ({placeholders})", states
                )}
                # Include all RUNNING jobs. JobLedger.prepare() skips active leases
                # and recovers expired/orphaned leases deterministically.
                selected_states.update(row["paper_id"] for row in con.execute(
                    "SELECT paper_id FROM jobs WHERE state='RUNNING'"
                ))
            else:
                states = ("RETRY_WAIT", "FAILED_PERMANENT")
                placeholders = ",".join("?" for _ in states)
                selected_states = {row["paper_id"] for row in con.execute(
                    f"SELECT paper_id FROM jobs WHERE state IN ({placeholders})", states
                )}
            con.close()
        elif args.failed_only:
            selected_states = set()
        else:
            # A first-time resume is equivalent to an initial run.
            selected_states = None

    def selected_papers():
        for paper in source_papers:
            relative = paper.relative_to(input_root).as_posix()
            current_snapshot = make_snapshot(paper)
            storage_id = current_snapshot.paper_id
            if args.paper_id and relative != args.paper_id and storage_id != args.paper_id and paper.name != args.paper_id:
                options["skipped_by_selection"] += 1
                continue
            if args.failed_only:
                if selected_states is None or storage_id not in selected_states:
                    options["skipped_by_selection"] += 1
                    continue
                options["eligible_papers"] += 1
                yield (paper, current_snapshot)
                continue
            options["eligible_papers"] += 1
            if args.resume and selected_states is not None and storage_id not in selected_states:
                if task_profile is not None:
                    # A new profile changes the eligible Figure/Panel set; do not reuse
                    # profile-free cached results when resuming with a Task Profile.
                    yield (paper, current_snapshot)
                    continue
                previous_fingerprint = prior_fingerprints.get(storage_id)
                previous_job_state = prior_job_states.get(storage_id)
                if previous_fingerprint is None or previous_job_state is None:
                    yield (paper, current_snapshot)
                    continue
                if previous_job_state not in {
                    "COMPLETED", "COMPLETED_WITH_REVIEW", "NEEDS_REVIEW", "BLOCKED"
                }:
                    yield (paper, current_snapshot)
                    continue
                paper_root = output_root / "papers" / storage_id
                bundle_path = paper_root / "paper_bundle.json"
                stage_state = processing_stage_state(current_snapshot, paper, output_root, options)
                try:
                    bundle = json.loads(bundle_path.read_text(encoding="utf-8")) if bundle_path.is_file() else {}
                    same_stage = bundle.get("stage_fingerprint") == stage_state["stage_fingerprint"]
                except (OSError, ValueError, TypeError):
                    same_stage = False
                if not same_stage or not bundle_is_intact(paper_root):
                    yield (paper, current_snapshot)
                    continue
                if args.force_recompute_reviewed:
                    digitization_path = paper_root / "digitization.json"
                    try:
                        digitization = json.loads(digitization_path.read_text(encoding="utf-8"))
                        reviewed = any(
                            item.get("review_state") == "REVIEWED_ACCEPTED"
                            for item in digitization.get("series", [])
                        )
                    except (OSError, ValueError, TypeError):
                        reviewed = False
                    if reviewed:
                        yield (paper, current_snapshot)
                        continue
                options["resume_cached_skipped"] += 1
                continue
            yield (paper, current_snapshot)

    result = run_corpus(input_root, output_root, selected_papers(), args.workers,
                        args.max_attempts, args.lease_seconds, args.dry_run, options)
    if task_profile is not None and not args.dry_run:
        causal_exports = []
        catalog = Catalog(output_root / "catalog.sqlite")
        try:
            for paper_root in sorted((output_root / "papers").glob("*")):
                if not paper_root.is_dir():
                    continue
                if not (
                    (paper_root / "digitization.json").is_file()
                    or (paper_root / "profile_prefilter_audit.json").is_file()
                ):
                    continue
                exported = export_causal_ready_bundle(
                    catalog,
                    output_root,
                    paper_root,
                    filters={"paper_id": paper_root.name},
                    condition_slots=task_profile.get("condition_slots", []),
                )
                causal_exports.append({
                    "paper_id": paper_root.name,
                    "path": str(paper_root / "causal_ready_bundle.json"),
                    "panel_count": exported.get("panel_count", 0),
                    "series_count": exported.get("series_count", 0),
                    "point_count": exported.get("point_count", 0),
                    "missing_curve_count": exported.get("missing_curve_count", 0),
                })
        finally:
            catalog.close()
        result["causal_ready_exports"] = causal_exports
    print(json.dumps(result, indent=2))
    return 0 if result.get("failed", 0) == 0 else 1


def _status(args) -> int:
    db = args.output_root / "catalog.sqlite"
    if not db.is_file():
        print(json.dumps({"status": "NO_CATALOG"}))
        return 0
    ledger = JobLedger(db)
    counts = ledger.status()
    ledger.close()
    if args.command == "report":
        report_path = args.output_root / "run_report.json"
        report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
        report["current_job_state_counts"] = counts
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(json.dumps({"jobs": counts}, indent=2))
    return 0


def _query(args) -> int:
    catalog = Catalog(args.output_root / "catalog.sqlite")
    try:
        rows = catalog.query_series(_filters(args), args.limit)
    finally:
        catalog.close()
    print(json.dumps(rows, indent=2, ensure_ascii=False))
    return 0


def _export(args) -> int:
    catalog = Catalog(args.output_root / "catalog.sqlite")
    try:
        manifest = export_dataset(catalog, args.output_root, args.out, _filters(args),
                                 include_review_required=not args.reviewed_only, fmt=args.format)
    finally:
        catalog.close()
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


def _review(args) -> int:
    if args.review_command == "apply":
        result = apply_review_patch(args.output_root, args.patch, args.dry_run)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result["status"] in {"REVIEWED_ACCEPTED", "DRY_RUN_OK", "ALREADY_APPLIED"} else 2
    catalog = Catalog(args.output_root / "catalog.sqlite")
    try:
        rows = catalog.list_reviews()
    finally:
        catalog.close()
    print(json.dumps(rows, indent=2, ensure_ascii=False))
    return 0


def _rebuild(args) -> int:
    catalog = Catalog(args.output_root / "catalog.sqlite")
    try:
        print(json.dumps(catalog.rebuild_from_artifacts(args.output_root), indent=2))
    finally:
        catalog.close()
    return 0


def _validate_external_sources(
    input_root: Path, snapshot_data: dict, source_label: str,
) -> list[str]:
    """Recheck external upstream references without serializing their absolute paths."""
    errors: list[str] = []
    external_sources = snapshot_data.get("external_sources", [])
    if not isinstance(external_sources, list):
        return [f"{source_label}: external_sources must be a list"]

    root = input_root.resolve()
    source_dir_value = snapshot_data.get("source_dir", ".")
    paper_dir = (root / str(source_dir_value)).resolve()
    try:
        paper_dir.relative_to(root)
    except ValueError:
        return [f"{source_label}: unsafe paper source_dir for external-source validation"]

    artifacts = snapshot_data.get("artifacts", [])
    evidence_paths = [
        (root / item["path"]).resolve()
        for item in artifacts
        if isinstance(item, dict) and item.get("role") == "evidence_index"
        and isinstance(item.get("path"), str)
    ]
    if not evidence_paths:
        evidence_paths = [paper_dir / "evidence_index.json"]

    for record in external_sources:
        if not isinstance(record, dict):
            errors.append(f"{source_label}: malformed external source record")
            continue
        reference = record.get("reference")
        if reference != "evidence_index.json#/inventory/main_pdf":
            errors.append(f"{source_label}: unsupported external source reference {reference!r}")
            continue
        if record.get("status") not in {
            "HASH_VERIFIED", "HASH_COMPUTED_NO_EXPECTED_SHA256",
        }:
            errors.append(
                f"{source_label}: external MAIN PDF was not accepted "
                f"({record.get('status', 'UNKNOWN')})"
            )
            continue

        payload = None
        for evidence_path in evidence_paths:
            try:
                evidence_path.relative_to(root)
            except ValueError:
                errors.append(f"{source_label}: unsafe evidence_index path")
                continue
            try:
                with evidence_path.open("r", encoding="utf-8-sig") as stream:
                    value = json.load(stream)
                if isinstance(value, dict):
                    payload = value
                    break
            except (OSError, ValueError):
                continue
        if payload is None:
            errors.append(f"{source_label}: evidence_index unavailable for external MAIN PDF check")
            continue

        inventory = payload.get("inventory")
        entry = inventory.get("main_pdf") if isinstance(inventory, dict) else None
        raw_path = entry.get("path") if isinstance(entry, dict) else None
        if not isinstance(raw_path, str) or not raw_path.strip():
            errors.append(f"{source_label}: evidence_index MAIN PDF path missing")
            continue

        declared = Path(raw_path).expanduser()
        if declared.is_absolute():
            candidate = declared.resolve()
        else:
            candidates = [(paper_dir / declared).resolve(), (root / declared).resolve()]
            candidate = None
            for item in candidates:
                try:
                    item.relative_to(paper_dir)
                    candidate = item
                    break
                except ValueError:
                    try:
                        item.relative_to(root)
                        candidate = item
                        break
                    except ValueError:
                        continue
            if candidate is None:
                errors.append(f"{source_label}: relative external MAIN PDF path escapes input tree")
                continue

        if not candidate.is_file():
            errors.append(f"{source_label}: external MAIN PDF missing: {candidate}")
            continue
        expected_snapshot_hash = str(record.get("sha256") or "").strip().lower()
        expected_index_hash = str(entry.get("sha256") or "").strip().lower()
        recorded_expected = str(record.get("expected_sha256") or "").strip().lower()
        if recorded_expected and expected_index_hash != recorded_expected:
            errors.append(f"{source_label}: evidence_index MAIN PDF SHA256 declaration changed")
            continue
        try:
            actual_hash = sha256_file(candidate)
        except OSError as exc:
            errors.append(
                f"{source_label}: external MAIN PDF unreadable "
                f"({type(exc).__name__})"
            )
            continue
        if expected_snapshot_hash and actual_hash != expected_snapshot_hash:
            errors.append(f"{source_label}: external MAIN PDF SHA256 changed")
        if expected_index_hash and actual_hash != expected_index_hash:
            errors.append(f"{source_label}: external MAIN PDF does not match evidence_index SHA256")
    return errors


def _validate(args) -> int:
    root = args.output_root
    errors = []
    checked = 0
    for paper_root in sorted((root / "papers").glob("*")) if (root / "papers").exists() else []:
        for name in ("paper_manifest.json", "figure_inventory.json", "panel_layout.json",
                     "digitization.json", "paper_bundle.json"):
            path = paper_root / name
            if not path.is_file():
                errors.append(f"{path}: missing")
                continue
            try:
                json.loads(path.read_text(encoding="utf-8"))
                checked += 1
            except Exception as exc:
                errors.append(f"{path}: {type(exc).__name__}: {exc}")
        bundle_path = paper_root / "paper_bundle.json"
        if bundle_path.is_file():
            try:
                bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
                for relative, expected_hash in bundle.get("content_hashes", {}).items():
                    artifact = (paper_root / relative).resolve()
                    try:
                        artifact.relative_to(paper_root.resolve())
                    except ValueError:
                        errors.append(f"{bundle_path}: unsafe artifact path {relative}")
                        continue
                    if not artifact.is_file():
                        errors.append(f"{artifact}: bundle artifact missing")
                    elif sha256_file(artifact) != expected_hash:
                        errors.append(f"{artifact}: bundle SHA256 mismatch")
            except Exception as exc:
                errors.append(f"{bundle_path}: bundle hash validation failed: {type(exc).__name__}: {exc}")
        if args.input_root:
            manifest_path = paper_root / "paper_manifest.json"
            if manifest_path.is_file():
                try:
                    data = json.loads(manifest_path.read_text(encoding="utf-8"))
                    for artifact in data.get("artifacts", []):
                        expected = artifact.get("sha256")
                        if not expected or str(expected).startswith("UNREADABLE:"):
                            continue
                        source = (args.input_root.resolve() / artifact["path"]).resolve()
                        try:
                            source.relative_to(args.input_root.resolve())
                        except ValueError:
                            errors.append(f"{source}: unsafe upstream path")
                            continue
                        if not source.is_file():
                            errors.append(f"{source}: upstream source missing")
                        elif sha256_file(source) != expected:
                            errors.append(f"{source}: upstream SHA256 changed")
                    errors.extend(_validate_external_sources(
                        args.input_root, data, str(manifest_path)
                    ))
                except Exception as exc:
                    errors.append(f"{manifest_path}: {type(exc).__name__}: {exc}")
    if args.input_root:
        stream_path = root / "corpus_manifest.jsonl"
        if stream_path.is_file():
            with stream_path.open("r", encoding="utf-8") as stream:
                for line_number, line in enumerate(stream, 1):
                    try:
                        snapshot = json.loads(line)
                    except json.JSONDecodeError:
                        errors.append(f"{stream_path}:{line_number}: invalid JSONL record")
                        continue
                    for artifact in snapshot.get("artifacts", []):
                        expected = artifact.get("sha256")
                        if not expected or str(expected).startswith("UNREADABLE:"):
                            continue
                        source = (args.input_root.resolve() / artifact["path"]).resolve()
                        try:
                            source.relative_to(args.input_root.resolve())
                        except ValueError:
                            errors.append(f"{stream_path}:{line_number}: unsafe upstream path")
                            continue
                        if not source.is_file():
                            errors.append(f"{source}: upstream source missing")
                        elif sha256_file(source) != expected:
                            errors.append(f"{source}: upstream SHA256 changed since scan")
    print(json.dumps({"checked_json_artifacts": checked, "errors": errors,
                      "status": "OK" if not errors else "INVALID"}, indent=2))
    return 0 if not errors else 1


def _trace_image(args) -> int:
    from .trajectory import write_trajectory_artifacts

    result = write_trajectory_artifacts(
        args.image, tuple(args.plot_box), args.out,
        max_tracks=args.max_tracks,
        max_gap_columns=args.max_gap_columns,
        max_abs_slope=args.max_abs_slope,
        max_slope_change=args.max_slope_change,
        min_contrast=args.min_contrast,
        min_x_coverage=args.min_x_coverage,
        min_active_columns=args.min_active_columns,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _benchmark(args) -> int:
    from .benchmark import evaluate_gold_benchmark

    manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    predictions = json.loads(args.predictions.read_text(encoding="utf-8-sig"))
    report = evaluate_gold_benchmark(manifest, predictions)
    atomic_write_json(args.output, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return {"PASS": 0, "FAIL": 1, "NOT_EVALUATED": 2}.get(report.get("status"), 2)


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "scan":
            return _scan(args)
        if args.command == "run":
            return _run(args)
        if args.command in {"status", "report"}:
            return _status(args)
        if args.command == "query":
            return _query(args)
        if args.command == "export":
            return _export(args)
        if args.command == "review":
            return _review(args)
        if args.command == "index":
            return _rebuild(args)
        if args.command == "validate":
            return _validate(args)
        if args.command == "trace-image":
            return _trace_image(args)
        if args.command == "benchmark":
            return _benchmark(args)
        if args.command == "backend-probe":
            from .backend_probe import main as probe_main
            return probe_main([*(str(p) for p in args.pdfs), "--out", str(args.out),
                               "--render-scale", str(args.render_scale)])
    except Exception as exc:
        print(f"sfd: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 2
