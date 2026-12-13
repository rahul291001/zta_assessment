"""Local API security and behaviour (review R1: H1, H2, M6). Each attack scenario from the review is
re-run here as a regression test."""
from __future__ import annotations

import io
import json
import threading
import zipfile

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from oreta import api  # noqa: E402
from oreta.pipeline import run  # noqa: E402

from .fixtures.synthetic.make_export import write  # noqa: E402

TOKEN = "t" * 43
BASE = "http://127.0.0.1:8765"
OK = {"X-Oreta-Session": TOKEN}


def synthetic_zip(tmp_path, name="s", **kw) -> bytes:
    folder = write(tmp_path / name, **kw)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in folder.rglob("*"):
            if p.is_file():
                zf.write(p, p.relative_to(folder.parent).as_posix())
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    default = tmp_path / "default_out"
    run(write(tmp_path / "default_src"), default, data_class="test_tenant")
    monkeypatch.setattr(api, "DEFAULT_OUT", default)
    monkeypatch.setattr(api, "WORKSPACES", tmp_path / "ws")
    return TestClient(api.create_app(port=8765, token=TOKEN), base_url=BASE)


def form(**kw):
    base = {"data_class": "synthetic", "organisation": "Org A", "assessment": "Q1"}
    base.update(kw)
    return {k: v for k, v in base.items() if v is not None}


