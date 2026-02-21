#!/usr/bin/env python3
"""
EV Charge Limiter — Web server with auto-detection and Pushover notifications.

Runs continuously:
  1. Monitors the charger for plug-in events (DPS 3 = "charger_charging")
  2. Sends a Pushover notification with a link to enter SOC
  3. Web UI to enter SOC, monitor progress, and manually stop
  4. Automatically stops charging at target SOC

Usage:
    python server.py
"""

import json
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests
from flask import Flask, jsonify, render_template_string, request

import tinytuya

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

CONFIG_PATH = Path(__file__).parent / "config.json"


def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)


CONFIG = load_config()

# ---------------------------------------------------------------------------
# Global charging state
# ---------------------------------------------------------------------------

state = {
    "status": "idle",           # idle | waiting_for_soc | charging | complete | stopped
    "current_soc": None,
    "target_soc": CONFIG["ev"]["target_soc_pct"],
    "energy_delivered_kwh": 0.0,
    "energy_needed_kwh": 0.0,
    "estimated_soc": None,
    "power_watts": 0,
    "started_at": None,
    "last_update": None,
    "charger_dps3": None,
}

state_lock = threading.Lock()

# ---------------------------------------------------------------------------
# Tuya device
# ---------------------------------------------------------------------------


def connect_device():
    cfg = CONFIG["tuya"]
    device = tinytuya.OutletDevice(
        dev_id=cfg["device_id"],
        address=cfg["ip_address"],
        local_key=cfg["local_key"],
        version=cfg["version"],
    )
    device.set_socketPersistent(True)
    return device


def read_charger(device):
    """Read charger status. Returns (power_watts, status_str) or (None, None)."""
    status = device.status()
    if not status or "dps" not in status:
        return None, None
    dps = status["dps"]
    power = float(dps.get("9", 0))
    charger_status = dps.get("3", "unknown")
    return power, charger_status


def turn_off_charger(device):
    device.set_value("16", False)


# ---------------------------------------------------------------------------
# Pushover notification
# ---------------------------------------------------------------------------


def send_pushover(title, message, url=None):
    po = CONFIG.get("pushover", {})
    token = po.get("api_token", "")
    user = po.get("user_key", "")
    if not token or not user or "YOUR_" in token:
        print(f"  [pushover disabled] {title}: {message}")
        return

    data = {
        "token": token,
        "user": user,
        "title": title,
        "message": message,
    }
    if url:
        data["url"] = url
        data["url_title"] = "Enter SOC"

    try:
        requests.post("https://api.pushover.net/1/messages.json", data=data, timeout=10)
    except Exception as e:
        print(f"  [pushover error] {e}")


# ---------------------------------------------------------------------------
# Background monitor thread
# ---------------------------------------------------------------------------


