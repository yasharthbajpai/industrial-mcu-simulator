"""
FastAPI Web Server

Serves the industrial HMI dashboard and provides:
    - WebSocket endpoint for real-time state streaming
    - REST endpoints for simulator control
    - Static file serving for the dashboard
"""

import asyncio
import json
import os

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from simulator.engine import SimulatorEngine

app = FastAPI(title="Industrial Embedded Systems Simulator", version="1.0.0")

# Serve static files
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Single simulator instance
simulator = SimulatorEngine()


class ProgramRequest(BaseModel):
    source: str = ""
    name: str = "custom"


class SpeedRequest(BaseModel):
    ticks_per_update: int = 10


@app.get("/", response_class=HTMLResponse)
async def index():
    """Serve the main dashboard page."""
    index_path = os.path.join(STATIC_DIR, "index.html")
    with open(index_path, "r") as f:
        return HTMLResponse(content=f.read())


@app.get("/api/state")
async def get_state():
    """Get current simulator state."""
    return JSONResponse(content=simulator.get_state())


@app.get("/api/samples")
async def get_samples():
    """Get list of sample programs."""
    return JSONResponse(content=simulator.get_sample_programs())


@app.post("/api/load")
async def load_program(req: ProgramRequest):
    """Load a custom program."""
    result = simulator.load_program(req.source, req.name)
    return JSONResponse(content=result)


@app.post("/api/load_sample/{name}")
async def load_sample(name: str):
    """Load a built-in sample program."""
    result = simulator.load_sample(name)
    return JSONResponse(content=result)


@app.post("/api/run")
async def run():
    """Start continuous execution."""
    simulator.running = True
    return JSONResponse(content={"running": True})


@app.post("/api/pause")
async def pause():
    """Pause execution."""
    simulator.running = False
    return JSONResponse(content={"running": False})


@app.post("/api/step")
async def step():
    """Execute a single instruction."""
    simulator.running = False
    result = simulator.step()
    return JSONResponse(content={**result, **simulator.get_state()})


@app.post("/api/reset")
async def reset():
    """Reset the simulator."""
    simulator.reset()
    return JSONResponse(content={"reset": True})


@app.post("/api/estop")
async def estop():
    """Trigger emergency stop."""
    result = simulator.trigger_estop()
    return JSONResponse(content=result)


@app.post("/api/speed")
async def set_speed(req: SpeedRequest):
    """Set simulation speed."""
    simulator.set_speed(req.ticks_per_update)
    return JSONResponse(content={"ticks_per_update": simulator.ticks_per_update})


@app.post("/api/overheat/{action}")
async def overheat(action: str):
    """Start or stop furnace overheat simulation."""
    if action == "start":
        simulator.start_overheat()
    elif action == "stop":
        simulator.stop_overheat()
    return JSONResponse(content={"overheat": action})


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    """
    WebSocket endpoint for real-time state streaming.
    
    Sends simulator state at ~20 FPS when running.
    Also accepts control commands from the dashboard.
    """
    await ws.accept()
    try:
        while True:
            # If simulator is running, execute ticks and send state
            if simulator.running and simulator.program_loaded and not simulator.cpu.halted:
                simulator.run_ticks()
                state = simulator.get_state()
                await ws.send_json(state)
                await asyncio.sleep(0.05)  # ~20 FPS
            else:
                # Send state periodically even when paused (peripherals still tick)
                if simulator.program_loaded:
                    simulator.peripherals.tick()
                state = simulator.get_state()
                await ws.send_json(state)
                await asyncio.sleep(0.1)

            # Check for incoming messages (non-blocking)
            try:
                data = await asyncio.wait_for(ws.receive_text(), timeout=0.01)
                msg = json.loads(data)
                await _handle_ws_message(msg)
            except asyncio.TimeoutError:
                pass
            except Exception:
                pass

    except WebSocketDisconnect:
        pass


async def _handle_ws_message(msg: dict):
    """Handle WebSocket control messages."""
    action = msg.get("action")
    if action == "run":
        simulator.running = True
    elif action == "pause":
        simulator.running = False
    elif action == "step":
        simulator.running = False
        simulator.step()
    elif action == "reset":
        simulator.reset()
    elif action == "estop":
        simulator.trigger_estop()
    elif action == "load_sample":
        simulator.load_sample(msg.get("name", ""))
    elif action == "speed":
        simulator.set_speed(msg.get("value", 10))
    elif action == "overheat_start":
        simulator.start_overheat()
    elif action == "overheat_stop":
        simulator.stop_overheat()
    elif action == "load_custom":
        simulator.load_program(msg.get("source", ""), msg.get("name", "custom"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
