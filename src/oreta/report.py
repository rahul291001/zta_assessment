"""Assessment report (DOCX) for IT and security leadership.

Built ONLY from the redacted dashboard dataset. Organised around the Microsoft Zero Trust Assessment checks
themselves: for each failed check, its name, Microsoft's risk rating, the recommendation level, the user impact
of the fix, what was found, why it matters and Microsoft's remediation. By owner decision (2026-12-07) the report
holds only the Top 10 findings, each with one combined fix list, and never refers readers to the internal website.

By owner decision (2026-12-02) the report shows no scoring values or formula and no internal baseline control
identifiers or control counts. Ordering follows the assessment engine's approved ranking.
"""
from __future__ import annotations

import collections
import re
from pathlib import Path

TIER_LABEL = {"mandatory": "Required", "recommended": "Recommended", "advanced": "Optional (advanced hardening)"}
TIER_ORDER = ("mandatory", "recommended", "advanced")
RISK_COLOUR = {"High": "C00000", "Medium": "B45F06", "Low": "38761D"}
IMPACT_TEXT = {
    "High": "High: users are likely to notice the change. Plan communication and a pilot group.",
    "Medium": "Medium: some users may notice the change. Communicate before rollout.",
    "Low": "Low: little or no noticeable change for users.",
}
LICENCE_NAMES = {"EntraIDP1": "Microsoft Entra ID P1", "EntraIDP2": "Microsoft Entra ID P2",
                 "EntraWorkloadID": "Microsoft Entra Workload ID", "Intune": "Microsoft Intune"}
ACCENT, GREY, AMBER = "1F3864", "5F6670", "8A5A00"


# ----------------------------------------------------------------------------------------------- data
def ordered_findings(d: dict, view: str | None = None) -> list[dict]:
    """One entry per failing ZTA check, in the engine's ranking order (priority issues, then further
    confirmed deviations, then unconfirmed ones). A check shared by several controls appears once."""
    view = view or d["meta"]["primary_view"]
    v = d["prioritisation"][view]
    tests = {t["test_id"]: t for t in d["tests"]}
    ctl = {c["id"]: c for c in d["controls"]}
    sections = (("priority", v["top"]), ("further", [i for i in v["backup"] if i["confirmed"]]),
                ("unconfirmed", [i for i in v["backup"] if not i["confirmed"]]))
    out, seen = [], {}
    for section, issues in sections:
        for i in issues:
            recs = {r["control_id"]: r for r in i["recommendations"]}
            for cid in i["controls"]:
                for tid in i["control_tests"].get(cid, []):
                    tier = ctl.get(cid, {}).get("tier", "recommended")
                    if tid in seen:                       # keep the strongest recommendation level
                        e = seen[tid]
                        if TIER_ORDER.index(tier) < TIER_ORDER.index(e["tier"]):
                            e["tier"] = tier
                        continue
                    e = {"test": tests.get(tid, {"test_id": tid, "title": f"ZTA check {tid}"}), "issue": i,
                         "control": ctl.get(cid, {}), "rec": recs.get(cid), "section": section, "tier": tier,
                         "together": [x for x in i["test_ids"] if x != tid] if i.get("correlation") else []}
                    seen[tid] = e
                    out.append(e)
    return out


RATING_ORDER = ("High", "Medium", "Low")


def _highest(values) -> str | None:
    vals = [v for v in values if v in RATING_ORDER]
    return min(vals, key=RATING_ORDER.index) if vals else None


def display_title(issue: dict) -> str:
    """The finding title as the website shows it (mirrors dashboard model.displayTitle)."""
    prefix = "Deviations concentrated in one configuration object:"
    t = issue["title"]
    return t[len(prefix):].strip() if t.startswith(prefix) else t


def top_findings(d: dict, view: str | None = None) -> list[dict]:
    """Owner decision 2026-12-07: the report holds only the Top 10 priority findings, exactly as the website
    lists them. Each entry is one finding with the failing ZTA checks behind it (ranking order kept)."""
    view = view or d["meta"]["primary_view"]
    tests = {t["test_id"]: t for t in d["tests"]}
    ctl = {c["id"]: c for c in d["controls"]}
    out = []
    for i in d["prioritisation"][view]["top"]:
        recs = {r["control_id"]: r for r in i["recommendations"]}
        checks, seen = [], set()
        for cid in i["controls"]:
            for tid in i["control_tests"].get(cid, []):
                if tid in seen:
                    continue
                seen.add(tid)
                checks.append({"test": tests.get(tid, {"test_id": tid, "title": f"ZTA check {tid}"}), "issue": i,
                               "control": ctl.get(cid, {}), "rec": recs.get(cid),
                               "tier": ctl.get(cid, {}).get("tier", "recommended")})
        out.append({"issue": i, "checks": checks,
                    "tier": i.get("max_tier") if i.get("max_tier") in TIER_ORDER else
                    min((c["tier"] for c in checks), key=TIER_ORDER.index, default="recommended")})
    return out


