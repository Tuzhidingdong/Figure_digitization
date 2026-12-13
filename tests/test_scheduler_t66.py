from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import types
from concurrent.futures import Future
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

import pytest

from scientific_figure_data import scheduler
from scientific_figure_data.models import InputArtifact, JobState, PaperSnapshot
from scientific_figure_data.profiles import load_task_profile


def _snapshot_for(input_root: Path, paper_name: str, inventory_path: Path) -> PaperSnapshot:
    return PaperSnapshot(
        paper_id=paper_name,
        source_dir=paper_name,
        detected_upstream_version=None,
        adapter_version="t66-test",
        created_at="2026-01-01T00:00:00+00:00",
        artifacts=[
            InputArtifact(
                path=f"{paper_name}/figure_inventory.json",
                role="figure_inventory",
                size_bytes=inventory_path.stat().st_size,
                mtime_ns=inventory_path.stat().st_mtime_ns,
                sha256="t66-test-hash",
            )
        ],
        input_fingerprint=f"t66-{paper_name}",
    )


def test_axis_ocr_fallback_keeps_at_most_eight_non_excluded_figures_and_prefers_main(
    tmp_path,
):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    figures = [
        {
            "figure_id": "Figure S1",
            "caption": "Voltage profiles of selected cycles",
            "x_label": "Cycle number",
            "y_label": "CE (%)",
        }
    ]
    figures.extend(
        {
            "figure_id": f"Figure {index}",
            "caption": "Voltage profiles of selected cycles",
            "x_label": "Cycle number",
            "y_label": "CE (%)",
        }
        for index in range(1, 10)
    )
    figures.append({
        "figure_id": "Figure SEM",
        "caption": "SEM images of the cycled anode",
        "x_label": "Cycle number",
        "y_label": "CE (%)",
    })
    inventory_path = paper_dir / "figure_inventory.json"
    inventory_path.write_text(
        json.dumps({"figures": figures}, ensure_ascii=False),
        encoding="utf-8",
    )

    overlay_root, _, audit = scheduler._task_profile_pre_filter(
        input_root,
        "paper",
        _snapshot_for(input_root, "paper", inventory_path),
        load_task_profile("example_azib_ce"),
    )
    try:
        assert overlay_root.is_dir()
        filtered = json.loads(
            (overlay_root / "paper" / "figure_inventory.json").read_text(encoding="utf-8")
        )["figures"]
        assert len(filtered) == 8
        assert all(
            figure["profile_prefilter_mode"] == "AXIS_OCR_FALLBACK"
            for figure in filtered
        )
        assert [figure["figure_id"] for figure in filtered] == [
            f"Figure {index}" for index in range(1, 9)
        ]
        assert "Figure SEM" not in {figure["figure_id"] for figure in filtered}
        assert "Figure S1" not in {figure["figure_id"] for figure in filtered}
        assert audit["summary"]["axis_ocr_fallback_figures"] == 8
        assert audit["decision_mode"] == "AXIS_OCR_FALLBACK"
        assert any(
            item["figure_id"] == "Figure SEM"
            and item["reason"] == "EXCLUDED_BY_PROFILE_PATTERN"
            for item in audit["skipped_figures"]
        )
    finally:
        scheduler._rmtree_with_readonly_retry(overlay_root, ignore_errors=True)


@pytest.mark.parametrize(
    ("asset_name", "asset_role"),
    (("figure.png", "figure_image"), ("source.pdf", "main_pdf")),
)
def test_axis_ocr_fallback_uses_available_image_or_pdf_without_explicit_axis_labels(
    tmp_path, asset_name, asset_role,
):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    asset_path = paper_dir / asset_name
    asset_path.write_bytes(b"test asset")
    inventory_path = paper_dir / "figure_inventory.json"
    inventory_path.write_text(
        json.dumps({"figures": [{
            "figure_id": "Figure 1",
            "caption": "Unclassified overview",
        }]}),
        encoding="utf-8",
    )
    snapshot = _snapshot_for(input_root, "paper", inventory_path)
    snapshot.artifacts.append(InputArtifact(
        path=f"paper/{asset_name}",
        role=asset_role,
        size_bytes=asset_path.stat().st_size,
        mtime_ns=asset_path.stat().st_mtime_ns,
        sha256=f"t66-{asset_role}",
    ))

    overlay_root, _, audit = scheduler._task_profile_pre_filter(
        input_root,
        "paper",
        snapshot,
        load_task_profile("example_azib_ce"),
    )
    try:
        filtered = json.loads(
            (overlay_root / "paper" / "figure_inventory.json").read_text(encoding="utf-8")
        )["figures"]
        assert [item["profile_prefilter_mode"] for item in filtered] == [
            "AXIS_OCR_FALLBACK"
        ]
        assert audit["summary"]["axis_ocr_fallback_figures"] == 1
    finally:
        scheduler._rmtree_with_readonly_retry(overlay_root, ignore_errors=True)


