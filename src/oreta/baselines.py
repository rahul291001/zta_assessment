"""Several named baselines (owner decision 2026-12-09).

The list of baselines lives in ``baseline/baselines.json`` (created on first use). Each baseline is one catalogue
with its own version history:

* the original **Oreta baseline** is ``baseline/catalogue.json`` (history in ``baseline/history/``);
* every other baseline lives in ``baseline/library/<id>/catalogue.json`` (history in ``.../history/``).

A baseline can be created (empty, or as a copy of another), renamed / re-described, made the default, archived and
restored. "Delete" means archive: an archived baseline cannot be chosen for new assessments, but it and its history
are kept so earlier reports stay explainable. The default baseline and the last active one cannot be archived.
Every operation needs a reason and an approver and is recorded in the baseline's own log.
Controls inside a baseline are changed with :mod:`oreta.baseline_edit`.
"""
from __future__ import annotations

import copy
import re
from datetime import date
from pathlib import Path

from . import baseline_edit as be

ROOT = be.REPO_ROOT / "baseline"
ORETA = {"id": "oreta", "name": "Oreta baseline", "folder": ".",
         "description": "Oreta's universal Microsoft 365 Zero Trust baseline: the security controls every assessment "
                        "is compared with.",
         "archived": False, "created": "2026-11-28", "created_from": None, "log": []}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")


