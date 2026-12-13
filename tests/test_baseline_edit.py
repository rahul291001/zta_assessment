"""Controlled baseline changes (owner request 2026-12-09): add / update / retire with reason and approver,
validation, version bump, changelog, history snapshot, and the internal API behind the Baseline page."""
from __future__ import annotations

import json
import shutil

import pytest

from oreta import baseline_edit as b

from .conftest import REPO, load

ACTIVE = REPO / "baseline/catalogue.json"
OK = dict(reason="Agreed in the baseline review", approved_by="Product owner", today="2026-12-09")


def test_live_catalogue_is_valid():
    assert b.validate(load(ACTIVE)) == []


def test_update_bumps_patch_and_records_everything():
    cat = load(ACTIVE)
    new, entry = b.change(cat, "update", control_id="ORB-D01-01", fields={"tier": "mandatory"}, **OK)
    assert new["catalogue_version"] == b.bump(cat["catalogue_version"], "patch") == entry["version"]
    assert new["changelog"][0] == entry and "Product owner" in entry["approval"] and OK["reason"] in entry["change"]
    ctl = next(c for c in new["controls"] if c["id"] == "ORB-D01-01")
    assert ctl["tier"] == "mandatory" and ctl["change_log"][-1].startswith(entry["version"])
    assert cat["catalogue_version"] != new["catalogue_version"]          # input left untouched


def test_add_gets_next_id_and_pillar_from_sub_area():
    cat = load(ACTIVE)
    new, entry = b.change(cat, "add", domain="D05", fields={
        "name": "Example device control", "objective": "Protect devices.", "expected_state": "Devices are managed.",
        "rationale": "Unmanaged devices bypass policy.", "tier": "advanced", "unassessed": ["24572"]}, **OK)
    ids = [c["id"] for c in cat["controls"] if c["domain"] == "D05"]
    added = next(c for c in new["controls"] if c["id"] not in {x["id"] for x in cat["controls"]})
    assert added["id"] == f"ORB-D05-{max(int(i[-2:]) for i in ids) + 1:02d}" and added["pillar"] == "devices"
    assert new["catalogue_version"] == b.bump(cat["catalogue_version"], "minor")


def test_add_by_security_area_only_and_move_between_areas():
    cat = load(ACTIVE)
    new, _ = b.change(cat, "add", fields={
        "pillar": "infrastructure", "name": "Example infrastructure control", "objective": "Protect cloud workloads.",
        "expected_state": "Workloads are protected.", "rationale": "Unprotected workloads are exposed.",
        "tier": "advanced", "related": ["21787"]}, **OK)
    added = next(c for c in new["controls"] if c["id"] not in {x["id"] for x in cat["controls"]})
    assert added["pillar"] == "infrastructure" and added["id"].startswith("ORB-D16-")
    moved, entry = b.change(cat, "update", control_id="ORB-D01-01", fields={"pillar": "security_operations"}, **OK)
    assert next(c for c in moved["controls"] if c["id"] == "ORB-D01-01")["pillar"] == "security_operations"
    with pytest.raises(b.BaselineError) as e:
        b.change(cat, "update", control_id="ORB-D01-01", fields={"pillar": "nowhere"}, **OK)
    assert any("security area" in p for p in e.value.problems)


def test_retire_parks_orphaned_checks_so_nothing_is_dropped():
    cat = load(ACTIVE)
    target = next(c for c in cat["controls"] if c["id"] == "ORB-D01-01")
    new, _ = b.change(cat, "retire", control_id="ORB-D01-01", **OK)
    assert all(c["id"] != "ORB-D01-01" for c in new["controls"])
    assert b.homes(cat) <= b.homes(new)                                  # approval condition 1
    for t in set(target["direct"] + target["unassessed"]) - {t for c in new["controls"] for r in b.TEST_LISTS for t in c[r]}:
        assert new["uncatalogued"][t]["reason_code"] == "retired_control"
    assert new["retired_controls"][-1]["id"] == "ORB-D01-01"


def test_parked_check_put_into_a_control_is_unparked():
    cat = load(ACTIVE)
    parked = sorted(cat.get("uncatalogued") or {})
    if not parked:
        pytest.skip("no parked checks in the live baseline")
    t = parked[0]
    ctl = next(c for c in cat["controls"] if c["id"] == "ORB-D01-01")
    new, entry = b.change(cat, "update", control_id="ORB-D01-01", fields={"unassessed": ctl["unassessed"] + [t]}, **OK)
    assert t not in new["uncatalogued"] and t in entry["change"] and b.homes(cat) <= b.homes(new)


