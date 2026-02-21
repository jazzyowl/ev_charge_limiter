#!/bin/bash
set -e

echo "=== EV Charge Limiter Setup ==="
echo ""

# 1. Homebrew
if ! command -v brew &>/dev/null; then
    echo "[1/6] Installing Homebrew..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    # Add brew to PATH for Apple Silicon
    if [ -f /opt/homebrew/bin/brew ]; then
        eval "$(/opt/homebrew/bin/brew shellenv)"
    fi
else
    echo "[1/6] Homebrew already installed."
fi

# 2. Python
if ! /opt/homebrew/bin/python3 --version &>/dev/null; then
    echo "[2/6] Installing Python..."
    brew install python3
else
    echo "[2/6] Python already installed: $(/opt/homebrew/bin/python3 --version)"
fi

# 3. Tailscale
if ! brew list tailscale &>/dev/null; then
    echo "[3/6] Installing Tailscale..."
    brew install tailscale
else
    echo "[3/6] Tailscale already installed."
fi

echo "[3/6] Starting Tailscale service..."
sudo brew services start tailscale

echo ""
echo "ACTION REQUIRED: Run 'tailscale up' and log into your Tailscale account."
echo "Press Enter once you have authenticated and 'tailscale status' shows this machine..."
read -r

# 4. Get Tailscale hostname
HOSTNAME=$(tailscale status --json | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['Self']['DNSName'].rstrip('.'))" 2>/dev/null)
if [ -z "$HOSTNAME" ]; then
    echo "Could not detect Tailscale hostname automatically."
    echo "Run: tailscale status"
    echo "Enter your full Tailscale hostname (e.g. my-mac.tail1234.ts.net):"
    read -r HOSTNAME
fi
echo "[4/6] Tailscale hostname: $HOSTNAME"

# 5. Generate TLS cert
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "[5/6] Generating TLS certificate for $HOSTNAME..."
cd "$SCRIPT_DIR"
sudo tailscale cert "$HOSTNAME"
sudo chown "$(whoami)" "$HOSTNAME.crt" "$HOSTNAME.key"
echo "      Cert files created: $HOSTNAME.crt / $HOSTNAME.key"

# 6. Update config.json with new hostname
echo "[6/6] Updating config.json with Tailscale hostname..."
python3 -c "
import json
with open('config.json') as f:
    cfg = json.load(f)
cfg['server']['tailscale_hostname'] = '$HOSTNAME'
with open('config.json', 'w') as f:
    json.dump(cfg, f, indent=4)
print('  config.json updated.')
"

# 7. Python venv + dependencies
echo "[+] Creating Python virtual environment..."
/opt/homebrew/bin/python3 -m venv "$SCRIPT_DIR/venv"
"$SCRIPT_DIR/venv/bin/pip" install -q -r "$SCRIPT_DIR/requirements.txt"
echo "    Dependencies installed."

echo ""
echo "=== Setup complete! ==="
echo ""
echo "Start the server with:"
echo "  source $SCRIPT_DIR/venv/bin/activate && python $SCRIPT_DIR/server.py"
echo ""
echo "Access the web UI at:"
echo "  https://$HOSTNAME:5050"