def test_axis_ocr_fallback_rejects_two_explicitly_mismatched_axes_even_with_image_asset(
    tmp_path,
):
    input_root = tmp_path / "input"
    paper_dir = input_root / "paper"
    paper_dir.mkdir(parents=True)
    asset_path = paper_dir / "figure.png"
    asset_path.write_bytes(b"test image")
    inventory_path = paper_dir / "figure_inventory.json"
    inventory_path.write_text(
        json.dumps({"figures": [{
            "figure_id": "Figure 1",
            "caption": "Unclassified overview",
            "x_label": "Distance",
            "y_label": "Intensity",
        }]}),
        encoding="utf-8",
    )
    snapshot = _snapshot_for(input_root, "paper", inventory_path)
    snapshot.artifacts.append(InputArtifact(
        path="paper/figure.png",
        role="figure_image",
        size_bytes=asset_path.stat().st_size,
        mtime_ns=asset_path.stat().st_mtime_ns,
        sha256="t66-figure-image",
    ))

    overlay_root, _, audit = scheduler._task_profile_pre_filter(
        input_root,
        "paper",
        snapshot,
        load_task_profile("example_azib_ce"),
    )

    assert overlay_root == Path()
    assert audit["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert audit["summary"]["axis_ocr_fallback_figures"] == 0
    assert audit["skipped_figures"][0]["reason"] == "CAPTION_INCLUDE_PATTERN_REQUIRED"


def test_axis_ocr_fallback_does_not_rescue_a_paper_with_only_excluded_figures(tmp_path):
    input_root = tmp_path / "input"
    paper_dir = input_root / "only-excluded"
    paper_dir.mkdir(parents=True)
    inventory_path = paper_dir / "figure_inventory.json"
    inventory_path.write_text(
        json.dumps({
            "figures": [{
                "figure_id": "Figure SEM",
                "caption": "SEM images of the cycled anode",
            }]
        }),
        encoding="utf-8",
    )

    overlay_root, _, audit = scheduler._task_profile_pre_filter(
        input_root,
        "only-excluded",
        _snapshot_for(input_root, "only-excluded", inventory_path),
        load_task_profile("example_azib_ce"),
    )

    assert overlay_root == Path()
    assert audit["status"] == "SKIPPED_OUT_OF_PROFILE_SCOPE"
    assert audit["summary"]["matched_figures"] == 0
    assert audit["summary"]["axis_ocr_fallback_figures"] == 0
    assert audit["skipped_figures"][0]["reason"] == "EXCLUDED_BY_PROFILE_PATTERN"


def test_readonly_directory_cleanup_retries_after_chmod(tmp_path, monkeypatch):
    target = tmp_path / "readonly-tree"
    target.mkdir()
    readonly_file = target / "readonly.txt"
    readonly_file.write_text("read-only", encoding="utf-8")
    readonly_file.chmod(stat.S_IREAD)

    real_rmtree = scheduler.shutil.rmtree
    real_chmod = scheduler.os.chmod
    chmod_calls = []

    def record_chmod(path, mode):
        chmod_calls.append((Path(path), mode))
        return real_chmod(path, mode)

    def simulate_first_delete_error(path, *, onerror=None):
        assert onerror is not None
        error = PermissionError("simulated Windows read-only deletion failure")

        def retry_file(file_path):
            Path(file_path).unlink()

        onerror(retry_file, str(readonly_file), (PermissionError, error, None))
        real_rmtree(path)

    monkeypatch.setattr(scheduler.os, "chmod", record_chmod)
    monkeypatch.setattr(scheduler.shutil, "rmtree", simulate_first_delete_error)

    scheduler._rmtree_with_readonly_retry(target)

    assert not target.exists()
    assert chmod_calls == [(readonly_file, stat.S_IWRITE)]


def _install_fake_run_corpus_runtime(monkeypatch, input_root, output_root, paper_names):
    ledger_instances = []
    catalog_instances = []

    class FakeLedger:
        def __init__(self, *_args, **_kwargs):
            self.attempts = {}
            self.states = {}
            self.worker_ids = {}
            self.events = []
            ledger_instances.append(self)

        def prepare(self, paper_id):
            return True

        def start(self, paper_id, worker_id, input_fingerprint):
            self.attempts[paper_id] = self.attempts.get(paper_id, 0) + 1
            self.worker_ids[paper_id] = worker_id

        def finish(self, paper_id, state, error=None, worker_pid=None):
            self.states[paper_id] = state
            self.events.append((paper_id, state, error, worker_pid))

        def attempt_count(self, paper_id):
            return self.attempts.get(paper_id, 0)

        def heartbeat(self, _paper_id):
            return None

        def event(self, paper_id, event_type, payload):
            self.events.append((paper_id, event_type, payload))

        def close(self):
            return None

    class FakeCatalog:
        def __init__(self, *_args, **_kwargs):
            self.indexed = []
            catalog_instances.append(self)

        def index_paper(self, snapshot, *_args, **_kwargs):
            self.indexed.append(snapshot.paper_id)

        def close(self):
            return None

    class FakeReportConnection:
        def execute(self, *_args, **_kwargs):
            return self

        def fetchall(self):
            return []

        def close(self):
            return None

    monkeypatch.setattr(scheduler, "JobLedger", FakeLedger)
    monkeypatch.setattr(scheduler, "Catalog", FakeCatalog)
    monkeypatch.setattr(scheduler, "connect_catalog", lambda *_args, **_kwargs: FakeReportConnection())
    monkeypatch.setattr(scheduler, "snapshot_paper", lambda paper, *_args, **_kwargs: PaperSnapshot(
        paper_id=paper.name,
        source_dir=paper.name,
        detected_upstream_version=None,
        adapter_version="t66-test",
        created_at="2026-01-01T00:00:00+00:00",
        input_fingerprint=f"fingerprint-{paper.name}",
    ))
    monkeypatch.setattr(scheduler, "_free_disk_bytes", lambda _path: 10**12)
    monkeypatch.setattr(scheduler, "_free_memory_bytes", lambda: 10**12)

    def fake_process(_input_root, paper_relative, _output_root, _options, snapshot):
        return {
            "snapshot": snapshot.to_dict(),
            "figures": [],
            "panels": [],
            "series": [],
            "status": "COMPLETED",
            "job_state": JobState.COMPLETED.value,
            "resource_usage": {},
            "_worker_pid": os.getpid(),
            "_worker_cpu_seconds": 0.0,
            "_worker_temp_directory": tempfile.gettempdir(),
        }

    monkeypatch.setattr(scheduler, "_process_paper_task", fake_process)

    pipeline_module = types.ModuleType("scientific_figure_data.pipeline")
    pipeline_module.ALGORITHM_VERSION = "t66-test"
    pipeline_module.algorithm_implementation_fingerprint = lambda: "t66-test-fingerprint"
    profiles_module = types.ModuleType("scientific_figure_data.profiles")
    profiles_module.profile_registry_fingerprint = lambda: "t66-profile-fingerprint"
    qc_module = types.ModuleType("scientific_figure_data.qc")
    qc_module.load_thresholds = lambda _path=None: {"status": "TEST"}
    monkeypatch.setitem(sys.modules, "scientific_figure_data.pipeline", pipeline_module)
    monkeypatch.setitem(sys.modules, "scientific_figure_data.profiles", profiles_module)
    monkeypatch.setitem(sys.modules, "scientific_figure_data.qc", qc_module)

    for paper_name in paper_names:
        (input_root / paper_name).mkdir(parents=True, exist_ok=True)

    return ledger_instances, catalog_instances


def _run_fake_corpus(input_root, output_root, paper_names, workers, *, in_process=False):
    options = {
        "min_free_disk_mb": 0,
        "min_free_memory_mb": 0,
        "temp_disk_limit_mb": 64,
    }
    if in_process:
        options["in_process"] = True
    return scheduler.run_corpus(
        input_root,
        output_root,
        [input_root / name for name in paper_names],
        workers=workers,
        options=options,
    )


@pytest.mark.parametrize(
    ("workers", "explicit_in_process"),
    ((1, True), (0, False)),
)
def test_explicit_or_zero_worker_mode_executes_in_process_without_creating_executor(
    tmp_path, monkeypatch, workers, explicit_in_process,
):
    input_root = tmp_path / "input"
    output_root = tmp_path / "output"
    input_root.mkdir()
    output_root.mkdir()
    ledgers, catalogs = _install_fake_run_corpus_runtime(
        monkeypatch, input_root, output_root, ["paper-a", "paper-b"],
    )

    def unexpected_executor(**_kwargs):
        pytest.fail("in-process execution must not construct ProcessPoolExecutor")

    monkeypatch.setattr(scheduler, "ProcessPoolExecutor", unexpected_executor)

    report = _run_fake_corpus(
        input_root, output_root, ["paper-a", "paper-b"],
        workers=workers, in_process=explicit_in_process,
    )

    assert report["completed"] == 2
    assert report["failed"] == 0
    assert report["workers"] == 1
    assert report["requested_workers"] == workers
    assert all(
        worker_id.startswith("in-process-")
        for worker_id in ledgers[0].worker_ids.values()
    )
    assert ledgers[0].states == {
        "paper-a": JobState.COMPLETED.value,
        "paper-b": JobState.COMPLETED.value,
    }
    assert set(catalogs[0].indexed) == {"paper-a", "paper-b"}


def test_workers_one_defaults_to_process_pool_and_preserves_pool_worker_id(tmp_path, monkeypatch):
    input_root = tmp_path / "input"
    output_root = tmp_path / "output"
    input_root.mkdir()
    output_root.mkdir()
    ledgers, catalogs = _install_fake_run_corpus_runtime(
        monkeypatch, input_root, output_root, ["paper-a", "paper-b"],
    )
    executors = []

    class FakeExecutor:
        def __init__(self, **_kwargs):
            executors.append(self)

        def submit(self, function, *args, **kwargs):
            future = Future()
            try:
                future.set_result(function(*args, **kwargs))
            except Exception as exc:
                future.set_exception(exc)
            return future

        def shutdown(self, wait=False, cancel_futures=False):
            return None

    monkeypatch.setattr(scheduler, "ProcessPoolExecutor", FakeExecutor)

    report = _run_fake_corpus(
        input_root, output_root, ["paper-a", "paper-b"], workers=1,
    )

    assert len(executors) == 1
    assert report["completed"] == 2
    assert report["failed"] == 0
    assert report["workers"] == 1
    assert report["requested_workers"] == 1
    assert all(
        worker_id.startswith("pool-")
        for worker_id in ledgers[0].worker_ids.values()
    )
    assert set(catalogs[0].indexed) == {"paper-a", "paper-b"}


def test_broken_process_pool_rebuilds_once_and_completes_remaining_papers(
    tmp_path, monkeypatch,
):
    input_root = tmp_path / "input"
    output_root = tmp_path / "output"
    input_root.mkdir()
    output_root.mkdir()
    paper_names = ["paper-a", "paper-b", "paper-c"]
    ledgers, catalogs = _install_fake_run_corpus_runtime(
        monkeypatch, input_root, output_root, paper_names,
    )

    executors = []

    class FakeExecutor:
        def __init__(self, **_kwargs):
            self.generation = len(executors) + 1
            self.submit_count = 0
            self._processes = {}
            self.shutdown_calls = []
            executors.append(self)

        def submit(self, _function, *_args, **_kwargs):
            self.submit_count += 1
            future = Future()
            if self.generation == 1 and self.submit_count == 1:
                future.set_exception(BrokenProcessPool("simulated worker crash"))
            else:
                _input_root, paper_relative, _output_root, _options, snapshot = _args
                future.set_result({
                    "snapshot": snapshot.to_dict(),
                    "figures": [],
                    "panels": [],
                    "series": [],
                    "status": "COMPLETED",
                    "job_state": JobState.COMPLETED.value,
                    "resource_usage": {},
                    "_worker_pid": os.getpid(),
                    "_worker_cpu_seconds": 0.0,
                    "_worker_temp_directory": tempfile.gettempdir(),
                })
            return future

        def shutdown(self, wait=False, cancel_futures=False):
            self.shutdown_calls.append((wait, cancel_futures))

    monkeypatch.setattr(scheduler, "ProcessPoolExecutor", FakeExecutor)

    report = _run_fake_corpus(input_root, output_root, paper_names, workers=2)

    assert len(executors) >= 2
    assert report["completed"] == len(paper_names)
    assert report["failed"] == 0
    assert report["retried"] >= 1
    assert ledgers[0].states == {
        paper_name: JobState.COMPLETED.value for paper_name in paper_names
    }
    assert set(catalogs[0].indexed) == set(paper_names)
    assert max(ledgers[0].attempts.values()) <= 2
