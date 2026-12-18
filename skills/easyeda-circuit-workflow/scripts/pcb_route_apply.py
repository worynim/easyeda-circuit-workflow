#!/usr/bin/env python3
"""Draw the traces and vias of route_out.json, made by pcb_plan_route.py, into the EasyEDA PCB.

Usage:
  python3 scripts/pcb_route_apply.py route_out.json --dry-run --replace-all   # show what would be erased/created; changes nothing
  python3 scripts/pcb_route_apply.py route_out.json --replace-all             # erase existing routing and replace it with the plan
  python3 scripts/pcb_route_apply.py route_out.json --add-only                # keep existing routing, only add
  python3 scripts/pcb_route_apply.py route_out.json --nets VSYS,3V3           # replace only these nets (plan items of other nets are skipped)
  python3 scripts/pcb_route_apply.py --restore route_backups/<time>/dump.json # put traces/vias back from a backup

One mode is required: --replace-all, --add-only, --nets or --restore. Without one, the script only prints the preview.

Before changing anything it reads the open project/PCB and the current routing, and prints:
project and PCB name, mode, erase layers, traces/vias to erase per net, traces/vias to create, and existing traces in
the erase scope that are not in the plan (these are often hand edits: if there are any, use --nets or --add-only).
Then it saves a backup (route_backups/<time>/dump.json, same format as pcb_route_check.py --save, plus the plan and the
preview) next to route_out.json (--backup-dir to change), and applies in stages: erase → create → refresh → save.
If a stage fails it prints the stage, the backup folder and the --restore command.

Layers (2-layer and 4-layer boards):
- Erase layers = top (1) + bottom (2) + every inner layer (15–44) the plan draws on. Vias are through-hole, so they
  belong to every layer.
- If the erase scope has traces on an inner layer the plan does not draw on, it stops: erasing the vias under those
  traces would leave them half-connected. Add that layer to the plan, narrow with --nets, or pass --erase-layers 15,16
  to erase them as well.
- Vias without a net (mounting holes, etc.), parts, pours (copper areas) and copper fills are never touched.

New vias' connection info is not refreshed right away and DRC may see them as open, so each via this run created is
moved 5 mil and back once (api-pitfalls.md). Existing vias are not touched. If the new vias cannot be identified
(count mismatch), refresh is skipped with a warning; then run pcb_drc.py and refresh by hand only if it reports opens.

- Does not apply if fails is not empty (--force overrides it, but the principle is not to use it).
- After applying, check again with pcb_route_check.py and pcb_drc.py.
"""
import argparse
import datetime
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_route_check as rc  # noqa: E402

TOL = 1.0  # mil: endpoints this close count as the same
OUTER = (1, 2)


def is_copper(layer):
    return layer in OUTER or 15 <= layer <= 44


def layer_name(layer):
    return {1: "top", 2: "bottom"}.get(layer, f"inner{layer - 14}" if 15 <= layer <= 44 else str(layer))


def _same_track(l, t):
    if l["net"] != t["net"] or l["layer"] != t["layer"]:
        return False
    near = lambda p, q: abs(p[0] - q[0]) <= TOL and abs(p[1] - q[1]) <= TOL  # noqa: E731
    return (near(l["a"], t["a"]) and near(l["b"], t["b"])) or (near(l["a"], t["b"]) and near(l["b"], t["a"]))