class Registry:
    def __init__(self, root: Path = ROOT):
        self.root = Path(root)
        self.path = self.root / "baselines.json"

    # ------------------------------------------------------------------ reading
    def load(self) -> dict:
        if self.path.is_file():
            return be.json.loads(self.path.read_text(encoding="utf-8"))
        return {"default": "oreta", "baselines": [copy.deepcopy(ORETA)]}

    def entry(self, bid: str | None, reg: dict | None = None) -> dict:
        reg = reg or self.load()
        bid = bid or reg["default"]
        for e in reg["baselines"]:
            if e["id"] == bid:
                return e
        raise be.BaselineError([f"Unknown baseline {bid!r}"])

    def folder(self, e: dict) -> Path:
        return (self.root / e["folder"]).resolve()

    def catalogue_path(self, bid: str | None = None) -> Path:
        return self.folder(self.entry(bid)) / "catalogue.json"

    def history(self, bid: str | None = None) -> Path:
        return self.folder(self.entry(bid)) / "history"

    def listing(self) -> list[dict]:
        reg = self.load()
        out = []
        for e in reg["baselines"]:
            p = self.folder(e) / "catalogue.json"
            cat = be.load(p) if p.is_file() else {"controls": [], "catalogue_version": "?"}
            areas: dict[str, int] = {}
            for c in cat["controls"]:
                areas[c.get("pillar", "")] = areas.get(c.get("pillar", ""), 0) + 1
            out.append({**{k: e[k] for k in ("id", "name", "description", "archived", "created", "created_from")},
                        "default": e["id"] == reg["default"], "version": cat.get("catalogue_version"),
                        "controls": len(cat["controls"]), "controls_by_area": areas, "log": e.get("log", [])})
        return out

    # ------------------------------------------------------------------ writing
    def _save(self, reg: dict) -> None:
        be._atomic_write(self.path, be.json.dumps(reg, indent=1, ensure_ascii=False) + "\n")

    @staticmethod
    def _check(reason: str, approved_by: str) -> tuple[str, str]:
        reason, approved_by = (reason or "").strip(), (approved_by or "").strip()
        problems = []
        if len(reason) < 10:
            problems.append("Give a reason for the change (at least 10 characters)")
        if len(approved_by) < 2:
            problems.append("Name the person who approved the change")
        if problems:
            raise be.BaselineError(problems)
        return reason, approved_by

    @staticmethod
    def _log(e: dict, change: str, reason: str, approved_by: str, today: str) -> dict:
        item = {"date": today, "approval": f"Approved by {approved_by}", "change": f"{change} Reason: {reason}"}
        e.setdefault("log", []).insert(0, item)
        return item

    def _name_ok(self, reg: dict, name: str, skip: str | None = None) -> str:
        name = " ".join((name or "").split())
        if len(name) < 3:
            raise be.BaselineError(["Give the baseline a name (at least 3 characters)"])
        if any(e["name"].lower() == name.lower() and e["id"] != skip for e in reg["baselines"]):
            raise be.BaselineError([f"A baseline called {name!r} already exists"])
        return name

    def create(self, *, name: str, description: str, source: str | None, reason: str, approved_by: str,
               today: str | None = None, dry_run: bool = False) -> dict:
        """New baseline: a copy of ``source`` (its controls and parked checks), or empty when source is None."""
        today = today or date.today().isoformat()
        reason, approved_by = self._check(reason, approved_by)
        reg = self.load()
        name = self._name_ok(reg, name)
        bid = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "baseline"
        base, n = bid, 2
        while any(e["id"] == bid for e in reg["baselines"]) or (self.root / "library" / bid).exists():
            bid, n = f"{base}-{n}", n + 1
        created_from = None
        if source:
            src = self.entry(source, reg)
            cat = copy.deepcopy(be.load(self.folder(src) / "catalogue.json"))
            created_from = f"{src['name']} version {cat['catalogue_version']}"
            origin = f"a copy of {created_from}"
        else:
            cat = copy.deepcopy(be.load(self.catalogue_path("oreta")))   # structure only: areas, tiers, ID prefixes
            cat.update({"controls": [], "uncatalogued": {}, "future_ai_domain": {}})
            origin = "empty"
        cat.pop("retired_controls", None)            # retirements belong to the source baseline's own history
        version = "1.0.0"
        entry = {"version": version, "date": today, "approval": f"Approved by {approved_by}",
                 "change": f"Baseline {name!r} created ({origin}). Reason: {reason}"}
        cat.update({"baseline_name": name, "catalogue_version": version, "changelog": [entry],
                    "status": f"APPROVED - version {version} approved by {approved_by} on {today}"})
        problems = be.validate(cat)
        if problems:
            raise be.BaselineError(problems)
        e = {"id": bid, "name": name, "description": " ".join((description or "").split()),
             "folder": f"library/{bid}", "archived": False, "created": today,
             "created_from": created_from, "log": []}
        self._log(e, f"Created ({origin}).", reason, approved_by, today)
        if dry_run:
            return {"id": bid, "name": name, "change": entry["change"]}
        folder = self.root / "library" / bid
        folder.mkdir(parents=True, exist_ok=False)
        be._atomic_write(folder / "catalogue.json", be.dumps(cat))
        reg["baselines"].append(e)
        self._save(reg)
        return {"id": bid, "name": name, "change": entry["change"]}

    def update(self, bid: str, op: str, *, reason: str, approved_by: str, name: str | None = None,
               description: str | None = None, today: str | None = None, dry_run: bool = False) -> dict:
        """op: details (rename / describe), archive, restore, default."""
        today = today or date.today().isoformat()
        reason, approved_by = self._check(reason, approved_by)
        reg = self.load()
        e = self.entry(bid, reg)
        if op == "details":
            changes = []
            if name is not None and " ".join(name.split()) != e["name"]:
                new = self._name_ok(reg, name, skip=e["id"])
                changes.append(f"renamed from {e['name']!r} to {new!r}")
                e["name"] = new
            if description is not None and " ".join(description.split()) != e.get("description", ""):
                e["description"] = " ".join(description.split())
                changes.append("description changed")
            if not changes:
                raise be.BaselineError(["Nothing was changed"])
            change = "Details: " + "; ".join(changes) + "."
        elif op == "archive":
            if e["archived"]:
                raise be.BaselineError(["This baseline is already archived"])
            if e["id"] == reg["default"]:
                raise be.BaselineError(["The default baseline cannot be archived; make another baseline the default first"])
            if sum(not x["archived"] for x in reg["baselines"]) <= 1:
                raise be.BaselineError(["The last active baseline cannot be archived"])
            e["archived"] = True
            change = "Archived: no longer offered for new assessments; kept with its history."
        elif op == "restore":
            if not e["archived"]:
                raise be.BaselineError(["This baseline is not archived"])
            e["archived"] = False
            change = "Restored: offered for new assessments again."
        elif op == "default":
            if e["archived"]:
                raise be.BaselineError(["Restore the baseline before making it the default"])
            if reg["default"] == e["id"]:
                raise be.BaselineError(["This baseline is already the default"])
            reg["default"] = e["id"]
            change = "Made the default baseline for new assessments."
        else:
            raise be.BaselineError([f"Unknown change {op!r}"])
        item = self._log(e, change, reason, approved_by, today)
        if not dry_run:
            if op == "details" and e["folder"] != ".":           # keep the name inside the catalogue in step
                p = self.folder(e) / "catalogue.json"
                cat = be.load(p)
                if cat.get("baseline_name") != e["name"]:
                    cat["baseline_name"] = e["name"]
                    be._atomic_write(p, be.dumps(cat))
            self._save(reg)
        return {"id": e["id"], "name": e["name"], "change": item["change"]}
