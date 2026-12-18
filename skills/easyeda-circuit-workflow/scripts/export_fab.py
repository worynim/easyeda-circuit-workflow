#!/usr/bin/env python3
"""Fetch the fabrication files (Gerber, BOM, pick-and-place) of the currently open PCB through the bridge, check them,
and save them with a manifest. Does not order or upload.

Usage:
  python3 scripts/export_fab.py <name> [--rev v1.2] [-o fab]       # → fab/<name>_<rev>/ (or fab/<name>_<time>/ without --rev)
  python3 scripts/export_fab.py <name> --rev v1.2 --overwrite        # replace an existing folder of that revision
  python3 scripts/export_fab.py --check fab/<name>_v1.2              # check already saved files again (offline)

Checks (exit code 1 if any fails; the files are still saved so they can be looked at):
  - every file was generated and is not empty
  - Gerber ZIP: top/bottom copper, top/bottom solder mask, board outline and drill are present; inner copper files match
    the PCB's copper layer count; each Gerber ends with M02* and each drill file with M30
  - BOM designators = pick-and-place designators = PCB part designators (lists what is missing where).
    Parts left out on purpose (DNP, hand-soldered modules, logos) also show here: write the reason in the report.
Not checked (look at them in the fab's Gerber/assembly viewer before ordering): part rotation and polarity in the
pick-and-place file, pad-to-paste alignment, and the outline shape.

manifest.json records project, PCB, revision, time, copper layer count, and per file its name, size and SHA-256,
plus the Gerber ZIP's file list and the check results, so a folder can be traced back to the design it came from.
"""
import argparse
import base64
import csv
import datetime
import hashlib
import io
import json
import os
import re
import sys
import zipfile

EXT = {"gerber": ".zip", "bom": ".csv", "pnp": ".csv"}  # BOM/pick-and-place files are UTF-16 tab-separated

JS = """
const info = { project: '', pcb: '', copper: 0, parts: [] };
try { info.project = (await eda.dmt_Project.getCurrentProjectInfo())?.friendlyName || ''; } catch (e) {}
try { const d = await eda.dmt_SelectControl.getCurrentDocumentInfo();
  const p = (await eda.dmt_Pcb.getAllPcbsInfo()).find(x => x.uuid === d?.uuid); info.pcb = p ? p.name : ''; } catch (e) {}
try { const n = await eda.pcb_Layer.getTheNumberOfCopperLayers(); if (n) { info.copper = n; info.copperSource = 'count'; } } catch (e) {}
if (!info.copper) try { info.copper = ((await eda.pcb_Layer.getAllLayers()) || []).filter(L => L.id === 1 || L.id === 2 || (L.id >= 15 && L.id <= 44)).length;
  info.copperSource = 'layer list'; } catch (e) {}
try { info.parts = (await eda.pcb_PrimitiveComponent.getAll()).map(c => c.getState_Designator()).filter(x => x); } catch (e) {}
const files = {
  gerber: await eda.pcb_ManufactureData.getGerberFile(%(name)s + "_Gerber"),
  bom: await eda.pcb_ManufactureData.getBomFile(%(name)s + "_BOM", "csv"),
  pnp: await eda.pcb_ManufactureData.getPickAndPlaceFile(%(name)s + "_PickAndPlace", "csv", "mm"),
};
const out = {};
for (const [k, f] of Object.entries(files)) {
  if (!f) { out[k] = null; continue; }
  const bytes = new Uint8Array(await f.arrayBuffer());
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  out[k] = { name: f.name, data: btoa(bin) };
}
return { info, files: out };
"""

# Gerber role → patterns on the file name (EasyEDA Pro names like Gerber_TopLayer.GTL; KiCad/Altium-style extensions too)
ROLES = {
    "top copper": r"\.gtl$|toplayer\.",
    "bottom copper": r"\.gbl$|bottomlayer\.",
    "top mask": r"\.gts$|topsoldermask",
    "bottom mask": r"\.gbs$|bottomsoldermask",
    "outline": r"\.gko$|\.gm1$|boardoutline|edge_cuts",
    "drill": r"\.drl$|\.xln$|drill",
}
OPTIONAL = {"top silk": r"\.gto$|topsilk", "bottom silk": r"\.gbo$|bottomsilk", "top paste": r"\.gtp$|toppaste",
            "bottom paste": r"\.gbp$|bottompaste"}
