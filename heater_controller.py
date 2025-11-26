"""CircuitPython controller for a 6-channel heater with LED UI and thermistor mux."""
import time
import math
import board
import pwmio
import analogio
import digitalio
import neopixel
import rotaryio
from adafruit_debouncer import Debouncer

# Configuration constants
LED_PIN = board.GP26
LED_COUNT = 35
TEMP_LED_GROUPS = 6
TEMP_LEDS_PER_GROUP = 5
STATUS_LED_INDEX = {
    "select": 30,
    "all": 31,
    "heating": 32,
    "idle": 33,
    "cooling": 34,
}

THERMISTOR_BETA = 3950.0
THERMISTOR_R0 = 100000.0
THERMISTOR_T0 = 298.15  # Kelvin (25 C)
SERIES_RESISTOR = 100000.0  # Ohms in voltage divider
ADC_MAX = 65535.0
ADC_VREF = 3.3

HYSTERESIS_C = 2.0
SETTLE_TIME = 0.005
LONG_PRESS_S = 1.2

# Pin mapping
SELECT_PINS = [board.GP15, board.GP14, board.GP13, board.GP12, board.GP11, board.GP10]
ADC_PINS = [board.GP29, board.GP28, board.GP27]
HEATER_PINS = [board.GP9, board.GP8, board.GP7, board.GP6, board.GP5, board.GP4]

# Each thermistor uses one select pin and shares an ADC pin (two sensors per ADC).
SENSOR_MAP = [
    (0, 0),  # sensor 0 -> select GP15, ADC GP29
    (1, 0),  # sensor 1 -> select GP14, ADC GP29
    (2, 1),  # sensor 2 -> select GP13, ADC GP28
    (3, 1),  # sensor 3 -> select GP12, ADC GP28
    (4, 2),  # sensor 4 -> select GP11, ADC GP27
    (5, 2),  # sensor 5 -> select GP10, ADC GP27
]


def beta_temperature_c(resistance_ohms: float) -> float:
    """Convert resistance to Celsius using the Beta formula."""
    if resistance_ohms <= 0:
        return float("nan")
    inv_t = (1.0 / THERMISTOR_T0) + (1.0 / THERMISTOR_BETA) * math.log(resistance_ohms / THERMISTOR_R0)
    return (1.0 / inv_t) - 273.15


def configure_select_pins():
    pins = []
    for pin_id in SELECT_PINS:
        pin = digitalio.DigitalInOut(pin_id)
        pin.switch_to_output(value=False)
        pins.append(pin)
    return pins


def configure_adc_pins():
    return [analogio.AnalogIn(pin) for pin in ADC_PINS]


def configure_heaters():
    heaters = []
    for pin_id in HEATER_PINS:
        heaters.append(pwmio.PWMOut(pin_id, frequency=1000, duty_cycle=0))
    return heaters


def configure_button(pin=board.GP1):
    button_io = digitalio.DigitalInOut(pin)
    button_io.switch_to_input(pull=digitalio.Pull.UP)
    return Debouncer(button_io, interval=0.01)


class SystemState:
    IDLE = "idle"
    SELECT_HEATERS = "select_heaters"
    SET_TARGET = "set_target"
    HEATING = "heating"
    COOLING = "cooling"