def _why(e: dict) -> str:
    from .exports import why_it_matters
    return e["test"].get("zta_description") or why_it_matters(e["control"]) or ""


def _licence(e: dict) -> str:
    rec = e["rec"] or {}
    names = sorted({lp["product"] for lp in rec.get("licence_prerequisites", [])
                    if lp.get("test_id") == e["test"]["test_id"]})
    return "; ".join(names) or "Not stated by the assessment"


def _area(t: dict) -> str:
    pillar = ", ".join(t.get("pillar") or []) or "—"
    return f"{pillar} · {t['category']}" if t.get("category") else pillar


def _not_assessed_reason(t: dict) -> str | None:
    s, code = t.get("evidence_state"), (t.get("skip_reason") or "")
    if t.get("zta_status") == "Error":       # ZTA presents these as skipped: its data request failed
        return "Skipped: data could not be read during the assessment"
    if s == "not_assessed_licence":
        key = code.replace("NotLicensed", "")
        if not key or key == "NoCompatibleLicenseFound":
            return "Licence not available"
        return f"Licence not available: {LICENCE_NAMES.get(key, key)}"
    if s == "not_assessed_service_not_connected":
        svc = code.replace("NotConnected", "").removeprefix("To")
        return "Service not connected during the assessment" + (f" ({svc})" if svc and svc != "Service" else "")
    if s == "not_assessed_not_implemented":
        return "Check not yet available in this version of the assessment"
    if s == "not_assessed_other":
        return "Skipped by the assessment"
    if s == "unrecognised_status":
        return "Result status not recognised"
    if t.get("disposition") == "evidence_gap_unable":
        return "Result could not be confirmed (needs a closer look, access refused or value missing)"
    return None