def plan_changes(route, dump, mode, nets=None, extra_layers=()):
    """What an apply would do. Pure function (no bridge), so it is the dry-run and the safety check.

    mode: "replace-all" | "add-only" | "nets" | "restore". Returns a dict with erase_lines/erase_vias (ids),
    create_tracks/create_vias, erase_layers, per-net counts, not_in_plan (existing traces in scope missing from the plan),
    skipped (plan items outside --nets) and errors (reasons not to apply).
    """
    tracks, vias = list(route.get("tracks", [])), list(route.get("vias", []))
    errors, skipped = [], 0
    if mode == "nets":
        keep_t = [t for t in tracks if t["net"] in nets]
        keep_v = [v for v in vias if v["net"] in nets]
        skipped = len(tracks) - len(keep_t) + len(vias) - len(keep_v)
        tracks, vias = keep_t, keep_v
    bad = sorted({t["layer"] for t in tracks if not is_copper(t["layer"])})
    if bad:
        errors.append(f"plan has traces on non-copper layers {bad} (copper: 1 top, 2 bottom, 15–44 inner)")
    known = {L["id"] for L in dump.get("copperLayers", [])}
    if known:
        missing = sorted({t["layer"] for t in tracks if is_copper(t["layer"])} - known)
        if missing:
            errors.append(f"plan draws on layers {missing} that this PCB does not have (copper layers {sorted(known)})")
    plan_layers = {t["layer"] for t in tracks}
    lines = [l for l in dump.get("lines", []) if is_copper(l["layer"])]
    if mode == "restore":
        erase_layers = {l["layer"] for l in lines} | plan_layers | set(OUTER)
    else:
        erase_layers = set(OUTER) | {x for x in plan_layers if x >= 15} | set(extra_layers)
    in_scope = (lambda net: True) if mode in ("replace-all", "restore") else (lambda net: net in nets)
    if mode == "add-only":
        el, ev = [], []
    else:
        el = [l for l in lines if l["layer"] in erase_layers and in_scope(l["net"])]
        ev = [v for v in dump.get("vias", []) if v["net"] and in_scope(v["net"])]
        orphans = [l for l in lines if l["layer"] not in erase_layers and l["net"] and in_scope(l["net"])]
        if orphans:
            per = Counter(f"{layer_name(l['layer'])} {l['net']}" for l in orphans)
            errors.append("traces on layers outside the erase scope would lose their vias: "
                          + ", ".join(f"{k} ×{n}" for k, n in sorted(per.items()))
                          + ". Add the layer to the plan, narrow with --nets, or pass --erase-layers")
    not_in_plan = [l for l in el if not any(_same_track(l, t) for t in tracks)] if mode != "restore" else []
    per_net = {}
    for key, items in (("erase_tracks", el), ("erase_vias", ev), ("create_tracks", tracks), ("create_vias", vias)):
        for x in items:
            per_net.setdefault(x["net"] or "(no net)", Counter())[key] += 1
    return {"mode": mode, "erase_layers": sorted(erase_layers), "erase_lines": [l["id"] for l in el if "id" in l],
            "erase_vias": [v["id"] for v in ev if "id" in v], "create_tracks": tracks, "create_vias": vias,
            "per_net": {n: dict(c) for n, c in sorted(per_net.items())}, "not_in_plan": len(not_in_plan),
            "not_in_plan_nets": sorted({l["net"] for l in not_in_plan}), "skipped": skipped, "errors": errors}


def preview_text(ch, info):
    out = [f"Project: {info.get('project', '?')}   PCB: {info.get('pcb', '?')}",
           f"Mode: {ch['mode']}   erase layers: {', '.join(layer_name(x) for x in ch['erase_layers']) if ch['mode'] != 'add-only' else '-'}",
           f"Erase {len(ch['erase_lines'])} traces, {len(ch['erase_vias'])} vias / create {len(ch['create_tracks'])} traces, "
           f"{len(ch['create_vias'])} vias", f"{'Net':<16} {'-trk':>5} {'-via':>5} {'+trk':>5} {'+via':>5}"]
    for n, c in ch["per_net"].items():
        out.append(f"{n:<16} {c.get('erase_tracks', 0):>5} {c.get('erase_vias', 0):>5} "
                   f"{c.get('create_tracks', 0):>5} {c.get('create_vias', 0):>5}")
    if ch["skipped"]:
        out.append(f"{ch['skipped']} plan items of nets outside --nets are skipped.")
    if ch["not_in_plan"]:
        out.append(f"WARNING: {ch['not_in_plan']} existing traces to be erased are not in the plan "
                   f"(nets {', '.join(ch['not_in_plan_nets'])}). If any are hand edits, use --nets or --add-only.")
    for e in ch["errors"]:
        out.append(f"STOP: {e}")
    return "\n".join(out)