class HeaterController:
    def __init__(self):
        self.select_lines = configure_select_pins()
        self.adcs = configure_adc_pins()
        self.heaters = configure_heaters()
        self.pixels = neopixel.NeoPixel(LED_PIN, LED_COUNT, brightness=0.35, auto_write=False)
        self.encoder = rotaryio.IncrementalEncoder(board.GP3, board.GP2)
        self.button = configure_button()

        self.mode = SystemState.IDLE
        self.target_c = 50.0
        self.active_heaters = [True] * len(self.heaters)
        self.selected_heater = 0
        self.last_press_time = None

    def read_sensor(self, sensor_index: int) -> float:
        select_idx, adc_idx = SENSOR_MAP[sensor_index]
        # Disable all select lines to isolate the network.
        for pin in self.select_lines:
            pin.value = False
        self.select_lines[select_idx].value = True
        time.sleep(SETTLE_TIME)

        raw = self.adcs[adc_idx].value
        voltage = (raw / ADC_MAX) * ADC_VREF
        if voltage <= 0.01:
            resistance = float("inf")
        else:
            resistance = SERIES_RESISTOR * ((ADC_VREF / voltage) - 1.0)
        return beta_temperature_c(resistance)

    def read_all_temperatures(self):
        return [self.read_sensor(i) for i in range(len(SENSOR_MAP))]

    def update_temperature_leds(self, temps):
        # Temperatures 0-29
        for sensor_index, temp_c in enumerate(temps):
            start = sensor_index * TEMP_LEDS_PER_GROUP
            leds_on = max(0, min(TEMP_LEDS_PER_GROUP, int(temp_c / 20.0 + 0.5)))
            for i in range(TEMP_LEDS_PER_GROUP):
                idx = start + i
                if i < leds_on:
                    color = (0, 100 + i * 20, 0) if temp_c < self.target_c else (100 + i * 25, 25, 0)
                    self.pixels[idx] = color
                else:
                    self.pixels[idx] = (0, 0, 0)

    def update_status_leds(self):
        # Clear status LEDs first.
        for idx in STATUS_LED_INDEX.values():
            self.pixels[idx] = (0, 0, 0)

        if self.mode == SystemState.SELECT_HEATERS:
            self.pixels[STATUS_LED_INDEX["select"]] = (0, 0, 120)
        if all(self.active_heaters):
            self.pixels[STATUS_LED_INDEX["all"]] = (0, 150, 0)

        if self.mode == SystemState.HEATING:
            self.pixels[STATUS_LED_INDEX["heating"]] = (200, 80, 0)
        if self.mode == SystemState.IDLE:
            self.pixels[STATUS_LED_INDEX["idle"]] = (0, 40, 120)
        if self.mode == SystemState.COOLING:
            self.pixels[STATUS_LED_INDEX["cooling"]] = (0, 0, 150)

    def update_target_display(self):
        # Use first 20 LEDs to show target in 5 C steps.
        steps = int(self.target_c / 5)
        for i in range(20):
            if i <= steps:
                self.pixels[i] = (120, 0, 120)
            else:
                self.pixels[i] = (0, 0, 0)

    def set_heater_output(self, idx: int, enabled: bool):
        self.heaters[idx].duty_cycle = 65535 if enabled else 0

    def control_heaters(self, temps):
        if self.mode != SystemState.HEATING:
            for i in range(len(self.heaters)):
                self.set_heater_output(i, False)
            return

        for idx, temp_c in enumerate(temps):
            if not self.active_heaters[idx]:
                self.set_heater_output(idx, False)
                continue

            if math.isnan(temp_c):
                self.set_heater_output(idx, False)
                continue

            heater_on = self.heaters[idx].duty_cycle > 0
            if temp_c < (self.target_c - HYSTERESIS_C):
                self.set_heater_output(idx, True)
            elif temp_c > (self.target_c + HYSTERESIS_C):
                self.set_heater_output(idx, False)
            else:
                self.set_heater_output(idx, heater_on)

    def handle_encoder(self):
        position = self.encoder.position
        self.encoder.position = 0
        if position == 0:
            return

        if self.mode == SystemState.SELECT_HEATERS:
            self.selected_heater = (self.selected_heater + position) % len(self.heaters)
        elif self.mode == SystemState.SET_TARGET:
            self.target_c = min(100.0, max(0.0, self.target_c + position * 1.0))

    def handle_button(self):
        self.button.update()
        now = time.monotonic()

        if self.button.fell:
            self.last_press_time = now
        if self.button.rose and self.last_press_time is not None:
            press_length = now - self.last_press_time
            self.last_press_time = None
            if press_length >= LONG_PRESS_S:
                self.enter_cooling_mode()
            else:
                self.handle_short_press()

    def handle_short_press(self):
        if self.mode == SystemState.SELECT_HEATERS:
            self.active_heaters[self.selected_heater] = not self.active_heaters[self.selected_heater]
            self.mode = SystemState.SET_TARGET
        elif self.mode == SystemState.SET_TARGET:
            self.mode = SystemState.HEATING
        elif self.mode in (SystemState.IDLE, SystemState.HEATING, SystemState.COOLING):
            self.mode = SystemState.SELECT_HEATERS

    def enter_cooling_mode(self):
        self.mode = SystemState.COOLING
        for heater in self.heaters:
            heater.duty_cycle = 0

    def refresh_leds(self, temps):
        if self.mode == SystemState.SET_TARGET:
            self.update_target_display()
        else:
            self.update_temperature_leds(temps)

        # Highlight selected heater during selection.
        if self.mode == SystemState.SELECT_HEATERS:
            start = self.selected_heater * TEMP_LEDS_PER_GROUP
            for i in range(TEMP_LEDS_PER_GROUP):
                idx = start + i
                current = self.pixels[idx]
                self.pixels[idx] = (max(current[0], 40), max(current[1], 40), current[2])

        self.update_status_leds()
        self.pixels.show()

    def loop_once(self):
        self.handle_button()
        self.handle_encoder()

        temps = self.read_all_temperatures()
        if self.mode == SystemState.COOLING:
            pass
        elif self.mode == SystemState.IDLE and any(self.active_heaters):
            self.mode = SystemState.SELECT_HEATERS

        self.control_heaters(temps)
        self.refresh_leds(temps)
        time.sleep(0.05)


def main():
    controller = HeaterController()
    controller.mode = SystemState.IDLE
    while True:
        controller.loop_once()


if __name__ == "__main__":
    main()
