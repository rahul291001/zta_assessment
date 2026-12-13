"""ZTA schema profiles (P1) and the compatibility report (P2).

A profile (``config/zta_profiles/*.json``) declares every assumption the pipeline makes about a ZTA
export: field names (with aliases), status / skip-code / value vocabularies, log layout and which
report sections are required. A new ZTA version is supported by adding a profile file.

``check`` inspects a report against the selected profile BEFORE normalisation and lists every
missing required field, unknown field, unrecognised value, unexpected section and unsupported
version. Critical incompatibilities are ``fatal`` and stop the run (no misleading results).
"""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field
from pathlib import Path

from .jsonio import read_json

PROFILES_DIR = Path(__file__).resolve().parents[2] / "config" / "zta_profiles"
SAMPLE = 10


def parse_version(v) -> tuple[int, ...] | None:
    m = re.fullmatch(r"\s*v?(\d+(?:\.\d+)*)\s*", str(v or ""))
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def _in_range(ver: tuple[int, ...] | None, rng: dict) -> bool:
    if ver is None:
        return False
    lo, hi = parse_version(rng.get("min")), parse_version(rng.get("max_exclusive"))
    return (lo is None or ver >= lo) and (hi is None or ver < hi)


@dataclass
class Profile:
    data: dict
    _alias: dict[str, list[str]] = field(default_factory=dict)

    def __post_init__(self):
        self._alias = self.data["fields"]
        self.id = self.data["id"]

    # ---------------------------------------------------------------- field access
    def key(self, rec: dict, name: str) -> str | None:
        """The record key that holds canonical field ``name`` (first alias present)."""
        for k in self._alias.get(name, []):
            if k in rec:
                return k
        return None

    def get(self, rec: dict, name: str, default=None):
        k = self.key(rec, name)
        return rec[k] if k is not None else default

    def known_keys(self) -> set[str]:
        return {k for keys in self._alias.values() for k in keys}

    # ---------------------------------------------------------------- vocabularies
    def status(self, raw) -> str | None:
        """Canonical status, or None when the value is not in the profile vocabulary."""
        if raw is None:
            return None
        return self.data["status_vocabulary"].get(str(raw).strip().casefold())

    def value(self, vocab: str, raw) -> str | None:
        if raw is None or raw == "":
            return None
        return self.data["value_vocabularies"][vocab].get(str(raw).strip().casefold())

    def skip_state(self, status: str | None, code: str | None) -> str | None:
        """State for a recognised non-evaluated status; None when the skip code is unrecognised."""
        code = code or ""
        sc = self.data["skip_codes"]
        if status in self.data.get("not_implemented_statuses", []):
            return "not_assessed_not_implemented"
        if code in sc["exact"]:
            return sc["exact"][code]
        for prefix, state in sc["prefix"].items():
            if code.startswith(prefix):
                return state
        return None

    def evidence_state(self, rec: dict) -> str:
        raw = self.get(rec, "status")
        status = self.status(raw)
        if status is None:
            return "unrecognised_status"            # P3: never compliant, never an ordinary gap
        if status in self.data["status_to_state"]:
            return self.data["status_to_state"][status]
        return self.skip_state(status, self.get(rec, "skip_code") or None) or "not_assessed_other"

    # ---------------------------------------------------------------- logs
    def log_patterns(self) -> dict:
        lg = self.data["logs"]
        return {"directory": lg["directory"], "glob": lg["glob"], "header": re.compile(lg["header"]),
                "skip": re.compile(lg["skip"]), "graph_url": re.compile(lg["graph_url"], re.I)}


def load_profiles(directory: Path = PROFILES_DIR) -> list[Profile]:
    return [Profile(read_json(p)) for p in sorted(Path(directory).glob("*.json"))]


_DEFAULT: Profile | None = None


def default_profile() -> Profile:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = next(p for p in load_profiles() if p.id == "zta-3.x")
    return _DEFAULT


def select_profile(report: dict, profiles: list[Profile] | None = None) -> tuple[Profile, dict]:
    """Choose by version range first, then by schema signature (required fields present)."""
    profiles = profiles or load_profiles()
    ver_raw = report.get(profiles[0].data["report"]["version_field"]) if profiles else None
    ver = parse_version(ver_raw)
    by_version = [p for p in profiles if _in_range(ver, p.data["zta_versions"])]
    if by_version:
        return by_version[0], {"method": "version_range", "zta_version": ver_raw, "version_supported": True}

    def signature(p: Profile) -> int:
        tests = report.get(p.data["report"]["tests_section"]) or []
        return sum(all(p.key(t, f) for f in p.data["required_fields"]) for t in tests[:50] if isinstance(t, dict))

    best = max(profiles, key=lambda p: (signature(p), p.id))
    return best, {"method": "closest_signature", "zta_version": ver_raw, "version_supported": False}


