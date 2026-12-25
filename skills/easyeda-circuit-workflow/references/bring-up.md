# Bring-up (first power-on of a new board)

The design is not finished when the Gerbers are exported. Check the first boards in a fixed order so a fault shows up before it damages anything. Prepare the expected values while the design is fresh, before the boards arrive.

## Before the boards arrive: expected-value table

Make one table from the power tree (`workflow-design.md` 0.3) and the schematic, and keep it next to the review files.

| Item | What to write |
|---|---|
| Rail resistance to GND (power off) | Rough expected value or "not a short" (more than about 100 Ω for most logic rails; large bulk C makes the meter reading climb slowly) |
| Rail voltage | Nominal and allowed range (from the regulator's tolerance) |
| Idle current per supply input | Expected value with firmware not yet running, and the current limit to set on the bench supply (about 1.5–2× the expected idle current) |
| Reset / enable / boot pins | Expected level at power-on |
| Clock | Frequency to see (crystal, oscillator) if it can be probed |
| Test point list | Which test pad or header pin measures each item (`design-checklist.md` D10) |

## Order on the bench

Do not skip ahead. Stop at the first step that fails and find the cause before going on.

1. **Look**: under a magnifier or a phone camera, check part orientation (diodes, polarized caps, IC pin 1, LEDs), solder bridges on fine-pitch pins, missing or tombstoned parts, and that the connectors are the right way round.
2. **Measure without power**: resistance from every rail to GND, and between rails that sit next to each other. A near-zero reading is a short; find it before applying power.
3. **Power with a current limit**: use a bench supply set to the rail voltage and the limit from the table (or a USB meter / fused cable if there is no bench supply). Watch the current as you switch on. If it hits the limit, switch off at once and feel for a hot part.
4. **Rails, reset, clock**: measure each rail voltage against its range, then reset/enable/boot pin levels, then the clock if it can be probed. Only then load firmware.
5. **Interfaces one by one**: programming/debug port first, then each bus or peripheral (I2C scan, UART echo, sensor read, motor/driver at low load). Bring up high-current loads (motors, speakers, radio transmit) last and watch the rail while they switch.
6. **Record**: write each measured value next to the expected value, with the date and board number. A mismatch that turns out to be a design error becomes a rule in this skill (generalized, no board names).

## Measuring ripple and noise

- Use the scope probe's short ground spring (or a coax pigtail soldered at the C), not the long ground clip. A long ground lead picks up the switching edge and shows ringing that is not on the board.
- Measure across the output C of the rail, with the scope bandwidth limit stated (20 MHz is the usual setting for ripple).
- First touch the probe tip to its own ground at the same spot to see the noise floor of the setup.
- Write the probe, ground method and bandwidth limit next to the result, because a different setup gives a different number on the same board.

## Sources

- ADI ripple-measurement notes and general bring-up checklists (summarized in the user's circuit/PCB material list)
- ADI AN-1144, "Measuring Output Ripple and Switching Transients in Switching Regulators": https://www.analog.com/en/resources/app-notes/an-1144.html
