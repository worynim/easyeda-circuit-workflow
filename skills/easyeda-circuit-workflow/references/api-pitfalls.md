# EasyEDA Pro API usage and pitfalls (checked on V4.1.128)

The full API reference is in easyeda-api-skill. This document collects only what actually got stuck and calls confirmed to work.

## Connection

Two ways to reach the editor. `eda_exec.py` (and every script that uses it) picks the built-in CLI when it finds it
(`EASYEDA_BACKEND=auto|cli|bridge`).

**Built-in CLI (client 4.1.70+, the default)** — nothing to install or start besides the client.
- Executable: `easyeda-pro` (international) or `lceda-pro` (mainland). On macOS it is
  `/Applications/EasyEDA-Pro.app/Contents/MacOS/EasyEDA-Pro` and is often not on `PATH`; set `EASYEDA_CLI` to it if
  the script does not find it.
- Check: `easyeda-pro doctor` must print `"connected":true,"versionMatch":true`. If not, start the client.
- Session = one editor window. `python3 scripts/eda_exec.py --sessions` lists them (windows the user opened count too).
  With one live window the scripts use it; with several, set `EASYEDA_SESSION=<sessionId>`.
- A project can be opened without a window: `easyeda-pro open --path <project> --headless true` returns a session id;
  close it afterwards with `easyeda-pro session close --session <id> --destroy`. `.eprj3` folder projects stay in
  two-way sync with the editor.
- The JS runs as an async function body, as with the bridge. `ok:true` only means the code ran: throw in the JS when the
  operation's result is wrong. Code goes through `--code-file -` (stdin), so length is not limited.
- Discover, do not recall: `easyeda-pro --help`, `easyeda-pro --search <word>`, `easyeda-pro doc api --class-name
  <Class>` (methods), `... --method-name <m>` (signature), `easyeda-pro doc api --search <word>`. Subcommands take a
  space (`session list`); `<cmd> <sub> --help` prints the top-level help on 4.1.128, so read `<cmd> --help` instead.
- MCP: `easyeda-pro --mcp stdio` gives three generic tools (`help`, `discover`, `call`). The scripts here do not need it.
- PCB scripts read the active document. In a headless session open the PCB first (`eda_exec.open_pcb_js`), as
  schematic scripts already do with `--page`.

**Bridge (older clients)** — `EASYEDA_BACKEND=bridge`.
- Bridge server: the user starts it. In auto mode, running it in the background may be refused.
  ```
  node ~/.claude/skills/easyeda-api-skill/scripts/bridge-server.mjs
  ```
  Ports 49620–49629, `POST /execute`.
- The bridge has no authentication. Tell the user to turn it off when the work is done.
- `run-api-gateway` extension setup:
  - Enable it in Extension Manager → Installed. The gray "Disabled" text is a status indicator, not a button.
  - The Config tab appears only after enabling. Turn on "Allow interactive with external" and "Show at header menu" there.
  - An API Gateway menu then appears to the right of Help, with Reconnect inside it.
  - The extension tries to connect to the bridge only 5 times at startup. If the bridge was started later, press Reconnect.

Run: `python3 scripts/eda_exec.py 'return await ...'` or `-f file.js`. Either backend returns `{success, result}` or
`{success: false, error}`.

## Confirming results

- **Do not trust the API's "success" response or your own "done" judgment.** After work, read back to confirm: for schematics, part/pin/net counts from the netlist; for PCBs, `sync_check.py` and `pcb_drc.py`. In both a JLCPCB case that used the same bridge and LLM routing experiments, "done" reports differed from reality.
- Many methods return `null` on failure instead of throwing. Check return values.
- Use enums (`EPCB_LayerId.TOP`) for values like layers where possible. Do not guess signatures; check easyeda-api-skill's `references/`. If it is not in the docs, it does not exist.
- Calls are cut off at 30 seconds. Split large jobs.

## Schematic

**The schematic API works only when a schematic page is active.** With a PCB open it fails ("请先调用 dmt_EditorControl.openDocument…") or returns empty values. The scripts prepend `eda_exec.OPEN_SCH` to open the first schematic page first.

