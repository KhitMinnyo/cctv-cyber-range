import json
from pathlib import Path

import pytest

from app.lab_engine import LabEngine
from app.security_scenarios import CATALOG_PATH as SCENARIO_CATALOG


def _scenarios():
    document = json.loads(SCENARIO_CATALOG.read_text())
    return {scenario["slug"]: scenario for scenario in document["scenarios"]}


def _devices():
    return [f"CAM-{index:02d}" for index in range(1, 13)] + ["NVR-01"]


def _write(tmp_path: Path, labs):
    path = tmp_path / "labs.json"
    path.write_text(json.dumps({"schema_version": 1, "labs": labs}))
    return path


def _lab(**overrides):
    lab = {
        "lab_id": "lab-test-01",
        "title": "Test",
        "difficulty": "beginner",
        "target_devices": ["CAM-01"],
        "scenarios": ["default-credentials"],
        "objectives": ["x"],
        "points": {"default-credentials": 50},
        "remediation_summary": "x",
    }
    lab.update(overrides)
    return lab


def test_shipped_catalogue_is_valid():
    engine = LabEngine(_scenarios(), _devices())
    assert len(engine.labs) >= 1
    for lab in engine.labs:
        assert lab["lab_id"].startswith("lab-")


def test_rejects_non_runtime_scenario(tmp_path):
    scenarios = _scenarios()
    path = _write(tmp_path, [_lab(scenarios=["incorrect-vlan-segmentation"], points={"incorrect-vlan-segmentation": 10})])
    with pytest.raises(ValueError, match="not runtime-capable"):
        LabEngine(scenarios, _devices(), path)


def test_rejects_unknown_device_and_unknown_scenario(tmp_path):
    with pytest.raises(ValueError, match="unknown device"):
        LabEngine(_scenarios(), _devices(), _write(tmp_path, [_lab(target_devices=["CAM-99"])]))
    with pytest.raises(ValueError, match="unknown scenario"):
        LabEngine(_scenarios(), _devices(), _write(tmp_path, [_lab(scenarios=["nope"], points={"nope": 1})]))


def test_rejects_target_not_affected_by_scenario(tmp_path):
    path = _write(tmp_path, [_lab(target_devices=["CAM-08"], scenarios=["insecure-nvr-configuration"], points={"insecure-nvr-configuration": 10})])
    with pytest.raises(ValueError, match="not affected"):
        LabEngine(_scenarios(), _devices(), path)


def test_rejects_points_mismatch_and_duplicate_ids(tmp_path):
    with pytest.raises(ValueError, match="points must cover"):
        LabEngine(_scenarios(), _devices(), _write(tmp_path, [_lab(points={"other": 1})]))
    with pytest.raises(ValueError, match="Duplicate lab id"):
        LabEngine(_scenarios(), _devices(), _write(tmp_path, [_lab(), _lab()]))


def test_score_only_counts_verified_or_resolved_findings_on_targets():
    engine = LabEngine(_scenarios(), _devices())
    findings = [
        {"status": "verified", "scenario_id": "default-credentials", "device_id": "CAM-01"},
        {"status": "not_verified", "scenario_id": "weak-authentication", "device_id": "CAM-02"},
        {"status": "verified", "scenario_id": "weak-authentication", "device_id": "CAM-09"},
    ]
    score = engine.score("lab-credentials-01", findings)
    assert score["points_earned"] == 50
    completed = {item["scenario_id"]: item["completed"] for item in score["objectives"]}
    assert completed == {"default-credentials": True, "weak-authentication": False}


def test_resolved_finding_still_scores():
    engine = LabEngine(_scenarios(), _devices())
    score = engine.score("lab-rtsp-exposure-01", [{"status": "resolved", "scenario_id": "anonymous-rtsp", "device_id": "CAM-03"}])
    assert score["points_earned"] == 100


def test_reset_targets_are_limited_to_lab_scope():
    engine = LabEngine(_scenarios(), _devices())
    active = [
        {"device_id": "CAM-01", "scenario_id": "default-credentials"},
        {"device_id": "CAM-03", "scenario_id": "anonymous-rtsp"},
        {"device_id": "CAM-01", "scenario_id": "anonymous-rtsp"},
    ]
    targets = engine.reset_targets("lab-credentials-01", active)
    assert targets == [{"device_id": "CAM-01", "scenario_id": "default-credentials"}]


def test_unknown_lab_raises_key_error():
    engine = LabEngine(_scenarios(), _devices())
    with pytest.raises(KeyError):
        engine.score("missing", [])