# ----------------------------------------------------------------------------------------------- docx helpers
class _Doc:
    def __init__(self, d: dict):
        from docx import Document
        from docx.shared import Cm, Pt, RGBColor
        self.Pt, self.RGB = Pt, RGBColor
        self.doc = doc = Document()
        for s in doc.sections:
            s.left_margin = s.right_margin = Cm(2.2)
            s.top_margin = s.bottom_margin = Cm(2)
        normal = doc.styles["Normal"]
        normal.font.name, normal.font.size = "Calibri", Pt(10.5)
        for name, size in (("Title", 26), ("Heading 1", 16), ("Heading 2", 13), ("Heading 3", 11.5)):
            st = doc.styles[name]
            st.font.name, st.font.size, st.font.color.rgb = "Calibri", Pt(size), RGBColor.from_string(ACCENT)

    def para(self, text="", bold=False, italic=False, color=None, size=None, style=None, after=None):
        p = self.doc.add_paragraph(style=style)
        if text:
            r = p.add_run(text)
            r.bold, r.italic = bold, italic
            if color:
                r.font.color.rgb = self.RGB.from_string(color)
            if size:
                r.font.size = self.Pt(size)
        if after is not None:
            p.paragraph_format.space_after = self.Pt(after)
        return p

    def labelled(self, label: str, text: str):
        p = self.doc.add_paragraph()
        r = p.add_run(label + " ")
        r.bold = True
        r.font.color.rgb = self.RGB.from_string(ACCENT)
        p.add_run(text)
        return p

    @staticmethod
    def shade(cell, fill: str):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)
        cell._tc.get_or_add_tcPr().append(shd)

    def table(self, headers, rows, widths=None):
        from docx.shared import Cm
        t = self.doc.add_table(rows=1, cols=len(headers))
        t.style = "Table Grid"
        for c, h in zip(t.rows[0].cells, headers):
            c.text = ""
            r = c.paragraphs[0].add_run(h)
            r.bold, r.font.color.rgb = True, self.RGB.from_string("FFFFFF")
            self.shade(c, ACCENT)
        for row in rows:
            cells = t.add_row().cells
            for c, val in zip(cells, row):
                if isinstance(val, tuple):                   # (text, colour) for coloured, bold values
                    r = c.paragraphs[0].add_run(str(val[0]))
                    r.bold, r.font.color.rgb = True, self.RGB.from_string(val[1])
                else:
                    c.text = str(val)
        if widths:
            for row in t.rows:
                for c, w in zip(row.cells, widths):
                    c.width = Cm(w)
        self.para(after=2)
        return t

    def facts(self, rows):
        """Two-column key-facts table with a shaded label column."""
        from docx.shared import Cm
        t = self.doc.add_table(rows=0, cols=2)
        t.style = "Table Grid"
        for label, val in rows:
            a, b = t.add_row().cells
            a.text = ""
            ra = a.paragraphs[0].add_run(label)
            ra.bold = True
            self.shade(a, "EEF2F7")
            if isinstance(val, tuple):
                rb = b.paragraphs[0].add_run(str(val[0]))
                rb.bold, rb.font.color.rgb = True, self.RGB.from_string(val[1])
            else:
                b.text = str(val)
            a.width, b.width = Cm(4.6), Cm(12)
        self.para(after=2)

    def hyperlink(self, paragraph, url: str, text: str):
        from docx.opc.constants import RELATIONSHIP_TYPE as RT
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        r_id = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
        h = OxmlElement("w:hyperlink"); h.set(qn("r:id"), r_id)
        run = OxmlElement("w:r"); rpr = OxmlElement("w:rPr")
        col = OxmlElement("w:color"); col.set(qn("w:val"), "1757AC"); rpr.append(col)
        und = OxmlElement("w:u"); und.set(qn("w:val"), "single"); rpr.append(und)
        run.append(rpr)
        txt = OxmlElement("w:t"); txt.text = text; txt.set(qn("xml:space"), "preserve"); run.append(txt)
        h.append(run)
        paragraph._p.append(h)

    def footer(self, text: str):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        p = self.doc.sections[0].footer.paragraphs[0]
        r = p.add_run(text + "   ·   Page ")
        r.font.size, r.font.color.rgb = self.Pt(8), self.RGB.from_string(GREY)
        fld = OxmlElement("w:fldSimple"); fld.set(qn("w:instr"), "PAGE")
        fr = OxmlElement("w:r"); ft = OxmlElement("w:t"); ft.text = "1"; fr.append(ft); fld.append(fr)
        p._p.append(fld)