def test_check_library_names_checks_and_shows_where_they_are_used():
    cat = load(ACTIVE)
    ctl = cat["controls"][0]
    t = (ctl["direct"] or ctl["unassessed"])[0]
    dash = {"tests": [{"test_id": t, "title": "Example check title", "pillar": "Identity", "category": "Access",
                       "zta_risk": "High", "zta_description": "First sentence. Second sentence."}]}
    lib = b.check_library(cat, [dash])
    assert lib[t]["title"] == "Example check title" and lib[t]["about"] == "First sentence."
    assert any(u["control"] == ctl["id"] for u in lib[t]["used_by"])
    other = next(x for x in lib.values() if x["id"] != t)
    assert other["title"].startswith("Name not known yet")                 # never seen in an assessment
    assert set(b.homes(cat)) <= set(lib)                                    # every baseline check is listed


def test_check_map_prefers_real_names_and_counts_sightings():
    cat = load(ACTIVE)
    t = cat["controls"][0]["direct"][0]
    demo = {"meta": {"zta_version": "3.1.0"}, "tests": [{"test_id": t, "title": f"Synthetic check {t}"},
                                                         {"test_id": "99999", "title": "A brand-new Microsoft check", "pillar": ["AI"]}]}
    real = {"meta": {"zta_version": "2.6.0"}, "tests": [{"test_id": t, "title": "Real Microsoft name", "pillar": ["Identity"]}]}
    lib = b.check_library(cat, [demo, real])                  # demo is newer, but the real name still wins
    assert lib[t]["title"] == "Real Microsoft name" and lib[t]["areas"] == ["Identity"]
    assert lib[t]["seen_in"] == 2 and lib[t]["zta_versions"] == ["2.6.0", "3.1.0"]
    new = lib["99999"]                                        # a check the baseline does not know: a visible gap
    assert new["used_by"] == [] and new["parked"] is None and new["area"] == "AI"
    never = next(v for v in lib.values() if v["used_by"] and not v["seen_in"])
    assert never["title"] == b.UNKNOWN_TITLE


@pytest.mark.parametrize("kw, expected", [
    (dict(op="update", control_id="ORB-D01-01", fields={"tier": "mandatory"}, reason="short", approved_by="x"), "reason"),
    (dict(op="update", control_id="ORB-D01-01", fields={"tier": "mandatory"}, reason="A valid reason here", approved_by=""), "approved"),
    (dict(op="update", control_id="ORB-D01-01", fields={"tier": "critical"}, reason="A valid reason here", approved_by="Owner"), "importance"),
    (dict(op="update", control_id="ORB-D01-01", fields={"name": ""}, reason="A valid reason here", approved_by="Owner"), "Name is empty"),
    (dict(op="update", control_id="ORB-D01-01", fields={"direct": ["21787", "abc"]}, reason="A valid reason here", approved_by="Owner"), "digits"),
    (dict(op="update", control_id="ORB-D01-01", fields={"objective": "Fix this tenant only"}, reason="A valid reason here", approved_by="Owner"), "particular customer"),
    (dict(op="update", control_id="ORB-D01-01", fields={"id": "ORB-D99-01"}, reason="A valid reason here", approved_by="Owner"), "cannot be changed"),
    (dict(op="update", control_id="ORB-D01-01", fields={}, reason="A valid reason here", approved_by="Owner"), "Nothing was changed"),
    (dict(op="add", domain="D14", fields={}, reason="A valid reason here", approved_by="Owner"), "security area"),
    (dict(op="retire", control_id="ORB-XX", reason="A valid reason here", approved_by="Owner"), "Unknown control"),
])
def test_invalid_changes_are_refused(kw, expected):
    with pytest.raises(b.BaselineError) as e:
        b.change(load(ACTIVE), **kw)
    assert any(expected.lower() in p.lower() for p in e.value.problems), e.value.problems


def test_save_keeps_previous_version_and_writes_same_layout(tmp_path):
    live, hist = tmp_path / "catalogue.json", tmp_path / "history"
    shutil.copy(ACTIVE, live)
    cat = b.load(live)
    new, _ = b.change(cat, "update", control_id="ORB-D01-01", fields={"tier": "mandatory"}, **OK)
    snap = b.save(new, cat, path=live, history=hist)
    assert json.loads(snap.read_text(encoding="utf-8")) == cat
    assert b.load(live) == new and live.read_text(encoding="utf-8") == b.dumps(new)
    assert b.versions(hist) == [cat["catalogue_version"]]


