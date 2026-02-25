# EV Charge Limiter

Automatically stops a Tuya/Smart Life networked EV charger when the battery reaches a target state of charge (SOC). Built for EVs with no native charge limit feature.

A background server monitors the charger for plug-in events, sends a Pushover push notification with a link to a mobile web UI, and cuts power to the charger once enough energy has been delivered to hit the configured SOC target.

---

## How It Works

1. Car is plugged in — charger begins drawing power
2. Server detects the plug-in event via the Tuya local protocol
3. Pushover notification sent to your phone with a link to the web UI
4. You open the web UI and enter the current battery SOC
5. Server polls power draw every 30 seconds and integrates energy delivered (kWh)
6. When target SOC is reached, the charger switch is turned off
7. Completion notification sent via Pushover

**Energy calculation:**
```
energy_needed_kwh = (battery_capacity × Δ SOC%) / charging_efficiency
delivered += (watts / 1000) × (poll_interval_seconds / 3600)
```

---

## Requirements

- Python 3.9+
- A Level 2 EV charger on the Tuya/Smart Life platform that reports real-time power (watts)
- A free [Tuya IoT Platform](https://iot.tuya.com) account to obtain device credentials
- [Pushover](https://pushover.net) app for push notifications ($5 one-time)
- An always-on machine on the same local network as the charger (Mac, Raspberry Pi, etc.)

---

## Setup

### 1. Get Tuya device credentials

Create a free Cloud Project on [iot.tuya.com](https://iot.tuya.com), link your Smart Life account via **Tuya App Account Authorization**, then run the tinytuya wizard to extract credentials:

```bash
pip install tinytuya
python -m tinytuya wizard
```

This saves device credentials (Device ID, Local Key, IP) to `devices.json`.

### 2. Discover your charger's DPS keys

```bash
python -m tinytuya scan
```

Look for your charger in the output. Note which DPS key reports power in watts (commonly key `9` or `19`). Also note the firmware version.

Run the discovery helper to inspect all keys:

```bash
python discover_device.py
```

### 3. Configure

```bash
cp config.example.json config.json
```

Edit `config.json`:

| Field | Where to find it |
|-------|-----------------|
| `tuya.device_id` | Tuya IoT Platform → Devices, or `devices.json` |
| `tuya.local_key` | `devices.json` (from tinytuya wizard) |
| `tuya.ip_address` | `tinytuya scan` output, or your router's device list |
| `tuya.version` | `tinytuya scan` output (e.g. `3.4`) |
| `ev.battery_capacity_kwh` | Your EV's spec sheet |
| `pushover.api_token` | [pushover.net](https://pushover.net) → Create Application |
| `pushover.user_key` | Pushover app → Settings |
| `server.tailscale_hostname` | Optional — only needed for HTTPS via Tailscale |

> **Note:** If your charger's power reading DPS key is not `9`, update `get_power_watts()` in both `charge_limiter.py` and `server.py`. Run `discover_device.py` to identify the correct key.

### 4. Install dependencies

```bash
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

---

## Usage

### Always-on server (recommended)

Monitors continuously, sends Pushover notification when the car is plugged in, serves the mobile web UI:

```bash
python server.py
```

Open `http://<your-machine-ip>:5050` from your phone. Add to your home screen as a web app for quick access.

### Single-session CLI

Useful for testing or one-off sessions without running the full server:

```bash
python charge_limiter.py --current-soc 55
python charge_limiter.py --current-soc 55 --target-soc 80
python charge_limiter.py --current-soc 55 --dry-run    # monitor only, no shutoff
```

---

## Configuration Reference

```jsonc
{
    "tuya": {
        "device_id": "...",         // Tuya device identifier
        "local_key": "...",         // Encryption key for local protocol
        "ip_address": "...",        // Charger's LAN IP address
        "version": 3.4              // Tuya protocol version (from tinytuya scan)
    },
    "ev": {
        "battery_capacity_kwh": 40, // Usable battery capacity
        "charging_efficiency": 0.87,// Wall-to-battery efficiency (0.85–0.92 typical for L2)
        "target_soc_pct": 80        // Default charge limit
    },
    "polling": {
        "interval_seconds": 30,     // How often to read charger power
        "idle_threshold_watts": 100,// Below this = charger idle
        "idle_count_before_stop": 20// Consecutive idle readings before session ends (~10 min)
    },
    "pushover": {
        "api_token": "...",         // Pushover application token
        "user_key": "..."           // Pushover user key
    },
    "server": {
        "host": "0.0.0.0",
        "port": 5050,
        "tailscale_hostname": "..." // Optional: enables HTTPS via Tailscale TLS cert
    }
}
```

---

## Files

| File | Description |
|------|-------------|
| `server.py` | Always-on monitoring server with web UI and Pushover notifications |
| `charge_limiter.py` | Standalone CLI for single charging sessions |
| `discover_device.py` | Helper to inspect charger DPS keys |
| `config.example.json` | Configuration template — copy to `config.json` and fill in |
| `requirements.txt` | Python dependencies |
| `setup.sh` | Optional setup script for macOS with Tailscale HTTPS |
| `CLAUDE_SETUP.md` | Migration guide for moving to a new Mac |
| `PROMPTS.md` | The AI prompts used to build this project |
| `presentation.html` | Reveal.js presentation with interactive build session replay |

---

## Auto-start on macOS (launchd)

To run the server automatically at login, create `~/Library/LaunchAgents/com.ev-charge-limiter.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ev-charge-limiter</string>
    <key>ProgramArguments</key>
    <array>
        <string>/FULL/PATH/TO/ev_charge_limiter/venv/bin/python</string>
        <string>/FULL/PATH/TO/ev_charge_limiter/server.py</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>/tmp/ev-charge-limiter.log</string>
    <key>StandardErrorPath</key>
    <string>/tmp/ev-charge-limiter.log</string>
</dict>
</plist>
```

```bash
launchctl load ~/Library/LaunchAgents/com.ev-charge-limiter.plist
```

---

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| tinytuya | ≥1.13.0 | Local Tuya device communication |
| flask | ≥3.0 | Web server and API |
| requests | ≥2.31 | Pushover HTTP notifications |

---

## Security Notes

- `config.json` contains sensitive credentials — it is excluded from version control via `.gitignore`
- The server binds to `0.0.0.0` by default; restrict to `127.0.0.1` if you don't need LAN access
- For remote access outside your LAN, use a VPN (Tailscale recommended) rather than exposing port 5050 to the internet

---

## License

MIT