# ----------------------------------------------------------------------------------------------- report
def build(d: dict, path, view: str | None = None, labels: dict | None = None) -> None:
    from .exports import _run_date
    labels = labels or {}
    meta, o = d["meta"], d["overview"]
    view = view or meta["primary_view"]
    findings = ordered_findings(d, view)
    confirmed = [e for e in findings if e["section"] != "unconfirmed"]
    top10 = top_findings(d, view)
    v = d["prioritisation"][view]
    further_n = sum(1 for i in v["backup"] if i["confirmed"])
    unconfirmed_n = sum(1 for i in v["backup"] if not i["confirmed"])
    report_tests = [t for t in d["tests"] if t.get("zta_status") != "LogOnly"]
    completed = [t for t in report_tests if t["evidence_state"] in ("evaluated_pass", "evaluated_fail", "unable_to_determine")
                 and t.get("zta_status") != "Error"]
    gaps = collections.Counter(r for r in map(_not_assessed_reason, report_tests) if r)
    risk = collections.Counter(e["test"].get("zta_risk") or "Not rated" for e in confirmed)
    data_class = meta.get("data_class", "unclassified")
    run_date = str(meta.get("zta_executed_at") or "")[:10]

    w = _Doc(d)
    doc = w.doc
    doc.core_properties.title = "Zero Trust Assessment report"
    doc.core_properties.author = "Oreta"
    doc.core_properties.created = doc.core_properties.modified = _run_date(d)
    w.footer(f"Zero Trust Assessment report · {data_class.replace('_', ' ').title()} data · Contains security-sensitive information")

    # ------------------------------------------------------------------ cover
    doc.add_heading("Zero Trust Assessment Report", 0)
    w.para("Microsoft 365 and Microsoft Entra ID security findings", color=GREY, size=13, after=10)
    w.facts([("Organisation", labels.get("organisation") or "—"), ("Assessment", labels.get("assessment") or "—"),
             ("Assessment date", run_date or "—"),
             ("Source", f"Microsoft Zero Trust Assessment {meta.get('zta_version') or ''}".strip()),
             ("Data classification", data_class.replace("_", " ").title()),
             ("Prepared with", "Oreta: automated, offline analysis of the assessment export")])
    w.para(f"Data class: {data_class.replace('_', ' ').upper()}"
           + ("" if data_class == "customer" else " - not a customer deliverable"), bold=True,
           color=AMBER if data_class != "customer" else GREY)
    if "LIMITATION" in meta["redaction"]:
        w.para("Redaction is not complete for this export: names written as plain text inside assessment results "
               "may appear. Review the report before sharing (see About this report).", italic=True, color=AMBER)

    # ------------------------------------------------------------------ 1. executive summary
    doc.add_heading("1. Executive summary", 1)
    w.para(f"Microsoft's Zero Trust Assessment checked {len(report_tests)} security settings in this tenant"
           + (f" on {run_date}" if run_date else "") + f". {len(completed)} checks could be completed. "
           f"{len(confirmed)} of them found configuration that should be changed: "
           + ", ".join(f"{risk[k]} rated {k} risk" for k in ("High", "Medium", "Low") if risk[k])
           + (f", {risk['Not rated']} not rated" if risk["Not rated"] else "")
           + " by Microsoft." if confirmed else
           f"Microsoft's Zero Trust Assessment checked {len(report_tests)} security settings. "
           f"{len(completed)} checks could be completed, and none of them found a confirmed issue.")
    if top10:
        w.para(f"This report covers the top {len(top10)} priority findings, with Microsoft's steps to fix each one.")
        w.para("The most important actions are:", bold=True)
        for f in top10[:5]:
            w.para(f"{display_title(f['issue'])} ({_finding_risk(f) or 'not rated'} risk, "
                   f"{TIER_LABEL[f['tier']].split(' ')[0].lower()})", style="List Bullet")
    if gaps:
        lic = sum(n for r, n in gaps.items() if r.startswith("Licence"))
        svc = sum(n for r, n in gaps.items() if r.startswith("Service"))
        w.para(f"{sum(gaps.values())} checks could not be completed"
               + (f", mainly because of licensing ({lic}) and services that were not connected ({svc})" if lic or svc else "")
               + ". Those areas were not assessed and must not be read as secure (section 5).")
    w.para("How to read the ratings: Risk level is Microsoft's own rating of the weakness. Recommendation shows "
           "how fundamental the setting is: Required (its absence commonly enables account or tenant compromise), "
           "Recommended (standard hardening) or Optional (defence in depth or add-on products). User impact is "
           "Microsoft's rating of how noticeable the fix is for users.", italic=True, color=GREY)

    # ------------------------------------------------------------------ 2. at a glance
    doc.add_heading("2. Findings at a glance", 1)
    if top10:
        w.para(f"The top {len(top10)} priority findings, most important first.")
        w.table(["#", "Finding", "Risk", "Recommendation", "User impact", "ZTA checks"],
                [[n, display_title(f["issue"]), (_finding_risk(f) or "Not rated", RISK_COLOUR.get(_finding_risk(f), GREY)),
                  TIER_LABEL[f["tier"]].split(" (")[0], _highest(c["test"].get("user_impact") for c in f["checks"]) or "—",
                  len(f["checks"])]
                 for n, f in enumerate(top10, 1)], widths=[0.8, 7.6, 1.6, 2.6, 1.8, 2.0])
    else:
        w.para("No confirmed findings. See section 5 for what could not be assessed.")

    # ------------------------------------------------------------------ 3. detailed findings
    doc.add_heading("3. Detailed findings", 1)
    if top10:
        doc.add_heading("Top-priority findings", 2)
    for n, f in enumerate(top10, 1):
        _top_finding(w, n, f)
    if further_n:
        w.para(f"{further_n} further confirmed finding(s) ranked below the top {len(top10)} are not included in "
               "this report.", italic=True, color=GREY)

    # ------------------------------------------------------------------ 4. needs confirmation
    doc.add_heading("4. Results needing confirmation", 1)
    if unconfirmed_n:
        w.para(f"{unconfirmed_n} finding(s) rest only on weak evidence (for example, only externally owned "
               "applications were flagged). They are not presented as confirmed security failures and are not "
               "detailed in this report.")
    else:
        w.para("None. Every failed check in this report rests on confirmed evidence; weak evidence is never "
               "presented as confirmed security failures.")

    # ------------------------------------------------------------------ 5. not assessed
    doc.add_heading("5. What could not be assessed", 1)
    w.para("A check that did not run, or whose result could not be read, says nothing about the actual "
           "configuration. These areas are not assessed; they are not passes.")
    if gaps:
        w.table(["Reason", "Checks"], [[r, n] for r, n in gaps.most_common()], widths=[13, 3.7])
    by_area = collections.defaultdict(lambda: [0, 0, 0, 0])
    found_by_test = {e["test"]["test_id"] for e in confirmed}
    completed_ids = {t["test_id"] for t in completed}
    for t in report_tests:
        a = (t.get("pillar") or ["Other"])[0]
        by_area[a][0] += 1
        by_area[a][1] += t["test_id"] in completed_ids
        by_area[a][2] += t["test_id"] in found_by_test
        by_area[a][3] += _not_assessed_reason(t) is not None
    w.para("Coverage by Zero Trust area:", bold=True)
    w.table(["Area", "Checks", "Completed", "Findings", "Not assessed"],
            [[a, *v] for a, v in sorted(by_area.items(), key=lambda kv: -kv[1][0])], widths=[5, 2.6, 3, 2.6, 3.5])
    w.para("To assess these areas, re-run the Zero Trust Assessment with the missing licences, connected services "
           "and sufficient read permissions.", italic=True, color=GREY)
    if d.get("compatibility") and [x for x in d["compatibility"]["warnings"] if x["code"] != "redaction_incomplete"]:
        w.para("Notes on the assessment export:", bold=True)
        for x in d["compatibility"]["warnings"]:
            if x["code"] != "redaction_incomplete":
                w.para(x["message"], style="List Bullet")

    # ------------------------------------------------------------------ 6. about
    doc.add_heading("6. About this report", 1)
    w.labelled("Scope.", "This report analyses one export of the Microsoft Zero Trust Assessment. Oreta works "
               "offline from that export only: it did not connect to the tenant and changed nothing.")
    w.labelled("How findings are ordered.", "Findings follow an approved prioritisation that considers Microsoft's "
               "risk rating, how fundamental the setting is and how fully it deviates. Findings whose evidence is "
               "weak or whose licence availability is uncertain are placed lower.")
    w.labelled("Sources.", "Finding names, risk ratings, user-impact ratings, descriptions, remediation steps and "
               "links are Microsoft's own, taken from the assessment export. Every finding cites its ZTA check ID.")
    w.labelled("Baseline.", f"Compared with {meta.get('baseline_name') or 'Oreta baseline'}, version "
               f"{meta['catalogue_version']}.")
    w.labelled("Redaction.", meta["redaction"])
    w.para("Method status: the assessment method (baseline, prioritisation and correlation rules) is approved with "
           "conditions by the product owner; production readiness of the tool has not been established.",
           italic=True, color=GREY)
    w.para(f"Reference: Microsoft Zero Trust Assessment {meta.get('zta_version')} · Oreta {meta['pipeline_version']} "
           f"· result fingerprint {d['output_hash'][:16]}", italic=True, color=GREY, size=8.5)
    doc.save(path)


