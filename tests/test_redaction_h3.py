"""Review R1 / H3: redaction covers user, device and group identifiers - including names embedded in ZTA
results - consistently across the dashboard and every shareable export, and fails safe when the identity
export is missing. Evidence traceability (test IDs, source indexes, statuses) is preserved."""
from __future__ import annotations

import json
import shutil
import zipfile

import pytest

from oreta.pipeline import run
from oreta.redact import WITHHELD, Redactor

from .fixtures.synthetic.make_export import write

PERSON, DEVICE, GROUP = "Synthetic Alice Admin", "FAB-LAPTOP-0042", "Fabrikam Finance Approvers"


def shareable_text(out) -> str:
    report = out / "report"
    blob = (report / "dashboard.json").read_text(encoding="utf-8")
    for p in (report / "exports").iterdir():
        if p.suffix in (".docx", ".xlsx"):
            with zipfile.ZipFile(p) as zf:
                blob += " ".join(zf.read(n).decode("utf-8", "ignore") for n in zf.namelist() if n.endswith(".xml"))
        else:
            blob += p.read_text(encoding="utf-8-sig")
    return blob


def export_with_identities(tmp_path, keep_user=True):
    root = write(tmp_path / "in")
    exp = root / "zt-export"
    rp = exp / "assessment-output.json"
    rep = json.loads(rp.read_text(encoding="utf-8-sig"))
    t = next(x for x in rep["Tests"] if str(x["TestId"]) == "21787")
    t["TestResult"] = (f"\r\nNon-privileged users ({PERSON}) can create tenants; device {DEVICE} and group {GROUP} "
                       "are affected.\r\n")
    rp.write_text(json.dumps(rep), encoding="utf-8")
    (exp / "Device").mkdir()
    (exp / "Device" / "Device-0.json").write_text(json.dumps({"value": [{"displayName": DEVICE}]}))
    (exp / "Group").mkdir()
    (exp / "Group" / "Group-0.json").write_text(json.dumps({"value": [{"displayName": GROUP, "mail": "finapp@fabrikam-synthetic.example"}]}))
    if not keep_user:
        shutil.rmtree(exp / "User")
    return root


def test_user_device_group_names_redacted_everywhere(tmp_path):
    run(export_with_identities(tmp_path), tmp_path / "out")
    blob = shareable_text(tmp_path / "out")
    for secret in (PERSON, DEVICE, GROUP, "fabrikam-synthetic.example", "Fabrikam Payroll Connector"):
        assert secret.casefold() not in blob.casefold(), secret
    d = json.loads((tmp_path / "out" / "report" / "dashboard.json").read_text(encoding="utf-8"))
    row = next(t for t in d["tests"] if t["test_id"] == "21787")
    assert "[user-" in row["result"] and "[device-" in row["result"] and "[group-" in row["result"]
    assert row["source"]["index"] is not None                                     # traceability kept


def test_same_token_in_dashboard_and_exports(tmp_path):
    run(export_with_identities(tmp_path), tmp_path / "out")
    d = json.loads((tmp_path / "out" / "report" / "dashboard.json").read_text(encoding="utf-8"))
    token = next(t for t in d["tests"] if t["test_id"] == "21787")["result"].split("[device-")[1].split("]")[0]
    csv = (tmp_path / "out" / "report" / "exports" / "findings_all.csv").read_text(encoding="utf-8-sig")
    assert f"[device-{token}]" in csv


def test_missing_user_export_withholds_result_text_and_warns(tmp_path):
    run(export_with_identities(tmp_path, keep_user=False), tmp_path / "out")
    blob = shareable_text(tmp_path / "out")
    assert PERSON not in blob
    compat = json.loads((tmp_path / "out" / "compatibility.json").read_text(encoding="utf-8"))
    assert "redaction_degraded" in {w["code"] for w in compat["warnings"]}
    assert compat["redaction"]["zta_result_text_withheld"] is True
    d = json.loads((tmp_path / "out" / "report" / "dashboard.json").read_text(encoding="utf-8"))
    rows = {t["test_id"]: t for t in d["tests"]}
    assert rows["21787"]["result"] == WITHHELD
    assert rows["21787"]["zta_status"] == "Failed" and rows["21787"]["disposition"]   # classification stays
    internal = json.loads((tmp_path / "out" / "findings_normalised.json").read_text(encoding="utf-8"))
    assert any(PERSON in (f["technical_evidence"]["raw"] or "") for f in internal)     # raw evidence preserved internally


@pytest.mark.parametrize("text,leak", [
    ("Owner: [Jane Q Unknown](https://entra.microsoft.com/#view/Microsoft_AAD_UsersAndTenants/UserProfileMenuBlade/~/overview/userId/1b2c)", "Jane Q Unknown"),
    ("See [KIOSK-77](https://intune.microsoft.com/#view/Microsoft_Intune_Devices/DeviceDetailsMenuBlade/~/overview/deviceId/9f)", "KIOSK-77"),
    ("Group [Secret Ops](https://entra.microsoft.com/#view/Microsoft_AAD_IAM/GroupDetailsMenuBlade/~/Overview/groupId/aa)", "Secret Ops"),
    ("| User | Role |\n| :- | :- |\n| Jane Q Unknown | Global Administrator |", "Jane Q Unknown"),
    ("| Device name | OS |\n| --- | --- |\n| KIOSK-77 | Windows |", "KIOSK-77"),
    ("Object 3f2504e0-4f89-11d3-9a0c-0305e82c3301 changed", "3f2504e0-4f89-11d3-9a0c-0305e82c3301"),
    ("Contact jane.unknown@contoso.example", "jane.unknown@contoso.example"),
])
def test_structural_redaction_without_any_entity_export(text, leak):
    assert leak not in Redactor({}).text(text)


def test_settings_links_and_role_names_are_not_mistaken_for_identities():
    r = Redactor({})
    s = "[Users can register applications](https://entra.microsoft.com/#view/Microsoft_AAD_UsersAndTenants/UserManagementMenuBlade/~/UserSettings)"
    assert r.text(s) == s
    t = "| Role | Count |\n| :- | :- |\n| Global Administrator | 1 |"
    assert r.text(t) == t