# ---------------------------------------------------------------- H1: host / origin / token
def test_health_and_authorised_access(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert [r["run_id"] for r in client.get("/api/runs", headers=OK).json()] == ["default"]
    assert client.get("/api/runs/default/dashboard", headers=OK).status_code == 200


@pytest.mark.parametrize("host", ["attacker.example:8765", "127.0.0.1:9999", "localhost.attacker.example:8765",
                                  "0.0.0.0:8765", "[::1]:8765"])
def test_dns_rebinding_host_rejected(client, host):
    r = client.get("/api/runs/default/dashboard", headers={**OK, "Host": host})
    assert r.status_code == 421


@pytest.mark.parametrize("origin", ["https://attacker.example", "http://127.0.0.1:3000", "http://localhost:9999", "null"])
def test_cross_origin_rejected_even_with_token(client, origin, tmp_path):
    r = client.post("/api/runs", headers={**OK, "Origin": origin}, data=form(),
                    files={"file": ("x.zip", synthetic_zip(tmp_path), "application/zip")})
    assert r.status_code == 403
    assert not (tmp_path / "ws" / "synthetic").exists()


def test_cross_site_fetch_metadata_rejected(client):
    r = client.get("/api/runs", headers={**OK, "Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


@pytest.mark.parametrize("headers", [{}, {"X-Oreta-Session": ""}, {"X-Oreta-Session": "wrong"},
                                     {"X-Oreta-Session": TOKEN[:-1]}])
def test_missing_or_wrong_session_token_rejected(client, headers):
    for path in ("/api/runs", "/api/runs/default/dashboard", "/api/runs/default/exports"):
        assert client.get(path, headers=headers).status_code == 401


def test_cors_preflight_refused_and_no_cors_headers(client):
    r = client.options("/api/runs", headers={"Origin": BASE, "Access-Control-Request-Method": "POST"})
    assert r.status_code == 403
    r = client.get("/api/runs", headers=OK)
    assert "access-control-allow-origin" not in r.headers


def test_security_headers_and_no_docs(client):
    r = client.get("/api/runs", headers=OK)
    assert r.headers["x-frame-options"] == "DENY" and r.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["referrer-policy"] == "no-referrer"
    for path in ("/api/docs", "/api/openapi.json"):
        assert client.get(path, headers=OK).status_code in (401, 404)


def test_traversal_and_internal_outputs_not_served(client):
    for path in ("/api/runs/default/exports/..%2Ffindings_normalised.json", "/api/runs/../dashboard",
                 "/api/runs/zzz/dashboard", "/api/runs/default/exports/findings_normalised.json",
                 "/api/runs/customer--a--b/dashboard"):
        assert client.get(path, headers=OK).status_code == 404


# ---------------------------------------------------------------- H2: classification on upload
@pytest.mark.parametrize("fields,code", [
    ({"data_class": None}, 422),                                      # unclassified: rejected
    ({"data_class": "production"}, 422),
    ({"organisation": None}, 422), ({"assessment": None}, 422),
    ({"data_class": "customer"}, 422),                                # customer without authorisation
    ({"data_class": "customer", "authorisation_ref": "x"}, 422),
    ({"organisation": "../etc"}, 422),
])
def test_upload_requires_same_classification_as_cli(client, tmp_path, fields, code):
    r = client.post("/api/runs", headers=OK, data=form(**fields),
                    files={"file": ("x.zip", synthetic_zip(tmp_path), "application/zip")})
    assert r.status_code == code
    assert not list((tmp_path / "ws").glob("*/*/*/output/run_summary.json"))


def test_upload_into_classified_workspace(client, tmp_path):
    r = client.post("/api/runs", headers=OK, data=form(data_class="customer", authorisation_ref="DO-2026-007"),
                    files={"file": ("x.zip", synthetic_zip(tmp_path), "application/zip")})
    assert r.status_code == 200 and r.json()["ok"], r.text
    rid = r.json()["run_id"]
    assert rid == "customer--org-a--q1"
    ws = tmp_path / "ws" / "customer" / "org-a" / "q1"
    meta = json.loads((ws / "metadata.json").read_text(encoding="utf-8"))
    assert meta["data_class"] == "customer" and meta["authorisation_ref"] == "DO-2026-007"
    src = list((ws / "source").glob("*.zip"))
    assert len(src) == 1 and not (src[0].stat().st_mode & 0o222)                 # stored read-only
    assert json.loads((ws / "output" / "run_summary.json").read_text())["data_class"] == "customer"
    assert client.get(f"/api/runs/{rid}/dashboard", headers=OK).json()["meta"]["data_class"] == "customer"
    assert {r["run_id"] for r in client.get("/api/runs", headers=OK).json()} == {"default", rid}
    assert not list((tmp_path / "ws" / ".incoming").glob("*"))                    # no temp files left


def test_workspace_bound_to_one_source_via_upload(client, tmp_path):
    a, b = synthetic_zip(tmp_path, "a"), synthetic_zip(tmp_path, "b", include_unknown=True)
    assert client.post("/api/runs", headers=OK, data=form(), files={"file": ("a.zip", a, "application/zip")}).status_code == 200
    assert client.post("/api/runs", headers=OK, data=form(), files={"file": ("a.zip", a, "application/zip")}).status_code == 200
    r = client.post("/api/runs", headers=OK, data=form(), files={"file": ("b.zip", b, "application/zip")})
    assert r.status_code == 409


def test_non_export_upload_rejected_cleanly(client, tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.json", json.dumps({"hello": 1}))
    r = client.post("/api/runs", headers=OK, data=form(), files={"file": ("y.zip", buf.getvalue(), "application/zip")})
    assert r.status_code == 400
    assert "Traceback" not in r.text and str(tmp_path) not in r.text


def test_assessments_list_labels_status_and_no_secrets(client, tmp_path):
    """MVP list view: operator labels and processing status; failed runs listed but never served;
    the authorisation reference and internal error text never leave the server."""
    r = client.post("/api/runs", headers=OK, data=form(data_class="customer", authorisation_ref="DO-2026-007"),
                    files={"file": ("x.zip", synthetic_zip(tmp_path), "application/zip")})
    assert r.status_code == 200
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.json", json.dumps({"hello": 1}))
    assert client.post("/api/runs", headers=OK, data=form(assessment="Broken"),
                       files={"file": ("y.zip", buf.getvalue(), "application/zip")}).status_code == 400
    res = client.get("/api/assessments", headers=OK)
    assert res.status_code == 200
    rows = {a["run_id"]: a for a in res.json()}
    assert set(rows) == {"default", "customer--org-a--q1", "synthetic--org-a--broken"}
    ok = rows["customer--org-a--q1"]
    assert ok["status"] == "completed" and ok["organisation"] == "Org A" and ok["assessment"] == "Q1"
    assert ok["authorisation_recorded"] is True and ok["controls_total"] == 73 and ok["zta_version"]
    bad = rows["synthetic--org-a--broken"]
    assert bad["status"] == "failed" and "controls_total" not in bad and bad["status_text"]
    assert "DO-2026-007" not in res.text and str(tmp_path) not in res.text and "Error:" not in res.text
    assert client.get("/api/runs/synthetic--org-a--broken/dashboard", headers=OK).status_code == 404
    assert client.get("/api/assessments").status_code == 401                         # token still required


def test_generate_report_on_demand_is_guarded_and_writes_nothing(client, tmp_path):
    """Reports page: the DOCX is built in memory from the redacted dataset; same guard as every API call."""
    import docx
    before = sorted(p.name for p in (tmp_path / "default_out" / "report" / "exports").iterdir())
    r = client.get("/api/runs/default/report", headers=OK)
    assert r.status_code == 200 and r.content[:2] == b"PK" and "attachment" in r.headers["content-disposition"]
    text = "\n".join(p.text for p in docx.Document(io.BytesIO(r.content)).paragraphs)
    assert "3. Detailed findings" in text and "6. About this report" in text and "0.40" not in text
    assert "Reference run" in "\n".join(c.text for t in docx.Document(io.BytesIO(r.content)).tables
                                        for row in t.rows for c in row.cells)        # cover labels
    assert sorted(p.name for p in (tmp_path / "default_out" / "report" / "exports").iterdir()) == before
    assert client.get("/api/runs/default/report").status_code == 401
    assert client.get("/api/runs/default/report", headers={**OK, "Host": "attacker.example:8765"}).status_code == 421
    assert client.get("/api/runs/customer--a--b/report", headers=OK).status_code == 404


# ---------------------------------------------------------------- M6: concurrency
def test_concurrent_uploads_unique_temp_files_and_isolation(client, tmp_path):
    zips = {f"Org {i}": synthetic_zip(tmp_path, f"c{i}", include_unknown=bool(i % 2)) for i in range(4)}
    results = {}

    def go(org, blob):
        results[org] = client.post("/api/runs", headers=OK, data=form(organisation=org),
                                   files={"file": ("x.zip", blob, "application/zip")})
    threads = [threading.Thread(target=go, args=item) for item in zips.items()]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert all(r.status_code == 200 and r.json()["ok"] for r in results.values()), {k: v.text for k, v in results.items()}
    for org in zips:
        out = tmp_path / "ws" / "synthetic" / org.lower().replace(" ", "-") / "q1" / "output"
        unknown = json.loads((out / "run_summary.json").read_text())["catalogue_drift"]["export_tests_unknown_to_catalogue"]
        assert unknown["evaluated"] == (["99901"] if int(org[-1]) % 2 else [])  # each workspace got its own export


def test_busy_workspace_refused(client, tmp_path):
    ws = tmp_path / "ws" / "synthetic" / "org-a" / "q1"
    ws.mkdir(parents=True)
    (ws / ".lock").write_text("123")
    r = client.post("/api/runs", headers=OK, data=form(), files={"file": ("x.zip", synthetic_zip(tmp_path), "application/zip")})
    assert r.status_code == 409 and "busy" in r.json()["detail"]


def test_upload_uses_the_chosen_baseline(client, tmp_path):
    """Several baselines (2026-12-09): the upload names a baseline; the results record it; archived ones are refused."""
    import shutil

    from oreta import baselines
    from oreta.baseline_edit import CATALOGUE
    root = tmp_path / "baseline"
    root.mkdir()
    shutil.copy(CATALOGUE, root / "catalogue.json")
    reg = baselines.Registry(root)
    client.app.state.baselines = reg
    ok = dict(reason="Test of baseline choice", approved_by="Owner")
    bid = reg.create(name="Strict variant", description="", source="oreta", **ok)["id"]
    r = client.post("/api/runs", headers=OK, data=form(baseline=bid),
                    files={"file": ("x.zip", synthetic_zip(tmp_path), "application/zip")})
    assert r.status_code == 200, r.text
    d = client.get(f"/api/runs/{r.json()['run_id']}/dashboard", headers=OK).json()
    assert d["meta"]["baseline_name"] == "Strict variant" and d["meta"]["catalogue_version"] == "1.0.0"
    reg.update(bid, "archive", **ok)
    r = client.post("/api/runs", headers=OK, data=form(assessment="Q2", baseline=bid),
                    files={"file": ("x.zip", synthetic_zip(tmp_path, name="s2"), "application/zip")})
    assert r.status_code == 422 and "archived" in r.json()["detail"]
