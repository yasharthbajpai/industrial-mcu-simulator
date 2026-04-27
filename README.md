# 🏭 Industrial Embedded Systems Simulator

A **virtual microcontroller emulator** built in Python that simulates an industrial control unit — the kind of embedded system used in factories, manufacturing plants, and industrial automation.

The simulator runs custom assembly programs on a virtual CPU and visualizes everything on a real-time **Industrial HMI (Human-Machine Interface) dashboard**.

## ✨ Features

### Virtual Microcontroller Core
- **16-bit CPU** with 16 general-purpose registers, program counter, stack pointer, and status register
- **Custom instruction set** (~25 instructions): arithmetic, logic, branching, stack operations, interrupt control
- **Fetch-Decode-Execute cycle** — exactly how real processors work
- **4KB memory system** with memory-mapped I/O — the same architecture used in ARM Cortex-M and AVR microcontrollers

### Industrial Peripherals
- 🌡️ **Furnace Temperature Sensor** — realistic thermal simulation (800–1500°C)
- 🔵 **Pipeline Pressure Sensor** — 0–10 bar with noise
- ⚡ **Conveyor Belt Motor** — PWM speed control with physical inertia simulation
- 💡 **Status Indicators** — Running (green), Warning (amber), Fault (red)
- 🔔 **Alarm Buzzer** — audible alert indicator
- 🛑 **Emergency Stop (E-STOP)** — highest-priority interrupt, immediate shutdown

### Interrupt System
- **Priority-based interrupt controller** with 8 IRQ sources
- **Nested interrupt support** — high-priority interrupts can preempt lower ones
- **Hardware timer interrupts** — periodic sensor polling, PWM generation
- **GPIO pin-change interrupts** — E-STOP detection

### Real-Time HMI Dashboard
- **WebSocket-based** state streaming at ~20 FPS
- **Live CPU register viewer** with change highlighting
- **Animated gauge widgets** for temperature and pressure
- **Motor visualization** with RPM-proportional spinning animation
- **Glowing indicator lights** that respond to GPIO state
- **Assembly code viewer** with active instruction highlighting
- **Interrupt event log**
- **Custom code editor** — write and assemble your own programs

## 🚀 Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run the simulator
python -m server.app

# Open dashboard
open http://localhost:8080
```

## 📸 Walkthrough

### Dashboard — Factory Floor HMI
![Initial dashboard with gauges, indicators, motor display, and code panel](docs/dashboard_initial.png)

### Furnace Monitor — Fault Detected
The furnace temperature exceeded the critical threshold. The program automatically turned ON the **red FAULT indicator**, stopped the **conveyor motor**, activated the **alarm buzzer**, and executed `HALT`.

![Furnace fault state with red indicator and halted CPU](docs/dashboard_running.png)

### Overheat Simulation — Emergency Response
Clicking "Simulate Overheat" pushes furnace temperature to 1500°C, demonstrating the safety system response.

![Overheat scenario with temperature maxed](docs/dashboard_estop.png)

---

## 📁 Project Structure

```
├── simulator/           # Core embedded simulation engine
│   ├── cpu.py           # Virtual CPU (registers, ALU, fetch-decode-execute)
│   ├── memory.py        # Memory system with memory-mapped I/O
│   ├── gpio.py          # GPIO pin simulation
│   ├── interrupts.py    # Priority-based interrupt controller
│   ├── timers.py        # Hardware timer peripherals
│   ├── peripherals.py   # Industrial peripherals (furnace, pressure, motor)
│   ├── assembler.py     # Assembly language assembler
│   └── engine.py        # Main simulator orchestrator
├── server/
│   ├── app.py           # FastAPI + WebSocket server
│   └── static/
│       ├── index.html   # Industrial HMI dashboard
│       ├── style.css    # Dark industrial theme
│       └── app.js       # Real-time dashboard logic
└── requirements.txt
```

## 🎮 Built-in Demo Programs

| Program | Description |
|---------|-------------|
| **Furnace Monitor** | Monitors temperature, controls warning/fault lights, stops motor on critical temp |
| **Conveyor Control** | Ramps motor speed up and down using PWM |
| **Blink Indicators** | Cycles through all status indicator lights |
| **E-STOP Demo** | Full-speed operation with emergency stop interrupt demo |

## 🔧 Technical Concepts Demonstrated

- **Memory-Mapped I/O** — hardware register access through memory addresses
- **Interrupt handling** — priority-based preemptive interrupt servicing
- **Fetch-Decode-Execute cycle** — CPU instruction processing pipeline
- **PWM motor control** — pulse-width modulation for speed regulation
- **GPIO programming** — digital I/O pin configuration and control
- **Timer peripherals** — hardware counters with prescaler and compare match
- **Real-time systems** — sensor polling loops and time-critical event handling
- **Safety systems** — emergency stop implementation with highest-priority interrupts

## 📝 Custom Assembly Language

Write your own programs using the built-in instruction set:

```asm
; Example: Read sensor and control indicator
        MOV R0, #0x07       ; Configure GPIO pins as output
        STR R0, [0x1001]    ; Write to direction register
        SEI                 ; Enable interrupts

LOOP:
        LDR R1, [0x1030]    ; Read furnace temperature
        CMP R1, #200        ; Check threshold
        BGT WARNING         ; Branch if over threshold
        MOV R0, #1          ; Green light
        STR R0, [0x1000]
        JMP LOOP

WARNING:
        MOV R0, #2          ; Amber light
        STR R0, [0x1000]
        JMP LOOP
```

## 🛠 Built With

- **Python** — Core simulation engine
- **FastAPI** — Web server with WebSocket support
- **Vanilla HTML/CSS/JS** — No framework dependencies for the dashboard
