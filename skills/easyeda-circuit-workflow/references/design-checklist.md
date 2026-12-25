# Circuit review checklist

ERC only looks at connections. The items below check **whether the circuit is electrically right**. Go through them after drawing the schematic and before moving to the PCB.
The review has two stages.
1. **Rule check**: 0 ERC errors, then confirm D1–D16 below one by one.
2. **Meaning review**: re-read the netlist the way a person would. Check that TX/RX are not swapped, that pins actually support the function, and that signal direction and Enable polarity are right. A rule check alone does not catch these mistakes (in the CircuitLM experiments, a large share of circuits that passed ERC were caught at this stage).

In the report, give each item one of **pass / not applicable / needs user decision / not evaluated**. Do not record what you could not check as a pass.

| # | Check item |
|---|---|
| D1 | Symbol pin numbers, names, and package checked against the datasheet (or the module pinout table). The pin table names the source of each chosen pin: datasheet title and revision (or URL) and page or table |
| D2 | Decoupling on every IC power pin (usually 0.1 µF), bulk C at the power input (10 µF or more) |
| D3 | Open-drain buses (I2C, etc.) have pull-ups. If a module already has pull-ups, duplication has been checked |
| D4 | Reset, Enable, and strapping pin states are defined. No floating inputs |
| D5 | Each input pin's voltage is within the receiver's rating (3V3 ↔ 5V). Level shifting or a divider added where needed |
| D6 | UART TX↔RX are crossed. Enable polarity (High/Low) is right |
| D7 | LED current-limit resistors and divider resistors are calculated, with the basis left as a schematic comment |
| D8 | For external power inputs (battery, adapter), the need for reverse-voltage protection, fuse, and TVS has been judged and the decision written down |
| D9 | The need for ESD protection on data lines leaving the board has been judged. A chosen part states its IEC 61000-4-2 contact rating (8 kV is a common test level) and a capacitance the interface can take |
| D10 | **Designed to be testable**: ① a measurement point (test point or exposed pad) on every power rail, with a GND measurement point next to signal measurement points ② programming/debug pins (UART, SWD, etc.) and I2C/SPI buses brought out to pads or headers ③ parts with uncertain values (filters, dividers, series R, extra decoupling) left as 0 Ω, solder-jumper, or do-not-populate (DNP) option pads ④ rails whose current must be measured have a breakable jumper or 0 Ω |
| D11 | Power budget: on each rail, the sum of the loads' maximum currents is within the regulator, charger, and connector ratings. Peak loads such as motors, speakers, and radio transmission are included |
| D12 | Inductive loads (motors, relays, solenoids) have a flyback diode or driver-internal protection. Power is separated, or a C is placed, so motor noise does not get into the MCU supply |
| D13 | **Footprints checked against the datasheet's recommended land pattern** (library ones too): top view or bottom view (mirrored), pin 1 location and silk mark, whether all shield/retention pins are present, recommended thermal vias for the exposed pad (EP), whether through-hole drills are finished diameter, whether connector pin numbering matches the manufacturer drawing and the mating cable plugs in the right way round. **Transistors and MOSFETs: check pin by pin** (gate, source, drain or base, emitter, collector) for the exact manufacturer part, also when replacing it: the same package can have another pin order, and neither ERC nor DRC sees it. Use the latest datasheet revision |
| D14 | **Thermal calculation**: for every linear regulator, current-limit resistor, and motor/LED driver, compute PD = (Vin − Vout) × I (I²R for resistors) and TJ = TA + θJA × PD, and check it is within the maximum rating (usually 125 °C). Datasheet θJA is based on a JEDEC test board with wide copper, so it is worse on a small 2-layer board. If the margin is small, add copper area or thermal vias, or switch to a switching regulator |
| D15 | There is one GND. If the schematic has several GND symbol types (AGND, DGND, PGND), the reason has been checked and where they meet on the PCB has been decided (`pcb-rules.md` W5) |
| D16 | **Ratings with margin and parts that will stay available**: every capacitor voltage, resistor power, semiconductor voltage/power and connector/inductor current is within the derating limits (`part-selection.md` Derating, `scripts/design_calc.py derate`). No NRND, end-of-life or obsolete parts, each with a dated source in `review/lifecycle.json` (`bom_audit.py --lifecycle`); single-source main ICs are named in the report |

## Notes: commonly used values

If you use a module, most of these are inside the module. Check them when placing chips directly.