| Task | Call / pitfall |
|---|---|
| Find a part | `eda.lib_Device.getByLcscIds([...])`. Keyword search is `lib_Device.search(key)`, property search is `searchByProperties`. Stock and Basic status do not come from this API, so choose with `jlc_part_lookup.py` and then look up by C number |
| Supplier property | **After placing a part or editing its name/value, read back that the LCSC number property (`Supplier Part`, etc.) is still there.** In a JLCPCB case using the same bridge, parts placed via the API lost the property, and an edit that only changed the name erased it again |
| Place / edit a part | `sch_PrimitiveComponent.create / modify(id, {x, y, rotation, mirror, designator, addIntoPcb})` |
| Sheet size | Change the frame through the title block: `dmt_Schematic.modifySchematicPageTitleBlock(true, {"Page Size":f("A3"), "Width":f(1654), "Height":f(1169), "X Region Count":f(8), "Y Region Count":f(6)})` with `f=v=>({showTitle:false,showValue:false,value:v})`. Every item needs both booleans or the call fails. The A3 title block lands at about x 942–1644, y 15–191. `renderRegion` does not draw the frame; capture it with `sch_snap.py` |
| Moving blocks | No API moves primitives to another sheet; merging sheets means recreating the content on the target sheet from its definition, then `dmt_Schematic.deleteSchematicPage`. `sch_PrimitiveComponent.modify(id,{x,y})` moves only the part; its wires stay behind. Translating wires one at a time puts some on top of not-yet-moved wires and EasyEDA merges them (later `get(id)` returns undefined, names mix). To move a block, delete its wires and recreate them at the new position, or move wires in an order where none lands on another. Read the connections back afterwards |
| Power/GND flags | `sch_PrimitiveComponent.createNetFlag('Power'|'Ground', net, x, y)`. **Flags cannot be modified** ("仅当器件类型为元件时…" error). Delete and recreate. If an error occurs, the work done before it is left half applied, so read the state again |
| Pin coordinates | `sch_PrimitiveComponent.getAllPinsByPrimitiveId(id)` |
| Wires | `sch_PrimitiveWire.create([x1,y1,x2,y2,...], net?)`. Giving a net name again to a wire on a net that has a flag causes an ERC ONENETNAME warning. Give names only to nets without flags |
| Naming a net | `sch_PrimitiveWire.modify(id, {net:"LED_A"})`. A label is created automatically and may overlap a part body. Find the Name attribute in `sch_PrimitiveAttribute.getAll(wireId)` and move it with `modify(attrId, {x, y, rotation:0})` |
| Labels (Designator/Value) | `sch_PrimitiveAttribute.getAll(componentId)` → `modify(attrId, {x, y})`. The text anchor is bottom-left |
| bbox | `eda.sch_Primitive.getPrimitivesBBox([ids])`. Not in `sch_Document` (HTTP 500) |
| ERC | `sch_Drc.check(true,false,true)`. Right after saving it may return the previous result, so run it once more |
| Netlist | `sch_Netlist.getNetlist("JLCEDA")` (JSON). **With a PCB document open it returns an empty string.** Open the schematic page first: `dmt_EditorControl.openDocument(pageUuid)` |
| SPICE | EasyEDA Pro does not export SPICE. Convert with `easyeda_to_spice.py` (only R/C/L/D/LED supported; the rest are commented out) |
| Move the view | `dmt_EditorControl.zoomToRegion(x1, y1, x2, y2)` |
| Exclude from PCB | `sch_PrimitiveComponent.modify(id, {addIntoPcb:false})`. Keeps reference circuits from diverging from the PCB netlist |

## PCB

Units are mil and y is + upward. Layers: 1 Top, 2 Bottom, 3 Top Silk, 11 Board Outline, 12 Multi.

