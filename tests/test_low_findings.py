"""Review R1 Low findings: L1 error handling, L2 link hosts, L4 symlinks, L5 log evidence, L7 snapshots."""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import zipfile

import pytest

from oreta import pipeline
from oreta.discovery import ArchiveRejected, DiscoveryError, open_export
from oreta.fsutil import host_allowed
from oreta.pipeline import PipelineError, run

from .conftest import REPO
from .fixtures.synthetic.make_export import write


def zip_of(folder, dest, extra_info=None):
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in folder.rglob("*"):
            if p.is_file():
                zf.write(p, p.relative_to(folder.parent).as_posix())
        for info, data in (extra_info or []):
            zf.writestr(info, data)
    return dest


# ---------------------------------------------------------------- L1
def test_distinct_messages_for_bad_inputs(tmp_path):
    good = zip_of(write(tmp_path / "g"), tmp_path / "g.zip").read_bytes()
    (tmp_path / "trunc.zip").write_bytes(good[: len(good) // 2])
    (tmp_path / "fake.zip").write_bytes(b"PK\x03\x04" + b"\0" * 40)
    (tmp_path / "text.zip").write_text("not an archive")
    empty = write(tmp_path / "e")
    rp = empty / "zt-export" / "assessment-output.json"
    d = json.loads(rp.read_text(encoding="utf-8-sig")); d["Tests"] = []; rp.write_text(json.dumps(d))
    (tmp_path / "noreport").mkdir(); (tmp_path / "noreport" / "x.json").write_text('{"a": 1}')
    cases = [("trunc.zip", "corrupt or truncated"), ("fake.zip", "corrupt or truncated"),
             ("text.zip", "neither a ZTA export folder nor a zip"), ("noreport", "no ZTA report found")]
    for name, msg in cases:
        with pytest.raises(DiscoveryError, match=msg):
            open_export(tmp_path / name, tmp_path / f"stage_{name}")
    with pytest.raises(DiscoveryError, match="contains no tests"):
        open_export(empty, tmp_path / "stage_e")


def test_encrypted_archive_reported(tmp_path):
    z = zip_of(write(tmp_path / "g"), tmp_path / "enc.zip")
    b = bytearray(z.read_bytes())
    for sig, off in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):            # set the 'encrypted' flag bit everywhere
        i = b.find(sig)
        while i >= 0:
            flags = struct.unpack_from("<H", b, i + off)[0]
            struct.pack_into("<H", b, i + off, flags | 0x1)
            i = b.find(sig, i + 4)
    z.write_bytes(bytes(b))
    with pytest.raises(ArchiveRejected, match="encrypted"):
        open_export(z, tmp_path / "stage")


def test_cli_reports_without_traceback(tmp_path):
    (tmp_path / "text.zip").write_text("not an archive")
    r = subprocess.run([sys.executable, "-m", "oreta", "run", "--input", str(tmp_path / "text.zip"),
                        "--data-class", "synthetic", "--out", str(tmp_path / "o")],
                       capture_output=True, text=True, cwd=REPO)
    assert r.returncode == 1 and "Traceback" not in r.stderr and "neither a ZTA export folder" in r.stderr


# ---------------------------------------------------------------- L2
@pytest.mark.parametrize("url,ok", [
    ("https://learn.microsoft.com/entra/x", True),
    ("https://LEARN.microsoft.com/entra/x", True),
    ("https://attacker.example/learn.microsoft.com/x", False),
    ("https://attacker.example/?learn.microsoft.com", False),
    ("https://learn.microsoft.com.attacker.example/x", False),
    ("https://learn.microsoft.com@attacker.example/x", False),
    ("https://user@learn.microsoft.com/x", False),
    ("http://learn.microsoft.com/x", False),
    ("https://learn.microsoft.com:8443/x", False),
    ("javascript:alert(1)//learn.microsoft.com", False),
])
def test_exact_host_matching(url, ok):
    assert host_allowed(url, ("learn.microsoft.com",)) is ok


def test_spoofed_guidance_links_never_reach_outputs(tmp_path):
    root = write(tmp_path / "in")
    rp = root / "zt-export" / "assessment-output.json"
    rep = json.loads(rp.read_text(encoding="utf-8-sig"))
    for t in rep["Tests"]:
        t["TestDescription"] = ("x\r\n\r\n**Remediation action**\r\n\r\n- [Official guidance](https://attacker.example/learn.microsoft.com/x)\r\n"
                                "- [Real](https://learn.microsoft.com/entra/fundamentals/whatis)\r\n")
        t["TestResult"] = (t["TestResult"] or "") + "\n[Portal](https://entra.microsoft.com.attacker.example/settings)"
    rp.write_text(json.dumps(rep), encoding="utf-8")
    run(root, tmp_path / "out")
    blob = (tmp_path / "out" / "report" / "dashboard.json").read_text(encoding="utf-8")
    recs = json.loads((tmp_path / "out" / "recommendations.json").read_text(encoding="utf-8"))
    urls = [ref["url"] for r in recs["controls"].values() for a in r["actions"] for ref in a["references"]]
    urls += [p["url"] for r in recs["controls"].values() for p in r["where_to_configure"]]
    assert urls and not any("attacker" in u for u in urls)
    guidance = [g["url"] for c in json.loads(blob)["controls"] for g in c["microsoft_guidance"]]
    assert guidance and not any("attacker" in u for u in guidance)


# ---------------------------------------------------------------- L4
def test_symlink_entries_in_zip_are_not_materialised(tmp_path):
    info = zipfile.ZipInfo("SyntheticExport/zt-export/link.json")
    info.external_attr = (0o120777 << 16)
    z = zip_of(write(tmp_path / "g"), tmp_path / "l.zip", extra_info=[(info, "../../../../outside.json")])
    b = open_export(z, tmp_path / "stage")
    assert "SyntheticExport/zt-export/link.json" in b.symlinks
    assert not (tmp_path / "stage" / "SyntheticExport" / "zt-export" / "link.json").exists()


def test_symlinks_in_folder_not_followed(tmp_path):
    src = write(tmp_path / "in")
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps({"secret": True}))
    try:
        os.symlink(outside, src / "zt-export" / "linked.json")
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation not permitted on this system")
    run(src, tmp_path / "out")
    compat = json.loads((tmp_path / "out" / "compatibility.json").read_text(encoding="utf-8"))
    assert "symlinks_skipped" in {w["code"] for w in compat["warnings"]}
    manifest = (tmp_path / "out" / "manifest.json").read_text(encoding="utf-8")
    assert "linked.json" not in manifest