- **When placing an MCU chip directly**: first find and follow the vendor's hardware design guide or schematic checklist (e.g. Espressif, RP2040/RP2350, STM32 ANs). Common items: 0.1 µF per power pin and bulk C at the input; for radio chips, a supply sized for the transmit peak current (hundreds of mA); RC on the Reset/EN pin (e.g. 10 kΩ + 1 µF, not floating); pull-up/pull-down on strapping and boot pins and no large C on those pins; 22–33 Ω series on USB D+/D− (close to the chip); a small C on ADC pins.
- **When using an MCU dev board or module**: most of the above is inside the module. Instead, check the module pinout table for pins wired to on-board LEDs or buttons, boot pins, and input-only pins, and avoid those pins.
- **I2C pull-ups** (TI SLVA689): Rp(min) = (VDD − 0.4 V) / 3 mA, Rp(max) = tr / (0.8473 × Cb). tr is 1000 ns for standard mode, 300 ns for fast mode. Small boards usually use 2.2–4.7 kΩ.
- **Taking power from USB-C**: a 5.1 kΩ pull-down on CC1 and CC2 **each**. Tying them together into one leaves e-marker cables delivering no power (the Raspberry Pi 4 mistake).
- **Ceramic capacitors** lose capacitance with DC bias. Leave margin on the voltage rating.
- **Crystal load caps**: C1 = C2 = 2 × (CL − Cs). CL is the crystal datasheet value; Cs (pin + board stray capacitance) is usually 2–5 pF. Leave the calculation as a comment (ST AN2867).
- **Decoupling combinations**: a large and a small value side by side (e.g. 10 µF + 0.1 µF) covers a wide frequency range. Ceramic X7R/X5R, rated at least 2× the applied voltage. If unsure whether one is needed, make the pad and leave it unpopulated (ADI StudentZone).
- **Ferrite beads** go only on the power side, never on GND. If needed, use a π filter with a C on each side of the bead (TI SZZA009). Pick the bead by its impedance curve at the noise frequency, not by the 100 MHz headline value, and check it at the real DC current: impedance drops a lot under DC bias, so keep the current well below the rated current (Würth ANP025).
- **Reference circuits and evaluation boards** are a starting point, not the answer. Check that the datasheet revision is current, and for parts there only for evaluation (measurement ferrites, jumpers, option resistors), know why before keeping or removing them.
- **Unused MCU pins**: by default leave them with a No-Connect mark (L13) and set them in firmware as output Low or input with internal pull-up/pull-down. Floating inputs draw current and pick up noise. Do not tie pins directly to GND or power (a short if accidentally set as output). If the datasheet defines how to handle them, follow it. If they might be used later, bring them out to test pads (D10).
- **If there are high-speed interfaces**: at the schematic stage, decide the list of high-speed nets, differential pair names (`_P`/`_N`), positions for series termination R and AC-coupling C, and the layer count (whether 4 layers) (`high-speed-rules.md` H1, M1, H6, DP1).
- **LDO stability**: besides dissipation (D14) and dropout at the lowest input voltage, check the output capacitor the datasheet requires (minimum capacitance and ESR range). Some older LDOs need some ESR and can oscillate with only a low-ESR ceramic on the output; use the cap type the datasheet names or a part rated "stable with ceramic caps". If the rail feeds analog or RF parts, check the PSRR curve at the noise frequency (e.g. an upstream switcher's frequency), not only the DC value.
- **Current sensing**: connect the sense amplifier to the shunt with Kelvin (4-wire) traces from the inner edges of the shunt pads, not from the high-current trace (`pcb-rules.md` W40). Low-side sensing is simple but lifts the load's GND; high-side sensing needs an amplifier rated for the common-mode voltage and can detect a short to GND. Apply resistor-power derating to the shunt.
- **Op-amp driving a capacitive load** (long cable, ADC input, large C): a unity-gain buffer is the most likely to oscillate. Add a small series R (tens of Ω) at the output, or choose a part rated for the load; check the datasheet's stability-vs-load graph.
- **Divider or sensor into an ADC**: the source impedance must let the sample capacitor settle; check the ADC's maximum source impedance, or add a small C at the ADC pin (D7, `design_calc.py divider`).
- **Pin map with firmware**: keep one pin table (net, MCU pin, function, boot/strap notes, datasheet source and page) next to the schematic and update it in the same change whenever pins are reassigned (`pcb-rules.md` W21), so firmware and board do not drift apart.
- **Reverse-voltage protection** options: Schottky diode (simple, voltage drop) → P-MOSFET (low loss) → ideal-diode controller (lowest loss, more parts). TI SLVAE57.

## Sources

- Espressif schematic checklist (example): https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c3/schematic-checklist.html
- TI SLVA689 I2C pull-ups: https://ti.com/document-viewer/lit/html/slva689
- TI SLVAE57 reverse-voltage protection: https://ti.com/document-viewer/lit/html/SLVAE57
- USB-C sink design: https://people.kernel.org/bleung/how-to-design-a-proper-usb-c-power-sink-hint-not-the-way-raspberry-pi-4
- azonenberg schematic checklist: https://github.com/azonenberg/pcb-checklist/blob/master/schematic-checklist.md
- Altium schematic review checklist: https://resources.altium.com/p/schematic-review-checklist
- ADI StudentZone decoupling: https://www.analog.com/en/resources/analog-dialogue/studentzone/studentzone-may-2017.html
- TI SLVAE85 LDO thermal: https://www.ti.com/document-viewer/lit/html/SLVAE85A/GUID-F9A2E4B1-1404-4BB6-82DF-EE4D891A582F
- ST crystal and load cap selection: https://community.st.com/t5/stm32-mcus/how-to-select-a-compatible-crystal-and-load-capacitors-for-stm32/ta-p/780236
- Design for Test (Applied EE Notebook): https://applied-ee.github.io/ee-notebook/docs/design-development/schematic-design/design-for-test
- AltiumLive footprint mistakes: https://resources.altium.com/p/diabolical-footprint-mistakes-and-how-avoid-them-altiumlive-2022
- Würth ANP025 ferrite bead selection: https://www.we-online.com/en/support/knowledge/application-notes
- CircuitLM paper: https://arxiv.org/html/2601.04505v2