INFO_JS = """const __info = {};
try { __info.project = (await eda.dmt_Project.getCurrentProjectInfo())?.friendlyName || ''; } catch (e) {}
try { const d = await eda.dmt_SelectControl.getCurrentDocumentInfo();
  const p = (await eda.dmt_Pcb.getAllPcbsInfo()).find(x => x.uuid === d?.uuid); __info.pcb = p ? p.name : ''; } catch (e) {}
"""


def read_state_js():
    return INFO_JS + "const __dump = await (async () => {" + rc.DUMP_JS + "})();\nreturn { info: __info, dump: __dump };"


def erase_js(ch):
    return (f"const L={json.dumps(ch['erase_lines'])}, V={json.dumps(ch['erase_vias'])};"
            " if(L.length) await eda.pcb_PrimitiveLine.delete(L); if(V.length) await eda.pcb_PrimitiveVia.delete(V);"
            " return {lines:L.length, vias:V.length};")


def create_js(ch):
    js = ["const __ids = async () => new Set((await eda.pcb_PrimitiveVia.getAll()).map(v => v.getState_PrimitiveId()));",
          "const before = await __ids(); let n = 0;"]
    for t in ch["create_tracks"]:
        js.append(f"await eda.pcb_PrimitiveLine.create({json.dumps(t['net'])},{t['layer']},{t['a'][0]},{t['a'][1]},"
                  f"{t['b'][0]},{t['b'][1]},{t['w']}); n++;")
    for v in ch["create_vias"]:
        js.append(f"await eda.pcb_PrimitiveVia.create({json.dumps(v['net'])},{v['x']},{v['y']},{v.get('h', 12)},{v.get('d', 24)}); n++;")
    js.append("const after = await __ids(); return { n, newVias: [...after].filter(id => !before.has(id)) };")
    return "\n".join(js)


def refresh_js(ids):
    """Move only the given vias 5 mil and back, then read their x again to confirm they are where they were."""
    return (f"const ids = new Set({json.dumps(ids)}); const bad = [];"
            " for (const v of (await eda.pcb_PrimitiveVia.getAll()).filter(v => ids.has(v.getState_PrimitiveId()))) {"
            " const id = v.getState_PrimitiveId(), x = v.getState_X();"
            " await eda.pcb_PrimitiveVia.modify(id, {x: x + 5}); await eda.pcb_PrimitiveVia.modify(id, {x});"
            " const back = (await eda.pcb_PrimitiveVia.getAll()).find(u => u.getState_PrimitiveId() === id);"
            " if (!back || Math.abs(back.getState_X() - x) > 0.01) bad.push(id); }"
            " return { moved: ids.size, bad };")


