/**
 * Industrial MCU Simulator — Dashboard Logic
 * 
 * Handles WebSocket connection, real-time state updates,
 * and all UI interactions for the HMI dashboard.
 */

// ===== WebSocket Connection =====
let ws = null;
let connected = false;
let overheatActive = false;
let previousRegisters = new Array(16).fill(0);

function connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

    ws.onopen = () => {
        connected = true;
        console.log('WebSocket connected');
    };

    ws.onmessage = (event) => {
        try {
            const state = JSON.parse(event.data);
            updateDashboard(state);
        } catch (e) {
            console.error('Failed to parse state:', e);
        }
    };

    ws.onclose = () => {
        connected = false;
        console.log('WebSocket disconnected, reconnecting...');
        setTimeout(connectWebSocket, 2000);
    };

    ws.onerror = (err) => {
        console.error('WebSocket error:', err);
        ws.close();
    };
}

function sendWS(msg) {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(msg));
    }
}

// ===== Dashboard Update =====
function updateDashboard(state) {
    updateStatus(state);
    updateRegisters(state.cpu);
    updateFlags(state.cpu);
    updateCurrentInstruction(state.cpu);
    updateGPIO(state.gpio);
    updateIndicators(state.gpio);
    updateGauges(state.peripherals);
    updateMotor(state.peripherals.motor);
    updateBuzzer(state.gpio);
    updateInterruptLog(state.interrupts);
    updateCodeDisplay(state);
}

// ===== Status Badge =====
function updateStatus(state) {
    const badge = document.getElementById('statusBadge');
    const text = document.getElementById('statusText');

    badge.className = 'status-badge';
    if (!state.program.loaded) {
        badge.classList.add('idle');
        text.textContent = 'IDLE';
    } else if (state.cpu.halted) {
        badge.classList.add('halted');
        text.textContent = 'HALTED';
    } else if (state.running) {
        badge.classList.add('running');
        text.textContent = 'RUNNING';
    } else {
        badge.classList.add('paused');
        text.textContent = 'PAUSED';
    }

    document.getElementById('cycleCount').textContent = `Cycle: ${state.cpu.cycle_count}`;
}

// ===== Registers =====
function updateRegisters(cpu) {
    const grid = document.getElementById('registerGrid');
    let html = '';
    for (let i = 0; i < 16; i++) {
        const val = cpu.registers[i];
        const changed = val !== previousRegisters[i];
        html += `<div class="register-item${changed ? ' changed' : ''}">
            <span class="reg-name">R${i}</span>
            <span class="reg-value">0x${val.toString(16).toUpperCase().padStart(4, '0')}</span>
        </div>`;
    }
    grid.innerHTML = html;
    previousRegisters = [...cpu.registers];

    document.getElementById('regPC').textContent = `0x${cpu.pc.toString(16).toUpperCase().padStart(4, '0')}`;
    document.getElementById('regSP').textContent = `0x${cpu.sp.toString(16).toUpperCase().padStart(4, '0')}`;
    document.getElementById('regSR').textContent = `0x${cpu.sr.toString(16).toUpperCase().padStart(2, '0')}`;
}

// ===== Flags =====
function updateFlags(cpu) {
    const container = document.getElementById('flagsDisplay');
    const flags = cpu.flags;
    let html = '';
    for (const [name, active] of Object.entries(flags)) {
        html += `<div class="flag-badge${active ? ' active' : ''}">${name}</div>`;
    }
    container.innerHTML = html;
}

// ===== Current Instruction =====
function updateCurrentInstruction(cpu) {
    document.getElementById('currentInstr').textContent = cpu.current_instruction || '—';
}

// ===== GPIO Pins =====
function updateGPIO(gpio) {
    const container = document.getElementById('gpioPins');
    let html = '';
    for (const pin of gpio.pins) {
        const stateColor = pin.state ? 'var(--green)' : 'var(--text-muted)';
        const dirIcon = pin.direction === 'OUTPUT' ? '→' : '←';
        html += `<div style="display:flex;align-items:center;justify-content:space-between;padding:4px 6px;
                    border-bottom:1px solid rgba(42,58,82,0.3);font-size:11px;font-family:'JetBrains Mono',monospace;">
            <span style="color:var(--accent-cyan);width:24px;">${pin.pin}</span>
            <span style="flex:1;color:var(--text-secondary);font-size:10px;">${pin.name}</span>
            <span style="color:var(--text-muted);margin-right:8px;">${dirIcon} ${pin.direction}</span>
            <span style="display:inline-block;width:10px;height:10px;border-radius:50%;
                    background:${stateColor};box-shadow:${pin.state ? '0 0 8px ' + stateColor : 'none'};"></span>
        </div>`;
    }
    container.innerHTML = html;
}

