"""P5: the universal baseline, rules and configuration hold no customer-specific content.

Scans every JSON file under baseline/, rules/ and config/, and every string literal in the baseline
author scripts (comments excluded), for tenant annotations, tenant observations, e-mail addresses
and GUIDs. Tenant identifiers of the reference datasets are checked in test_reference_datasets.py.
"""
from __future__ import annotations

import ast
import json
import re

from .conftest import REPO

UNIVERSAL_DIRS = ("baseline", "rules", "config")
TENANT_WORDING = re.compile(r"this export|ZTA reports|in this tenant|first tenant|customer[- ]specific annotation", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
FORBIDDEN_KEYS = {"test_annotations", "annotations", "tenant_facts", "tenant_id", "TenantId", "TenantName"}


def json_files():
    return sorted(p for d in UNIVERSAL_DIRS for p in (REPO / d).rglob("*.json"))


def walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield f"{path}/{k}", k, None
            yield from walk(v, f"{path}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk(v, f"{path}[{i}]")
    elif isinstance(o, str):
        yield path, None, o


def test_universal_json_has_no_customer_content():
    problems = []
    for p in json_files():
        for path, key, text in walk(json.loads(p.read_text(encoding="utf-8"))):
            rel = p.relative_to(REPO).as_posix()
            if key in FORBIDDEN_KEYS:
                problems.append(f"{rel}{path}: forbidden key")
            if text and (TENANT_WORDING.search(text) or EMAIL.search(text) or GUID.search(text)):
                problems.append(f"{rel}{path}: {text[:60]!r}")
    assert not problems, problems


def test_author_sources_have_no_tenant_content():
    problems = []
    for p in sorted((REPO / "baseline" / "author").glob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id in ("ANNOT", "test_annotations"):
                problems.append(f"{p.name}: annotation name {node.id}")
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if TENANT_WORDING.search(node.value) or EMAIL.search(node.value) or GUID.search(node.value):
                    problems.append(f"{p.name}: {node.value[:60]!r}")
    assert not problems, problems


def test_historical_v01_lives_only_in_tests_golden():
    assert not (REPO / "baseline" / "catalogue_v0.1.json").exists()
    assert (REPO / "tests" / "golden" / "catalogue_v0.1.json").is_file()
    assert "test_annotations" in json.loads((REPO / "tests" / "golden" / "catalogue_v0.1.json").read_text(encoding="utf-8"))