| Task | Call / pitfall |
|---|---|
| Apply schematic | **First compare the schematic netlist with the PCB pad nets using `scripts/sync_check.py`.** Then calling `pcb_Document.importChanges()` **opens a confirmation dialog**. Look at the screen with computer-use, check the items, then press Apply Changes. If the dialog has unexpected items, stop and ask the user. After applying, run `sync_check.py` again and check there are 0 differences. If the same Designator appears in both "not in PCB" and "only in PCB", the schematic and PCB Unique IDs differ and importChanges **silently skipped** that part (a pitfall confirmed in the easyeda-mcp repository) |
| Outline | Make a rounded rectangle with `pcb_MathPolygon.createPolygon(['R', x, y, w, h, rot, round])` and then `pcb_PrimitivePolyline.create('', 11, poly, 10)` |
| Parts | `pcb_PrimitiveComponent.modify(id, {x, y, rotation})`. **Rotating 180° also flips the Designator** → see the Designator row below |
| Designator | `pcb_PrimitiveAttribute.modify(id, {x, y, rotation:0})`. Anchor is bottom-left (alignMode 3); `alignMode:5` centers it |
| Renaming a PCB designator | `pcb_PrimitiveComponent.modify(id, {designator})` is ignored when the new value equals the Designator attribute (silk) text already shown. Change it to a temporary value (`R3_TMP`) first, then to the target. Import Changes matches parts by unique ID, so it reports "No changes" for a designator mismatch |
| Tracks | `pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, widthMil)`. Make 45° bends directly with diagonal segments |
| GND polygon | `pcb_PrimitivePour.create(net, layer, poly, fillMethod, preserveSilos=false, name)` → `eda.pcb_PrimitivePour.rebuildAllCopperRegions()` (not on `pcb_Document`). Islands can remain even with preserveSilos false: remove them with keepout regions or stitching vias, then check RC-K |
| Copper fill | `pcb_PrimitiveFill` (a solid copper shape on a net, not a pour). Read it separately from pours; `pcb_route_check.py --save` dumps it as `copperFills` |
| Keepout region | `pcb_PrimitiveRegion.create(layer, poly, ruleTypes, name)`. Rule types: 2 no components, 5 no wires (traces and vias), 6 no fills, 7 no pours. A region with 5 over a part's pins flags every trace leaving those pins; to block only the pour, use 7. A full keepout (antenna) is [5, 6, 7] on every copper layer. Rectangle: `pcb_MathPolygon.createPolygon(['R', x, yTop, w, h, 0, 0])`. Dumped as `regions` |
| View | `pcb_Document.navigateToRegion` only pans, it does not zoom. Use `zoomToBoardOutline` or `dmt_EditorControl.zoomToRegion` |
| 3D view | No API. Open View → 3D Preview with computer-use and capture the app window |
| Layer count / inner layers | `pcb_Layer.setTheNumberOfCopperLayers(4)` (BETA). Layer IDs: 1 top, 2 bottom, inner layer n = 14 + n (15·16 on 4 layers). The inner layer type is `type` in `pcb_Layer.getAllLayers()`: `SIGNAL` (normal copper; make the GND plane with a fill) or `PLANE` (negative plane layer). On PLANE layers, splits are not read as fill pieces, so `pcb_hs_check.py`'s reference-plane check becomes "not evaluated". To check it, keep inner layers as SIGNAL and lay a GND pour. Read the stackup (prepreg thickness) with `pcb_Layer.getStackup()` and confirm it matches the fab's stackup |
| Differential pairs / equal length | `pcb_Drc.createDifferentialPair(name, P net, N net)`, `getAllDifferentialPairs()` (→ `{name, positiveNet, negativeNet}`), `createEqualLengthNetGroup(name, [nets], color)`, `createNetClass`. All BETA. Read back after creating to confirm. Route the pair itself (keeping spacing) with EasyEDA's differential pair routing tool (Route → Differential Pair), or make the two traces parallel with planned routing |
| Fill pieces | Read the fill result with `pcb_PrimitivePoured.getAll()` → `getState_PourFills()` (`fill`, `path.getSource()` per piece). The keep-islands option is the pour's `getState_PreserveSilos()`. `pcb_route_check.py` check RC-K uses this to find floating copper (W28). This dump was written from the easyeda-api-skill reference; the first time it runs on a real board, check once that the piece count matches the screen |
| DRC | `pcb_Drc.check(true,false,true)`. With the third argument true, it returns **a list of violations** rather than a count. `pcb_drc.py` prints a count per rule and the first violations of each (`--full` for all, `--save` for a file); put the list in the report as a table. Rules: `getCurrentRuleConfigurationName()`, `getCurrentRuleConfiguration()` (BETA, returns `undefined` on failure), `getNetRules()`, `getNetByNetRules()`, `getRegionRules()`, `getAllNetClasses()`. The configuration's inner format is "decided by EDA" and not documented, so `pcb_drc_rules.py` finds values by key name. The first time it runs on a real board, compare its values with Design → Design Rules and adjust `classify()` if a kind is missed |
| Autorouting | There is a built-in API `pcb_Document.autoRouting(props)` and a background variant `startAutoRouting` (easyeda-api-skill reference). Not used in the default procedure (`pcb-rules.md` notes) |
| Net names | `pcb_Net.getAllNetsName()`. Names starting with `$` are nets that were not named in the schematic |
| Output | `pcb_ManufactureData.getGerberFile / getBomFile / getPickAndPlaceFile` return File objects. They have no extension, so `export_fab.py` adds one. BOM and pick-and-place files are UTF-16 tab-separated. A `null` return means generation failed: treat it as a failure, not a skipped file |

