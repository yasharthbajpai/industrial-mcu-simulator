"""
Hardware Timer Simulation

Simulates hardware timers with prescaler, compare match, and interrupt generation.
    Timer0 : Periodic sensor polling (overflow interrupt)
    Timer1 : PWM generation for conveyor motor (compare match)
    Timer2 : Watchdog timer (system health monitor)

Register Map (base: 0x1010):
    0x1010 : TIMER0_CTRL    (enable, prescaler, mode)
    0x1011 : TIMER0_COUNT   (current counter value)
    0x1012 : TIMER0_COMPARE (compare match value)
    0x1013 : TIMER1_CTRL
    0x1014 : TIMER1_COUNT
    0x1015 : TIMER1_COMPARE
    0x1016 : TIMER2_CTRL
    0x1017 : TIMER2_COUNT
    0x1018 : TIMER2_COMPARE
"""

from typing import Callable, Optional
from simulator.memory import TIMER_START, MemoryRegion

NUM_TIMERS = 3
PRESCALER_VALUES = [1, 8, 64, 256]


class HardwareTimer:
    """A single hardware timer with prescaler and compare match."""

    def __init__(self, timer_id: int):
        self.timer_id = timer_id
        self.enabled = False
        self.prescaler_index = 0  # Index into PRESCALER_VALUES
        self.counter = 0
        self.compare_value = 255
        self.mode = 0  # 0=normal (overflow), 1=CTC (compare match)
        self._prescaler_counter = 0
        self._overflow_callback: Optional[Callable] = None
        self._compare_callback: Optional[Callable] = None
        self.pwm_duty = 0  # PWM duty cycle (0-255)

    def set_overflow_callback(self, cb: Callable):
        self._overflow_callback = cb

    def set_compare_callback(self, cb: Callable):
        self._compare_callback = cb

    def tick(self):
        """Advance the timer by one system clock tick."""
        if not self.enabled:
            return

        self._prescaler_counter += 1
        prescaler = PRESCALER_VALUES[self.prescaler_index]

        if self._prescaler_counter >= prescaler:
            self._prescaler_counter = 0
            self.counter += 1

            # Compare match check
            if self.counter >= self.compare_value:
                if self.mode == 1:  # CTC mode
                    self.counter = 0
                    if self._compare_callback:
                        self._compare_callback()
                # PWM: update duty cycle
                self.pwm_duty = self.compare_value

            # Overflow check (8-bit counter wraps at 256)
            if self.counter >= 256:
                self.counter = 0
                if self._overflow_callback:
                    self._overflow_callback()

    def get_ctrl_byte(self) -> int:
        """Pack control state into a single byte."""
        return ((1 if self.enabled else 0) |
                (self.prescaler_index << 1) |
                (self.mode << 3))

    def set_ctrl_byte(self, value: int):
        """Unpack control byte."""
        self.enabled = bool(value & 0x01)
        self.prescaler_index = (value >> 1) & 0x03
        self.mode = (value >> 3) & 0x01

    def reset(self):
        self.enabled = False
        self.prescaler_index = 0
        self.counter = 0
        self.compare_value = 255
        self.mode = 0
        self._prescaler_counter = 0
        self.pwm_duty = 0


class TimerSystem:
    """Manages all hardware timers."""

    def __init__(self):
        self.timers = [HardwareTimer(i) for i in range(NUM_TIMERS)]

    def tick(self):
        for timer in self.timers:
            timer.tick()

    def handle_read(self, address: int) -> int:
        offset = address - TIMER_START
        timer_idx = offset // 3
        reg = offset % 3
        if timer_idx >= NUM_TIMERS:
            return 0
        t = self.timers[timer_idx]
        if reg == 0:
            return t.get_ctrl_byte()
        elif reg == 1:
            return t.counter
        elif reg == 2:
            return t.compare_value
        return 0

    def handle_write(self, address: int, value: int):
        offset = address - TIMER_START
        timer_idx = offset // 3
        reg = offset % 3
        if timer_idx >= NUM_TIMERS:
            return
        t = self.timers[timer_idx]
        if reg == 0:
            t.set_ctrl_byte(value)
        elif reg == 1:
            t.counter = value
        elif reg == 2:
            t.compare_value = value

    def get_io_region(self) -> MemoryRegion:
        return MemoryRegion(
            name="Timers", start=TIMER_START, end=TIMER_START + 0x0F,
            on_read=self.handle_read, on_write=self.handle_write,
        )

    def reset(self):
        for t in self.timers:
            t.reset()

    def get_state(self) -> dict:
        return {
            "timers": [{
                "id": t.timer_id, "enabled": t.enabled,
                "prescaler": PRESCALER_VALUES[t.prescaler_index],
                "counter": t.counter, "compare": t.compare_value,
                "mode": "CTC" if t.mode == 1 else "Normal",
                "pwm_duty": t.pwm_duty,
            } for t in self.timers]
        }