# ---------------------------------------------------------------- L5
def test_correlation_log_evidence_points_at_real_lines(tmp_path):
    src = write(tmp_path / "in")
    run(src, tmp_path / "out")
    ev = json.loads((tmp_path / "out" / "test_data_source_evidence.json").read_text(encoding="utf-8"))
    d = json.loads((tmp_path / "out" / "report" / "dashboard.json").read_text(encoding="utf-8"))
    groups = [g for g in d["correlation"]["groups"] if g["kind"] == "shared_configuration"]
    assert groups and groups[0]["log_evidence"]
    for test, refs in groups[0]["log_evidence"].items():
        for ref in refs:
            assert ref["log"].startswith("logs/")                         # no export folder name
            line = (src / "zt-export" / ref["log"]).read_text(encoding="utf-8").splitlines()[ref["line"] - 1]
            assert "graph.microsoft.com" in line and ref["resource"].split("/")[-1] in line.lower()
    assert set(ev) >= set(groups[0]["tests"])


# ---------------------------------------------------------------- L7
def test_folder_processed_from_verified_snapshot(tmp_path, monkeypatch):
    src = write(tmp_path / "in")
    seen = []
    real_open = pipeline.open_export
    monkeypatch.setattr(pipeline, "open_export", lambda p, s: (seen.append(p), real_open(p, s))[1])
    run(src, tmp_path / "out")
    assert seen and src.resolve() not in [p.resolve() for p in seen]
    assert "snapshot" in str(seen[0])


def test_change_during_snapshot_detected(tmp_path, monkeypatch):
    src = write(tmp_path / "in")
    real = pipeline.snapshot_tree

    def tampering(a, b):
        links = real(a, b)
        f = next(b.rglob("*.json"))
        f.write_text(f.read_text(encoding="utf-8") + " ", encoding="utf-8")   # copy differs from original
        return links
    monkeypatch.setattr(pipeline, "snapshot_tree", tampering)
    with pytest.raises(PipelineError, match="snapshotted"):
        run(src, tmp_path / "out")


@pytest.mark.skipif(sys.platform != "win32", reason="directory junctions are a Windows feature")
def test_windows_junctions_not_followed(tmp_path):
    """Found during the R1 retest: junctions (no admin rights needed) were followed like directories."""
    src = write(tmp_path / "in")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.json").write_text(json.dumps({"secret": True}))
    junction = src / "zt-export" / "junc"
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(outside)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("could not create a junction")
    from oreta.fsutil import walk_files
    files, links = walk_files(src)
    assert junction in links and not any("secret.json" in str(f) for f in files)
    run(src, tmp_path / "out")
    compat = json.loads((tmp_path / "out" / "compatibility.json").read_text(encoding="utf-8"))
    assert "symlinks_skipped" in {w["code"] for w in compat["warnings"]}
    assert "secret.json" not in (tmp_path / "out" / "manifest.json").read_text(encoding="utf-8")