// ===== Indicator Lights =====
function updateIndicators(gpio) {
    const pins = gpio.pins;
    const greenPin = pins[0]; // GPIO0
    const amberPin = pins[1]; // GPIO1
    const redPin = pins[2];   // GPIO2

    const greenLight = document.getElementById('lightGreen');
    const amberLight = document.getElementById('lightAmber');
    const redLight = document.getElementById('lightRed');

    greenLight.className = `indicator-light green${greenPin.state ? ' on' : ''}`;
    amberLight.className = `indicator-light amber${amberPin.state ? ' on' : ''}`;
    redLight.className = `indicator-light red${redPin.state ? ' on' : ''}`;
}

// ===== Gauges =====
function updateGauges(peripherals) {
    // Temperature gauge
    const temp = peripherals.furnace.temperature;
    const tempPercent = Math.min(temp / 1500, 1);
    const tempOffset = 251 * (1 - tempPercent);
    const tempFill = document.getElementById('tempGaugeFill');

    let tempColor = 'var(--green)';
    if (temp > 1100) tempColor = 'var(--red)';
    else if (temp > 1000) tempColor = 'var(--amber)';

    tempFill.setAttribute('stroke-dashoffset', tempOffset);
    tempFill.setAttribute('stroke', tempColor);
    document.getElementById('tempValue').textContent = Math.round(temp);

    // Pressure gauge
    const press = peripherals.pressure.bar;
    const pressPercent = Math.min(press / 10, 1);
    const pressOffset = 251 * (1 - pressPercent);
    const pressFill = document.getElementById('pressGaugeFill');

    let pressColor = 'var(--accent-blue)';
    if (press > 8) pressColor = 'var(--red)';
    else if (press > 6) pressColor = 'var(--amber)';

    pressFill.setAttribute('stroke-dashoffset', pressOffset);
    pressFill.setAttribute('stroke', pressColor);
    document.getElementById('pressValue').textContent = press.toFixed(1);
}

// ===== Motor =====
function updateMotor(motor) {
    const rpmEl = document.getElementById('motorRPM');
    const barFill = document.getElementById('motorBarFill');
    const targetEl = document.getElementById('motorTarget');
    const statusEl = document.getElementById('motorStatus');
    const visual = document.getElementById('motorVisual');

    rpmEl.textContent = Math.round(motor.actual_rpm);
    targetEl.textContent = motor.target_speed;
    statusEl.textContent = motor.enabled ? 'ON' : 'OFF';
    statusEl.style.color = motor.enabled ? 'var(--green)' : 'var(--text-muted)';

    const barPercent = (motor.actual_rpm / 1500) * 100;
    barFill.style.width = `${Math.min(barPercent, 100)}%`;

    if (motor.actual_rpm > 10) {
        visual.classList.add('spinning');
        const spinDuration = Math.max(0.1, 2 - (motor.actual_rpm / 1500) * 1.9);
        visual.querySelector('.motor-rotor').style.animationDuration = `${spinDuration}s`;
    } else {
        visual.classList.remove('spinning');
    }
}

// ===== Buzzer =====
function updateBuzzer(gpio) {
    const buzzerPin = gpio.pins[4]; // GPIO4
    const buzzer = document.getElementById('buzzerIndicator');
    buzzer.className = `buzzer-indicator${buzzerPin.state ? ' active' : ''}`;
}

// ===== Interrupt Log =====
function updateInterruptLog(interrupts) {
    const container = document.getElementById('interruptLog');
    const log = interrupts.log;

    if (!log || log.length === 0) {
        container.innerHTML = '<div style="padding:8px;color:var(--text-muted);font-size:11px;text-align:center;">No interrupts</div>';
        return;
    }

    let html = '';
    for (const entry of log.slice().reverse()) {
        html += `<div class="int-log-entry">
            <span class="int-log-badge ${entry.event}">${entry.event}</span>
            <span class="int-log-name">${entry.name}</span>
            <span class="int-log-priority">P${entry.priority}</span>
        </div>`;
    }
    container.innerHTML = html;
}

