"""Inventory of raw Graph entity exports and derived tenant FACTS.

Only counts are emitted, never identifiers or names (tenant data is never emitted).
Every fact carries its source so evidence-quality rules can cite it.
"""
from __future__ import annotations

from pathlib import Path

from .discovery import ExportBundle
from .jsonio import read_json


def _records(entity_dir: Path) -> tuple[list[dict], list[str], list[str]]:
    data_files, model_files, records = [], [], []
    name = entity_dir.name
    for p in sorted(entity_dir.glob("*.json")):
        if p.name == f"{name}-model.json":
            model_files.append(p.name)
            continue
        if not p.name.startswith(name + "-"):
            continue
        data_files.append(p.name)
        try:
            obj = read_json(p)
        except ValueError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("value"), list):
            records.extend(r for r in obj["value"] if isinstance(r, dict))
    return records, data_files, model_files


def service_principal_owner_index(bundle: ExportBundle) -> dict[str, set[str]]:
    """displayName (casefolded) -> ownership classes {'customer','external','unknown'}.

    IN-MEMORY ONLY: display names can be tenant data, so this is never written to outputs.
    """
    sp_dir = bundle.export_dir / "ServicePrincipal"
    if not sp_dir.is_dir():
        return {}
    tenant_id = str(bundle.report.get("TenantId") or "").lower()
    records, _, _ = _records(sp_dir)
    index: dict[str, set[str]] = {}
    for sp in records:
        name = str(sp.get("displayName") or "").strip().casefold()
        if not name:
            continue
        owner = str(sp.get("appOwnerOrganizationId") or "").lower()
        cls = "unknown" if not owner or not tenant_id else ("customer" if owner == tenant_id else "external")
        index.setdefault(name, set()).add(cls)
    return index


def inventory(bundle: ExportBundle) -> dict:
    exp = bundle.export_dir
    entities: dict[str, dict] = {}
    recs: dict[str, list[dict]] = {}
    for d in sorted(p for p in exp.iterdir() if p.is_dir() and p.name not in ("logs", "db")):
        records, data_files, model_files = _records(d)
        if not data_files and not model_files:
            continue
        recs[d.name] = records
        entities[d.name] = {"records": len(records), "data_files": len(data_files),
                            "model_files": len(model_files), "exported": bool(data_files)}

    report = bundle.report
    tenant_id = str(report.get("TenantId") or "").lower()
    overview = (report.get("TenantInfo") or {}).get("TenantOverview") or {}
    facts: dict[str, dict] = {}

    def fact(name: str, value, source: str) -> None:
        facts[name] = {"value": value, "source": source}

    for k in sorted(overview):
        fact(f"tenant_overview.{k}", overview[k], "report TenantInfo.TenantOverview")

    sps = recs.get("ServicePrincipal")
    if sps is not None:
        owner_known = [s for s in sps if s.get("appOwnerOrganizationId")]
        own = [s for s in owner_known if str(s["appOwnerOrganizationId"]).lower() == tenant_id] if tenant_id else []
        fact("service_principals.total", len(sps), "raw ServicePrincipal export")
        fact("service_principals.customer_owned", len(own) if tenant_id else None,
             "raw ServicePrincipal appOwnerOrganizationId == report TenantId")
        fact("service_principals.externally_owned", len(owner_known) - len(own) if tenant_id else None,
             "raw ServicePrincipal appOwnerOrganizationId != report TenantId")
        fact("service_principals.owner_unknown", len(sps) - len(owner_known),
             "raw ServicePrincipal without appOwnerOrganizationId")
    users = recs.get("User")
    if users is not None:
        fact("users.total", len(users), "raw User export")
        fact("users.guests", sum(1 for u in users if u.get("userType") == "Guest"), "raw User userType")
        fact("users.on_premises_synced", sum(1 for u in users if u.get("onPremisesSyncEnabled")),
             "raw User onPremisesSyncEnabled")
    agent_overview = (report.get("TenantInfo") or {}).get("AgentOverview") or {}
    if agent_overview.get("TotalAgents") is not None:
        fact("agents.total", agent_overview["TotalAgents"], "report TenantInfo.AgentOverview.TotalAgents")
    for name, key in (("Application", "applications.total"), ("Device", "devices.total")):
        if name in recs:
            fact(key, len(recs[name]), f"raw {name} export")

    db = exp / "db" / "zt.db"
    return {
        "entities": entities,
        "tenant_facts": dict(sorted(facts.items())),
        "database": {"present": db.is_file(), "format": "DuckDB (not SQLite); not read by the pipeline"},
        "note": "Counts only. Identifiers, names and UPNs are deliberately not emitted.",
    }
