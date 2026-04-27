"""
Industrial Peripherals

Simulates industrial-grade peripherals attached to the microcontroller:
    - Furnace temperature sensor (800-1200°C range)
    - Pipeline pressure sensor (0-10 bar)
    - Conveyor belt motor (PWM speed control with inertia)

Peripheral Register Map (base: 0x1030):
    0x1030 : TEMP_LOW    (temperature reading, low byte)
    0x1031 : TEMP_HIGH   (temperature reading, high byte)
    0x1032 : PRESSURE    (pressure reading, 0-255 maps to 0-10 bar)
    0x1034 : MOTOR_SPEED (target speed, 0-255)
    0x1035 : MOTOR_RPM_L (actual RPM, low byte)
    0x1036 : MOTOR_RPM_H (actual RPM, high byte)
"""

import math
import random
from typing import Optional, Callable
from simulator.memory import PERIPH_START, MemoryRegion

REG_TEMP_LOW = 0x00
REG_TEMP_HIGH = 0x01
REG_PRESSURE = 0x02
REG_MOTOR_SPEED = 0x04
REG_MOTOR_RPM_L = 0x05
REG_MOTOR_RPM_H = 0x06


class FurnaceTemperature:
    """Simulates an industrial furnace temperature sensor."""

    def __init__(self):
        self.temperature = 850.0  # Starting temp in Celsius
        self.target = 950.0      # Equilibrium target
        self.noise_amplitude = 5.0
        self.drift_rate = 0.3    # How fast temp drifts toward target
        self._tick_count = 0
        self._overheat_mode = False
        self._overheat_rate = 2.0

    def tick(self):
        self._tick_count += 1
        noise = random.gauss(0, self.noise_amplitude)

        if self._overheat_mode:
            # Simulate runaway temperature increase
            self.temperature += self._overheat_rate + noise * 0.5
            self.temperature = min(self.temperature, 1500.0)
        else:
            # Drift toward target with noise
            diff = self.target - self.temperature
            self.temperature += diff * 0.01 * self.drift_rate + noise
            # Add slow sinusoidal variation (realistic thermal cycling)
            self.temperature += math.sin(self._tick_count * 0.02) * 2.0

        self.temperature = max(0.0, min(1500.0, self.temperature))

    def set_overheat(self, enabled: bool):
        self._overheat_mode = enabled

    def get_reading(self) -> int:
        """Return temperature as a 16-bit integer."""
        return int(self.temperature) & 0xFFFF

    def reset(self):
        self.temperature = 850.0
        self._tick_count = 0
        self._overheat_mode = False


class PressureSensor:
    """Simulates a pipeline pressure sensor (0-10 bar)."""

    def __init__(self):
        self.pressure = 4.5  # Starting pressure in bar
        self.target = 5.0
        self._tick_count = 0

    def tick(self):
        self._tick_count += 1
        noise = random.gauss(0, 0.1)
        diff = self.target - self.pressure
        self.pressure += diff * 0.02 + noise
        self.pressure += math.sin(self._tick_count * 0.03) * 0.15
        self.pressure = max(0.0, min(10.0, self.pressure))

    def get_reading(self) -> int:
        """Return pressure as 0-255 (maps to 0-10 bar)."""
        return int((self.pressure / 10.0) * 255) & 0xFF

    def reset(self):
        self.pressure = 4.5
        self._tick_count = 0


class ConveyorMotor:
    """Simulates a conveyor belt motor with inertia."""

    def __init__(self):
        self.target_speed = 0     # Commanded speed (0-255)
        self.actual_rpm = 0.0     # Current RPM with inertia
        self.max_rpm = 1500.0
        self.inertia = 0.05       # Ramp rate (simulates mass)
        self.enabled = False

    def tick(self):
        if not self.enabled or self.target_speed == 0:
            # Decelerate to stop
            self.actual_rpm *= (1.0 - self.inertia * 2)
            if self.actual_rpm < 1.0:
                self.actual_rpm = 0.0
            return

        target_rpm = (self.target_speed / 255.0) * self.max_rpm
        diff = target_rpm - self.actual_rpm
        self.actual_rpm += diff * self.inertia
        # Add slight vibration noise
        self.actual_rpm += random.gauss(0, 2.0)
        self.actual_rpm = max(0.0, min(self.max_rpm, self.actual_rpm))

    def emergency_stop(self):
        self.target_speed = 0
        self.enabled = False

    def get_rpm(self) -> int:
        return int(self.actual_rpm) & 0xFFFF

    def reset(self):
        self.target_speed = 0
        self.actual_rpm = 0.0
        self.enabled = False


class PeripheralSystem:
    """Manages all industrial peripherals and their memory-mapped I/O."""

    def __init__(self):
        self.furnace = FurnaceTemperature()
        self.pressure = PressureSensor()
        self.motor = ConveyorMotor()

    def tick(self):
        self.furnace.tick()
        self.pressure.tick()
        self.motor.tick()

    def handle_read(self, address: int) -> int:
        offset = address - PERIPH_START
        if offset == REG_TEMP_LOW:
            return self.furnace.get_reading() & 0xFF
        elif offset == REG_TEMP_HIGH:
            return (self.furnace.get_reading() >> 8) & 0xFF
        elif offset == REG_PRESSURE:
            return self.pressure.get_reading()
        elif offset == REG_MOTOR_SPEED:
            return self.motor.target_speed
        elif offset == REG_MOTOR_RPM_L:
            return self.motor.get_rpm() & 0xFF
        elif offset == REG_MOTOR_RPM_H:
            return (self.motor.get_rpm() >> 8) & 0xFF
        return 0

    def handle_write(self, address: int, value: int):
        offset = address - PERIPH_START
        if offset == REG_MOTOR_SPEED:
            self.motor.target_speed = value
            self.motor.enabled = value > 0

    def get_io_region(self) -> MemoryRegion:
        return MemoryRegion(
            name="Peripherals", start=PERIPH_START, end=PERIPH_START + 0x0F,
            on_read=self.handle_read, on_write=self.handle_write,
        )

    def reset(self):
        self.furnace.reset()
        self.pressure.reset()
        self.motor.reset()

    def get_state(self) -> dict:
        return {
            "furnace": {
                "temperature": round(self.furnace.temperature, 1),
                "overheat_mode": self.furnace._overheat_mode,
            },
            "pressure": {
                "bar": round(self.pressure.pressure, 2),
            },
            "motor": {
                "target_speed": self.motor.target_speed,
                "actual_rpm": round(self.motor.actual_rpm, 1),
                "enabled": self.motor.enabled,
            },
        }