def test_edited_baseline_still_runs_through_the_pipeline(tmp_path):
    """A saved change must produce a catalogue the pipeline accepts."""
    from oreta.pipeline import run

    from .fixtures.synthetic.make_export import write
    cat = load(ACTIVE)
    new, _ = b.change(cat, "update", control_id="ORB-D01-01", fields={"tier": "mandatory"}, **OK)
    new, _ = b.change(new, "retire", control_id="ORB-D02-01", **OK)
    p = tmp_path / "catalogue.json"
    p.write_text(b.dumps(new), encoding="utf-8")
    res = run(write(tmp_path / "src"), tmp_path / "out", catalogue_path=p, data_class="synthetic")
    assert res.ok


# ------------------------------------------------------------------ API (internal Baseline page)
fastapi = pytest.importorskip("fastapi")


@pytest.fixture()
def api_client(tmp_path):
    from fastapi.testclient import TestClient

    from oreta import api, baselines
    live = tmp_path / "baseline" / "catalogue.json"
    live.parent.mkdir()
    shutil.copy(ACTIVE, live)
    app = api.create_app(port=8765, token="t" * 43)
    app.state.baselines = baselines.Registry(live.parent)
    return TestClient(app, base_url="http://127.0.0.1:8765"), live


H = {"X-Oreta-Session": "t" * 43}


def test_api_baseline_needs_session(api_client):
    c, _ = api_client
    assert c.get("/api/baseline").status_code == 401
    assert c.post("/api/baseline/change", json={}).status_code == 401


def test_api_preview_then_save(api_client):
    c, live = api_client
    base = c.get("/api/baseline", headers=H).json()
    assert base["controls"] and "D14" not in base["domains"]
    body = {"op": "update", "control_id": "ORB-D01-01", "fields": {"tier": "mandatory"}, "reason": "Agreed in review",
            "approved_by": "Owner", "base_version": base["catalogue_version"]}
    r = c.post("/api/baseline/change", headers=H, json={**body, "dry_run": True})
    assert r.status_code == 200 and r.json()["preview"] and b.load(live)["catalogue_version"] == base["catalogue_version"]
    r = c.post("/api/baseline/change", headers=H, json=body)
    assert r.status_code == 200 and b.load(live)["catalogue_version"] == r.json()["entry"]["version"]
    assert (live.parent / "history" / f"catalogue-{base['catalogue_version']}.json").is_file()
    # a second save from the old page state is refused (someone changed it meanwhile)
    assert c.post("/api/baseline/change", headers=H, json=body).status_code == 409


def test_api_check_library(api_client):
    c, _ = api_client
    assert c.get("/api/baseline/checks").status_code == 401
    r = c.get("/api/baseline/checks", headers=H)
    assert r.status_code == 200
    lib = r.json()
    assert lib and all({"id", "title", "used_by", "parked"} <= set(v) for v in lib.values())


def test_api_reports_problems(api_client):
    c, _ = api_client
    v = c.get("/api/baseline", headers=H).json()["catalogue_version"]
    r = c.post("/api/baseline/change", headers=H, json={"op": "update", "control_id": "ORB-D01-01", "fields": {"name": ""},
                                                         "reason": "x", "approved_by": "", "base_version": v})
    assert r.status_code == 422 and len(r.json()["problems"]) >= 2


