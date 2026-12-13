"""FastAPI service: upload a ZTA export (zip), run the pipeline, serve the REDACTED report layer.

Security model (review R1, H1/H2/M6):
* Bound to 127.0.0.1 only (``oreta serve`` refuses other interfaces).
* Host allow-list (127.0.0.1:<port>, localhost:<port>) defeats DNS rebinding.
* Origin allow-list and Fetch-Metadata (``Sec-Fetch-Site``) refuse cross-site requests.
* Session-bound token: every ``/api`` call except ``/api/health`` needs header ``X-Oreta-Session``
  equal to a random per-server token (constant-time compare). The token reaches the dashboard in the
  URL *fragment* printed by ``oreta serve``, so it is never sent to a server or a referrer. A custom
  header also forces a CORS preflight, which this server never approves.
* Uploads require data class, organisation and assessment (and an authorisation reference for
  customer data) and are processed into ``workspaces/<class>/<org>/<assessment>/`` exactly like the
  CLI. Each upload streams to a unique temporary file; the hash is re-verified after the move; a
  per-workspace lock refuses concurrent runs into the same workspace.
Only ``<workspace>/output/report/`` content is served; internal outputs never leave the machine.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import shutil
import stat
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import baseline_edit, baselines
from .jsonio import read_json, sha256_file
from .pipeline import DEFAULT_OUT, REPO_ROOT, PipelineError, _remove_retry, run
from .workspace import WorkspaceError, bind, check_data_class, slug, workspace_dir, workspace_lock

DASHBOARD_DIST = REPO_ROOT / "dashboard" / "dist"
MAX_UPLOAD_BYTES = 500 * 1024 * 1024
RUN_ID = re.compile(r"^(default|(test_tenant|synthetic|customer)--[a-z0-9-]+--[a-z0-9-]+)$")
WORKSPACES = REPO_ROOT / "workspaces"
SESSION_HEADER = "x-oreta-session"
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
                                "base-uri 'none'; form-action 'self'"),
}


def _status_ok(d: Path) -> bool:
    s = d / "run_summary.json"
    if not s.is_file() or not (d / "report" / "dashboard.json").is_file():
        return False
    return read_json(s).get("status") == "ok"


_SUMMARY_CACHE: dict[str, tuple[float, dict]] = {}
STATUS_TEXT = {
    "failed": "Processing failed: the export was rejected or did not pass validation. No results are shown "
              "for failed runs. Re-upload a valid export under a new assessment name, or run it from the "
              "command line to see the full reason.",
    "incompatible": "The export's format is not supported by this version of Oreta (schema incompatible). "
                    "No results are shown.",
    "processing": "An assessment is being processed in this workspace.",
}


def _assessment_summary(d: Path) -> dict:
    """Small, redacted overview of a completed run, read only from report/dashboard.json (cached by mtime)."""
    p = d / "report" / "dashboard.json"
    key, mtime = str(p), p.stat().st_mtime
    hit = _SUMMARY_CACHE.get(key)
    if hit and hit[0] == mtime:
        return hit[1]
    x = read_json(p)
    o, r14 = x["overview"], x["overview"]["rollup"]["D14"]
    res = o["control_results"]
    view = x["prioritisation"][x["meta"]["primary_view"]]
    out = {
        "zta_version": x["meta"].get("zta_version"), "zta_executed_at": x["meta"].get("zta_executed_at"),
        "catalogue_version": x["meta"].get("catalogue_version"),
        "controls_total": r14["controls_total"], "assessed_controls": r14["assessed_controls"],
        "deviations": res.get("Baseline deviation", 0),
        "not_assessed": res.get("Insufficient evidence", 0) + res.get("Unable to determine", 0),
        "priority_findings": len(view["top"]),
        "redaction_complete": not (x["meta"].get("redaction_coverage") or {}).get("free_text_limitations"),
    }
    _SUMMARY_CACHE[key] = (mtime, out)
    return out


def _run_dir(run_id: str) -> Path:
    if not RUN_ID.match(run_id):
        raise HTTPException(404, "unknown run")
    if run_id == "default":
        d = DEFAULT_OUT
        if _status_ok(d) and read_json(d / "run_summary.json").get("data_class") != "test_tenant":
            raise HTTPException(404, "default run is not classified as test-tenant data")
    else:
        data_class, org, assessment = run_id.split("--", 2)
        d = WORKSPACES / data_class / org / assessment / "output"
    if not _status_ok(d):
        raise HTTPException(404, "run has no completed, valid report")   # M4: failed runs never served
    return d


def create_app(port: int = 8765, token: str | None = None) -> FastAPI:
    app = FastAPI(title="Oreta", version="0.2.0", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.token = token or secrets.token_urlsafe(32)
    app.state.baselines = baselines.Registry()           # several named baselines (2026-12-09)
    app.state.baseline_lock = threading.Lock()
    app.state.checks_cache = (None, {})
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    allowed_origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    @app.middleware("http")
    async def guard(request: Request, call_next):
        def deny(code: int, msg: str):
            return JSONResponse({"detail": msg}, status_code=code, headers=SECURITY_HEADERS)
        if request.headers.get("host", "").lower() not in allowed_hosts:
            return deny(421, "invalid Host header")                       # DNS rebinding
        origin = request.headers.get("origin")
        if origin is not None and origin not in allowed_origins:
            return deny(403, "cross-origin request refused")
        path = request.url.path
        if path.startswith("/api/"):
            if request.headers.get("sec-fetch-site") not in (None, "same-origin", "none"):
                return deny(403, "cross-site request refused")
            if request.method == "OPTIONS":
                return deny(403, "CORS preflight refused")
            if path != "/api/health":
                supplied = request.headers.get(SESSION_HEADER, "")
                if not hmac.compare_digest(supplied.encode(), app.state.token.encode()):
                    return deny(401, "missing or invalid session token")
        response = await call_next(request)
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        if path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/runs")
    def runs() -> list[dict]:
        out = []
        candidates = []
        if _status_ok(DEFAULT_OUT) and read_json(DEFAULT_OUT / "run_summary.json").get("data_class") == "test_tenant":
            candidates.append(("default", DEFAULT_OUT))
        for p in sorted(WORKSPACES.glob("*/*/*/output")):
            cls, org, ass = p.parent.parent.parent.name, p.parent.parent.name, p.parent.name
            if _status_ok(p):
                candidates.append((f"{cls}--{org}--{ass}", p))
        for rid, d in candidates:
            s = read_json(d / "run_summary.json")
            out.append({"run_id": rid, "data_class": s.get("data_class"), "output_hash": s["output_hash"],
                        "catalogue_version": s["catalogue_version"], "reconciliation_passed": s["reconciliation_passed"]})
        return out

    @app.get("/api/assessments")
    def assessments() -> list[dict]:
        """Every assessment workspace with its operator labels and processing status (MVP list view).

        Completed runs carry a small redacted overview from report/dashboard.json. Failed, incompatible
        and in-progress runs are listed with a status only: their outputs are never served (M4), and
        neither the authorisation reference nor the internal error text leaves the server."""
        out = []
        if (DEFAULT_OUT / "run_summary.json").is_file():
            s = read_json(DEFAULT_OUT / "run_summary.json")
            if s.get("status") != "ok" or s.get("data_class") == "test_tenant":
                out.append({"run_id": "default", "organisation": "Default test tenant", "assessment": "Reference run",
                            "data_class": s.get("data_class", "test_tenant"), "_dir": DEFAULT_OUT, "_status": s})
        for p in sorted(WORKSPACES.glob("*/*/*")):
            if not p.is_dir() or p.parent.parent.name not in ("test_tenant", "synthetic", "customer"):
                continue
            meta = read_json(p / "metadata.json") if (p / "metadata.json").is_file() else {}
            summ = p / "output" / "run_summary.json"
            out.append({"run_id": f"{p.parent.parent.name}--{p.parent.name}--{p.name}",
                        "organisation": meta.get("organisation") or p.parent.name,
                        "assessment": meta.get("assessment") or p.name,
                        "data_class": p.parent.parent.name,
                        "authorisation_recorded": bool(meta.get("authorisation_ref")),
                        "_dir": p / "output", "_lock": (p / ".lock").exists(),
                        "_status": read_json(summ) if summ.is_file() else {}})
        result = []
        for a in out:
            d, s = a.pop("_dir"), a.pop("_status")
            busy = a.pop("_lock", False)
            if busy:
                a["status"] = "processing"
            elif _status_ok(d):
                a["status"] = "completed"
                a.update(_assessment_summary(d))
            else:
                a["status"] = "incompatible" if s.get("status") == "incompatible" else "failed"
            if a["status"] != "completed":
                a["status_text"] = STATUS_TEXT[a["status"]]
            result.append(a)
        return result

    @app.get("/api/runs/{run_id}/dashboard")
    def dashboard(run_id: str) -> FileResponse:
        return FileResponse(_run_dir(run_id) / "report" / "dashboard.json", media_type="application/json")

    @app.get("/api/runs/{run_id}/report")
    def report(run_id: str) -> Response:
        """Generate the assessment report (DOCX) now, from the run's REDACTED dashboard.json only, with the
        current report template. Built in memory; nothing is written to the run folder."""
        import io

        from .exports import executive_report
        run_dir = _run_dir(run_id)
        d = read_json(run_dir / "report" / "dashboard.json")
        # cover labels: the operator's own organisation / assessment names (never the authorisation reference)
        meta_path = run_dir.parent / "metadata.json"
        m = read_json(meta_path) if run_id != "default" and meta_path.is_file() else {}
        labels = ({"organisation": m.get("organisation"), "assessment": m.get("assessment")} if m
                  else {"organisation": "Default test tenant", "assessment": "Reference run"})
        buf = io.BytesIO()
        executive_report(d, buf, labels=labels)
        return Response(buf.getvalue(), headers={"Content-Disposition": 'attachment; filename="assessment_report.docx"'},
                        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")

    @app.get("/api/runs/{run_id}/exports")
    def exports(run_id: str) -> list[dict]:
        d = _run_dir(run_id) / "report" / "exports"
        return [{"name": p.name, "bytes": p.stat().st_size} for p in sorted(d.glob("*")) if p.is_file()] if d.is_dir() else []

    @app.get("/api/runs/{run_id}/exports/{name}")
    def export_file(run_id: str, name: str) -> FileResponse:
        d = (_run_dir(run_id) / "report" / "exports").resolve()
        p = (d / name).resolve()
        if p.parent != d or not p.is_file():
            raise HTTPException(404, "no such export")
        return FileResponse(p, filename=p.name)

    @app.post("/api/runs")
    async def upload(file: UploadFile, data_class: str = Form(...), organisation: str = Form(...),
                     assessment: str = Form(...), authorisation_ref: str | None = Form(None),
                     baseline: str | None = Form(None)) -> JSONResponse:
        # H2: identical rules to the CLI - no unclassified or unauthorised customer upload is accepted
        try:
            chosen = app.state.baselines.entry(baseline or None)
        except baseline_edit.BaselineError as e:
            raise HTTPException(422, e.problems[0]) from e
        if chosen["archived"]:
            raise HTTPException(422, f"The baseline {chosen['name']!r} is archived; choose another one")
        cat_path = app.state.baselines.catalogue_path(chosen["id"])
        try:
            check_data_class(data_class, authorisation_ref)
            ws = workspace_dir(data_class, organisation, assessment, base=WORKSPACES)
        except WorkspaceError as e:
            raise HTTPException(422, str(e)) from e
        incoming = WORKSPACES / ".incoming"
        incoming.mkdir(parents=True, exist_ok=True)
        tmp = incoming / f"{uuid.uuid4().hex}.part"                     # M6: unique per request
        h, size = hashlib.sha256(), 0
        try:
            with open(tmp, "xb") as fh:
                while chunk := await file.read(1 << 20):
                    size += len(chunk)
                    if size > MAX_UPLOAD_BYTES:
                        raise HTTPException(413, "upload too large")
                    h.update(chunk)
                    fh.write(chunk)
            digest = h.hexdigest()
            fp = {"kind": "file", "files": 1, "sha256": digest}
            try:
                with workspace_lock(ws):
                    bind(ws, organisation, assessment, Path(file.filename or "upload.zip"), fp, data_class,
                         authorisation_ref)
                    src_dir = ws / "source"
                    src_dir.mkdir(exist_ok=True)
                    dest = src_dir / f"{digest[:16]}.zip"
                    if not dest.exists():
                        # copy, not rename: renames are blocked on managed Windows machines while
                        # antivirus scans the freshly written upload (WinError 5)
                        shutil.copyfile(tmp, dest)
                        os.chmod(dest, stat.S_IREAD)                      # immutable source copy
                    # the temporary upload is removed in ``finally`` below
                    if sha256_file(dest) != digest:                       # M6: verify after the move
                        raise HTTPException(500, "stored upload does not match the received bytes")
                    res = await run_in_threadpool(run, dest, ws / "output", catalogue_path=cat_path, data_class=data_class,
                                                  baseline_name=chosen["name"])
            except WorkspaceError as e:
                raise HTTPException(409, str(e)) from e
            except PipelineError as e:
                return JSONResponse({"run_id": None, "ok": False, "error": str(e)}, status_code=422)
            except HTTPException:
                raise
            except Exception as e:  # noqa: BLE001 - ingestion errors (not a ZTA export, corrupt archive)
                raise HTTPException(400, f"could not process upload: {type(e).__name__}: {str(e)[:200]}") from e
        finally:
            try:
                _remove_retry(tmp)
            except PermissionError:
                pass  # still locked by a scanner after retries; never mask the run's own result
        run_id = f"{data_class}--{slug(organisation)}--{slug(assessment)}"
        return JSONResponse({"run_id": run_id, "ok": res.ok, "output_hash": res.output_hash})

    # ------------------------------------------------------------------ baseline (owner request 2026-12-09)
    # Internal only: the whole API is session-bound and served on 127.0.0.1. Every change needs a reason and an
    # approver, is validated, versioned and recorded; see oreta.baseline_edit.
    def _baseline(bid: str | None) -> tuple[dict, Path]:
        try:
            e = app.state.baselines.entry(bid or None)
        except baseline_edit.BaselineError as err:
            raise HTTPException(404, err.problems[0]) from err
        return e, app.state.baselines.catalogue_path(e["id"])

    @app.get("/api/baselines")
    def baseline_list() -> list[dict]:
        return app.state.baselines.listing()

    @app.post("/api/baselines")
    async def baseline_manage(request: Request) -> JSONResponse:
        """Create a baseline, change its name or description, archive / restore it or make it the default."""
        try:
            body = await request.json()
        except ValueError:
            raise HTTPException(400, "expected a JSON body")
        if not isinstance(body, dict):
            raise HTTPException(400, "expected a JSON object")
        op = str(body.get("op", ""))
        common = dict(reason=str(body.get("reason", "")), approved_by=str(body.get("approved_by", "")),
                      dry_run=bool(body.get("dry_run")))
        with app.state.baseline_lock:
            try:
                if op == "create":
                    out = app.state.baselines.create(name=str(body.get("name", "")),
                                                     description=str(body.get("description", "")),
                                                     source=body.get("source") or None, **common)
                else:
                    out = app.state.baselines.update(str(body.get("baseline", "")), op,
                                                     name=body.get("name"), description=body.get("description"), **common)
            except baseline_edit.BaselineError as e:
                return JSONResponse({"problems": e.problems}, status_code=422)
        return JSONResponse({"preview": True, **out} if common["dry_run"] else {"saved": True, **out})

    @app.get("/api/baseline")
    def baseline(baseline: str | None = None) -> dict:
        e, path = _baseline(baseline)
        cat = baseline_edit.load(path)
        dp = baseline_edit.domain_pillar()
        return {
            "baseline": {k: e[k] for k in ("id", "name", "description", "archived")},
            "catalogue_version": cat["catalogue_version"], "status": cat.get("status"),
            "changelog": cat.get("changelog", []), "tier_definitions": cat.get("tier_definitions", {}),
            "domains": {k: v for k, v in cat["domains"].items() if k in dp}, "domain_pillar": dp,
            "pillars": {k: v["name"] for k, v in cat.get("pillars", {}).items()},
            "areas": [{"id": k, "name": v["name"], "zta": v.get("zta_pillar", v["name"]),
                       "open": v.get("status", "baseline") == "baseline", "note": v.get("note")}
                      for k, v in cat.get("pillars", {}).items()],
            "controls": [{k: c.get(k) for k in ("id", "domain", "pillar", *baseline_edit.EDITABLE, "change_log")}
                         for c in cat["controls"]],
            "retired_controls": [{k: r[k] for k in ("id", "name", "retired_in", "date", "reason", "approved_by")}
                                 for r in cat.get("retired_controls", [])],
            "history_versions": baseline_edit.versions(path.parent / "history"),
            "editable": list(baseline_edit.EDITABLE), "tiers": list(baseline_edit.TIERS),
        }

    @app.get("/api/baseline/checks")
    def baseline_checks(baseline: str | None = None) -> dict:
        """Names of the Microsoft checks, from the REDACTED results of every analysed assessment (newest first),
        with where the chosen baseline uses each one."""
        _, cat_path = _baseline(baseline)
        paths = [p for p in WORKSPACES.glob("*/*/*/output/report/dashboard.json") if _status_ok(p.parent.parent)]
        if _status_ok(DEFAULT_OUT):
            paths.append(DEFAULT_OUT / "report" / "dashboard.json")
        paths = sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True)
        names_path = app.state.baselines.root / "check_names.json"
        key = (str(cat_path), cat_path.stat().st_mtime, names_path.stat().st_mtime if names_path.is_file() else None,
               tuple((str(p), p.stat().st_mtime) for p in paths))
        if app.state.checks_cache[0] == key:
            return app.state.checks_cache[1]
        dashboards = []
        for p in paths:
            try:
                dashboards.append(read_json(p))
            except (OSError, ValueError):
                continue
        lib = baseline_edit.check_library(baseline_edit.load(cat_path), dashboards, baseline_edit.load_names(names_path))
        app.state.checks_cache = (key, lib)
        return lib

    @app.post("/api/baseline/change")
    async def baseline_change(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except ValueError:
            raise HTTPException(400, "expected a JSON body")
        if not isinstance(body, dict):
            raise HTTPException(400, "expected a JSON object")
        with app.state.baseline_lock:
            e, path = _baseline(body.get("baseline"))
            if e["archived"]:
                return JSONResponse({"problems": ["This baseline is archived. Restore it before changing it."]},
                                    status_code=409)
            cat = baseline_edit.load(path)
            if body.get("base_version") != cat["catalogue_version"]:
                return JSONResponse({"problems": [f"The baseline was changed meanwhile (now version "
                                                  f"{cat['catalogue_version']}). Reload the page and try again."]},
                                    status_code=409)
            # names typed for checks no assessment has shown yet (saved with the change, shared by all baselines)
            names, name_problems = baseline_edit.clean_names(body.get("check_names"))
            approved_by = str(body.get("approved_by", ""))
            try:
                new, entry = baseline_edit.change(
                    cat, str(body.get("op", "")), reason=str(body.get("reason", "")),
                    approved_by=approved_by, control_id=body.get("control_id"),
                    domain=body.get("domain"), fields=body.get("fields") if isinstance(body.get("fields"), dict) else {})
                if name_problems:
                    raise baseline_edit.BaselineError(name_problems)
            except baseline_edit.BaselineError as e:
                # only names were changed (the control itself is unchanged): save the names on their own
                names_only = e.problems == ["Nothing was changed"] and names and not name_problems
                if not names_only:
                    return JSONResponse({"problems": e.problems + [p for p in name_problems if p not in e.problems]},
                                        status_code=422)
                new = entry = None
            names_path = app.state.baselines.root / "check_names.json"
            current = baseline_edit.load_names(names_path)
            renamed = [t for t in sorted(names) if (current.get(t) or {}).get("title") != names[t]]
            note = f" Names recorded for check{'s' if len(renamed) > 1 else ''} {', '.join(renamed)}." if renamed else ""
            if entry is None and not renamed:
                return JSONResponse({"problems": ["Nothing was changed"]}, status_code=422)
            if entry is None:
                if len(approved_by.strip()) < 2:
                    return JSONResponse({"problems": ["Name the person who approved the change"]}, status_code=422)
                entry = {"version": cat["catalogue_version"], "change": note.strip(), "names_only": True}
            else:
                entry = {**entry, "change": entry["change"] + note}
            if body.get("dry_run"):
                return JSONResponse({"preview": True, "entry": entry})
            if new is not None:
                baseline_edit.save(new, cat, path=path, history=path.parent / "history")
            if renamed:
                baseline_edit.save_names(names_path, {t: names[t] for t in renamed}, approved_by.strip())
            return JSONResponse({"saved": True, "entry": entry})

    if DASHBOARD_DIST.is_dir():
        app.mount("/", StaticFiles(directory=DASHBOARD_DIST, html=True), name="dashboard")
    return app
