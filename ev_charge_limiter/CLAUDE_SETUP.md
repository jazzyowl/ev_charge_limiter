# EV Charge Limiter — Setup Instructions for Claude

## What This Is
A Flask web server that monitors and limits EV charging via a Tuya smart plug.
It serves an HTTPS web UI over Tailscale (private VPN) so it's accessible on all the user's devices without TLS warnings.

## Prerequisites (verify before starting)
- This Mac must NOT have the App Store version of Tailscale installed — it conflicts with the Homebrew version. If it is installed: remove its VPN profile from System Settings → VPN & Device Management, then delete the app.
- The project folder (`ev_charge_limiter/`) must already be present on this Mac (transferred via AirDrop or other means).

## Setup Steps

### Step 1 — Run the setup script
```bash
chmod +x ev_charge_limiter/setup.sh
bash ev_charge_limiter/setup.sh
```

The script will:
1. Install Homebrew (if missing)
2. Install Python 3 via Homebrew
3. Install and start Tailscale via Homebrew (**not** App Store)
4. Prompt you to authenticate Tailscale (`tailscale up`)
5. Generate a TLS cert for this Mac's Tailscale hostname
6. Update `config.json` with the new hostname
7. Create a Python venv and install dependencies

### Step 2 — Authenticate Tailscale
When the script pauses and asks you to run `tailscale up`:
```bash
tailscale up
```
Log in with the **same Tailscale account** used on the other Mac. Once `tailscale status` shows this machine, press Enter in the setup script to continue.

### Step 3 — Enable HTTPS certificates in Tailscale admin (if not already done)
Go to https://login.tailscale.com/admin/dns and ensure:
- **MagicDNS** is enabled
- **HTTPS Certificates** is enabled

### Step 4 — Start the server
```bash
source ev_charge_limiter/venv/bin/activate
python ev_charge_limiter/server.py
```

### Step 5 — Verify
Open Safari on any Tailscale-connected device and navigate to:
```
https://<new-mac-hostname>.tail999fc.ts.net:5050
```
No TLS warning should appear.

---

## Important Notes

### Cert renewal
The TLS cert expires every ~90 days. Renew with:
```bash
cd ev_charge_limiter
sudo tailscale cert <hostname>
sudo chown $(whoami) <hostname>.crt <hostname>.key
```

### Config
`config.json` contains:
- **Tuya** credentials (device_id, local_key, ip_address) — these are for the physical smart plug and don't change
- **Pushover** API token and user key — for push notifications to your phone
- **Server** settings — `tailscale_hostname` is updated automatically by `setup.sh`

The Tuya `ip_address` (`192.168.1.83`) is the local IP of the smart plug. If this Mac is on a different network, update it in `config.json`.

### Two Tailscale instances (known issue)
If the server is reachable from the Mac but not from other devices, check for two Tailscale instances running simultaneously:
```bash
netstat -rn | grep "100\."
```
If you see two different `utun` interfaces with 100.x IPs, the App Store Tailscale VPN profile is still active. Remove it from System Settings → VPN & Device Management and restart the Homebrew Tailscale service:
```bash
sudo brew services restart tailscale
tailscale up
```

### Starting server automatically on login
To run the server on startup, create a launchd plist at `~/Library/LaunchAgents/com.ev-charge-limiter.plist`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ev-charge-limiter</string>
    <key>ProgramArguments</key>
    <array>
        <string>/PATH/TO/ev_charge_limiter/venv/bin/python</string>
        <string>/PATH/TO/ev_charge_limiter/server.py</string>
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
Replace `/PATH/TO/` with the actual path, then:
```bash
launchctl load ~/Library/LaunchAgents/com.ev-charge-limiter.plist
```
