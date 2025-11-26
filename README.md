# MbHS

Welcome to the MbHS project repository.

## Description

This project is hosted on GitHub and contains the source code and documentation for MbHS.

## Getting Started

To get started with this project, clone the repository and follow the setup instructions in the documentation.

### Prerequisites

- Git
- [Add other prerequisites as needed]

### Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/SavuSavu/MbHS.git
   ```

2. Navigate to the project directory:
   ```bash
   cd MbHS
   ```

3. [Add installation steps as needed]

## Usage

This repository now includes a CircuitPython example for an RP2040 Zero that drives six heater channels with thermistor feedback and a 35-pixel NeoPixel status bar.

- Main firmware: `heater_controller.py`
  - GPIO assignments: thermistor selects on GP15–GP10, ADCs on GP29/GP28/GP27, heater PWMs on GP9–GP4, pixels on GP26, encoder on GP3/GP2 with a push button on GP1.
  - Modes: select heaters → set target temperature → heat; long-press the button for cooling/power cut.
  - LEDs 0–29 show temperatures by groups of five pixels per sensor; LEDs 30–34 indicate Select Heaters, All Heaters, Heating, Idle, and Cooling.
- Thermistor wiring notes: see `THERMISTOR_MUX.md` for the "poor man's mux" wiring that multiplexes six 100 kΩ NTCs onto three ADC pins using six select GPIOs.

To deploy, copy `heater_controller.py` to the RP2040 Zero running CircuitPython along with the `adafruit_debouncer` library, then power the board and interact via the rotary encoder/button.

## Contributing

Contributions are welcome! Please feel free to submit a pull request.

## License

[Add license information here]

## Contact

For more information, please contact the project maintainer.
