# PCB artwork conventions research (routing and silkscreen)

Background material for `pcb-rules.md`. Sources are semiconductor-vendor documents, EDA-company and PCB-fab guides, and open-source hardware company material. The IPC originals are paid and were not read directly; parts where a blog cites IPC are marked "unverified".
**Where this research and `pcb-rules.md` differ, `pcb-rules.md` applies.** Known differences: splitting directions (top horizontal, bottom vertical) is not used because it cuts the GND side (W16), and text reads in one direction, 0°, with 90° only when unavoidable (S2).

## 1. Summary: artwork that looks hand-drawn by a person

| # | Common problem | Convention | Basis |
|---|---|---|---|
| A | Exiting a pin diagonally right away | From SMD pins, first go straight at 0°/90°, and make the first bend about 1 mm past the pad edge (through-hole is an exception) | Altium SMD Entry / SMD-to-Corner rules |
| B | Small jogs and zigzags from the autorouter | Long straight runs + 1–2 45° bends following a **route plan (channels)**. Bundle traces going the same way **side by side at equal spacing** (like a bus) | SparkFun, Autodesk |
| C | Traces mixed on both sides fragment the GND plane | Signals on one side, the other side mostly GND plane. Opposite-side traces only as short hops. If both sides must be used, split directions, e.g. top horizontal and bottom vertical | Altium, MIT, Microchip 2-layer guides |
| D | Traces graze past pads | Enter the pad **with a branch**. Pass between pins only when clearance is enough | SparkFun forum |
| E | Designators overlap outlines and other silk | **Outside the part-outline silk**, not overlapping pads, vias, or other text. One or two reading directions (0°, 90°) | Cadence, JLCPCB, Altium |
| F | No module names or pin names | **Pin names** on connectors and headers, names on modules, +/− on power, board name and version in one place | Adafruit, Hackaday, DigiKey |
| G | No teardrops | Teardrops on through-hole pins and vias (no side effects on boards without high-speed signals) | Recommended by IPC-2221A (per citing sources), Altium |

## 2. Semiconductor-vendor documents

### Espressif — wireless MCU hardware design guide (PCB Layout Design)
- Recommends 4 layers but allows 2. On 2 layers, **signals and parts on one side, GND on the other**.
- Do not break the GND plane under RF, the crystal, or the chip. With a module, this part is inside the module. No copper or parts under and in front of the module antenna is a common recommendation.
- Recommends surrounding signal lines such as UART with GND copper and stitching them with GND vias.

### TI
- SLVA959 (motor driver layout best practices): place and route high-current path parts first, the control section in a quiet area, and make GND a stable reference.
- Common 2-layer board layout: decoupling caps on the same side as the IC, connected without vias. Slow control signals may use the opposite side and vias.
- Class D amplifiers (SLAA896, etc.): keep the switching node (speaker output) area small, and the power pin → decoupling → GND path short and wide.

### Analog Devices
- Keep filterless class D amplifier output traces short, with the +/− traces side by side.
- "Staying Well Grounded" (Analog Dialogue): **an unbroken GND plane** is more practical than a star ground.
- For high-current loads such as amplifiers and motor drivers, run power and GND side by side and short, and keep their GND return current from passing through the MCU/analog GND path.

### Digital MEMS microphones (I2S/PDM)
- Evaluation boards usually have just one 0.1 µF bypass C. Keep data and clock lines short and away from switching and clock noise.

## 3. What well-known boards and open-source hardware companies look like

- **SparkFun** (EAGLE guide, "According to Pete"): traces are straight + 45° bends, no 90°, T-branches allowed. Do not design at the fab minimum. **Placement decides artwork quality.** Use a GND plane. Do not put vias over silk text, and cover vias with solder mask (tenting).
- **Adafruit Feather family**: large **pin names in silk** next to the headers, on both sides. Triangle marks for polarity and pin 1. A board name logo. Small-part Designators are omitted or kept small, prioritizing information people must read (pin names, polarity).
- **Hackaday "making helpful PCBs"**: pinout in silk on every connector, on every side it is accessed from. Board version number in one place.
- Common look: signals going the same way run side by side in **parallel bundles**, bending together at 45°. Traces leaving a pin row **come out briefly perpendicular to the pins** and then join the bundle.

