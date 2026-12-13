"""Filesystem and link helpers shared by discovery, fingerprinting and recommendations (review R1: L2, L4, L7)."""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from urllib.parse import urlsplit


def walk_files(root: Path) -> tuple[list[Path], list[Path]]:
    """Regular files under ``root`` (sorted) and the symbolic links found. Links are never followed (L4)."""
    files, links = [], []

    def is_link(p: Path) -> bool:
        # Windows directory junctions are reparse points that is_symlink() does not report (found in R1 retest)
        return p.is_symlink() or bool(getattr(p, "is_junction", lambda: False)())

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        d = Path(dirpath)
        for name in list(dirnames):
            if is_link(d / name):                             # symlinked/junction directory: do not descend
                links.append(d / name)
                dirnames.remove(name)
        for name in filenames:
            p = d / name
            (links if p.is_symlink() else files).append(p)
    return sorted(files), sorted(links)


def snapshot_tree(src: Path, dest: Path) -> list[Path]:
    """Copy the regular files of ``src`` into ``dest`` (L7: process a private snapshot). Returns skipped links."""
    files, links = walk_files(src)
    for f in files:
        target = dest / f.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, target)
    return links


def host_allowed(url: str, hosts: set[str] | tuple[str, ...]) -> bool:
    """L2: https and an EXACT allow-listed hostname (no substring tricks, no userinfo, no other port)."""
    try:
        u = urlsplit(url)
    except ValueError:
        return False
    if u.scheme != "https" or u.username or u.password or u.port not in (None, 443):
        return False
    return (u.hostname or "").lower() in {h.lower() for h in hosts}
