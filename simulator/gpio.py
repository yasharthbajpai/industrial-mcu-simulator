"""
GPIO (General Purpose Input/Output) Simulation

Simulates the GPIO peripheral of an industrial microcontroller.

Industrial Pin Assignment:
    GPIO0 : Running indicator (green light)
    GPIO1 : Warning indicator (amber light)
    GPIO2 : Fault indicator (red light)
    GPIO3 : Conveyor motor enable
    GPIO4 : Alarm buzzer
    GPIO5 : Emergency Stop input (active LOW)
    GPIO6 : Spare output
    GPIO7 : Spare input

GPIO Register Map (base: 0x1000):
    0x1000 : PIN_STATE   - current pin states / set output pins
    0x1001 : PIN_DIR     - 0=input, 1=output (per bit)
    0x1002 : PIN_PULLUP  - pull-up resistors (per bit)
    0x1003 : PIN_INTMASK - pin-change interrupts (per bit)
    0x1004 : PIN_INTFLAG - interrupt flags (read to clear)
"""

from typing import Callable, Optional
from simulator.memory import GPIO_START, MemoryRegion

REG_PIN_STATE = 0x00
REG_PIN_DIR = 0x01
REG_PIN_PULLUP = 0x02
REG_PIN_INTMASK = 0x03
REG_PIN_INTFLAG = 0x04
NUM_PINS = 8

PIN_RUNNING_LIGHT = 0
PIN_WARNING_LIGHT = 1
PIN_FAULT_LIGHT = 2
PIN_MOTOR_ENABLE = 3
PIN_ALARM_BUZZER = 4
PIN_ESTOP = 5
PIN_SPARE_OUT = 6
PIN_SPARE_IN = 7

PIN_NAMES = {
    0: "Running (Green)", 1: "Warning (Amber)", 2: "Fault (Red)",
    3: "Motor Enable", 4: "Alarm Buzzer", 5: "E-STOP",
    6: "Spare Out", 7: "Spare In",
}


class GPIO:
    """Simulates an 8-pin GPIO peripheral for industrial I/O."""

    def __init__(self):
        self._pin_state = 0x00
        self._pin_dir = 0x00
        self._pin_pullup = 0x00
        self._pin_intmask = 0x00
        self._pin_intflag = 0x00
        self._interrupt_callback: Optional[Callable[[int], None]] = None
        # E-STOP: input with pull-up, default HIGH (not pressed)
        self._pin_dir &= ~(1 << PIN_ESTOP)
        self._pin_pullup |= (1 << PIN_ESTOP)
        self._pin_state |= (1 << PIN_ESTOP)
        # Spare input
        self._pin_dir &= ~(1 << PIN_SPARE_IN)
        self._pin_pullup |= (1 << PIN_SPARE_IN)
        self._pin_state |= (1 << PIN_SPARE_IN)

    def set_interrupt_callback(self, cb: Callable[[int], None]):
        self._interrupt_callback = cb

    def read_pin(self, pin: int) -> int:
        return (self._pin_state >> pin) & 1

    def write_pin(self, pin: int, value: int):
        if not ((self._pin_dir >> pin) & 1):
            return
        old = (self._pin_state >> pin) & 1
        if value:
            self._pin_state |= (1 << pin)
        else:
            self._pin_state &= ~(1 << pin)
        new = (self._pin_state >> pin) & 1
        if old != new and (self._pin_intmask >> pin) & 1:
            self._pin_intflag |= (1 << pin)
            if self._interrupt_callback:
                self._interrupt_callback(pin)

    def set_external_input(self, pin: int, value: int):
        """Set an input pin from external source (E-STOP button, sensor)."""
        if (self._pin_dir >> pin) & 1:
            return
        old = (self._pin_state >> pin) & 1
        if value:
            self._pin_state |= (1 << pin)
        else:
            self._pin_state &= ~(1 << pin)
        new = (self._pin_state >> pin) & 1
        if old != new and (self._pin_intmask >> pin) & 1:
            self._pin_intflag |= (1 << pin)
            if self._interrupt_callback:
                self._interrupt_callback(pin)

    def handle_read(self, address: int) -> int:
        offset = address - GPIO_START
        if offset == REG_PIN_STATE:
            return self._pin_state
        elif offset == REG_PIN_DIR:
            return self._pin_dir
        elif offset == REG_PIN_PULLUP:
            return self._pin_pullup
        elif offset == REG_PIN_INTMASK:
            return self._pin_intmask
        elif offset == REG_PIN_INTFLAG:
            flags = self._pin_intflag
            self._pin_intflag = 0
            return flags
        return 0

    def handle_write(self, address: int, value: int):
        offset = address - GPIO_START
        if offset == REG_PIN_STATE:
            for pin in range(NUM_PINS):
                if (self._pin_dir >> pin) & 1:
                    bit_val = (value >> pin) & 1
                    old = (self._pin_state >> pin) & 1
                    if bit_val:
                        self._pin_state |= (1 << pin)
                    else:
                        self._pin_state &= ~(1 << pin)
                    if old != bit_val and (self._pin_intmask >> pin) & 1:
                        self._pin_intflag |= (1 << pin)
                        if self._interrupt_callback:
                            self._interrupt_callback(pin)
        elif offset == REG_PIN_DIR:
            self._pin_dir = value
        elif offset == REG_PIN_PULLUP:
            self._pin_pullup = value
        elif offset == REG_PIN_INTMASK:
            self._pin_intmask = value
        elif offset == REG_PIN_INTFLAG:
            self._pin_intflag = value

    def get_io_region(self) -> MemoryRegion:
        return MemoryRegion(
            name="GPIO", start=GPIO_START, end=GPIO_START + 0x0F,
            on_read=self.handle_read, on_write=self.handle_write,
        )

    def reset(self):
        self._pin_state = 0x00
        self._pin_dir = 0x00
        self._pin_pullup = 0x00
        self._pin_intmask = 0x00
        self._pin_intflag = 0x00
        self._pin_dir &= ~(1 << PIN_ESTOP)
        self._pin_pullup |= (1 << PIN_ESTOP)
        self._pin_state |= (1 << PIN_ESTOP)
        self._pin_dir &= ~(1 << PIN_SPARE_IN)
        self._pin_pullup |= (1 << PIN_SPARE_IN)
        self._pin_state |= (1 << PIN_SPARE_IN)

    def get_state(self) -> dict:
        pins = []
        for i in range(NUM_PINS):
            pins.append({
                "pin": i, "name": PIN_NAMES.get(i, f"GPIO{i}"),
                "direction": "OUTPUT" if (self._pin_dir >> i) & 1 else "INPUT",
                "state": (self._pin_state >> i) & 1,
                "pullup": bool((self._pin_pullup >> i) & 1),
                "int_enabled": bool((self._pin_intmask >> i) & 1),
            })
        return {"pins": pins}