def monitor_loop():
    """Continuously monitors the charger and manages charging sessions."""
    poll_cfg = CONFIG["polling"]
    ev_cfg = CONFIG["ev"]
    interval = poll_cfg["interval_seconds"]
    idle_threshold = poll_cfg["idle_threshold_watts"]
    idle_limit = poll_cfg["idle_count_before_stop"]
    server_cfg = CONFIG.get("server", {})
    port = server_cfg.get("port", 5050)

    device = connect_device()
    idle_count = 0
    was_charging = False
    last_poll = time.time()

    print("Monitor started. Watching for charger activity...")

    while True:
        now = time.time()
        dt_hours = (now - last_poll) / 3600.0
        last_poll = now

        power, charger_status = read_charger(device)
        if power is None:
            print(f"  [{datetime.now():%H:%M:%S}] Connection error, retrying...")
            time.sleep(interval)
            # Reconnect on persistent failure
            try:
                device = connect_device()
            except Exception:
                pass
            continue

        with state_lock:
            state["power_watts"] = power
            state["charger_dps3"] = charger_status
            state["last_update"] = datetime.now().isoformat()

            # Detect plug-in: charger just started charging
            is_charging = charger_status == "charger_charging"

            if is_charging and not was_charging and state["status"] == "idle":
                print(f"\n  [{datetime.now():%H:%M:%S}] *** EV PLUGGED IN — charger active ***")
                state["status"] = "waiting_for_soc"
                state["energy_delivered_kwh"] = 0.0
                send_pushover(
                    "EV Charger Active",
                    "Your EV is now charging. Tap to enter current SOC.",
                    url=f"https://{server_cfg.get('tailscale_hostname', '127.0.0.1')}:{port}",
                )

            # Accumulate energy if we have a SOC and are actively managing
            if state["status"] == "charging" and power > idle_threshold:
                state["energy_delivered_kwh"] += (power / 1000.0) * dt_hours
                idle_count = 0

                usable = state["energy_delivered_kwh"] * ev_cfg["charging_efficiency"]
                state["estimated_soc"] = state["current_soc"] + (usable / ev_cfg["battery_capacity_kwh"] * 100.0)

                # Check target
                if state["energy_delivered_kwh"] >= state["energy_needed_kwh"]:
                    print(f"\n  [{datetime.now():%H:%M:%S}] *** TARGET SOC REACHED — stopping charger ***")
                    turn_off_charger(device)
                    state["status"] = "complete"
                    send_pushover(
                        "EV Charging Complete",
                        f"Reached ~{state['estimated_soc']:.0f}% SOC. "
                        f"Delivered {state['energy_delivered_kwh']:.2f} kWh. Charger OFF.",
                    )

            elif state["status"] == "charging" and power <= idle_threshold:
                idle_count += 1
                print(f"  [{datetime.now():%H:%M:%S}] Idle reading: {power:.0f} W (count {idle_count}/{idle_limit})")
                if idle_count >= idle_limit:
                    usable = state["energy_delivered_kwh"] * ev_cfg["charging_efficiency"]
                    state["estimated_soc"] = state["current_soc"] + (usable / ev_cfg["battery_capacity_kwh"] * 100.0)
                    print(f"\n  [{datetime.now():%H:%M:%S}] Charger idle. Est SOC: {state['estimated_soc']:.1f}%")
                    state["status"] = "complete"
                    send_pushover(
                        "EV Charging Stopped",
                        f"Charger went idle at ~{state['estimated_soc']:.0f}% SOC.",
                    )

            # Reset when charger goes idle and we're done
            if not is_charging and was_charging and state["status"] in ("complete", "stopped"):
                print(f"  [{datetime.now():%H:%M:%S}] Charger disconnected. Resetting.")
                state["status"] = "idle"
                state["current_soc"] = None
                state["estimated_soc"] = None
                state["energy_delivered_kwh"] = 0.0
                idle_count = 0

            was_charging = is_charging

        # Log periodically when actively charging
        with state_lock:
            if state["status"] == "charging":
                pct = (state["energy_delivered_kwh"] / state["energy_needed_kwh"] * 100) if state["energy_needed_kwh"] else 0
                print(
                    f"  [{datetime.now():%H:%M:%S}] "
                    f"{power:6.0f} W | "
                    f"{state['energy_delivered_kwh']:.3f} / {state['energy_needed_kwh']:.2f} kWh "
                    f"({pct:.1f}%) | "
                    f"Est SOC: {state['estimated_soc']:.1f}%"
                )

        time.sleep(interval)


def _get_local_suffix():
    """Try to get this machine's local IP last octet for the pushover URL."""
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.168.1.1", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip.split(".")[-1]
    except Exception:
        return "X"


# ---------------------------------------------------------------------------
# Flask web app
# ---------------------------------------------------------------------------