// ===== Code Display =====
function updateCodeDisplay(state) {
    if (!state.program.loaded || !state.program.source_lines.length) return;

    const container = document.getElementById('codeDisplay');
    const pc = state.cpu.pc;
    const lines = state.program.source_lines;

    let html = '';
    for (let i = 0; i < lines.length; i++) {
        const isActive = i === pc;
        html += `<div class="code-line${isActive ? ' active' : ''}">
            <span class="code-line-num">${i}</span>
            <span class="code-line-text">${escapeHtml(lines[i])}</span>
        </div>`;
    }
    container.innerHTML = html;

    document.getElementById('programName').textContent = state.program.name;

    // Auto-scroll to active line
    const activeLine = container.querySelector('.code-line.active');
    if (activeLine) {
        activeLine.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// ===== Control Buttons =====
document.getElementById('btnRun').addEventListener('click', () => sendWS({ action: 'run' }));
document.getElementById('btnPause').addEventListener('click', () => sendWS({ action: 'pause' }));
document.getElementById('btnStep').addEventListener('click', () => sendWS({ action: 'step' }));
document.getElementById('btnReset').addEventListener('click', () => {
    sendWS({ action: 'reset' });
    overheatActive = false;
    document.getElementById('btnOverheat').textContent = '🔥 Simulate Overheat';
    document.getElementById('btnOverheat').classList.remove('active');
    document.getElementById('codeDisplay').innerHTML = `<div class="empty-state">
        <div class="empty-state-icon">📋</div>
        <div class="empty-state-text">Select a program from the<br>Simulation Scenarios below</div>
    </div>`;
    document.getElementById('programName').textContent = 'No program loaded';
});
document.getElementById('btnEstop').addEventListener('click', () => sendWS({ action: 'estop' }));

document.getElementById('speedSlider').addEventListener('input', (e) => {
    sendWS({ action: 'speed', value: parseInt(e.target.value) });
});

// ===== Sample Programs =====
function loadSample(name) {
    sendWS({ action: 'load_sample', name: name });
    // Switch to loaded tab
    switchTab('loaded');
}

// ===== Overheat Toggle =====
function toggleOverheat() {
    overheatActive = !overheatActive;
    const btn = document.getElementById('btnOverheat');
    if (overheatActive) {
        sendWS({ action: 'overheat_start' });
        btn.textContent = '❄️ Stop Overheat';
        btn.classList.add('active');
    } else {
        sendWS({ action: 'overheat_stop' });
        btn.textContent = '🔥 Simulate Overheat';
        btn.classList.remove('active');
    }
}

// ===== Custom Program Editor =====
function loadCustomProgram() {
    const source = document.getElementById('codeEditor').value;
    if (!source.trim()) return;
    sendWS({ action: 'load_custom', source: source, name: 'custom' });
    switchTab('loaded');
    document.getElementById('assembleError').innerHTML = '';
}

// ===== Tabs =====
function switchTab(tabName) {
    document.querySelectorAll('.tab-btn').forEach((btn, i) => {
        btn.classList.toggle('active', (i === 0 && tabName === 'loaded') || (i === 1 && tabName === 'editor'));
    });
    document.getElementById('tabLoaded').classList.toggle('active', tabName === 'loaded');
    document.getElementById('tabEditor').classList.toggle('active', tabName === 'editor');
}

// ===== Init =====
function initRegisterGrid() {
    const grid = document.getElementById('registerGrid');
    let html = '';
    for (let i = 0; i < 16; i++) {
        html += `<div class="register-item">
            <span class="reg-name">R${i}</span>
            <span class="reg-value">0x0000</span>
        </div>`;
    }
    grid.innerHTML = html;
}

function initFlags() {
    const container = document.getElementById('flagsDisplay');
    const flagNames = ['Z', 'C', 'N', 'V', 'I'];
    container.innerHTML = flagNames.map(f => `<div class="flag-badge">${f}</div>`).join('');
}

function initGPIO() {
    const container = document.getElementById('gpioPins');
    const names = ['Running (Green)', 'Warning (Amber)', 'Fault (Red)',
                   'Motor Enable', 'Alarm Buzzer', 'E-STOP', 'Spare Out', 'Spare In'];
    let html = '';
    for (let i = 0; i < 8; i++) {
        html += `<div style="display:flex;align-items:center;justify-content:space-between;padding:4px 6px;
                    border-bottom:1px solid rgba(42,58,82,0.3);font-size:11px;font-family:'JetBrains Mono',monospace;">
            <span style="color:var(--accent-cyan);width:24px;">${i}</span>
            <span style="flex:1;color:var(--text-secondary);font-size:10px;">${names[i]}</span>
            <span style="color:var(--text-muted);margin-right:8px;">—</span>
            <span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:var(--text-muted);"></span>
        </div>`;
    }
    container.innerHTML = html;
}

// Start everything
initRegisterGrid();
initFlags();
initGPIO();
connectWebSocket();
