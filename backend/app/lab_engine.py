import json
import os
from pathlib import Path


CATALOG_PATH = Path(os.getenv("CAMERA_CONFIG_DIR", Path(__file__).resolve().parents[2] / "config")) / "pentesting_labs.json"
SCORED_STATUSES = {"verified", "resolved"}


class LabEngine:
    """Read-only lab catalogue with evidence-based scoring.

    Points are awarded only from security_findings rows produced by the
    existing verification pipeline. Labs never mark an objective complete
    on their own, and reset is delegated to the scenario deactivation path.
    """

    def __init__(self, scenarios: dict, device_ids, path: Path = None):
        self.scenarios = scenarios
        self.device_ids = set(device_ids)
        document = json.loads((path or CATALOG_PATH).read_text())
        self.scope = document.get("scope", "isolated_loopback_lab_only")
        self.labs = document["labs"]
        self.validate()

    def validate(self):
        seen = set()
        for lab in self.labs:
            lab_id = lab["lab_id"]
            if lab_id in seen:
                raise ValueError(f"Duplicate lab id: {lab_id}")
            seen.add(lab_id)
            for device_id in lab["target_devices"]:
                if device_id not in self.device_ids:
                    raise ValueError(f"{lab_id} targets unknown device {device_id}")
            for scenario_id in lab["scenarios"]:
                scenario = self.scenarios.get(scenario_id)
                if not scenario:
                    raise ValueError(f"{lab_id} references unknown scenario {scenario_id}")
                if not scenario.get("runtime_capable", True):
                    raise ValueError(f"{lab_id} references a scenario that is not runtime-capable: {scenario_id}")
                affected = set(scenario.get("affected_devices", []))
                for device_id in lab["target_devices"]:
                    if device_id not in affected:
                        raise ValueError(f"{lab_id} target {device_id} is not affected by {scenario_id}")
            if set(lab["points"]) != set(lab["scenarios"]):
                raise ValueError(f"{lab_id} points must cover exactly its scenarios")
            if any(not isinstance(value, int) or value <= 0 for value in lab["points"].values()):
                raise ValueError(f"{lab_id} points must be positive integers")

    def _lab(self, lab_id: str):
        lab = next((item for item in self.labs if item["lab_id"] == lab_id), None)
        if not lab:
            raise KeyError(lab_id)
        return lab

    def reset_targets(self, lab_id: str, active_runs):
        """Return active scenario runs that belong to this lab's targets."""
        lab = self._lab(lab_id)
        targets = set(lab["target_devices"])
        scenarios = set(lab["scenarios"])
        return [
            run for run in active_runs
            if run["device_id"] in targets and run["scenario_id"] in scenarios
        ]

    def score(self, lab_id: str, findings):
        lab = self._lab(lab_id)
        targets = set(lab["target_devices"])
        earned = {}
        for finding in findings:
            if finding["status"] not in SCORED_STATUSES:
                continue
            if finding["device_id"] not in targets:
                continue
            scenario_id = finding["scenario_id"]
            if scenario_id in lab["points"]:
                earned.setdefault(scenario_id, finding)
        total = sum(lab["points"].values())
        gained = sum(lab["points"][scenario_id] for scenario_id in earned)
        return {
            "lab_id": lab_id,
            "points_earned": gained,
            "points_available": total,
            "objectives": [
                {
                    "scenario_id": scenario_id,
                    "points": points,
                    "completed": scenario_id in earned,
                    "device_id": earned[scenario_id]["device_id"] if scenario_id in earned else None,
                }
                for scenario_id, points in lab["points"].items()
            ],
        }
