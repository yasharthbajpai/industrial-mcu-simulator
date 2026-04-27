"""
Simulator Engine

Main orchestrator that wires together all components:
    CPU ↔ Memory ↔ GPIO ↔ Timers ↔ Interrupts ↔ Peripherals

This is the top-level class that the web server interacts with.
It manages the simulation loop, handles program loading, and
provides state snapshots for the dashboard.
"""

import time
from typing import Optional

from simulator.assembler import assemble, AssemblerError
from simulator.cpu import CPU
from simulator.gpio import GPIO, PIN_ESTOP
from simulator.interrupts import InterruptController, IRQ_TIMER0, IRQ_TIMER1, IRQ_ESTOP
from simulator.memory import Memory, PROGRAM_START
from simulator.peripherals import PeripheralSystem
from simulator.timers import TimerSystem


# Default sample programs
SAMPLE_PROGRAMS = {
    "furnace_monitor": """\
; ==========================================
; Industrial Furnace Monitor
; ==========================================
; Monitors furnace temperature and controls
; warning/fault indicator lights.
; Runs conveyor at half speed.
; E-STOP interrupt halts everything.
; ==========================================

        ; --- Setup GPIO directions ---
        MOV R0, #0x07       ; Pins 0,1,2 as output (indicator lights)
        OR R0, R0, R0       ; (already set)
        MOV R1, #0x08       ; Pin 3 as output (motor enable)
        OR R0, R0, R1
        MOV R1, #0x10       ; Pin 4 as output (alarm)
        OR R0, R0, R1
        STR R0, [0x1001]    ; Set GPIO direction register

        ; --- Turn on running light ---
        MOV R0, #1          ; Bit 0 = running light
        STR R0, [0x1000]    ; Green light ON

        ; --- Start conveyor motor at half speed ---
        MOV R0, #128        ; Half speed (0-255)
        STR R0, [0x1034]    ; Write to motor speed register

        ; --- Enable interrupts ---
        SEI

MAIN_LOOP:
        ; --- Read furnace temperature ---
        LDR R1, [0x1030]    ; Read temp low byte
        LDR R2, [0x1031]    ; Read temp high byte

        ; --- Check warning threshold (1050°C) ---
        CMP R1, #200        ; Simplified: check low byte > 200
        BGT CHECK_CRITICAL
        
        ; --- Normal: green light only ---
        MOV R0, #1          ; Green ON, others OFF
        STR R0, [0x1000]
        JMP MAIN_LOOP

CHECK_CRITICAL:
        ; --- Check critical threshold ---
        CMP R1, #240        ; Very high reading
        BGT FAULT_STATE

        ; --- Warning state: amber light ---
        MOV R0, #3          ; Green + Amber ON
        STR R0, [0x1000]
        JMP MAIN_LOOP

FAULT_STATE:
        ; --- Critical: red light + stop motor ---
        MOV R0, #4          ; Red light ON only
        STR R0, [0x1000]
        MOV R0, #0
        STR R0, [0x1034]    ; Stop motor
        MOV R0, #0x10       ; Alarm buzzer
        LDR R3, [0x1000]
        OR R0, R3, R0
        STR R0, [0x1000]
        HALT
""",

    "conveyor_control": """\
; ==========================================
; Conveyor Belt Speed Controller
; ==========================================
; Ramps motor speed up and down in a cycle.
; Demonstrates PWM control via registers.
; ==========================================

        ; --- Setup ---
        MOV R0, #0x0F       ; Pins 0-3 as output
        STR R0, [0x1001]    ; GPIO direction

        MOV R0, #1          ; Running light ON
        STR R0, [0x1000]

        SEI                 ; Enable interrupts
        MOV R5, #0          ; Speed counter

RAMP_UP:
        ; --- Increase speed ---
        ADD R5, R5, #5      ; Increment speed
        STR R5, [0x1034]    ; Write to motor speed register

        ; --- Small delay (burn cycles) ---
        MOV R6, #100
DELAY1:
        SUB R6, R6, #1
        CMP R6, #0
        BNE DELAY1

        ; --- Check if max speed ---
        CMP R5, #250
        BLT RAMP_UP

RAMP_DOWN:
        ; --- Decrease speed ---
        SUB R5, R5, #5
        STR R5, [0x1034]

        MOV R6, #100
DELAY2:
        SUB R6, R6, #1
        CMP R6, #0
        BNE DELAY2

        CMP R5, #0
        BGT RAMP_DOWN

        ; --- Restart cycle ---
        JMP RAMP_UP
""",

    "emergency_stop": """\
; ==========================================
; Emergency Stop Demo
; ==========================================
; Runs motor at full speed with all lights.
; Pressing E-STOP triggers ISR that halts
; everything immediately.
; ==========================================

        ; --- Setup GPIO ---
        MOV R0, #0x1F       ; Pins 0-4 as output
        STR R0, [0x1001]

        ; --- Enable E-STOP interrupt ---
        MOV R0, #0x20       ; Pin 5 interrupt mask
        STR R0, [0x1003]    ; GPIO interrupt mask register
        
        ; --- Turn on running light, start motor ---
        MOV R0, #1
        STR R0, [0x1000]    ; Green light
        MOV R0, #200        ; Motor speed
        STR R0, [0x1034]

        SEI

        ; --- Main loop: blink warning light ---
LOOP:
        MOV R0, #3          ; Green + Amber
        STR R0, [0x1000]
        
        MOV R6, #200
DELAY_ON:
        SUB R6, R6, #1
        CMP R6, #0
        BNE DELAY_ON
        
        MOV R0, #1          ; Green only
        STR R0, [0x1000]
        
        MOV R6, #200
DELAY_OFF:
        SUB R6, R6, #1
        CMP R6, #0
        BNE DELAY_OFF
        
        JMP LOOP
""",

    "blink_indicator": """\
; ==========================================
; Indicator Light Blinker
; ==========================================
; Simple demo: cycles through all three
; indicator lights (green, amber, red).
; ==========================================

        ; --- Setup ---
        MOV R0, #0x07       ; Pins 0-2 as output
        STR R0, [0x1001]

        SEI

CYCLE:
        ; --- Green ---
        MOV R0, #1
        STR R0, [0x1000]
        MOV R6, #250
GREEN_WAIT:
        SUB R6, R6, #1
        CMP R6, #0
        BNE GREEN_WAIT

        ; --- Amber ---
        MOV R0, #2
        STR R0, [0x1000]
        MOV R6, #250
AMBER_WAIT:
        SUB R6, R6, #1
        CMP R6, #0
        BNE AMBER_WAIT

        ; --- Red ---
        MOV R0, #4
        STR R0, [0x1000]
        MOV R6, #250
RED_WAIT:
        SUB R6, R6, #1
        CMP R6, #0
        BNE RED_WAIT

        ; --- All on ---
        MOV R0, #7
        STR R0, [0x1000]
        MOV R6, #250
ALL_WAIT:
        SUB R6, R6, #1
        CMP R6, #0
        BNE ALL_WAIT

        JMP CYCLE
""",
}