def _finding_risk(f: dict) -> str | None:
    return _highest(c["test"].get("zta_risk") for c in f["checks"])


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\[(])")
_MD_LINK_NESTED = re.compile(r"\[((?:[^\[\]]|\[[^\]]*\])*)\]\((?:https?://[^)\s]+)\)")   # link text may hold [token]
MAX_BULLETS = 8


def _first_sentence(text: str | None, limit: int = 220) -> str:
    """First sentence of Microsoft's text, markdown removed, kept short for the report."""
    from .recommendations import plain
    lines = [ln.strip() for ln in (text or "").splitlines()]
    body = next((ln for ln in lines if ln and not ln.startswith(("#", "|", "---"))), "")
    s = plain(_MD_LINK_NESTED.sub(r"\1", body))
    s = _SENTENCE_END.split(s, 1)[0].strip()
    if len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return s


def _found(c: dict) -> str:
    t, rec = c["test"], c["rec"] or {}
    r = next((o["result"] for o in rec.get("observed_state", []) if o["test_id"] == t["test_id"]), None) \
        or t.get("result")
    s = _first_sentence(r)
    return s if s and not s.startswith("[ZTA result text withheld") else f"Not met: {t['title']}"


def _own_actions(c: dict) -> list[dict]:
    rec = c["rec"] or {}
    return [a for a in rec.get("actions", []) if a.get("from_test") == c["test"]["test_id"]] or rec.get("actions", [])


