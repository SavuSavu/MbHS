# "Poor Man's Mux" for Six 100k NTC Thermistors

This approach time-multiplexes six thermistors onto three ADC channels using six digital "select" pins. Each thermistor forms a voltage divider with a fixed 100 kΩ resistor to ground; the top of the thermistor is driven by a dedicated GPIO that is normally low (or configured as input) to keep the node high-impedance when inactive.

## Wiring per thermistor
- Thermistor top lead → its select pin (GPIO).
- Thermistor bottom lead → ADC node.
- 100 kΩ resistor from the same ADC node → ground.
- ADC node also connects to one of the three MCU ADC pins (two thermistors share each ADC pin).

### Channel pairing
- Sensors 1–2 share ADC0 (GP29) with selects GP15 and GP14.
- Sensors 3–4 share ADC1 (GP28) with selects GP13 and GP12.
- Sensors 5–6 share ADC2 (GP27) with selects GP11 and GP10.

## How it works
1. All select pins stay LOW by default, de-energizing the dividers.
2. To read one thermistor, set only its select pin HIGH, wait a few milliseconds for the node to settle, and sample the corresponding ADC pin.
3. Convert the measured voltage to resistance using the divider equation: `R_therm = R_series * (Vref / Vout - 1)`.
4. Return the select pin LOW before moving to the next sensor.

Because only one thermistor is powered at a time, the ADC line sees a single divider and the readings stay isolated without an analog switch IC. Keep the ADC sampling rate modest (e.g., ~20 Hz total) to limit self-heating.
