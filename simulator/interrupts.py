"""
Interrupt Controller

Simulates a priority-based interrupt controller with nested interrupt support.

IRQ Table:
    IRQ0 : Timer0 overflow     (Priority: High)     - Periodic sensor polling
    IRQ1 : Timer1 compare      (Priority: Medium)   - PWM generation
    IRQ2 : GPIO5 pin change    (Priority: Highest)  - Emergency Stop
    IRQ3 : Watchdog timeout     (Priority: Highest)  - System health
    IRQ4 : ADC conversion done  (Priority: Low)      - Temperature ready
    IRQ5-7 : Software interrupts (Priority: Varies)

Register Map (base: 0x1020):
    0x1020 : INT_ENABLE  - Global interrupt enable flags (per IRQ)
    0x1021 : INT_FLAGS   - Pending interrupt flags
    0x1022 : INT_PRIORITY - Priority levels (2 bits per IRQ)
    0x1023 : INT_ACTIVE  - Currently active interrupt
"""

from typing import Callable, Optional
from simulator.memory import INT_CTRL_START, MemoryRegion

NUM_IRQS = 8

IRQ_TIMER0 = 0
IRQ_TIMER1 = 1
IRQ_ESTOP = 2
IRQ_WATCHDOG = 3
IRQ_ADC = 4
IRQ_SW0 = 5
IRQ_SW1 = 6
IRQ_SW2 = 7

IRQ_NAMES = {
    0: "Timer0 Overflow", 1: "Timer1 Compare", 2: "E-STOP",
    3: "Watchdog", 4: "ADC Done", 5: "SW Int 0", 6: "SW Int 1", 7: "SW Int 2",
}

# Default priorities (0=lowest, 3=highest)
DEFAULT_PRIORITIES = {
    IRQ_TIMER0: 2, IRQ_TIMER1: 1, IRQ_ESTOP: 3,
    IRQ_WATCHDOG: 3, IRQ_ADC: 0, IRQ_SW0: 1, IRQ_SW1: 1, IRQ_SW2: 1,
}


class InterruptController:
    """Priority-based interrupt controller with nested interrupt support."""

    def __init__(self):
        self._enable_mask = 0x00       # Which IRQs are enabled
        self._pending_flags = 0x00     # Which IRQs are pending
        self._priority = [DEFAULT_PRIORITIES.get(i, 1) for i in range(NUM_IRQS)]
        self._active_irq: Optional[int] = None  # Currently executing IRQ
        self._active_priority: int = -1
        self._global_enable = False    # Global interrupt enable (SEI/CLI)
        self._log: list[dict] = []
        self._max_log = 50
        self._nested_stack: list[tuple[int, int]] = []  # Stack of (irq, priority)

    def set_global_enable(self, enabled: bool):
        self._global_enable = enabled

    def is_global_enabled(self) -> bool:
        return self._global_enable

    def enable_irq(self, irq: int):
        self._enable_mask |= (1 << irq)

    def disable_irq(self, irq: int):
        self._enable_mask &= ~(1 << irq)

    def set_priority(self, irq: int, priority: int):
        self._priority[irq] = priority & 0x03

    def request_interrupt(self, irq: int):
        """Request an interrupt (called by peripherals)."""
        if irq < 0 or irq >= NUM_IRQS:
            return
        self._pending_flags |= (1 << irq)
        self._log_event("requested", irq)

    def get_pending_interrupt(self) -> Optional[int]:
        """
        Check for the highest-priority pending interrupt.
        Returns IRQ number or None.
        """
        if not self._global_enable:
            return None

        best_irq = None
        best_priority = self._active_priority  # Must be higher than current

        for irq in range(NUM_IRQS):
            if (self._pending_flags >> irq) & 1 and (self._enable_mask >> irq) & 1:
                if self._priority[irq] > best_priority:
                    best_priority = self._priority[irq]
                    best_irq = irq

        return best_irq

    def acknowledge_interrupt(self, irq: int):
        """Acknowledge and begin servicing an interrupt."""
        self._pending_flags &= ~(1 << irq)
        if self._active_irq is not None:
            self._nested_stack.append((self._active_irq, self._active_priority))
        self._active_irq = irq
        self._active_priority = self._priority[irq]
        self._log_event("acknowledged", irq)

    def complete_interrupt(self):
        """Complete the current interrupt (called on RETI)."""
        if self._active_irq is not None:
            self._log_event("completed", self._active_irq)
        if self._nested_stack:
            self._active_irq, self._active_priority = self._nested_stack.pop()
        else:
            self._active_irq = None
            self._active_priority = -1

    def handle_read(self, address: int) -> int:
        offset = address - INT_CTRL_START
        if offset == 0x00:
            return self._enable_mask
        elif offset == 0x01:
            return self._pending_flags
        elif offset == 0x02:
            # Pack priorities: 2 bits per IRQ, first 4 IRQs in one byte
            val = 0
            for i in range(4):
                val |= (self._priority[i] & 0x03) << (i * 2)
            return val
        elif offset == 0x03:
            return self._active_irq if self._active_irq is not None else 0xFF
        return 0

    def handle_write(self, address: int, value: int):
        offset = address - INT_CTRL_START
        if offset == 0x00:
            self._enable_mask = value
        elif offset == 0x01:
            self._pending_flags = value
        elif offset == 0x02:
            for i in range(4):
                self._priority[i] = (value >> (i * 2)) & 0x03

    def get_io_region(self) -> MemoryRegion:
        return MemoryRegion(
            name="Interrupt Controller", start=INT_CTRL_START,
            end=INT_CTRL_START + 0x0F,
            on_read=self.handle_read, on_write=self.handle_write,
        )

    def _log_event(self, event: str, irq: int):
        entry = {"event": event, "irq": irq, "name": IRQ_NAMES.get(irq, f"IRQ{irq}"),
                 "priority": self._priority[irq]}
        self._log.append(entry)
        if len(self._log) > self._max_log:
            self._log.pop(0)

    def reset(self):
        self._enable_mask = 0x00
        self._pending_flags = 0x00
        self._priority = [DEFAULT_PRIORITIES.get(i, 1) for i in range(NUM_IRQS)]
        self._active_irq = None
        self._active_priority = -1
        self._global_enable = False
        self._log.clear()
        self._nested_stack.clear()

    def get_state(self) -> dict:
        return {
            "global_enable": self._global_enable,
            "enable_mask": self._enable_mask,
            "pending": self._pending_flags,
            "active_irq": self._active_irq,
            "priorities": self._priority[:],
            "log": self._log[-10:],
        }