def _recommend(c: dict) -> dict | None:
    """The check's first actionable Microsoft step (skips steps that are only an article title question)."""
    acts = _own_actions(c)
    return next((a for a in acts if not a["step"].rstrip().endswith("?")), acts[0] if acts else None)


def _top_finding(w: _Doc, n: int, f: dict) -> None:
    """One Top 10 finding in consultant style (owner request 2026-12-07): What we found / What we recommend as
    short bullets (one per check), ONE Microsoft guidance link, and an Effort / User impact footer."""
    checks, issue = f["checks"], f["issue"]
    risk = _finding_risk(f)
    impact = _highest(c["test"].get("user_impact") for c in checks)
    effort = _highest(c["test"].get("effort") for c in checks)
    licences = sorted({x for c in checks for x in _licence(c).split("; ") if x != "Not stated by the assessment"})
    w.doc.add_heading(f"{n}. {display_title(issue)}", 3)
    # highest-risk checks first, so a long grouped finding shows what matters most within the bullet cap
    by_risk = sorted(checks, key=lambda c: RATING_ORDER.index(c["test"].get("zta_risk"))
                     if c["test"].get("zta_risk") in RATING_ORDER else len(RATING_ORDER))

    def bullets(items: list[str]) -> None:
        items = list(dict.fromkeys(i for i in items if i))
        for s in items[:MAX_BULLETS]:
            w.para(s, style="List Bullet", after=1)
        if len(items) > MAX_BULLETS:
            w.para(f"+ {len(items) - MAX_BULLETS} more of lower or equal risk.", italic=True, color=GREY, after=1)

    w.para("What we found", bold=True, color=ACCENT, after=2)
    bullets([_found(c) for c in by_risk])

    recs = [(c, _recommend(c)) for c in by_risk]
    w.para("What we recommend", bold=True, color=ACCENT, after=2)
    shown = [_first_sentence(a["step"]) for _, a in recs if a]
    bullets(shown)
    if not any(shown):
        w.para("The assessment gives no remediation step for this finding.", style="List Bullet", after=1)
    # ONE guidance link per finding: the Microsoft Learn reference whose title best matches the finding
    title_words = set(re.findall(r"[a-z]{4,}", display_title(issue).lower()))
    refs = list({r["url"]: r for c in by_risk for a in _own_actions(c) for r in a.get("references", [])}.values())
    ref = max(refs, key=lambda r: len(title_words & set(re.findall(r"[a-z]{4,}", (r.get("text") or "").lower()))),
              default=None)
    if ref:
        p = w.labelled("Microsoft guidance:", "")
        w.hyperlink(p, ref["url"], ref.get("text") or "Microsoft Learn")

    p = w.doc.add_paragraph()
    for k, (label, val, colour) in enumerate((("Risk:", risk or "Not rated", RISK_COLOUR.get(risk)),
                                              ("Effort:", effort or "Not rated", None),
                                              ("User impact:", impact or "Not rated", None))):
        r = p.add_run(("     " if k else "") + label + " ")
        r.bold, r.font.color.rgb = True, w.RGB.from_string(ACCENT)
        r = p.add_run(val)
        if colour:
            r.bold, r.font.color.rgb = True, w.RGB.from_string(colour)
    w.para(f"{TIER_LABEL[f['tier']].split(' (')[0]} · Licence: {'; '.join(licences) or 'not stated'} · "
           f"ZTA checks: {', '.join(c['test']['test_id'] for c in checks) or '—'}", color=GREY, size=8.5)
    notes = [cv["text"] for c in checks for cv in (c["rec"] or {}).get("caveats", [])
             if cv.get("test_id") in (c["test"]["test_id"], None) and cv.get("text")]
    # the licence-uncertainty caveat recurs per control with small wording differences: state it once, plainly
    lic_notes = [x for x in notes if "Licence status cannot be confirmed" in x]
    notes = list(dict.fromkeys(x for x in notes if x not in lic_notes))
    if lic_notes:
        notes.append("Some of these settings need the licences listed above. The assessment could not confirm that "
                     "the tenant has them; check licensing before planning the change.")
    for note in notes:
        w.para("Note: " + note, italic=True, color=AMBER)
