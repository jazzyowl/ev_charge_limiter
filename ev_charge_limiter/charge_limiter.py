#!/usr/bin/env python3
"""
EV Charge Limiter — stops a Tuya/Smart Life charger when target SOC is reached.

Usage:
    python charge_limiter.py --current-soc 20
    python charge_limiter.py --current-soc 45 --target-soc 80

The script polls the charger's power reading, integrates energy over time,
and turns off the charger once enough kWh have been delivered.
"""

import argparse
import json
import signal
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import tinytuya


def load_config():
    config_path = Path(__file__).parent / "config.json"
    with open(config_path) as f:
        return json.load(f)


def connect_charger(tuya_cfg):
    """Connect to the charger via local Tuya protocol."""
    device = tinytuya.OutletDevice(
        dev_id=tuya_cfg["device_id"],
        address=tuya_cfg["ip_address"],
        local_key=tuya_cfg["local_key"],
        version=tuya_cfg["version"],
    )
    device.set_socketPersistent(True)
    return device


def get_power_watts(device):
    """Read current power draw in watts from the charger.

    DPS key mapping for this charger (discovered via tinytuya scan):
      - DPS 9:  Power in watts (e.g. 5595 = 5595W)
      - DPS 4:  Current in amps (e.g. 24 = 24A)
      - DPS 1:  Energy counter (e.g. 862 = 86.2 kWh total)
      - DPS 3:  Charger status string (e.g. "charger_charging")
      - DPS 16: Switch (True/False)
    """
    status = device.status()
    if not status or "dps" not in status:
        return None

    dps = status["dps"]

    # Power is on DPS key 9 in watts
    if "9" in dps:
        return float(dps["9"])

    print(f"  [warn] Could not find power reading. DPS keys: {dps}")
    return None


def turn_off_charger(device):
    """Turn off the charger switch via DPS 16."""
    device.set_value("16", False)
    print("\n*** CHARGER TURNED OFF ***")


def format_duration(seconds):
    return str(timedelta(seconds=int(seconds)))


def main():
    parser = argparse.ArgumentParser(description="EV Charge Limiter")
    parser.add_argument(
        "--current-soc", type=float, required=True,
        help="Current battery state of charge (percent, e.g. 20)"
    )
    parser.add_argument(
        "--target-soc", type=float, default=None,
        help="Target SOC (default: from config, typically 80)"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Monitor only, don't actually turn off the charger"
    )
    args = parser.parse_args()

    config = load_config()
    ev_cfg = config["ev"]
    poll_cfg = config["polling"]

    target_soc = args.target_soc or ev_cfg["target_soc_pct"]
    current_soc = args.current_soc
    battery_kwh = ev_cfg["battery_capacity_kwh"]
    efficiency = ev_cfg["charging_efficiency"]
    interval = poll_cfg["interval_seconds"]
    idle_threshold = poll_cfg["idle_threshold_watts"]
    idle_limit = poll_cfg["idle_count_before_stop"]

    if current_soc >= target_soc:
        print(f"Current SOC ({current_soc}%) already >= target ({target_soc}%). Nothing to do.")
        return

    # Energy needed from the wall (accounting for charging losses)
    energy_needed_kwh = (battery_kwh * (target_soc - current_soc) / 100.0) / efficiency

    print("=" * 55)
    print("  EV Charge Limiter")
    print("=" * 55)
    print(f"  Battery capacity:  {battery_kwh} kWh")
    print(f"  Current SOC:       {current_soc}%")
    print(f"  Target SOC:        {target_soc}%")
    print(f"  Efficiency factor: {efficiency}")
    print(f"  Energy to deliver: {energy_needed_kwh:.2f} kWh (from wall)")
    print(f"  Poll interval:     {interval}s")
    if args.dry_run:
        print(f"  Mode:              DRY RUN (will not turn off charger)")
    print("=" * 55)

    print("\nConnecting to charger...")
    device = connect_charger(config["tuya"])

    # Test connection
    test_power = get_power_watts(device)
    if test_power is not None:
        print(f"  Connected. Current power draw: {test_power:.0f} W")
    else:
        print("  Connected but could not read power. Check DPS key mapping.")
        print("  Run: python -m tinytuya scan")
        print("  Then: device.status() to see available DPS keys.")
        return

    energy_delivered_kwh = 0.0
    idle_count = 0
    start_time = time.time()
    last_poll = start_time

    # Graceful shutdown
    running = True
    def handle_signal(sig, frame):
        nonlocal running
        print(f"\n\nInterrupted. Energy delivered so far: {energy_delivered_kwh:.3f} kWh")
        running = False
    signal.signal(signal.SIGINT, handle_signal)

    print("\nMonitoring...\n")

    while running:
        now = time.time()
        dt_hours = (now - last_poll) / 3600.0
        last_poll = now

        power_w = get_power_watts(device)
        if power_w is None:
            print(f"  [{datetime.now():%H:%M:%S}] Failed to read power, retrying...")
            time.sleep(interval)
            continue

        # Integrate energy
        if power_w > idle_threshold:
            energy_delivered_kwh += (power_w / 1000.0) * dt_hours
            idle_count = 0
        else:
            idle_count += 1

        # Estimate current SOC
        usable_energy = energy_delivered_kwh * efficiency
        estimated_soc = current_soc + (usable_energy / battery_kwh * 100.0)
        pct_complete = (energy_delivered_kwh / energy_needed_kwh) * 100.0
        elapsed = format_duration(now - start_time)

        print(
            f"  [{datetime.now():%H:%M:%S}] "
            f"{power_w:6.0f} W | "
            f"Delivered: {energy_delivered_kwh:6.3f} / {energy_needed_kwh:.2f} kWh "
            f"({pct_complete:5.1f}%) | "
            f"Est SOC: {estimated_soc:5.1f}% | "
            f"Elapsed: {elapsed}"
        )

        # Check if target reached
        if energy_delivered_kwh >= energy_needed_kwh:
            print(f"\n  Target energy reached! ({energy_delivered_kwh:.3f} kWh delivered)")
            if args.dry_run:
                print("  DRY RUN: would turn off charger now.")
            else:
                turn_off_charger(device)
            break

        # Detect if EV stopped drawing power (finished or disconnected)
        if idle_count >= idle_limit:
            print(f"\n  Charger idle for {idle_count * interval}s. "
                  f"EV may have stopped charging.")
            print(f"  Energy delivered: {energy_delivered_kwh:.3f} kWh, "
                  f"Est SOC: {estimated_soc:.1f}%")
            break

        time.sleep(interval)

    elapsed_total = format_duration(time.time() - start_time)
    print(f"\nSession complete. Total time: {elapsed_total}")
    print(f"Total energy from wall: {energy_delivered_kwh:.3f} kWh")


if __name__ == "__main__":
    main()
