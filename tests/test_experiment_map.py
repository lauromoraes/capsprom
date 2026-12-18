"""Extraction of the experiment navigation map: the two likeliest misreadings and one plain case."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "build_experiment_map", Path(__file__).resolve().parents[1] / "scripts/build_experiment_map.py")
experiment_map = importlib.util.module_from_spec(spec)
spec.loader.exec_module(experiment_map)

LOG = """# Research log

## R-10 · 2026-12-01 · Reading of the pilot

Read out under configs/pilot_v1.yaml; see R-3 for the design.

## R-12 — Correction to R-10: the gap is not noise

R-10 said the gap was noise.

## R-11 · 2026-12-02 · Release v2 drafted

It supersedes release v1 (R-9). This corrects R-8, which named the wrong host.
"""


def edges_of(edges, kind):
    return {(e["from"], e["to"], e["confidence"]) for e in edges if e["type"] == kind}


def test_log_excerpt_gives_entries_and_stated_edges():
    nodes, edges = experiment_map.parse_log(LOG)
    assert [n["id"] for n in nodes] == ["R-10", "R-12", "R-11"]  # file order, not numeric order
    assert nodes[0]["date"] == "2026-12-01" and nodes[0]["readable_name"] == "Reading of the pilot"
    assert nodes[1]["date"] is None and "date" in nodes[1]["gaps"]
    assert ("R-10", "cfg:pilot_v1", "text") in edges_of(edges, "cites")
    assert ("R-10", "R-3", "text") in edges_of(edges, "cites")


def test_corrected_entry_is_linked_and_supersedes_is_not_a_correction():
    _, edges = experiment_map.parse_log(LOG)
    assert edges_of(edges, "corrects") == {("R-12", "R-10", "header"), ("R-11", "R-8", "body-regex")}
    assert ("R-11", "R-9", "text") in edges_of(edges, "cites")  # "supersedes" stays a citation


def test_release_without_an_approved_contract_or_authorization():
    release = """
release:
  status: draft_pending_owner_authorization
  drafted_on: '2026-12-17'
scope:
  contract: configs/pilot_v2.yaml
  contract_sha256: abc
execution_gates:
  training_enabled: false
"""
    nodes, edges = experiment_map.parse_config("pilot_v2_grid_release_v1", release)
    node = nodes[0]
    assert node["type"] == "release" and node["state"] == "draft" and node["family"] == "pilot"
    assert not [n for n in nodes if n["type"] == "owner decision"]  # no authorization was recorded
    assert node["attrs"]["gates_closed"] == ["training_enabled"]
    assert ("cfg:pilot_v2_grid_release_v1", "cfg:pilot_v2", "field") in edges_of(edges, "derives from")

    contract = """
contract:
  status: design_approved_execution_blocked
  approved_on: '2026-12-18'
  approval_log: R-1042 ("Aprovo os dois")
  confirmatory_use_enabled: false
inherits:
  study_contract: configs/study_v1.yaml
  study_contract_sha256: e174
arms:
  G3: {role: reference}
  B1: {role: ablation}
readout:
  comparisons:
    - B1 - G3 (does the second input change performance)
execution_gates:
  owner_contract_approval: true
  final_fits_enabled: false
"""
    nodes, edges = experiment_map.parse_config("pilot_v2", contract)
    by_type = {n["type"]: n for n in nodes}
    # approving the contract is its own act and opens no gate
    assert nodes[0]["state"] == "design approved, execution blocked"
    assert by_type["owner decision"]["log"] == ["R-1042"]
    assert ("decision:pilot_v2:approves", "cfg:pilot_v2", "field") in edges_of(edges, "approves")
    assert not edges_of(edges, "authorizes")
    assert ("cfg:pilot_v2", "cfg:study_v1", "field") in edges_of(edges, "inherits from")
    assert "reason for succeeding the earlier version" in nodes[0]["gaps"]  # v2 without changes_from_v1
    assert by_type["contrast"]["attrs"]["inference"] == "descriptive"
    assert {e["role"] for e in edges if e["type"] == "compares"} == {"arm", "reference"}


def test_status_is_read_from_any_block_and_its_absence_is_not_guessed():
    nodes, _ = experiment_map.parse_config("pilot_x_v1", "pilot:\n  status: design_locked_execution_blocked\n")
    assert nodes[0]["state"] == "design approved, execution blocked"
    nodes, _ = experiment_map.parse_config("review_v1", "review:\n  status: reviewed\n")
    assert nodes[0]["state"] == "status outside the listed states" and nodes[0]["state_raw"] == "reviewed"
    nodes, _ = experiment_map.parse_config("acq_v1", "acquisition:\n  sources: []\n")
    assert nodes[0]["state"] == "no status field" and "status" in nodes[0]["gaps"]
    assert experiment_map.map_state("failed_blocked_by_design") == "stopped"
