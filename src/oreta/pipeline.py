"""End-to-end pipeline: discovery -> normalisation -> reconciliation -> baseline assessment.

Outputs (all deterministic JSON) are written to ``out_dir``. Raises ``PipelineError`` if any
reconciliation or baseline validation check fails, after writing outputs for inspection.
"""
from __future__ import annotations

import hashlib
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import catalogue as cat_mod
from . import evidence as ev_mod
from .catalogue_runtime import fatal_failures, parked_tests, resolve
from .coverage import coverage
from .mapping import enrich
from . import scoring
from . import correlation as corr_mod
from . import recommendations as rec_mod
from .redact import build_redactor
from . import exports, presentation
from .discovery import manifest, open_export
from .jsonio import read_json, write_json
from .logs import data_source_evidence, data_sources, log_only_tests, test_logs
from .normalise import normalise_report
from .raw_inventory import inventory, service_principal_owner_index
from .reconcile import reconcile
from . import schema
from .fsutil import snapshot_tree
from .workspace import assert_outside, fingerprint

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = REPO_ROOT / "data" / "test_tenant" / "ZeroTrustReport.zip"   # owner's authorised test tenant
DEFAULT_OUT = REPO_ROOT / "out"
DEFAULT_CATALOGUE = REPO_ROOT / "baseline" / "catalogue.json"
PIPELINE_VERSION = "0.2.0"


class PipelineError(RuntimeError):
    pass


_KNOWN_OUTPUTS = ("manifest.json", "raw_inventory.json", "findings_normalised.json", "log_only_tests.json",
                  "reconciliation.json", "test_data_sources.json", "test_data_source_evidence.json",
                  "evidence_quality.json",
                  "baseline_assessment.json", "coverage.json", "correlation.json", "recommendations.json",
                  "prioritisation.json", "compatibility.json", "run_summary.json")


OUTPUT_MARKER = ".oreta-output"


def _clear_previous_outputs(out_dir: Path) -> None:
    """Remove this pipeline's own earlier outputs so a rejected run cannot be mistaken for a valid one."""
    import shutil
    for name in _KNOWN_OUTPUTS:
        (out_dir / name).unlink(missing_ok=True)
    shutil.rmtree(out_dir / "report", ignore_errors=True)


def _is_oreta_output(d: Path) -> bool:
    return (d / OUTPUT_MARKER).is_file() or (d / "run_summary.json").is_file()


def _guard_destination(final: Path) -> None:
    """Atomic publication replaces the whole folder, so it must be new, empty or an Oreta output folder."""
    if final.exists() and (not final.is_dir() or (any(final.iterdir()) and not _is_oreta_output(final))):
        raise PipelineError(f"output folder {final} is not empty and is not an Oreta output folder; "
                            "choose a new or dedicated folder")


def _remove_retry(p: Path, attempts: int = 10, delay: float = 0.2) -> None:
    """Delete a file or folder, retrying while Windows (antivirus / indexer) briefly holds a handle."""
    import shutil
    import time
    for i in range(attempts):
        try:
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink(missing_ok=True)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(delay * (i + 1))


def _publish(stage: Path, final: Path) -> None:
    """M4: publish a fully validated run WITHOUT renaming anything. Folder/file renames fail on managed
    Windows machines while antivirus scans freshly written files (WinError 5), copies do not.

    Validity is decided only by ``run_summary.json`` (status "ok"), so it is removed first and copied
    last: while the copy is in progress, or if it is interrupted, the folder never reads as a valid run."""
    import shutil
    final.mkdir(parents=True, exist_ok=True)
    _remove_retry(final / "run_summary.json")
    for child in list(final.iterdir()):
        _remove_retry(child)
    summary = stage / "run_summary.json"
    for child in stage.iterdir():
        if child == summary:
            continue
        if child.is_dir():
            shutil.copytree(child, final / child.name)
        else:
            shutil.copyfile(child, final / child.name)
    shutil.copyfile(summary, final / "run_summary.json")
    shutil.rmtree(stage, ignore_errors=True)


def _fail(stage: Path, final: Path, error: BaseException) -> None:
    """M4: a failed run never looks like a completed assessment - earlier results are removed and only
    diagnostics remain (run_summary status failed/incompatible, compatibility.json when available)."""
    import shutil
    final.mkdir(parents=True, exist_ok=True)
    _clear_previous_outputs(final)
    status = "incompatible" if str(error).startswith("schema incompatible") else "failed"
    if (stage / "compatibility.json").is_file():
        shutil.copyfile(stage / "compatibility.json", final / "compatibility.json")
    write_json(final / "run_summary.json", {"pipeline_version": PIPELINE_VERSION, "status": status,
                                            "error": f"{type(error).__name__}: {str(error)[:500]}"})
    (final / OUTPUT_MARKER).write_text("oreta output folder\n", encoding="utf-8")
    shutil.rmtree(stage, ignore_errors=True)


