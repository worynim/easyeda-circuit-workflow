#!/usr/bin/env python3
"""Package, install and compare copies of the skill, so every copy (Claude Code folder, .skill uploads) comes from the
same repository state instead of being kept in step by hand.

Usage:
  python3 tools/package_skill.py                         # dist/easyeda-circuit-workflow-<version>.skill (zip)
  python3 tools/package_skill.py --out ~/Downloads       # put the package elsewhere
  python3 tools/package_skill.py --install               # copy to ~/.claude/skills/easyeda-circuit-workflow (backs up the old copy)
  python3 tools/package_skill.py --install /path/skills  # another skills folder
  python3 tools/package_skill.py --compare ~/.claude/skills/easyeda-circuit-workflow   # list drift: changed / missing / extra
  python3 tools/package_skill.py --compare old.skill     # a package works too

The package is a zip whose top folder is easyeda-circuit-workflow/ with SKILL.md inside (the layout claude.ai skill
upload expects). It adds PACKAGE.json: version (top entry of CHANGELOG.md), git commit, date, SHA-256 per file.
Left out: __pycache__, *.pyc, .DS_Store, route_backups/, fab/.
--install moves an existing copy to <skills folder>/../skill-backups/easyeda-circuit-workflow-<time>/ first.
Exit code of --compare: 0 if identical, 1 if there is drift.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NAME = "easyeda-circuit-workflow"
SRC = os.path.join(REPO, "skills", NAME)
SKIP_DIRS = {"__pycache__", "route_backups", "fab", ".pytest_cache"}
SKIP_FILES = {".DS_Store", "PACKAGE.json"}


def files(root=SRC):
    out = []
    for d, dirs, fs in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.startswith("."))
        for f in sorted(fs):
            if f in SKIP_FILES or f.endswith(".pyc"):
                continue
            p = os.path.join(d, f)
            out.append(os.path.relpath(p, root).replace(os.sep, "/"))
    return out


def sha(data):
    return hashlib.sha256(data).hexdigest()


def version():
    try:
        for line in open(os.path.join(REPO, "CHANGELOG.md"), encoding="utf-8"):
            m = re.match(r"^## \[?([0-9][^\]\s]*)\]?", line)
            if m:
                return m.group(1)
    except OSError:
        pass
    return "0.0.0"


def commit():
    try:
        c = subprocess.run(["git", "-C", REPO, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", REPO, "status", "--porcelain", "--", SRC], capture_output=True, text=True).stdout.strip()
        return c + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def digest(root=SRC):
    return {f: sha(open(os.path.join(root, f), "rb").read()) for f in files(root)}


def info():
    return {"name": NAME, "version": version(), "commit": commit(),
            "created": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "files": digest()}


def package(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    meta = info()
    path = os.path.join(out_dir, f"{NAME}-{meta['version']}.skill")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files():
            z.write(os.path.join(SRC, f), f"{NAME}/{f}")
        z.writestr(f"{NAME}/PACKAGE.json", json.dumps(meta, indent=1, ensure_ascii=False))
    return path, meta


def install(skills_dir):
    skills_dir = os.path.expanduser(skills_dir)
    dest = os.path.join(skills_dir, NAME)
    backup = None
    if os.path.exists(dest):
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = os.path.join(os.path.dirname(os.path.abspath(skills_dir)), "skill-backups", f"{NAME}-{stamp}")
        os.makedirs(os.path.dirname(backup), exist_ok=True)
        shutil.move(dest, backup)
    os.makedirs(dest)
    for f in files():
        os.makedirs(os.path.dirname(os.path.join(dest, f)), exist_ok=True)
        shutil.copy2(os.path.join(SRC, f), os.path.join(dest, f))
    with open(os.path.join(dest, "PACKAGE.json"), "w", encoding="utf-8") as fp:
        json.dump(info(), fp, indent=1, ensure_ascii=False)
    return dest, backup


def other_digest(target):
    target = os.path.expanduser(target)
    if os.path.isdir(target):
        return digest(target)
    with zipfile.ZipFile(target) as z:
        out = {}
        for n in z.namelist():
            if n.endswith("/"):
                continue
            rel = n.split("/", 1)[1] if "/" in n else n
            parts = rel.split("/")
            if parts[-1] in SKIP_FILES or rel.endswith(".pyc") or any(p in SKIP_DIRS for p in parts[:-1]):
                continue
            out[rel] = sha(z.read(n))
        return out


def compare(target):
    mine, theirs = digest(), other_digest(target)
    return {"changed": sorted(f for f in mine if f in theirs and mine[f] != theirs[f]),
            "missing": sorted(f for f in mine if f not in theirs),
            "extra": sorted(f for f in theirs if f not in mine)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(REPO, "dist"))
    ap.add_argument("--install", nargs="?", const="~/.claude/skills", metavar="SKILLS_DIR")
    ap.add_argument("--compare", metavar="COPY")
    a = ap.parse_args()
    if a.compare:
        d = compare(a.compare)
        for k, v in d.items():
            for f in v:
                print(f"{k:<8} {f}")
        n = sum(len(v) for v in d.values())
        print(f"{'identical' if not n else str(n) + ' file(s) differ'} ({a.compare} vs repository {commit()})")
        sys.exit(1 if n else 0)
    if a.install:
        dest, backup = install(a.install)
        print(f"installed {dest}" + (f" (old copy moved to {backup})" if backup else ""))
        return
    path, meta = package(os.path.expanduser(a.out))
    print(f"{path}  version {meta['version']}  commit {meta['commit']}  {len(meta['files'])} files")


if __name__ == "__main__":
    main()
