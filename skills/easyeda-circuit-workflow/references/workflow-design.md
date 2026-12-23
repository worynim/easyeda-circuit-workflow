# Workflow: requirements, parts, schematic, simulation

Steps 0.3–2 of the workflow in `SKILL.md`. Read this file when starting a new board or drawing/editing a schematic. `scripts/...` paths are relative to the skill folder.

## 0.3 Requirements and block diagram

Before choosing parts, make one table and one block diagram. For items the user did not state, write down an assumption and get it confirmed.

| Item | Example |
|---|---|
| Input power | Type (USB, battery, adapter), voltage range |
| Rails (power tree) | Per rail: source, voltage and allowed tolerance, maximum and peak current with margin (start +20%, +10% once measured), ripple budget for sensitive loads, power-on order dependencies (a rail or enable that must come up after another) |
| Functions/loads | Sensors, outputs, communication, parts people see and touch |
| Mechanical | Board size limit, connector/button/display positions, mounting holes |
| Assembly | Hand soldering / JLC assembly, layer count |
| High-speed signals | List of high-speed nets (interface, target impedance, length-mismatch limit), differential pairs. Judge by edge rate (`high-speed-rules.md` H1) |
| Specialist areas | None, or which items of "Scope and limits" apply (mains, high voltage, RF transmit, precision analog, high power, certification, DDR/PCIe…) |

The block diagram shows power flow and signal flow together. This table is the input to D11 (power budget), D14 (thermal), the trace-width calculation, and the layer-count decision (M1).

## 0.5 Part selection

Search for parts each time (`python3 scripts/jlc_part_lookup.py "10k 0402"`). Its list is sorted by stock, tier and price, **not by fit**: first drop the candidates that fail steps 1–4, then rank the rest by 5–7.
1. **Function and pins**: does what the circuit needs, pinout and package match (or the footprint can follow).
2. **Ratings with derating**: voltage, current, power and temperature within the derating limits (`design_calc.py derate`).
3. **Lifecycle and supply, before proposing the part**: look at the manufacturer page and search for a PCN/EOL notice; no NRND, last-time-buy or obsolete parts; enough stock, and a second source or "none". Record it in `review/lifecycle.json` (`part-selection.md` "Lifecycle and supply").
4. **Footprint and assembly**: the footprint exists and is correct, JLC can place it (or it is hand-soldered on purpose).
5. **In stock** at JLCPCB.
6. **Basic → Preferred Extended → Extended.** Extended adds a loading fee per part type.
7. **Lower total cost**: unit price at the order quantity + loading fee + minimum order quantity, not the 1-piece unit price alone.

Find the chosen C number in the EasyEDA library (`lib_Device.getByLcscIds`) and place it, then read back that the C-number property is still there after placing. Hand-soldered modules (MCU dev boards, charger modules, etc.) are an exception; say so in the report. Details in `references/part-selection.md`.

## 1. Schematic

1. Split the circuit into functional blocks and decide the flow of each block.
   - Flow is usually top→bottom, left→right. It is not an absolute rule.
   - **Do not automatically place series parts vertically.** Choose the direction that reads best, but **keep one direction within a chain.**
   - If a wire bends twice or more, try rotating the part.
2. Place parts tightly (5–10 between pins). Connect blocks with flags or net labels.
3. Align the heights of nearby power/GND flags.
4. Move the circuit into an empty area away from the title block and frame.
5. Name the main nets (LED_A, 3V3 …). Put the voltage in power net names (`3V3`, `5V`, `VBAT`; not just `VCC`). Move auto-generated labels if they overlap.
   - Check pin numbers and names against the library symbol or datasheet. Do not write them from memory. If the part is not in the library, stop and ask.
   - For every pin you choose (MCU GPIO, strapping, ADC, power, connector pins), record the source in the pin table: datasheet title and revision (or URL) and the page or table number (`design-checklist.md` D1). A pin without a source counts as not checked.
   - Mark intentionally unused pins with No-Connect.
   - Name differential pairs as matching `<name>_P`/`<name>_N`, and attach target impedance and length mismatch to high-speed nets as placement notes (L17).
   - Attach intent that the artwork must respect as placement notes: "this C next to the power pin", "this trace max 1 A", "keep away from noise source" (`schematic-rules.md` L16).
6. Keep Designator/Value **in the same position on every part (default: right of or below-right of the part), consistent within 1 grid**.
7. Run verification.
   ```bash
   python3 scripts/sch_erc.py                          # ERC, must be 0
   python3 scripts/sch_layout_check.py --parts U1,R1,C1  # layout rules L4–L10, L12, L15, R3, R8
   ```
   For multiple sheets use `--page <number|name>` or `--all-pages`. List sheets and PCBs with `python3 scripts/eda_exec.py --docs`. Other scripts that read schematics or PCBs also accept `--page`, `--pcb`.
8. Zoom into screenshots and check by eye (save a region with `scripts/sch_snap.py`, or use the zoom of a screen-control tool). Look for overlaps and awkwardness the automatic checks miss. Before writing "no overlaps", read every piece of text one by one.
9. Go through the **circuit checklist** (`references/design-checklist.md`). After the D1–D16 rule checks (including footprint cross-check, thermal calculation, and test pads), re-read the netlist for a meaning review (TX/RX, pin functions, logic levels).
   Calculate part values with the script and paste its output line as the schematic comment (D7, D14):
   ```bash
   python3 scripts/design_calc.py led --vs 3.3 --vf 2.0 --i 0.005      # also: crystal, ldo, divider, buck, derate
   ```

**Netlist diff on every edit.** Before changing a schematic, save its netlist; after the change, compare and name what was meant to change:
```bash
python3 scripts/sch_netlist_diff.py snap review/net_before.json
# ... edit ...
python3 scripts/sch_netlist_diff.py diff review/net_before.json --expect U1.5,U1.6,Q2   # pins (U1.5) or whole parts (Q2)
```
It compares which pins share a net, not net names, so auto names (`$1N...`) that change by themselves show only as renames. A pin outside `--expect` that joined, left or moved between nets is UNEXPECTED (exit code 1): fix it, or explain why it was meant and add it. Take a new snapshot before the next edit.

**Edit incrementally.** To fix a schematic or PCB, change only what needs changing (move, relabel, replace that part). Never wipe and redraw the whole sheet or board.

Do not touch parts the user drew themselves. Even if a check flags them, only report it. When continuing on a schematic or placement the user edited by hand, **first read and record the current state (part positions, wires, labels)** and edit on top of it. Leave placement outside the scope of work as it is.

**Confirm work results by reading them back.** Do not trust the API's success response or a judgment that "it's done" (`api-pitfalls.md` "Confirming results").

## 2. Simulation (only for circuits that allow it)

```bash
python3 scripts/easyeda_to_spice.py --fetch --save-netlist sim/x.netlist.json --vsrc +5V=5 -o sim/x.cir --run
```
Requires ngspice. Only R/C/L/D/LED are supported. Use the per-net currents directly when calculating PCB trace width.