def _write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def save_backup(folder, state, route, ch, preview):
    os.makedirs(folder, exist_ok=True)
    _write(os.path.join(folder, "dump.json"), json.dumps(state["dump"], ensure_ascii=False))
    _write(os.path.join(folder, "route_out.json"), json.dumps(route, ensure_ascii=False))
    _write(os.path.join(folder, "summary.json"), json.dumps({"info": state["info"], "mode": ch["mode"],
           "erase_layers": ch["erase_layers"], "per_net": ch["per_net"]}, ensure_ascii=False, indent=1))
    _write(os.path.join(folder, "preview.txt"), preview + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("route_out", nargs="?")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--replace-all", action="store_true", help="erase all existing routing in the erase layers, then apply")
    g.add_argument("--add-only", action="store_true", help="do not erase existing traces/vias")
    g.add_argument("--nets", help="replace only these nets (comma-separated); plan items of other nets are skipped")
    g.add_argument("--restore", metavar="DUMP", help="put traces/vias back from a backup dump.json")
    ap.add_argument("--dry-run", action="store_true", help="print the preview only; change nothing")
    ap.add_argument("--erase-layers", help="extra inner layers to erase too (e.g. 15,16)")
    ap.add_argument("--backup-dir", help="where to put backups (default: route_backups/ next to the route file)")
    ap.add_argument("--force", action="store_true", help="apply even with fails (not recommended)")
    a = ap.parse_args()

    if a.restore:
        with open(a.restore, encoding="utf-8") as f:
            d = json.load(f)
        d = d.get("result", d)
        route = {"tracks": [{k: l[k] for k in ("net", "layer", "a", "b", "w")} for l in d.get("lines", []) if is_copper(l["layer"])],
                 "vias": [{"net": v["net"], "x": v["x"], "y": v["y"], "d": v["d"], "h": v.get("h") or v["d"] / 2}
                          for v in d.get("vias", []) if v["net"]]}
        mode, nets, src = "restore", None, a.restore
    else:
        if not a.route_out:
            ap.error("route_out.json is required (or --restore DUMP)")
        with open(a.route_out, encoding="utf-8") as f:
            route = json.load(f)
        if route.get("fails") and not a.force:
            sys.exit(f"Plan check failed with {len(route['fails'])} issue(s): not applying. Fix the pcb_plan_route.py result first.")
        nets = set(a.nets.split(",")) if a.nets else None
        mode = "nets" if nets else "add-only" if a.add_only else "replace-all" if a.replace_all else None
        src = a.route_out

    from eda_exec import execute
    res = execute(read_state_js())
    if not res.get("success"):
        sys.exit(f"Reading the current PCB failed: {str(res)[:500]}")
    state = res["result"]
    extra = [int(x) for x in a.erase_layers.split(",")] if a.erase_layers else []
    ch = plan_changes(route, state["dump"], mode or "replace-all", nets, extra)
    preview = preview_text(ch, state["info"])
    print(preview)
    if ch["errors"]:
        sys.exit("Not applied.")
    if a.dry_run:
        print("\nDry run: nothing changed.")
        return
    if mode is None:
        sys.exit("\nNo mode given, nothing changed. Above is what --replace-all would do. Choose --replace-all, --nets or --add-only.")

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    base = a.backup_dir or os.path.join(os.path.dirname(os.path.abspath(src)), "route_backups")
    folder = os.path.join(base, stamp)
    save_backup(folder, state, route, ch, preview)
    print(f"\nBackup: {folder}")
    restore_cmd = f"python3 {os.path.relpath(__file__)} --restore {os.path.join(folder, 'dump.json')}"

    def fail(stage, r):
        sys.exit(f"Stopped at stage '{stage}': {str(r)[:400]}\nBackup: {folder}\nTo put the routing back: {restore_cmd}")

    if mode != "add-only" and (ch["erase_lines"] or ch["erase_vias"]):
        r = execute(erase_js(ch))
        if not r.get("success"):
            fail("erase", r)
        print(f"Erased {r['result']['lines']} traces, {r['result']['vias']} vias")
    r = execute(create_js(ch), timeout=300)
    if not r.get("success"):
        fail("create", r)
    created, new_vias = r["result"]["n"], r["result"]["newVias"]
    print(f"Created {created} items")
    if len(new_vias) == len(ch["create_vias"]):
        if new_vias:
            r = execute(refresh_js(new_vias), timeout=300)
            if not r.get("success"):
                fail("refresh", r)
            if r["result"]["bad"]:
                print(f"WARNING: {len(r['result']['bad'])} new vias did not return to their position: {r['result']['bad'][:10]}")
            print(f"Refreshed {r['result']['moved']} new vias (existing vias untouched)")
    else:
        print(f"WARNING: found {len(new_vias)} new vias, expected {len(ch['create_vias'])}: refresh skipped, no via was moved. "
              "If pcb_drc.py reports opens at new vias, move those vias 5 mil and back by hand.")
    r = execute("await eda.pcb_Document.save(); return true;")
    if not r.get("success"):
        fail("save", r)
    print("Saved. Now check with pcb_route_check.py and pcb_drc.py.")


if __name__ == "__main__":
    main()
