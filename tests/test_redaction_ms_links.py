"""Redaction must not break Microsoft's own links (found 2026-12-07: a tenant whose user list held a
@microsoft.com address turned every Microsoft Learn link into learn.[domain-n]/..., and a user named like
'Security' rewrote documentation paths). Tenant names elsewhere, and in portal paths, are still redacted."""
from oreta.redact import Redactor


def _red():
    return Redactor({"microsoft.com": "[domain-1]", "Security": "[user-1]", "Contoso Admin": "[user-2]"})


def test_learn_links_kept_whole():
    url = "https://learn.microsoft.com/entra/identity/role-based-access-control/security-emergency-access"
    assert _red().text(f"See [Emergency access]({url}).") == f"See [Emergency access]({url})."
    assert _red().text(url) == url


def test_portal_host_kept_but_path_redacted():
    r = _red()
    url = "https://entra.microsoft.com/#view/Microsoft_AAD_IAM/AuthenticationMethodsMenuBlade"
    assert r.text(url) == url
    assert r.text("https://entra.microsoft.com/#search/Security") == "https://entra.microsoft.com/#search/[user-1]"


def test_vocabulary_fields_never_redacted_but_free_text_is():
    """Found 2026-12-09: a tenant user named "Error" turned ZTA status "Error" into "[user-n]"."""
    r = Redactor({"Error": "[user-9]"})
    out = r.obj({"zta_status": "Error", "assessment_status": "Error", "result": "Error reported by Error"})
    assert out["zta_status"] == "Error" and out["assessment_status"] == "Error"
    assert out["result"] == "[user-9] reported by [user-9]"


def test_terms_outside_microsoft_urls_still_redacted():
    r = _red()
    s = "Mail from jane at microsoft.com; Contoso Admin owns https://learn.microsoft.com/a and https://example.com/Security"
    out = r.text(s)
    assert "microsoft.com;" not in out and "[domain-1];" in out and "[user-2] owns" in out
    assert "https://learn.microsoft.com/a" in out and "https://example.com/[user-1]" in out