INNER = r"\.g\d+$|innerlayer\d+|\.in\d+\.|inner\d+"


def check_gerber_zip(data, copper=0, copper_sure=True):
    """Returns (file list, roles found, problems, warnings). copper_sure=False: a layer-count mismatch is only a warning."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return [], {}, ["Gerber file is not a ZIP"], []
    names = [n for n in z.namelist() if not n.endswith("/")]
    low = {n: os.path.basename(n).lower() for n in names}
    found, problems, warnings = {}, [], []
    for role, pat in {**ROLES, **OPTIONAL}.items():
        hit = [n for n in names if re.search(pat, low[n])]
        if hit:
            found[role] = hit
        elif role in ROLES:
            problems.append(f"Gerber: no {role} file")
    inner = [n for n in names if re.search(INNER, low[n])]
    found["inner copper"] = inner
    if copper and len(inner) != max(copper - 2, 0):
        msg = f"Gerber: {len(inner)} inner copper files, PCB has {copper} copper layers (expected {copper - 2})"
        (problems if copper_sure else warnings).append(msg if copper_sure else msg + " — layer count read from the layer list, check by hand")
    drills = set(found.get("drill", []))
    for n in names:
        body = z.read(n)
        if not body.strip():
            problems.append(f"Gerber: {n} is empty")
        elif n in drills:
            if b"M30" not in body:
                problems.append(f"Gerber: drill file {n} has no end mark (M30)")
        elif re.search(r"\.(g[a-z0-9]{1,3}|gbr)$", low[n]) and b"M02" not in body:
            problems.append(f"Gerber: {n} has no end mark (M02*)")
    return names, found, problems, warnings


def _text(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or data[1:2] == b"\x00":  # EasyEDA writes UTF-16 (with or without BOM)
        try:
            return data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-16-le")
        except UnicodeDecodeError:
            pass
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def table_designators(data):
    """Designators listed in a BOM or pick-and-place table (tab or comma separated, any column order)."""
    t = _text(data)
    first = t.splitlines()[0] if t.strip() else ""
    rows = list(csv.reader(io.StringIO(t), delimiter="\t" if "\t" in first else ","))
    if not rows:
        return []
    head = [h.strip().strip('"').lower() for h in rows[0]]
    col = next((i for i, h in enumerate(head) if h in ("designator", "designators", "ref", "reference")), None)
    if col is None:
        return []
    out = []
    for r in rows[1:]:
        if col < len(r):
            out += [x.strip() for x in re.split(r"[,\s]+", r[col]) if x.strip()]
    return out


def compare_parts(bom, pnp, pcb):
    problems = []
    sets = {"BOM": set(bom), "pick-and-place": set(pnp), "PCB": set(pcb)}
    pairs = [("PCB", "BOM"), ("PCB", "pick-and-place"), ("BOM", "pick-and-place")]
    for a, b in pairs:
        if not sets[a] or not sets[b]:
            continue
        only_a, only_b = sorted(sets[a] - sets[b]), sorted(sets[b] - sets[a])
        if only_a:
            problems.append(f"in {a} but not {b} ({len(only_a)}): {', '.join(only_a[:20])}")
        if only_b:
            problems.append(f"in {b} but not {a} ({len(only_b)}): {', '.join(only_b[:20])}")
    dup = sorted({d for d in pnp if pnp.count(d) > 1})
    if dup:
        problems.append(f"pick-and-place lists these more than once: {', '.join(dup[:20])}")
    for k, v in (("BOM", bom), ("pick-and-place", pnp)):
        if not v:
            problems.append(f"{k}: no Designator column or no rows")
    return problems


def check_files(files, info):
    """files: {kind: bytes or None}. Returns (problems, details)."""
    problems, details = [], {"warnings": []}
    for kind in EXT:
        if files.get(kind) is None:
            problems.append(f"{kind}: generation failed")
        elif not files[kind]:
            problems.append(f"{kind}: file is empty")
    if files.get("gerber"):
        names, found, p, w = check_gerber_zip(files["gerber"], info.get("copper", 0), info.get("copperSource", "count") == "count")
        problems += p
        details["warnings"] += w
        details["gerber_files"] = names
        details["gerber_roles"] = {k: v for k, v in found.items() if v}
    bom = table_designators(files["bom"]) if files.get("bom") else []
    pnp = table_designators(files["pnp"]) if files.get("pnp") else []
    if files.get("bom") and files.get("pnp"):
        problems += compare_parts(bom, pnp, info.get("parts", []))
    details["counts"] = {"bom_designators": len(bom), "pnp_designators": len(pnp), "pcb_parts": len(info.get("parts", []))}
    return problems, details


def manifest(info, saved, details, problems, rev):
    return {"project": info.get("project", ""), "pcb": info.get("pcb", ""), "revision": rev,
            "created": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "copper_layers": info.get("copper", 0), "copper_source": info.get("copperSource", ""),
            "files": [{"kind": k, "name": os.path.basename(p), "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
                      for k, (p, b) in saved.items()],
            **details, "problems": problems}


def report(problems, details):
    c = details.get("counts", {})
    print(f"Parts: BOM {c.get('bom_designators', 0)} / pick-and-place {c.get('pnp_designators', 0)} / PCB {c.get('pcb_parts', 0)}")
    roles = details.get("gerber_roles", {})
    if roles:
        print("Gerber: " + ", ".join(f"{k} {len(v)}" for k, v in roles.items()))
    for w in details.get("warnings", []):
        print(f"WARNING: {w}")
    if problems:
        print("\nFAIL")
        for p in problems:
            print(f"  - {p}")
    else:
        print("\nPASS. Still check rotation/polarity in the fab's assembly viewer before ordering.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name", nargs="?")
    ap.add_argument("-o", "--outdir", default="fab")
    ap.add_argument("--rev", help="revision label for the folder and manifest (default: time stamp)")
    ap.add_argument("--overwrite", action="store_true", help="replace files in an existing folder")
    ap.add_argument("--check", metavar="FOLDER", help="check a saved folder again (uses its manifest.json for PCB info)")
    a = ap.parse_args()

    if a.check:
        with open(os.path.join(a.check, "manifest.json"), encoding="utf-8") as fp:
            m = json.load(fp)
        files = {}
        for f in m["files"]:
            with open(os.path.join(a.check, f["name"]), "rb") as fp:
                files[f["kind"]] = fp.read()
        info = {"copper": m.get("copper_layers", 0), "copperSource": m.get("copper_source", "count"),
                "parts": m.get("pcb_parts_list", [])}
        problems, details = check_files(files, info)
        report(problems, details)
        raise SystemExit(1 if problems else 0)
    if not a.name:
        ap.error("name is required (or --check FOLDER)")

    rev = a.rev or datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = os.path.join(a.outdir, f"{a.name}_{rev}")
    if os.path.isdir(folder) and os.listdir(folder) and not a.overwrite:
        sys.exit(f"{folder} already has files. Use another --rev, or --overwrite to replace them.")

    from eda_exec import execute
    res = execute(JS % {"name": json.dumps(a.name)}, timeout=300)
    if not res.get("success"):
        raise SystemExit(f"Export failed: {res}")
    info, raw = res["result"]["info"], res["result"]["files"]
    os.makedirs(folder, exist_ok=True)
    files, saved = {}, {}
    for kind, f in raw.items():
        if not f:
            files[kind] = None
            continue
        b = base64.b64decode(f["data"])
        files[kind] = b
        name = f["name"]
        if not name.lower().endswith(EXT[kind]):  # EasyEDA sometimes returns names without an extension
            name += EXT[kind]
        path = os.path.join(folder, name)
        with open(path, "wb") as fp:
            fp.write(b)
        saved[kind] = (path, b)
        print(f"{kind}: {path} ({len(b)} bytes)")
    problems, details = check_files(files, info)
    m = manifest(info, saved, details, problems, rev)
    m["pcb_parts_list"] = sorted(info.get("parts", []))
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as fp:
        json.dump(m, fp, ensure_ascii=False, indent=1)
    print(f"manifest: {os.path.join(folder, 'manifest.json')}")
    report(problems, details)
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