# ------------------------------------------------------------------ several baselines (owner decision 2026-12-09)
def test_baselines_create_copy_rename_default_archive(api_client):
    c, live = api_client
    lst = c.get("/api/baselines", headers=H).json()
    assert [x["id"] for x in lst] == ["oreta"] and lst[0]["default"] and lst[0]["name"] == "Oreta baseline"
    ok = {"reason": "Owner wants a healthcare variant", "approved_by": "Owner"}
    r = c.post("/api/baselines", headers=H, json={"op": "create", "name": "Oreta healthcare", "source": "oreta",
                                                  "description": "For hospitals", **ok, "dry_run": True})
    assert r.status_code == 200 and r.json()["preview"] and not (live.parent / "library").exists()
    r = c.post("/api/baselines", headers=H, json={"op": "create", "name": "Oreta healthcare", "source": "oreta", **ok})
    assert r.status_code == 200 and r.json()["id"] == "oreta-healthcare"
    copy_ = b.load(live.parent / "library" / "oreta-healthcare" / "catalogue.json")
    assert copy_["catalogue_version"] == "1.0.0" and copy_["baseline_name"] == "Oreta healthcare"
    assert [x["id"] for x in copy_["controls"]] == [x["id"] for x in b.load(live)["controls"]]
    # duplicate names refused; an empty baseline is allowed
    assert c.post("/api/baselines", headers=H, json={"op": "create", "name": "oreta HEALTHCARE", **ok}).status_code == 422
    r = c.post("/api/baselines", headers=H, json={"op": "create", "name": "Empty start", **ok})
    assert r.status_code == 200 and b.load(live.parent / "library" / "empty-start" / "catalogue.json")["controls"] == []
    # the copy's controls change without touching the Oreta baseline
    before = b.load(live)
    v = c.get("/api/baseline?baseline=oreta-healthcare", headers=H).json()["catalogue_version"]
    r = c.post("/api/baseline/change", headers=H, json={"baseline": "oreta-healthcare", "op": "update",
               "control_id": "ORB-D01-01", "fields": {"tier": "mandatory"}, "base_version": v, **ok})
    assert r.status_code == 200 and b.load(live) == before
    # rename, default and archive rules
    assert c.post("/api/baselines", headers=H, json={"op": "details", "baseline": "oreta-healthcare",
                                                     "name": "Oreta hospitals", **ok}).status_code == 200
    assert b.load(live.parent / "library" / "oreta-healthcare" / "catalogue.json")["baseline_name"] == "Oreta hospitals"
    r = c.post("/api/baselines", headers=H, json={"op": "archive", "baseline": "oreta", **ok})
    assert r.status_code == 422 and "default" in r.json()["problems"][0]
    assert c.post("/api/baselines", headers=H, json={"op": "default", "baseline": "oreta-healthcare", **ok}).status_code == 200
    assert c.post("/api/baselines", headers=H, json={"op": "archive", "baseline": "oreta", **ok}).status_code == 200
    lst = {x["id"]: x for x in c.get("/api/baselines", headers=H).json()}
    assert lst["oreta"]["archived"] and lst["oreta-healthcare"]["default"]
    assert lst["oreta"]["log"][0]["change"].startswith("Archived")
    assert live.is_file()                                                   # archiving never erases
    r = c.post("/api/baseline/change", headers=H, json={"baseline": "oreta", "op": "update", "control_id": "ORB-D01-01",
               "fields": {"tier": "mandatory"}, "base_version": before["catalogue_version"], **ok})
    assert r.status_code == 409                                             # archived: restore first
    assert c.post("/api/baselines", headers=H, json={"op": "restore", "baseline": "oreta", **ok}).status_code == 200


def test_baseline_management_needs_reason_and_approver(api_client):
    c, _ = api_client
    r = c.post("/api/baselines", headers=H, json={"op": "create", "name": "X baseline", "reason": "", "approved_by": ""})
    assert r.status_code == 422 and len(r.json()["problems"]) == 2
    assert c.post("/api/baselines", json={}).status_code == 401


def test_new_check_can_be_named_and_microsoft_name_wins_later(api_client):
    """Owner request 2026-12-09: a check number no assessment has shown can be given a name when it is added."""
    c, live = api_client
    v = c.get("/api/baseline", headers=H).json()["catalogue_version"]
    ctl = b.load(live)["controls"][0]
    body = {"op": "update", "control_id": ctl["id"], "fields": {"related": ctl["related"] + ["99901"]},
            "check_names": {"99901": "Agents use managed identities"}, "reason": "New Microsoft check added",
            "approved_by": "Owner", "base_version": v}
    r = c.post("/api/baseline/change", headers=H, json={**body, "dry_run": True})
    assert r.status_code == 200 and "Names recorded for check 99901" in r.json()["entry"]["change"]
    assert not (live.parent / "check_names.json").exists()                  # dry run writes nothing
    assert c.post("/api/baseline/change", headers=H, json=body).status_code == 200
    lib = c.get("/api/baseline/checks", headers=H).json()
    assert lib["99901"]["title"] == "Agents use managed identities" and lib["99901"]["name_source"] == "entered"
    assert lib["99901"]["entered_by"] == "Owner"
    # renaming on its own (control unchanged) is allowed and recorded
    v = c.get("/api/baseline", headers=H).json()["catalogue_version"]
    r = c.post("/api/baseline/change", headers=H, json={**body, "fields": {"related": ctl["related"] + ["99901"]},
               "check_names": {"99901": "Agents use managed identities only"}, "base_version": v})
    assert r.status_code == 200 and r.json()["entry"]["names_only"]
    assert c.get("/api/baseline", headers=H).json()["catalogue_version"] == v   # no new baseline version
    # bad input is refused
    r = c.post("/api/baseline/change", headers=H, json={**body, "check_names": {"abc": "x"}, "base_version": v})
    assert r.status_code == 422
    # once an assessment shows the check, Microsoft's own name wins
    names = b.load_names(live.parent / "check_names.json")
    lib = b.check_library(b.load(live), [{"tests": [{"test_id": "99901", "title": "Microsoft's real title"}]}], names)
    assert lib["99901"]["title"] == "Microsoft's real title" and lib["99901"]["name_source"] == "microsoft"
