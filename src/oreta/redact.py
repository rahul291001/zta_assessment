"""Redaction of tenant identifiers for SHAREABLE outputs (dashboard data, exports, reports).

Three layers (review R1, H3):
1. Entity terms - names/identifiers from every identity export present: report header, User, UserRegistrationDetails,
   SignIn, Device, Group, customer-owned ServicePrincipal, Application, agent identities; domains from UPNs.
2. Structural redaction, independent of entity exports - markdown links to user/device/group portal blades, cells
   under identity columns of markdown tables, object GUIDs, e-mail addresses / UPNs, *.onmicrosoft.com names.
3. Fail-safe - if the User export is missing although the tenant has users, free-text ZTA result content
   (``evidence``) is WITHHELD from shareable outputs instead of risking disclosure; test IDs, statuses and
   classifications stay, so evidence traceability is preserved.
The term map lives in memory only and is never written. Matching is word-bounded; single all-lowercase
display names identify nobody and are skipped (D-018). Token numbering is stable per run.
"""
from __future__ import annotations

import re
from typing import Any

from .discovery import ExportBundle
from .fsutil import host_allowed
from .jsonio import read_json

EMAIL = re.compile(r"\b[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
ONMICROSOFT = re.compile(r"\b[A-Za-z0-9-]+\.onmicrosoft\.com\b", re.I)
GUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
OBJECT_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]*)\)")
# object-DETAIL blades only: settings/list blades (e.g. UserManagementMenuBlade/~/UserSettings) are not identities
OBJECT_KIND = (
    ("user", re.compile(r"UserProfileMenuBlade|UserDetailsMenuBlade|/userId/", re.I)),
    ("device", re.compile(r"DeviceDetailsMenuBlade|DeviceDetails\.|/deviceId/", re.I)),
    ("group", re.compile(r"GroupDetailsMenuBlade|GroupDetails\.|/groupId/", re.I)),
)
IDENTITY_COLUMN = re.compile(
    r"^(users?|display ?name|user ?display ?name|user ?principal ?name|upn|owners?|members?|devices?|device ?name|"
    r"groups?|group ?name|account|sponsors?|manager|e-?mail|mail|assigned ?to|principal)$", re.I)