@dataclass
class RunResult:
    out_dir: Path
    outputs: dict[str, str]  # file name -> sha256
    output_hash: str
    reconciliation_passed: bool
    baseline_validation_passed: bool
    report_outputs: dict | None = None

    @property
    def ok(self) -> bool:
        return self.reconciliation_passed and self.baseline_validation_passed


def run(input_path: Path = DEFAULT_INPUT, out_dir: Path = DEFAULT_OUT, catalogue_path: Path = DEFAULT_CATALOGUE,
        strict: bool = True, **kwargs) -> RunResult:
    """Run the pipeline into a private staging folder and publish it atomically only when it completed
    and validated (M4). Any failure leaves only diagnostics in ``out_dir`` and re-raises."""
    import uuid
    final = Path(out_dir)
    assert_outside(Path(input_path), final)
    _guard_destination(final)
    final.parent.mkdir(parents=True, exist_ok=True)
    stage = final.parent / f".{final.name}.staging-{uuid.uuid4().hex[:12]}"
    try:
        result = _run(input_path, stage, catalogue_path, strict, **kwargs)
        (stage / OUTPUT_MARKER).write_text("oreta output folder\n", encoding="utf-8")
    except BaseException as e:
        _fail(stage, final, e)
        raise
    _publish(stage, final)
    result.out_dir = final
    return result