class SimulatorEngine:
    """
    Main simulator engine that orchestrates all components.
    
    The web server creates one instance and interacts with it
    through load/run/step/pause/reset methods.
    """

    def __init__(self):
        self.memory = Memory()
        self.cpu = CPU(self.memory)
        self.gpio = GPIO()
        self.interrupts = InterruptController()
        self.timers = TimerSystem()
        self.peripherals = PeripheralSystem()

        # Wire up memory-mapped I/O regions
        self.memory.register_io_region(self.gpio.get_io_region())
        self.memory.register_io_region(self.timers.get_io_region())
        self.memory.register_io_region(self.interrupts.get_io_region())
        self.memory.register_io_region(self.peripherals.get_io_region())

        # Wire CPU callbacks for SEI/CLI
        self.cpu.set_callbacks(
            on_sei=lambda: self.interrupts.set_global_enable(True),
            on_cli=lambda: self.interrupts.set_global_enable(False),
            on_reti=lambda: self.interrupts.complete_interrupt(),
        )

        # Wire timer interrupts
        self.timers.timers[0].set_overflow_callback(
            lambda: self.interrupts.request_interrupt(IRQ_TIMER0)
        )
        self.timers.timers[1].set_compare_callback(
            lambda: self.interrupts.request_interrupt(IRQ_TIMER1)
        )

        # Wire GPIO pin-change interrupt (E-STOP)
        self.gpio.set_interrupt_callback(self._on_gpio_interrupt)

        # State
        self.running = False
        self.program_loaded = False
        self.current_program_name = ""
        self.source_lines: list[str] = []
        self.labels: dict[str, int] = {}
        self.tick_count = 0
        self.error_message = ""

        # Simulation speed control
        self.ticks_per_update = 10  # How many CPU ticks per simulation step

    def _on_gpio_interrupt(self, pin: int):
        """Handle GPIO pin-change interrupts."""
        if pin == PIN_ESTOP:
            self.interrupts.request_interrupt(IRQ_ESTOP)

    def load_program(self, source: str, name: str = "custom") -> dict:
        """Assemble and load a program into memory."""
        self.reset()
        try:
            instructions, labels, source_lines = assemble(source)
            self.memory.load_program(instructions)
            self.source_lines = source_lines
            self.labels = labels
            self.program_loaded = True
            self.current_program_name = name
            self.error_message = ""
            return {
                "success": True,
                "instruction_count": len(instructions),
                "labels": labels,
                "name": name,
            }
        except AssemblerError as e:
            self.error_message = str(e)
            return {"success": False, "error": str(e)}
        except Exception as e:
            self.error_message = str(e)
            return {"success": False, "error": str(e)}

    def load_sample(self, name: str) -> dict:
        """Load a built-in sample program."""
        if name not in SAMPLE_PROGRAMS:
            return {"success": False, "error": f"Unknown program: {name}"}
        return self.load_program(SAMPLE_PROGRAMS[name], name)

    def step(self) -> dict:
        """Execute a single instruction."""
        if not self.program_loaded:
            return {"error": "No program loaded"}

        # Check for pending interrupts before executing
        self._check_interrupts()

        # Execute one CPU instruction
        executed = self.cpu.tick()

        # Advance peripherals and timers
        self.timers.tick()
        self.peripherals.tick()
        self.tick_count += 1

        # Update motor enable from GPIO
        motor_enable = self.gpio.read_pin(3)
        if not motor_enable and self.peripherals.motor.enabled:
            # Motor was disabled via GPIO
            pass  # Motor speed register controls it

        return {"executed": executed, "halted": self.cpu.halted}

    def run_ticks(self, n: int = None) -> dict:
        """Execute N ticks (or ticks_per_update if not specified)."""
        if not self.program_loaded:
            return {"error": "No program loaded"}

        n = n or self.ticks_per_update
        executed_count = 0

        for _ in range(n):
            if self.cpu.halted:
                break
            self._check_interrupts()
            self.cpu.tick()
            self.timers.tick()
            self.peripherals.tick()
            self.tick_count += 1
            executed_count += 1

        return {"executed": executed_count, "halted": self.cpu.halted}

    def _check_interrupts(self):
        """Check for and service pending interrupts."""
        irq = self.interrupts.get_pending_interrupt()
        if irq is not None:
            self.interrupts.acknowledge_interrupt(irq)
            # In a real system, we'd jump to the IVT entry.
            # For simplicity, if E-STOP fires, we halt and set fault.
            if irq == IRQ_ESTOP:
                self._handle_estop()

    def _handle_estop(self):
        """Handle the Emergency Stop interrupt."""
        # Stop motor immediately
        self.peripherals.motor.emergency_stop()
        self.peripherals.motor.target_speed = 0
        self.memory._data[0x1034] = 0  # Clear motor speed register

        # Set fault light, clear others
        self.gpio._pin_dir |= 0x07  # Ensure indicator pins are output
        self.gpio._pin_state = (self.gpio._pin_state & ~0x07) | 0x04  # Red only

        # Halt CPU
        self.cpu.halted = True

    def trigger_estop(self):
        """Trigger E-STOP from the dashboard button."""
        # Set the E-STOP pin LOW (active low)
        self.gpio.set_external_input(PIN_ESTOP, 0)
        # Also directly handle it for immediate response
        self._handle_estop()
        self.interrupts.request_interrupt(IRQ_ESTOP)
        return {"estop": True}

    def set_speed(self, ticks_per_update: int):
        """Set simulation speed."""
        self.ticks_per_update = max(1, min(100, ticks_per_update))

    def start_overheat(self):
        """Start furnace overheat simulation."""
        self.peripherals.furnace.set_overheat(True)

    def stop_overheat(self):
        """Stop furnace overheat simulation."""
        self.peripherals.furnace.set_overheat(False)

    def reset(self):
        """Reset the entire simulator to initial state."""
        self.memory.reset()
        self.cpu.reset()
        self.gpio.reset()
        self.interrupts.reset()
        self.timers.reset()
        self.peripherals.reset()
        self.running = False
        self.program_loaded = False
        self.current_program_name = ""
        self.source_lines = []
        self.labels = {}
        self.tick_count = 0
        self.error_message = ""

        # Re-wire I/O regions (memory was reset)
        self.memory.register_io_region(self.gpio.get_io_region())
        self.memory.register_io_region(self.timers.get_io_region())
        self.memory.register_io_region(self.interrupts.get_io_region())
        self.memory.register_io_region(self.peripherals.get_io_region())

    def get_state(self) -> dict:
        """Get complete simulator state for the dashboard."""
        return {
            "cpu": self.cpu.get_state(),
            "gpio": self.gpio.get_state(),
            "interrupts": self.interrupts.get_state(),
            "timers": self.timers.get_state(),
            "peripherals": self.peripherals.get_state(),
            "program": {
                "loaded": self.program_loaded,
                "name": self.current_program_name,
                "source_lines": self.source_lines,
                "labels": self.labels,
            },
            "running": self.running,
            "tick_count": self.tick_count,
            "ticks_per_update": self.ticks_per_update,
            "error": self.error_message,
        }

    def get_sample_programs(self) -> dict:
        """Return list of available sample programs."""
        return {
            name: source.split("\n")[1].strip("; ").strip()
            for name, source in SAMPLE_PROGRAMS.items()
        }