def rule_versions(zta_version, rule_files: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """P7: which rule-bearing files were validated for this export's ZTA version."""
    ver = parse_version(zta_version)
    rows, warnings = [], []
    for name, doc in sorted(rule_files.items()):
        validated = doc.get("validated_zta_versions")
        ok = bool(validated) and ver is not None and ver in {parse_version(v) for v in validated}
        rows.append({"file": name, "validated_zta_versions": validated, "validated_for_this_export": ok})
        if not validated:
            warnings.append({"code": "rule_file_without_validated_versions",
                             "message": f"{name} does not declare validated_zta_versions."})
        elif not ok:
            warnings.append({"code": "rules_not_validated_for_version",
                             "message": f"{name} was validated on ZTA {', '.join(validated)}, not on this export's "
                                        f"version {zta_version!r}; its rules are applied as-is and need review."})
    return rows, warnings


def finalise(compat: dict, *, log_stats: dict, drift: dict, evidence: dict, logs_expected: bool,
             rule_files: dict[str, dict] | None = None, redaction: dict | None = None,
             symlinks: list[str] | None = None) -> dict:
    """Add facts only known after parsing: log format, catalogue drift, population-rule review flags."""
    out = dict(compat)
    warnings = list(out["warnings"])
    out["logs"] = log_stats
    if logs_expected and not log_stats.get("logs_directory_present"):
        warnings.append({"code": "logs_absent", "message": "No per-test logs found: log-only tests and "
                         "configuration-object correlation cannot be derived for this export."})
    elif log_stats.get("log_files_unparsed"):
        warnings.append({"code": "log_format_unrecognised",
                         "message": f"{len(log_stats['log_files_unparsed'])} log file(s) did not match the profile's "
                                    "log header format and were not used.",
                         "files": log_stats["log_files_unparsed"][:SAMPLE]})
    unk = drift["export_tests_unknown_to_catalogue"]
    if drift["catalogue_tests_missing_from_export"]:
        warnings.append({"code": "catalogue_tests_missing_from_export",
                         "message": f"{len(drift['catalogue_tests_missing_from_export'])} catalogue test(s) are not in "
                                    "this export; their controls are assessed on the remaining evidence only.",
                         "test_ids": drift["catalogue_tests_missing_from_export"][:SAMPLE],
                         "count": len(drift["catalogue_tests_missing_from_export"])})
    for kind in ("evaluated", "not_evaluated"):
        if unk[kind]:
            warnings.append({"code": f"unknown_test_{kind}",
                             "message": f"{len(unk[kind])} {kind.replace('_', ' ')} test(s) unknown to the baseline "
                                        "catalogue; preserved with an explicit disposition, not assessed against controls.",
                             "test_ids": unk[kind][:SAMPLE], "count": len(unk[kind])})
    if evidence.get("needs_review"):
        warnings.append({"code": "population_rule_review",
                         "message": "Passed tests use absence wording but match no population-scope rule (rules "
                                    "validated on ZTA 3.1 English titles); vacuity was not inferred - review.",
                         "test_ids": evidence["needs_review"][:SAMPLE], "count": len(evidence["needs_review"])})
    if symlinks:
        warnings.append({"code": "symlinks_skipped",
                         "message": f"{len(symlinks)} symbolic link(s) in the export were not followed or read.",
                         "count": len(symlinks)})
    if redaction is not None:
        out["redaction"] = redaction
        if redaction.get("zta_result_text_withheld"):
            warnings.append({"code": "redaction_degraded",
                             "message": "The User entity export is missing although the tenant has users: names quoted "
                                        "in ZTA results cannot be redacted reliably, so free-text result content is "
                                        "withheld from shareable outputs (test IDs, statuses and classifications remain)."})
        gaps = [g["entity"] for g in redaction.get("free_text_limitations") or []]
        if gaps:
            warnings.append({"code": "redaction_incomplete",
                             "message": f"No {' / '.join(gaps)} inventory in this export: {' / '.join(g.lower() for g in gaps)} "
                                        "names written as plain text inside ZTA results may remain unredacted. Portal "
                                        "links and identity table columns are still redacted. Redaction is not complete; "
                                        "review shareable outputs before distribution.",
                             "entities": gaps})
    if rule_files is not None:
        rows, rw = rule_versions(out["profile_selection"]["zta_version"], rule_files)
        out["rule_versions"] = rows
        warnings += rw
    out["warnings"] = warnings
    out["catalogue_drift"] = drift
    return out


def check(report: dict, profile: Profile, selection: dict) -> dict:
    d = profile.data
    fatal: list[str] = []
    warnings: list[dict] = []

    def warn(code: str, message: str, ids=None):
        item = {"code": code, "message": message}
        if ids:
            item["test_ids"] = sorted(ids)[:SAMPLE]
            item["count"] = len(ids)
        warnings.append(item)

    if not selection["version_supported"]:
        warn("unsupported_zta_version",
             f"ZTA version {selection['zta_version']!r} is outside every profile's range; profile "
             f"'{profile.id}' (closest schema) was used. Results must be reviewed.")
    elif parse_version(selection["zta_version"]) not in {parse_version(v) for v in d.get("validated_zta_versions", [])}:
        warn("unvalidated_zta_version",
             f"ZTA version {selection['zta_version']} is in the range of profile '{profile.id}' but not one of its "
             f"validated versions {d.get('validated_zta_versions')}.")

    rep = d["report"]
    missing_req = [s for s in rep["required_sections"] if s not in report]
    if missing_req:
        fatal.append(f"required report section(s) missing: {missing_req}")
    known_sections = set(rep["required_sections"]) | set(rep["optional_sections"])
    unknown_sections = sorted(k for k in report if k not in known_sections)
    if unknown_sections:
        warn("unknown_report_sections", f"report sections not described by profile '{profile.id}': {unknown_sections}")
    missing_optional = sorted(s for s in rep["optional_sections"] if s not in report)

    tests = report.get(rep["tests_section"]) or []
    if not isinstance(tests, list):
        fatal.append(f"'{rep['tests_section']}' is not a list")
        tests = []
    ids: list[str] = []
    missing_required: dict[str, list] = collections.defaultdict(list)
    missing_recommended: dict[str, int] = collections.Counter()
    unknown_fields: dict[str, int] = collections.Counter()
    unrec: dict[str, dict[str, list]] = {k: collections.defaultdict(list)
                                         for k in ("status", "skip_code", "risk", "impact", "effort")}
    known = profile.known_keys()
    for i, t in enumerate(tests):
        if not isinstance(t, dict):
            fatal.append(f"test record #{i} is not an object")
            continue
        tid = str(profile.get(t, "id", f"#{i}"))
        ids.append(tid)
        for f in d["required_fields"]:
            if profile.key(t, f) is None or profile.get(t, f) in (None, ""):
                missing_required[f].append(tid)
        for f in d["recommended_fields"]:
            if profile.key(t, f) is None:
                missing_recommended[f] += 1
        for k in t:
            if k not in known:
                unknown_fields[k] += 1
        raw_status = profile.get(t, "status")
        status = profile.status(raw_status)
        if raw_status not in (None, "") and status is None:
            unrec["status"][str(raw_status)].append(tid)
        if status is not None and status not in d["status_to_state"]:
            code = profile.get(t, "skip_code") or ""
            if code and profile.skip_state(status, code) is None:
                unrec["skip_code"][str(code)].append(tid)
        for vocab, fname in (("risk", "risk"), ("impact", "impact"), ("effort", "effort")):
            raw = profile.get(t, fname)
            if raw not in (None, "") and profile.value(vocab, raw) is None:
                unrec[vocab][str(raw)].append(tid)

    for f, tids in missing_required.items():
        fatal.append(f"required field '{f}' (aliases {d['fields'][f]}) missing or empty in "
                     f"{len(tids)}/{len(tests)} test records, e.g. {tids[:5]}")
    dupes = sorted(k for k, n in collections.Counter(ids).items() if n > 1)
    if dupes:
        fatal.append(f"duplicate test IDs: {dupes[:SAMPLE]}")
    for f, n in sorted(missing_recommended.items()):
        warn("missing_recommended_field", f"field '{f}' absent in {n}/{len(tests)} test records")
    for k, n in sorted(unknown_fields.items()):
        warn("unknown_test_field", f"test field '{k}' (in {n} records) is not described by profile '{profile.id}'")
    labels = {"status": ("unrecognised_status", "status value; tests get evidence state 'unrecognised_status'"),
              "skip_code": ("unrecognised_skip_code", "skip code; tests classified 'not_assessed_other'"),
              "risk": ("unrecognised_risk_value", "TestRisk value; risk factor reported as unknown"),
              "impact": ("unrecognised_impact_value", "TestImpact value; shown as unknown"),
              "effort": ("unrecognised_effort_value", "implementation effort value; shown as unknown")}
    for vocab, values in unrec.items():
        for val, tids in sorted(values.items()):
            code, text = labels[vocab]
            warn(code, f"unrecognised {text}: {val!r}", tids)

    return {
        "profile": profile.id, "profile_selection": selection,
        "validated_zta_versions": d.get("validated_zta_versions", []),
        "fatal": fatal, "compatible": not fatal,
        "warnings": warnings,
        "missing_optional_sections": missing_optional,
        "unknown_report_sections": unknown_sections,
        "tests_in_report": len(tests),
    }