TABLE_SEP = re.compile(r"^\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
WITHHELD = "[ZTA result text withheld: identity export missing, redaction cannot be guaranteed]"
# Microsoft's own sites. A tenant whose user list contains e.g. a @microsoft.com guest made "microsoft.com" a
# redaction term, which rewrote every Microsoft link (learn.[domain-n]/...) and broke them. Public documentation
# pages carry no tenant data, so their whole URL is kept; for portal links only the host name is kept and the
# path is still redacted (a portal path naming a tenant object must stay redacted).
DOC_HOSTS = ("learn.microsoft.com",)
MS_HOSTS = DOC_HOSTS + ("entra.microsoft.com", "portal.azure.com", "intune.microsoft.com", "admin.microsoft.com",
                        "security.microsoft.com", "purview.microsoft.com", "compliance.microsoft.com")
URL = re.compile(r"https?://[^\s)\]\"'<>]+")
# Fields holding a fixed vocabulary, an identifier or Oreta's own catalogue values: never tenant data. Found
# 2026-12-09: a tenant user named "Error" turned ZTA status "Error" into "[user-n]". Free text stays redacted.
VOCABULARY_KEYS = frozenset({
    "zta_status", "assessment_status", "test_status", "evidence_state", "disposition", "tier", "max_tier", "pillar",
    "domain", "control_result", "assurance", "outcome", "evidence_basis", "applicability", "applicability_reason_code",
    "skip_reason", "zta_risk", "user_impact", "effort", "original_severity", "minimum_license", "technologies",
    "role", "test_id", "test_ids", "issue_id", "category", "home", "evidence_status", "data_class",
})


def is_identifying(name: str) -> bool:
    """A display name worth redacting. A single all-lowercase word (e.g. a service account
    called 'accounts') identifies nobody and would corrupt ordinary prose if replaced."""
    name = name.strip()
    if len(name) < 3:
        return False
    return not re.fullmatch(r"[a-z]+", name)


def _object_link(m: re.Match) -> str:
    for kind, pat in OBJECT_KIND:
        if pat.search(m.group(2)):
            return f"[{kind}]"
    return m.group(0)


def _redact_tables(s: str) -> str:
    """Blank cells under identity columns of markdown tables (structural; no entity export needed)."""
    if "|" not in s or "\n" not in s:
        return s
    lines = s.split("\n")
    out, cols = [], None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if "|" in stripped and i + 1 < len(lines) and TABLE_SEP.match(lines[i + 1].strip()):
            headers = [c.strip().strip("*") for c in stripped.strip("|").split("|")]
            cols = {k for k, h in enumerate(headers) if IDENTITY_COLUMN.match(h)}
            out.append(line)
            continue
        if cols and "|" in stripped and not TABLE_SEP.match(stripped):
            cells = stripped.strip("|").split("|")
            cells = [(" [redacted] " if k in cols and c.strip() not in ("", "-", "—") else c) for k, c in enumerate(cells)]
            out.append("|" + "|".join(cells) + "|")
            continue
        if "|" not in stripped:
            cols = None
        out.append(line)
    return "\n".join(out)


class Redactor:
    def __init__(self, terms: dict[str, str], skipped: int = 0, coverage: dict | None = None,
                 withhold_evidence: bool = False):
        # longest first so "Jane Doe Admin" is replaced before "Jane Doe"
        self._terms = sorted(((k, v) for k, v in terms.items() if k and len(k) >= 3),
                             key=lambda kv: (-len(kv[0]), kv[0]))
        # word-bounded: a short name never matches inside another word
        self._pattern = (re.compile(r"(?<![\w])(?:" + "|".join(re.escape(k) for k, _ in self._terms) + r")(?![\w])",
                                    re.I) if self._terms else None)
        self._lookup = {k.casefold(): v for k, v in self._terms}
        self.skipped_generic_names = skipped
        self.coverage = coverage or {}
        self.withhold_evidence = withhold_evidence

    @property
    def size(self) -> int:
        return len(self._terms)

    def text(self, s: str | None) -> str | None:
        if not s:
            return s
        s = OBJECT_LINK.sub(_object_link, s)
        s = _redact_tables(s)
        s = EMAIL.sub("[email]", s)
        s = ONMICROSOFT.sub("[tenant-domain]", s)
        s = GUID.sub("[object-id]", s)
        if self._pattern:
            s = self._terms_outside_ms_urls(s)
        return s

    def _sub_terms(self, s: str) -> str:
        return self._pattern.sub(lambda m: self._lookup[m.group(0).casefold()], s)

    def _terms_outside_ms_urls(self, s: str) -> str:
        """Term redaction, except Microsoft documentation URLs (kept whole) and Microsoft portal host names."""
        out, pos = [], 0
        for m in URL.finditer(s):
            url = m.group(0)
            if not host_allowed(url, MS_HOSTS):
                continue
            out.append(self._sub_terms(s[pos:m.start()]))
            if host_allowed(url, DOC_HOSTS):
                out.append(url)
            else:
                head = re.match(r"https://[^/?#]+", url).group(0)
                out.append(head + self._sub_terms(url[len(head):]))
            pos = m.end()
        out.append(self._sub_terms(s[pos:]))
        return "".join(out)

    def evidence(self, s: str | None) -> str | None:
        """Free text quoted from a ZTA result. Withheld entirely when redaction cannot be guaranteed."""
        if not s:
            return s
        return WITHHELD if self.withhold_evidence else self.text(s)

    def obj(self, o: Any) -> Any:
        if isinstance(o, str):
            return self.text(o)
        if isinstance(o, list):
            return [self.obj(x) for x in o]
        if isinstance(o, dict):
            return {k: (v if k in VOCABULARY_KEYS else self.obj(v)) for k, v in o.items()}
        return o


def _names(records: list[dict], *fields: str) -> list[str]:
    return sorted({str(r.get(f) or "").strip() for r in records for f in fields} - {""})


def build_redactor(bundle: ExportBundle) -> Redactor:
    rep = bundle.report
    terms: dict[str, str] = {}
    for key, token in (("TenantId", "[tenant-id]"), ("TenantName", "[tenant]"), ("Account", "[account]")):
        v = rep.get(key)
        if v:
            terms[str(v)] = token
    domains: set[str] = set()
    if rep.get("Domain"):
        domains.add(str(rep["Domain"]))
    coverage: dict[str, int | None] = {}

    def entity(name: str) -> list[dict]:
        recs = _records(bundle, name)
        coverage[name] = len(recs) if (bundle.export_dir / name).is_dir() else None
        return recs

    users = entity("User")
    all_names = _names(users, "displayName")
    names = [n for n in all_names if is_identifying(n)]
    upns = sorted(set(_names(users, "userPrincipalName")) | {m for m in _names(users, "mail") if "@" in m})
    for upn in upns:
        if "@" in upn:
            domains.add(upn.split("@", 1)[1])
    for i, upn in enumerate(upns, 1):
        terms[upn] = f"[upn-{i}]"
    for i, n in enumerate(names, 1):
        terms[n] = f"[user-{i}]"
    tenant_id = str(rep.get("TenantId") or "").lower()
    own_sps = sorted({str(s.get("displayName") or "").strip() for s in entity("ServicePrincipal")
                      if tenant_id and str(s.get("appOwnerOrganizationId") or "").lower() == tenant_id} - {""})
    for i, n in enumerate(own_sps, 1):
        terms[n] = f"[app-{i}]"
    for i, d in enumerate(sorted(domains, key=str.casefold), 1):
        if not d.lower().endswith(".onmicrosoft.com"):
            terms[d] = f"[domain-{i}]"

    # Additional identity sources (H3). New prefixes keep the established token numbering stable.
    extra = [("person", ("UserRegistrationDetails", "SignIn"), ("userDisplayName",)),
             ("upn", ("UserRegistrationDetails", "SignIn"), ("userPrincipalName",)),
             ("device", ("Device",), ("displayName",)),
             ("group", ("Group",), ("displayName", "mail", "mailNickname")),
             ("app", ("Application",), ("displayName",)),
             ("agent", ("AgentIdentity", "AgentIdentityBlueprint", "AgentIdentityBlueprintPrincipal"), ("displayName",))]
    counters: dict[str, int] = {"upn": len(upns), "app": len(own_sps)}
    for prefix, entities, fields in extra:
        found = sorted({n for e in entities for n in _names(entity(e), *fields)} - set(terms))
        for n in found:
            if prefix not in ("upn",) and not is_identifying(n):
                continue
            counters[prefix] = counters.get(prefix, 0) + 1
            terms[n] = f"[{prefix}-{counters[prefix]}]"
    overview = (rep.get("TenantInfo") or {}).get("TenantOverview") or {}
    user_count = overview.get("UserCount")
    withhold = coverage.get("User") is None and user_count != 0
    # Owner decision 2026-11-28 (R1-residual deferred): result text is NOT withheld when only the Group or
    # Device inventory is missing, but the limitation is disclosed and complete redaction is never claimed.
    # A missing inventory counts unless the tenant overview says there are none of those objects.
    free_text_gaps = [{"entity": e, "objects_in_tenant": overview.get(k)}
                      for e, k in (("Group", "GroupCount"), ("Device", "DeviceCount"))
                      if coverage.get(e) is None and overview.get(k) != 0]
    cov = {"entity_exports": {k: v for k, v in sorted(coverage.items())},
           "structural": ["portal object links", "identity table columns", "object GUIDs", "e-mail/UPN", "onmicrosoft names"],
           "zta_result_text_withheld": withhold,
           "free_text_limitations": free_text_gaps,
           "complete": not withhold and not free_text_gaps,
           "terms": len(terms), "skipped_generic_names": len(all_names) - len(names)}
    return Redactor(terms, skipped=len(all_names) - len(names), coverage=cov, withhold_evidence=withhold)


def disclosure(coverage: dict) -> str:
    """Plain statement of redaction scope for every shareable output (never claims more than was done)."""
    base = ("Tenant identifiers (tenant, domains, user names, UPNs, customer app names and any user, device, group, "
            "app or agent names found in the export's inventories) are replaced by tokens; portal object links, "
            "identity table columns, object IDs and e-mail addresses are redacted structurally.")
    if coverage.get("zta_result_text_withheld"):
        base += " ZTA free-text results are withheld because the User inventory is missing."
    gaps = [g["entity"].lower() for g in coverage.get("free_text_limitations") or []]
    if gaps:
        names = " and ".join(gaps)
        base += (f" LIMITATION: this export has no {names} inventory, so {names} names written as plain text inside "
                 f"ZTA results may remain unredacted. Redaction is not complete; review before sharing.")
    return base


def _records(bundle: ExportBundle, entity: str) -> list[dict]:
    d = bundle.export_dir / entity
    out: list[dict] = []
    if not d.is_dir():
        return out
    for p in sorted(d.glob(f"{entity}-*.json")):
        if p.name.endswith("-model.json"):
            continue
        try:
            obj = read_json(p)
        except ValueError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("value"), list):
            out += [r for r in obj["value"] if isinstance(r, dict)]
    return out
