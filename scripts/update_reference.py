"""Regenerate the expected summary of reference dataset(s) - ONLY after an approved, explained change.

Usage: python scripts/update_reference.py --dataset <id|all> --reason "<why the expected output changes>"
The reason is appended to tests/reference/CHANGELOG.md together with the changed fields, so every
change to a regression expectation is deliberate and reviewable (P8).
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from oreta.jsonio import dumps, read_json  # noqa: E402
from oreta.pipeline import run  # noqa: E402
from oreta.regression import REGISTRY, diff, summary  # noqa: E402
from tests.fixtures.synthetic.make_export import write  # noqa: E402


def make_source(ds: dict, tmp: Path) -> Path:
    gen = dict(ds["generator"])
    if gen.pop("kind", "basic") == "rich":
        from tests.fixtures.synthetic.make_rich_export import write as write_rich
        return write_rich(tmp / "in", **gen)
    return write(tmp / "in", **gen)

def produce(ds: dict, tmp: Path) -> dict | None:
    if ds.get("generator") is not None:
        src = make_source(ds, tmp)
    elif ds.get("source") and (REPO / ds["source"]).is_file():
        src = REPO / ds["source"]
    else:
        return None
    run(src, tmp / "out")
    return summary(tmp / "out")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--reason", required=True)
    args = ap.parse_args()
    if len(args.reason.strip()) < 15:
        print("give a real reason (approval reference and what changes)", file=sys.stderr)
        return 2
    reg = read_json(REGISTRY)
    log = []
    for ds in reg["datasets"]:
        if args.dataset not in ("all", ds["id"]) or not ds.get("expected"):
            continue
        with tempfile.TemporaryDirectory() as t:
            new = produce(ds, Path(t))
        if new is None:
            print(f"skip {ds['id']}: source not available")
            continue
        path = REGISTRY.parent / ds["expected"]
        old = read_json(path) if path.is_file() else {}
        changes = diff(old, new)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(dumps(new).encode("utf-8"))
        print(f"{ds['id']}: {len(changes)} change(s)")
        log.append((ds["id"], changes))
    if log:
        cl = REGISTRY.parent / "CHANGELOG.md"
        lines = [f"\n## {datetime.date.today().isoformat()} - {args.reason.strip()}\n"]
        for ds_id, changes in log:
            lines.append(f"- {ds_id}: {len(changes)} change(s)\n")
            lines += [f"  - `{c[:160]}`\n" for c in changes[:40]]
            if len(changes) > 40:
                lines.append(f"  - ... {len(changes) - 40} more\n")
        with open(cl, "a", encoding="utf-8", newline="\n") as fh:
            fh.writelines(lines)
    return 0


if __name__ == "__main__":
    sys.exit(main())
