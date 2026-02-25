#!/usr/bin/env python3
"""
Helper to discover your Tuya charger's device ID, IP, and DPS keys.

Steps:
1. First run `python -m tinytuya scan` to find devices on your network
2. Then run this script with your device details to see what DPS keys it exposes
3. Update config.json with the correct values
"""

import json
import sys
from pathlib import Path

import tinytuya


def main():
    config_path = Path(__file__).parent / "config.json"
    with open(config_path) as f:
        config = json.load(f)

    tuya_cfg = config["tuya"]

    if "YOUR_" in tuya_cfg["device_id"]:
        print("You need to fill in config.json first.\n")
        print("To get your device credentials:")
        print("  1. Go to https://iot.tuya.com/ and create an account")
        print("  2. Create a Cloud Project (free tier)")
        print("  3. Link your Smart Life app account under 'Devices'")
        print("  4. Find your charger in the device list")
        print("  5. Copy the Device ID and Local Key into config.json")
        print("  6. Run `python -m tinytuya scan` to find the IP address")
        print()
        print("Alternatively, use tinytuya's wizard:")
        print("  python -m tinytuya wizard")
        return

    print(f"Connecting to device {tuya_cfg['device_id']} at {tuya_cfg['ip_address']}...")

    device = tinytuya.OutletDevice(
        dev_id=tuya_cfg["device_id"],
        address=tuya_cfg["ip_address"],
        local_key=tuya_cfg["local_key"],
        version=tuya_cfg["version"],
    )

    status = device.status()
    print("\nDevice status response:")
    print(json.dumps(status, indent=2))

    if status and "dps" in status:
        print("\n\nDPS Key Reference (common for Tuya energy devices):")
        print("  DPS 1  = Switch (on/off)")
        print("  DPS 5  = Power (watts or deci-watts)")
        print("  DPS 6  = Energy/kWh counter")
        print("  DPS 17 = Total energy (depends on device)")
        print("  DPS 18 = Current (mA)")
        print("  DPS 19 = Power (watts or deci-watts)")
        print("  DPS 20 = Voltage (deci-volts)")
        print("\nYour device DPS keys:")
        for key, value in sorted(status["dps"].items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0):
            print(f"  DPS {key:>3} = {value}")

        print("\n  -> Check which key shows ~5641 (your ~5.641kW reading)")
        print("  -> Update the get_power_watts() function in charge_limiter.py if needed")


if __name__ == "__main__":
    main()