## computer-use

- The target app bundle id is `com.easyeda.pro`. Coordinate clicks sometimes do not work on checkboxes; click using the element_index found with `app_ax_find`.
- When done, release the lock with `app_release`.
- For screenshots, zoom into just the circuit area with `app_zoom` and save it (cp the blob path). Without a screen-control tool, use `scripts/sch_snap.py` (saves a zoomed schematic/PCB region) and `scripts/pcb_snap.py`, and for GUI actions that truly need a click, ask the user specifically what to press.

## Writing PCB routing and silkscreen scripts

- **Delete traces by ID, not by a filter.** A condition such as "net X on layer 2" also catches traces drawn earlier that should stay. List the candidates (ID, net, layer, end points), check them against the plan, then delete those IDs.
- EasyEDA splits a trace in two where another trace T-joins it. Checks that look at a single segment see a junction there; `pcb_route_check.py` treats the two collinear pieces as one trunk.
- Newly created vias sometimes show as unconnected in DRC. Moving the via 5 mil and back refreshes the connection info. **Move only the vias you just created** (ID difference before/after creation), never every via on the board: that also touches the user's vias. `pcb_route_apply.py` does this and reads the x back to confirm the via returned.
- The routing apply script takes a list of bend points per net (planned routing, `pcb-rules.md` W15) and creates them with `pcb_PrimitiveLine.create`. `scripts/pcb_plan_route.py` (check) and `scripts/pcb_route_apply.py` (apply) do this. Before applying, check angles (0/45/90), clearance to other nets, outline, body keepouts, and via-to-pad clearance with the script. Include the last segment that reaches the pad center in the clearance check. Otherwise you get Track-to-Track clearance errors.
- If you use a grid router directly, some connections get trapped depending on net order. You can solve it by iterating: move failed connections to the front and route again. The resulting shapes still need to be cleaned up to match W15.
- There is no teardrop API. Add them through the Tools → Teardrop menu (UI). EasyEDA's top menus are web menus, so they are not in `app_menu` and do not open with background clicks either. Use full screen control, or have the user do it.
- Moving a Designator: `pcb_PrimitiveAttribute.modify(id,{x,y,rotation,fontSize,lineWidth,alignMode})`. Overlap check: `pcb_Primitive.getPrimitivesBBox`. Board text: `pcb_PrimitiveString.create(layer 3|4, x, y, text, 'default', 40, 6, 5, 0, false, 0, false, false)`. Keep the mirror argument false for bottom (4) text too. EasyEDA flips it on the bottom layer by itself, so passing true flips it twice.
- Per-layer snapshots: `pcb_Layer.setLayerVisible([layers...], true)` then `getCurrentRenderedAreaImage`. The second argument is not "turn on" but **"hide the layers not listed"**. When done, call `setLayerVisible()` with no arguments to show all layers again. `scripts/pcb_snap.py` does this.
- Part-outline silk coordinates cannot be obtained from the API. To check silk overlaps, temporarily hide the Designators (or move them off the board), make **an image of only the silk layer** (top 3+11, bottom 4+11), align mil coordinates to pixels using the board outline, then check candidate text positions in pixels. Include pads, vias, traces, and other text as obstacles. `scripts/pcb_silk_place.py` does preparation, capture, position finding, and applying in one go, and returns any text it could not place to its original position.
- Module name text only looks for a position close to its part (within about 4 mm). Further away, it looks like another part's name.