app = Flask(__name__)

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>EV Charge Limiter</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, sans-serif; background: #1a1a2e; color: #eee; padding: 20px; }
        .card { background: #16213e; border-radius: 16px; padding: 24px; margin-bottom: 16px; }
        h1 { font-size: 22px; margin-bottom: 16px; text-align: center; }
        .status-badge {
            display: inline-block; padding: 6px 16px; border-radius: 20px;
            font-weight: 600; font-size: 14px; text-transform: uppercase;
        }
        .status-idle { background: #444; }
        .status-waiting_for_soc { background: #e67e22; color: #fff; }
        .status-charging { background: #27ae60; color: #fff; animation: pulse 2s infinite; }
        .status-complete { background: #2980b9; color: #fff; }
        .status-stopped { background: #c0392b; color: #fff; }
        @keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.7; } }
        .metric { display: flex; justify-content: space-between; padding: 10px 0;
                   border-bottom: 1px solid #1a1a2e; }
        .metric:last-child { border: none; }
        .metric-label { color: #888; font-size: 14px; }
        .metric-value { font-size: 18px; font-weight: 600; }
        .progress-bar { background: #333; border-radius: 10px; height: 20px; margin: 16px 0; overflow: hidden; }
        .progress-fill { background: linear-gradient(90deg, #27ae60, #2ecc71); height: 100%;
                         border-radius: 10px; transition: width 1s ease; }
        input[type=number] {
            width: 100%; padding: 14px; font-size: 18px; border-radius: 10px;
            border: 2px solid #333; background: #0f3460; color: #fff; margin: 8px 0;
        }
        button {
            width: 100%; padding: 14px; font-size: 16px; font-weight: 600;
            border-radius: 10px; border: none; cursor: pointer; margin: 4px 0;
        }
        .btn-start { background: #27ae60; color: #fff; }
        .btn-stop { background: #c0392b; color: #fff; }
        .btn-start:disabled { background: #555; }
        .center { text-align: center; }
        .small { font-size: 12px; color: #666; margin-top: 8px; }
    </style>
</head>
<body>
    <h1>EV Charge Limiter</h1>

    <div class="card center">
        <span class="status-badge status-{{ state.status }}" id="statusBadge">{{ state.status.replace('_', ' ') }}</span>
    </div>

    <div class="card" id="socForm" style="display: {{ 'block' if state.status in ('waiting_for_soc', 'idle') else 'none' }}">
        <div class="metric-label">Enter current battery SOC (%)</div>
        <input type="number" id="socInput" min="0" max="100" value="{{ state.current_soc or '' }}" placeholder="e.g. 55">
        <div class="metric-label" style="margin-top:8px">Target SOC (%)</div>
        <input type="number" id="targetInput" min="1" max="100" value="{{ state.target_soc }}">
        <button class="btn-start" id="startBtn" onclick="startCharging()">Start Monitoring</button>
    </div>

    <div class="card" id="progressCard" style="display: {{ 'block' if state.status in ('charging', 'complete', 'stopped') else 'none' }}">
        <div class="metric">
            <span class="metric-label">Power</span>
            <span class="metric-value" id="power">{{ "%.0f"|format(state.power_watts) }} W</span>
        </div>
        <div class="metric">
            <span class="metric-label">Energy delivered</span>
            <span class="metric-value" id="energy">{{ "%.3f"|format(state.energy_delivered_kwh) }} kWh</span>
        </div>
        <div class="metric">
            <span class="metric-label">Target energy</span>
            <span class="metric-value" id="target_energy">{{ "%.2f"|format(state.energy_needed_kwh) }} kWh</span>
        </div>
        <div class="metric">
            <span class="metric-label">Estimated SOC</span>
            <span class="metric-value" id="soc">{{ "%.1f"|format(state.estimated_soc or 0) }}%</span>
        </div>
        <div class="progress-bar">
            <div class="progress-fill" id="progressFill" style="width: {{ (state.energy_delivered_kwh / state.energy_needed_kwh * 100) if state.energy_needed_kwh else 0 }}%"></div>
        </div>
        <button class="btn-stop" onclick="stopCharging()" id="stopBtn"
                style="display: {{ 'block' if state.status == 'charging' else 'none' }}">
            Stop Charging Now
        </button>
    </div>

    <div class="card">
        <div class="metric">
            <span class="metric-label">Charger status</span>
            <span class="metric-value" id="dps3">{{ state.charger_dps3 or '—' }}</span>
        </div>
        <div class="metric">
            <span class="metric-label">Last update</span>
            <span class="metric-value" id="lastUpdate">{{ state.last_update or '—' }}</span>
        </div>
    </div>

    <p class="center small">Auto-refreshes every 10 seconds</p>

    <script>
        function startCharging() {
            const soc = document.getElementById('socInput').value;
            const target = document.getElementById('targetInput').value;
            if (!soc) { alert('Enter current SOC'); return; }
            fetch('/api/start', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({current_soc: parseFloat(soc), target_soc: parseFloat(target)})
            }).then(r => r.json()).then(d => { if (d.ok) location.reload(); else alert(d.error); });
        }

        function stopCharging() {
            if (!confirm('Stop charging now?')) return;
            fetch('/api/stop', {method: 'POST'})
                .then(r => r.json()).then(() => location.reload());
        }

        function refresh() {
            fetch('/api/state').then(r => r.json()).then(s => {
                document.getElementById('statusBadge').className = 'status-badge status-' + s.status;
                document.getElementById('statusBadge').textContent = s.status.replace(/_/g, ' ');
                document.getElementById('power').textContent = s.power_watts.toFixed(0) + ' W';
                document.getElementById('energy').textContent = s.energy_delivered_kwh.toFixed(3) + ' kWh';
                document.getElementById('target_energy').textContent = s.energy_needed_kwh.toFixed(2) + ' kWh';
                document.getElementById('soc').textContent = (s.estimated_soc || 0).toFixed(1) + '%';
                document.getElementById('dps3').textContent = s.charger_dps3 || '—';
                document.getElementById('lastUpdate').textContent = s.last_update || '—';

                const pct = s.energy_needed_kwh ? (s.energy_delivered_kwh / s.energy_needed_kwh * 100) : 0;
                document.getElementById('progressFill').style.width = Math.min(pct, 100) + '%';

                const showForm = (s.status === 'idle' || s.status === 'waiting_for_soc');
                document.getElementById('socForm').style.display = showForm ? 'block' : 'none';
                document.getElementById('progressCard').style.display = showForm ? 'none' : 'block';
                document.getElementById('stopBtn').style.display = s.status === 'charging' ? 'block' : 'none';
            });
        }

        setInterval(refresh, 10000);
    </script>
</body>
</html>
"""


@app.route("/")
def index():
    with state_lock:
        return render_template_string(HTML_TEMPLATE, state=state)


@app.route("/api/state")
def api_state():
    with state_lock:
        return jsonify(state)


@app.route("/api/start", methods=["POST"])
def api_start():
    data = request.get_json()
    current_soc = data.get("current_soc")
    target_soc = data.get("target_soc", CONFIG["ev"]["target_soc_pct"])

    if current_soc is None:
        return jsonify({"ok": False, "error": "current_soc required"}), 400
    if current_soc >= target_soc:
        return jsonify({"ok": False, "error": f"Current SOC ({current_soc}%) >= target ({target_soc}%)"}), 400

    ev_cfg = CONFIG["ev"]
    energy_needed = (ev_cfg["battery_capacity_kwh"] * (target_soc - current_soc) / 100.0) / ev_cfg["charging_efficiency"]

    with state_lock:
        state["status"] = "charging"
        state["current_soc"] = current_soc
        state["target_soc"] = target_soc
        state["energy_needed_kwh"] = energy_needed
        state["energy_delivered_kwh"] = 0.0
        state["estimated_soc"] = current_soc
        state["started_at"] = datetime.now().isoformat()

    print(f"\n  Charging session started: {current_soc}% -> {target_soc}% ({energy_needed:.2f} kWh needed)")
    return jsonify({"ok": True, "energy_needed_kwh": energy_needed})


@app.route("/api/stop", methods=["POST"])
def api_stop():
    device = connect_device()
    turn_off_charger(device)

    with state_lock:
        state["status"] = "stopped"

    print(f"\n  *** MANUALLY STOPPED via web UI ***")
    send_pushover("EV Charger Stopped", "Charging was manually stopped via web UI.")
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    server_cfg = CONFIG.get("server", {})
    host = server_cfg.get("host", "0.0.0.0")
    port = server_cfg.get("port", 5050)

    # Start monitor in background thread
    monitor = threading.Thread(target=monitor_loop, daemon=True)
    monitor.start()

    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.1.1", 80))
        local_ip = s.getsockname()[0]
    except Exception:
        local_ip = "localhost"
    finally:
        s.close()

    print(f"\n  Web UI: http://{local_ip}:{port}")
    print(f"  Pushover will notify when charger becomes active.\n")

    hostname = server_cfg.get("tailscale_hostname", "")
    cert = Path(__file__).parent / f"{hostname}.crt"
    key = Path(__file__).parent / f"{hostname}.key"
    ssl_context = (str(cert), str(key)) if cert.exists() and key.exists() else None
    app.run(host=host, port=port, debug=False, ssl_context=ssl_context)


if __name__ == "__main__":
    main()