def _run(input_path: Path, out_dir: Path, catalogue_path: Path = DEFAULT_CATALOGUE, strict: bool = True,
         rules_path: Path = ev_mod.RULES_PATH,
         scoring_path: Path = scoring.CONFIG_PATH,
         correlation_path: Path = corr_mod.RULES_PATH, data_class: str | None = None,
         baseline_name: str | None = None) -> RunResult:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, str] = {}
    # P6: the source export is immutable - outputs never inside it; fingerprint before and after.
    source_before = fingerprint(Path(input_path))

    def emit(name: str, obj) -> None:
        outputs[name] = write_json(out_dir / name, obj)

    with tempfile.TemporaryDirectory(prefix="oreta-") as tmp:
        source = Path(input_path)
        skipped_links: list[str] = []
        if source.is_dir():
            # L7: process a private snapshot of the folder, verified against the original fingerprint
            snap = Path(tmp) / "snapshot" / source.name
            skipped_links = [p.relative_to(source.parent).as_posix() for p in snapshot_tree(source, snap)]
            if fingerprint(snap)["sha256"] != source_before["sha256"]:
                raise PipelineError("source export changed while it was being snapshotted")
            source = snap
        bundle = open_export(source, Path(tmp) / "extract")
        if not bundle.symlinks and skipped_links:
            bundle.symlinks = skipped_links
        report_rel = bundle.rel(bundle.report_path)
        # P1/P2: select the ZTA schema profile and check compatibility BEFORE interpreting anything.
        profile, selection = schema.select_profile(bundle.report)
        compat = schema.check(bundle.report, profile, selection)
        if compat["fatal"]:
            write_json(out_dir / "compatibility.json", compat)     # copied to the destination by _fail
            raise PipelineError("schema incompatible: " + "; ".join(compat["fatal"]))
        findings = normalise_report(bundle.report, report_rel, profile)
        log_stats: dict = {}
        logs = test_logs(bundle, profile, log_stats)
        log_only = log_only_tests(logs, {f["original_id"] for f in findings})
        recon = reconcile(bundle.report, findings, log_only, profile)
        inv = inventory(bundle)
        sp_index = service_principal_owner_index(bundle)  # in memory only (holds names)
        redactor = build_redactor(bundle)                 # in memory only (holds identifiers)
        report_meta = {k: bundle.report.get(k) for k in ("CurrentVersion", "ExecutedAt")}
        symlinks = list(bundle.symlinks)
        emit("manifest.json", manifest(bundle))
        emit("raw_inventory.json", inv)

    emit("findings_normalised.json", findings)
    emit("log_only_tests.json", log_only)
    emit("reconciliation.json", recon)
    sources = data_sources(logs)
    emit("test_data_sources.json", sources)
    source_evidence = data_source_evidence(logs)                  # L5: log file + line per Graph resource
    emit("test_data_source_evidence.json", source_evidence)

    evidence = ev_mod.evaluate(findings, inv["tenant_facts"], sp_index, ev_mod.load_rules(rules_path))
    emit("evidence_quality.json", evidence)

    catalogue = read_json(catalogue_path)
    # Resolve the universal catalogue against THIS export (evaluated tests decide status; drift reported).
    effective, drift = resolve(catalogue, findings, log_only)
    assessment = enrich(cat_mod.assess(effective, findings, log_only, ev_mod.annotations(evidence)),
                        evidence, effective, catalogue)
    fatal = fatal_failures(assessment["validation"], drift, parked_tests(catalogue))
    rule_files = {
        "config/zta_profiles/" + profile.id + ".json": profile.data,
        "baseline/catalogue.json": catalogue,
        "rules/evidence_quality.json": read_json(rules_path),
        "rules/correlation.json": read_json(correlation_path),
        "rules/recommendation_context.json": read_json(rec_mod.CONTEXT_RULES_PATH),
        "config/scoring.json": read_json(scoring_path),
    }
    compat = schema.finalise(compat, log_stats=log_stats, drift=drift, evidence=evidence,
                             logs_expected=bool(findings), rule_files=rule_files, redaction=redactor.coverage,
                             symlinks=symlinks)
    emit("baseline_assessment.json", assessment)
    cov = coverage(catalogue, findings, log_only)
    emit("coverage.json", cov)

    corr = corr_mod.correlate(assessment, findings, sources, corr_mod.load_rules(correlation_path))
    emit("correlation.json", corr)

    recs = rec_mod.build(assessment, findings, evidence, corr, redactor)
    emit("recommendations.json", recs)

    cfg = scoring.load_config(scoring_path)
    ranked = scoring.rank(assessment, findings, cfg)
    grouped = scoring.rank(assessment, findings, cfg, corr["scoring_groups"], corr["redundant_controls"])
    # G2 + G3 approved with conditions (2026-11-28): the correlated ranking is primary; the
    # per-control ranking is kept as an alternative view so every individual finding stays visible.
    def view(r, groups=None, redundant=None, label=""):
        return {"label": label, "top": r["top"], "backup": r["backup"], "top_statement": r["top_statement"],
                "buckets": scoring.buckets(assessment, findings, log_only, cov, r),
                "sensitivity": scoring.sensitivity(assessment, findings, cfg, groups, redundant)}

    prioritisation = {
        "config_version": cfg["version"], "config_status": cfg["status"],
        "correlation_rules_version": corr["rules_version"], "correlation_rules_status": corr["rules_status"],
        "not_scored_factors": cfg["not_scored_factors"],
        "primary_view": "correlated",
        "views": {
            "correlated": view(grouped, corr["scoring_groups"], corr["redundant_controls"],
                               "Prioritised issues (evidenced correlation applied)"),
            "individual": view(ranked, label="Individual controls (no correlation)"),
        },
        "top_composition_change": scoring.top_diff(ranked, grouped),
    }
    emit("prioritisation.json", prioritisation)
    emit("compatibility.json", compat)

    output_hash = hashlib.sha256("".join(f"{k}:{v}\n" for k, v in sorted(outputs.items()))
                                 .encode()).hexdigest()
    result = RunResult(out_dir, dict(sorted(outputs.items())), output_hash, recon["all_passed"], not fatal)
    summary = {
        "status": "ok" if result.ok else "failed",
        "pipeline_version": PIPELINE_VERSION,
        "catalogue_version": catalogue.get("catalogue_version"),
        # which named baseline this run was compared with (several baselines since 2026-12-09)
        "baseline_name": baseline_name or catalogue.get("baseline_name") or "Oreta baseline",
        "evidence_rules_version": evidence["rules_version"],
        "outputs": result.outputs, "output_hash": output_hash,
        "reconciliation_passed": result.reconciliation_passed,
        "baseline_validation_passed": result.baseline_validation_passed,
        "counts": recon["counts"],
        "catalogue_drift": drift,
        "data_class": data_class or "unclassified",
        "schema_profile": compat["profile"],
        "compatibility_warnings": len(compat["warnings"]),
        "baseline_validation_fatal_failures": fatal,
    }
    # Shareable, redacted presentation layer: the dashboard, API and exports read only this.
    dashboard = presentation.build(
        run_summary=summary, report_meta=report_meta, assessment=assessment, findings=findings,
        log_only=log_only, evidence=evidence, coverage=cov, correlation=corr, recommendations=recs,
        prioritisation=prioritisation, reconciliation=recon, inventory=inv, red=redactor,
        compatibility=compat, source_evidence=source_evidence)
    result.report_outputs = {"report/dashboard.json": write_json(out_dir / "report" / "dashboard.json", dashboard)}
    result.report_outputs.update({f"report/exports/{k}": v for k, v in
                                  exports.build_all(dashboard, out_dir / "report" / "exports").items()})
    summary["report_outputs"] = result.report_outputs
    source_after = fingerprint(Path(input_path))
    summary["source_integrity"] = {"before": source_before, "after": source_after,
                                   "unchanged": source_before == source_after}
    write_json(out_dir / "run_summary.json", summary)
    if source_before != source_after:
        raise PipelineError("source export changed during processing (fingerprint mismatch); results discarded")
    if strict and not result.ok:
        failed = [c["check"] for c in recon["checks"] if not c["passed"]]
        failed += fatal
        raise PipelineError("validation failed: " + "; ".join(failed))
    return result
