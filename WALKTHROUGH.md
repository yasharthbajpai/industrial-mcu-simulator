# Industrial Embedded Systems Simulator — Walkthrough

## What Was Built

A complete **virtual microcontroller emulator** themed around industrial automation, with a real-time web dashboard. The entire simulator runs in Python with zero hardware required.

## Demo Screenshots

### Initial Dashboard — Factory Floor HMI
![Initial dashboard with gauges, indicators, and code panel](docs/dashboard_initial.png)

### Furnace Monitor Running — Fault Detected
The furnace temperature exceeded the critical threshold (1001°C). The program automatically:
- Turned ON the **red FAULT indicator** light
- Stopped the **conveyor motor** (RPM → 0)
- Activated the **alarm buzzer**
- Executed `HALT` instruction

![Furnace fault state with red indicator and halted CPU](docs/dashboard_running.png)

### Overheat Simulation — Temperature Maxed at 1500°C
Clicking "Simulate Overheat" pushes furnace temperature to maximum, demonstrating the safety system response.

![Overheat with temperature at 1500°C](docs/dashboard_estop.png)

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Web Dashboard (Browser)               │
│  Register View │ Gauges │ GPIO Pins │ Code Viewer        │
└────────────────────────┬────────────────────────────────┘
                         │ WebSocket (~20 FPS)
┌────────────────────────┴────────────────────────────────┐
│                  FastAPI Server (app.py)                  │
└────────────────────────┬────────────────────────────────┘
                         │
┌────────────────────────┴────────────────────────────────┐
│               Simulator Engine (engine.py)               │
│  ┌─────────┐ ┌────────┐ ┌──────┐ ┌──────┐ ┌──────────┐ │
│  │   CPU   │ │ Memory │ │ GPIO │ │Timers│ │Interrupts│ │
│  │ 16 regs │ │ 4KB    │ │ 8pin │ │  3x  │ │ 8 IRQs   │ │
│  │ 25 inst │ │ MMIO   │ │      │ │      │ │ priority │ │
│  └─────────┘ └────────┘ └──────┘ └──────┘ └──────────┘ │
│  ┌─────────────────────────────────────────────────────┐ │
│  │              Industrial Peripherals                  │ │
│  │  🌡️ Furnace  │  🔵 Pressure  │  ⚡ Conveyor Motor   │ │
│  └─────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
```

## Files

| Component | File | Description |
|-----------|------|-------------|
| **CPU Core** | `simulator/cpu.py` | 16 registers, 25 instructions, fetch-decode-execute cycle |
| **Memory** | `simulator/memory.py` | 4KB with memory-mapped I/O regions |
| **GPIO** | `simulator/gpio.py` | 8 industrial I/O pins (indicators, motor, E-STOP) |
| **Interrupts** | `simulator/interrupts.py` | Priority-based controller with nested support |
| **Timers** | `simulator/timers.py` | Hardware timers with prescaler, compare match, PWM |
| **Peripherals** | `simulator/peripherals.py` | Furnace temp, pressure sensor, conveyor motor |
| **Assembler** | `simulator/assembler.py` | Assembly text → 32-bit machine code |
| **Engine** | `simulator/engine.py` | Orchestrator + 4 built-in sample programs |
| **Server** | `server/app.py` | FastAPI + WebSocket real-time streaming |
| **Dashboard** | `server/static/` | HTML + CSS + JS industrial HMI interface |

## How to Run

```bash
pip install -r requirements.txt
python -m server.app
# Open http://localhost:8080
```

## Verified Functionality

- ✅ Server starts and serves dashboard
- ✅ Furnace Monitor program loads and runs
- ✅ Temperature gauge updates in real-time
- ✅ Fault detection triggers red indicator + motor stop
- ✅ Overheat simulation pushes temp to 1500°C
- ✅ E-STOP button halts the system immediately
- ✅ GPIO pins show correct OUTPUT/INPUT states
- ✅ Assembly code viewer highlights current instruction
- ✅ Register values update with change highlighting
- ✅ Custom assembly editor works (write + assemble + run)
