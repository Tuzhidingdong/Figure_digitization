from __future__ import annotations

import csv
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

from scientific_figure_data import pipeline, scheduler
from scientific_figure_data.exporter import export_causal_ready_bundle
from scientific_figure_data.models import JobState, PaperSnapshot
from scientific_figure_data.profiles import load_task_profile, validate_task_profile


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


ROOT = Path(__file__).resolve().parents[1]


class _Catalog:
    def __init__(self, records):
        self.records = records

    def iter_query_series(self, filters, batch_size=250):
        yield from sorted(
            self.records,
            key=lambda row: (row["paper_id"], row["figure_id"], row["panel_id"], row["series_id"]),
        )

    def series_associations(self, series_id):
        return {}


def _export_panel(
    tmp_path: Path, y_values, y_axis_text: str, panel_ocr: str | None = None,
    include_direct_y_axis: bool = True,
):
    output_root = tmp_path / "output"
    destination = output_root / "papers" / "paper"
    (destination / "series" / "F1__P1").mkdir(parents=True)
    (destination / "profile_prefilter_audit.json").write_text(
        json.dumps({"profile_id": "example_azib_ce"}), encoding="utf-8"
    )
    metadata = {
        "profile_ocr_evidence": {
            "normalized_text": panel_ocr if panel_ocr is not None else y_axis_text,
        },
        "condition_contexts": {
            "PANEL": f"Panel description\nCycle number\n{y_axis_text}",
            "PANEL_OCR": panel_ocr if panel_ocr is not None else y_axis_text,
        },
    }
    if include_direct_y_axis:
        metadata["y_axis_label"] = y_axis_text
    record = {
        "paper_id": "paper",
        "figure_id": "F1",
        "panel_id": "P1",
        "series_id": "S1",
        "label": "Series condition: Control",
        "metadata_json": json.dumps(metadata),
        "y_axis_side": "LEFT",
        "qc_status": "REVIEWED",
        "review_state": "REVIEWED_ACCEPTED",
        "extraction_status": "EXTRACTED",
        "x_unit": None,
        "y_unit": None,
    }
    points_path = destination / "series" / "F1__P1" / "panel_series.csv"
    with points_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["series_id", "point_index", "x_value", "y_value", "pixel_x", "pixel_y"],
        )
        writer.writeheader()
        for index, y_value in enumerate(y_values):
            writer.writerow({
                "series_id": "S1",
                "point_index": index,
                "x_value": index + 1,
                "y_value": y_value,
                "pixel_x": 20 + index * 10,
                "pixel_y": 100 - index * 10,
            })

    condition_slots = [{
        "slot_name": "series_condition",
        "value_type": "categorical",
        "unit_patterns": [],
        "extraction_regexes": [r"(?i)series condition:\s*(?P<value>control)"],
        "inheritance_scope": "series",
        "required": False,
        "explicit_absent_patterns": [],
    }]
    result = export_causal_ready_bundle(
        _Catalog([record]),
        output_root,
        destination,
        filters={"paper_id": "paper"},
        condition_slots=condition_slots,
    )
    return result["bundle"]["panels"][0]


def _profile_slot(profile, name):
    return next(slot for slot in profile["condition_slots"] if slot["slot_name"] == name)


def test_low_physical_y_range_blocks_panel_readiness(tmp_path):
    panel = _export_panel(
        tmp_path,
        [0.8, 0.65, 0.5, 0.35, 0.2],
        "Voltage (V)",
    )

    assert panel["causal_readiness"].startswith("NOT_READY")
    assert "PANEL_Y_RANGE_BELOW_TARGET_MIN" in panel["causal_readiness_reasons"]


def test_voltage_only_y_axis_is_excluded(tmp_path):
    panel = _export_panel(
        tmp_path,
        [98, 97, 96, 95, 94],
        "Voltage (V)",
    )

    assert panel["causal_readiness"].startswith("NOT_READY")
    assert "NON_TARGET_PANEL_AXIS_MISMATCH" in panel["causal_readiness_reasons"]


def test_dual_axis_panel_is_retained_when_target_axis_is_also_detected(tmp_path):
    panel = _export_panel(
        tmp_path,
        [98, 97, 96, 95, 94],
        "Voltage (V)",
        "Voltage (V) | Coulombic efficiency (%)",
    )

    assert "NON_TARGET_PANEL_AXIS_MISMATCH" not in panel["causal_readiness_reasons"]
    # The Voltage-side physical series must still be quarantined. Detecting
    # the Coulombic-efficiency axis retains the Panel, not the wrong-axis data.
    assert panel["series"] == []
    assert len(panel["quarantined_out_of_bounds_series"]) == 1
    assert (
        panel["quarantined_out_of_bounds_series"][0]["quarantine_reason"]
        == "NON_TARGET_Y_AXIS_SERIES"
    )


def test_normal_efficiency_curve_remains_ready(tmp_path):
    panel = _export_panel(
        tmp_path,
        [98, 97, 96, 95, 94],
        "Coulombic efficiency (%)",
    )

    assert panel["causal_readiness"] == "READY_FOR_CAUSAL_REVIEW"


def test_min_expected_y_max_rejects_non_finite_or_boolean_values():
    profile = load_task_profile(ROOT / "configs" / "profiles" / "example_azib_ce.yaml")
    profile["target_selection"]["min_expected_y_max"] = True
    with pytest.raises(ValueError, match="min_expected_y_max must be a finite number"):
        validate_task_profile(profile)


def test_additive_concentration_stays_panel_scoped_with_verified_guards():
    profile = load_task_profile(ROOT / "configs" / "profiles" / "example_azib_ce.yaml")
    slot = _profile_slot(profile, "additive_concentration")

    assert slot["inheritance_scope"] == "panel"
    assert any("(?-i:mM)" in pattern for pattern in slot["unit_patterns"])
    assert any("additive" in pattern and "free" in pattern for pattern in slot["explicit_absent_patterns"])
    assert any("bare" in pattern and "electrolyte" in pattern for pattern in slot["explicit_absent_patterns"])


def test_voltage_axis_from_structured_panel_context_is_excluded(tmp_path):
    panel = _export_panel(
        tmp_path,
        [98, 97, 96, 95, 94],
        "Voltage (V)",
        "",
        include_direct_y_axis=False,
    )

    assert "NON_TARGET_PANEL_AXIS_MISMATCH" in panel["causal_readiness_reasons"]

def test_pipeline_safe_rmtree_handles_readonly_cleanup(tmp_path, monkeypatch):
    target = tmp_path / "readonly-tree"
    nested = target / "series"
    nested.mkdir(parents=True)
    readonly_file = nested / "readonly.csv"
    readonly_file.write_text("partial\\n", encoding="utf-8")

    real_rmtree = pipeline.shutil.rmtree
    real_chmod = pipeline.os.chmod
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

    monkeypatch.setattr(pipeline.os, "chmod", record_chmod)
    monkeypatch.setattr(pipeline.shutil, "rmtree", simulate_first_delete_error)

    pipeline._safe_rmtree(target)

    assert not target.exists()
    assert chmod_calls == [(readonly_file, stat.S_IWRITE)]