## 4. Silkscreen placement conventions

| Item | Recommendation | Source |
|---|---|---|
| Position | Close to the part, **not under the part body or on the outline**. Visible after soldering | Cadence checklist, JLCPCB, Flux |
| Overlap | Never overlapping pads or solder areas. Also avoid vias (ink drops out of open vias over 0.4 mm) | DigiKey, Hackaday.io, SparkFun |
| Reading direction | **Only two directions**: left→right (0°), bottom→top (90°). No upside-down or mirrored text (bottom side is drawn mirrored so it reads correctly after fabrication) | JLCPCB, AtlasPCB (cites IPC-7351, unverified) |
| Size | Height ≥ 1.0 mm (0.035 inch or more, 0.05 inch recommended), stroke width ≥ 0.15 mm | Hackaday.io, VSE |
| Timing | Tidy last, after placement and routing are done | Hackaday.io |
| Content | Designator, polarity/pin 1, connector pin names, board name and version | DigiKey, Adafruit, Hackaday |

## 5. Teardrops

- Widen where pads/vias meet traces so the connection is not broken by drill misregistration (breakout). They also resist mechanical stress better.
- IPC-2221A recommends them as a reliability method (cited by Altium, PCBWay).
- Be careful on high-speed and impedance-controlled traces, since they change the impedance. On boards without high-speed signals, **add them to every through-hole pin and via**.

## Sources

- Espressif PCB Layout Design (ESP32-C3 example): https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c3/pcb-layout-design.html
- Espressif PCB Layout Design (ESP32-C2 example): https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c2/pcb-layout-design.html
- TI SLVA959B motor driver layout: https://www.ti.com/document-viewer/lit/html/SLVA959B/GUID-6DD955E8-D335-46E1-8D60-031CDD9B0408
- TI SLAA896 (class D layout): https://ti.com/lit/pdf/slaa896
- ADI Staying Well Grounded: https://www.analog.com/en/resources/analog-dialogue/articles/staying-well-grounded.html
- Altium SMD Entry rule: https://altium.com/documentation/altium-designer/pcb-smt-rule-smd-entry
- Altium 2-layer GND plane: https://resources.altium.com/p/understanding-ground-planes-your-two-layer-pcb
- MIT PCB class material: https://pcb.mit.edu/lectures/recitations/IAP2026PCBClassRecitation05.pdf
- Microchip 2-layer boards: https://onlinedocs.microchip.com/oxy/GUID-52972CAB-8C1D-44E1-99A1-4899C2769960-en-US-2/GUID-FCA6F4C8-473A-497F-A0AE-42F4DEE9B54F.html
- SparkFun According to Pete: https://sparkfun.com/news/1248
- SparkFun Better PCBs in Eagle: https://sparkfun.com/tutorials/115
- DigiKey PCB Best Practices: https://www.digikey.com/en/resources/design-tools/pcb-best-practices
- Adafruit Feather RP2040 pinouts: https://learn.adafruit.com/adafruit-feather-rp2040/pinouts
- Hackaday helpful PCBs: https://hackaday.com/2023/05/09/share-your-projects-making-helpful-pcbs
- Cadence silkscreen guide: https://resources.pcb.cadence.com/blog/2022-essential-pcb-silkscreen-guidelines-for-layout
- JLCPCB reference designators: https://jlcpcb.com/blog/pcb-reference-designators
- Altium silkscreen guide: https://resources.altium.com/p/your-guide-pcb-silkscreen
- Altium teardrops: https://resources.altium.com/p/how-to-increase-design-yield-quality-with-teardrops
- Altium trace routing and solder joints: https://resources.altium.com/p/pcb-cad-design-for-manufacturing-guidelines-how-trace-routing-can-affect-solder-joints
