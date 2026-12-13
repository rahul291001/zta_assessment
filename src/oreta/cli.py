"""Command line: ``oreta run`` and ``oreta validate`` (the single all-in-one check)."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from .jsonio import read_json
from .pipeline import DEFAULT_CATALOGUE, DEFAULT_INPUT, DEFAULT_OUT, REPO_ROOT, PipelineError, run
from .discovery import DiscoveryError
from .workspace import WorkspaceError


def _print_run(res) -> None:
    summary = read_json(res.out_dir / "run_summary.json")
    recon = read_json(res.out_dir / "reconciliation.json")
    base = read_json(res.out_dir / "baseline_assessment.json")
    print(f"reconciliation: {'PASS' if res.reconciliation_passed else 'FAIL'}")
    for c in recon["checks"]:
        print(f"  {'PASS' if c['passed'] else 'FAIL'}  {c['check']}  | {c['detail'][:110]}")
    print(f"baseline validation: {'PASS' if res.baseline_validation_passed else 'FAIL'}")
    for c in base["validation"]["checks"]:
        print(f"  {'PASS' if c['passed'] else 'FAIL'}  {c['check']}")
    print("counts:", summary["counts"]["by_status"], "| log-only:", summary["counts"]["log_only_tests"])
    print("control results:", base["results_summary"])
    print("output hash:", res.output_hash)


class _nolock:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _out_dir(args) -> Path:
    """P6/M5: --org/--assessment select an isolated workspace. Without them, customer data is refused and the
    shared default folder out/ only accepts the default test-tenant export."""
    if not getattr(args, "org", None) and not getattr(args, "assessment", None):
        out = Path(args.out).resolve()
        if args.data_class == "customer":
            raise WorkspaceError("customer data must be processed into a workspace: add --org and --assessment")
        if out == DEFAULT_OUT.resolve() and (args.data_class != "test_tenant"
                                             or Path(args.input).resolve() != DEFAULT_INPUT.resolve()):
            raise WorkspaceError("the shared output folder out/ only holds the default test-tenant export; "
                                 "use --org/--assessment (or a dedicated --out) for other data")
        return out
    if getattr(args, "org", None) or getattr(args, "assessment", None):
        from .workspace import bind, fingerprint, workspace_dir
        if not (args.org and args.assessment and args.data_class):
            raise WorkspaceError("--org, --assessment and --data-class must be given together")
        ws = workspace_dir(args.data_class, args.org, args.assessment)
        bind(ws, args.org, args.assessment, Path(args.input), fingerprint(Path(args.input)),
             args.data_class, args.authorisation_ref)
        return ws / "output"
    return Path(args.out)


def cmd_run(args) -> int:
    try:
        out = _out_dir(args)
        from .workspace import workspace_lock
        lock = workspace_lock(out.parent) if out.name == "output" and getattr(args, "org", None) else _nolock()
        with lock:
            res = run(Path(args.input), out, Path(args.catalogue), strict=True,
                      data_class=getattr(args, "data_class", None))
    except (PipelineError, WorkspaceError, DiscoveryError) as e:
        print(f"PIPELINE FAILED: {e}", file=sys.stderr)
        return 1
    _print_run(res)
    return 0


def cmd_validate(args) -> int:
    # validation always processes the owner's authorised default test-tenant export into out/
    args.input, args.out, args.data_class = str(DEFAULT_INPUT), str(DEFAULT_OUT), "test_tenant"
    args.org = args.assessment = args.authorisation_ref = None
    print("== 1/3 pipeline run")
    if cmd_run(args) != 0:
        return 1
    print("== 2/3 determinism (second run must be byte-identical)")
    first = read_json(Path(args.out) / "run_summary.json")["output_hash"]
    second = run(Path(args.input), Path(args.out), Path(args.catalogue), data_class="test_tenant").output_hash
    if first != second:
        print(f"FAIL: output hash changed {first} -> {second}", file=sys.stderr)
        return 1
    print(f"PASS: {second}")
    print("== 3/3 test suite", flush=True)
    import os
    env = {**os.environ, "ORETA_REQUIRE_REFERENCE_DATA": "1"}     # L6: missing reference data fails, never skips
    return subprocess.call([sys.executable, "-m", "pytest", str(REPO_ROOT / "tests")], cwd=REPO_ROOT, env=env)


def cmd_serve(args) -> int:
    import secrets

    import uvicorn

    from .api import create_app
    if args.host not in ("127.0.0.1", "localhost"):
        print("refusing to bind beyond localhost: the service is a local prototype", file=sys.stderr)
        return 2
    token = secrets.token_urlsafe(32)
    # the token travels in the URL fragment: never sent to a server, never in a referrer
    print(f"Oreta dashboard (this session only): http://127.0.0.1:{args.port}/#session={token}", flush=True)
    uvicorn.run(create_app(port=args.port, token=token), host="127.0.0.1", port=args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="oreta")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="process one ZTA export")
    r.add_argument("--input", default=str(DEFAULT_INPUT), help="ZTA export folder or zip")
    r.add_argument("--data-class", required=True, choices=["test_tenant", "synthetic", "customer"],
                   help="test_tenant | synthetic | customer (customer needs --authorisation-ref and a workspace)")
    r.add_argument("--org", help="organisation label (operator's own text) for an isolated workspace")
    r.add_argument("--assessment", help="assessment label; with --org writes to workspaces/<class>/<org>/<assessment>/")
    r.add_argument("--authorisation-ref", help="data owner's authorisation reference (required for customer data)")
    r.add_argument("--out", default=str(DEFAULT_OUT), help="dedicated output folder (default out/: test tenant only)")
    r.add_argument("--catalogue", default=str(DEFAULT_CATALOGUE))
    r.set_defaults(fn=cmd_run)
    v = sub.add_parser("validate", help="default test-tenant run + determinism + full test suite")
    v.add_argument("--catalogue", default=str(DEFAULT_CATALOGUE))
    v.set_defaults(fn=cmd_validate)
    srv = sub.add_parser("serve", help="run the local API + dashboard")
    srv.add_argument("--host", default="127.0.0.1")
    srv.add_argument("--port", type=int, default=8765)
    srv.set_defaults(fn=cmd_serve)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
