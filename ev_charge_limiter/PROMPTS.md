# EV Charge Limiter — Development Prompts

A record of the prompts used to build this application via Claude Code.

---

## 1. Initial Concept

> I have a basic level 2 ev charger, networked with the smartlife app. I would like to automate stopping the charge at 80% of the ev capacity. The ev does not have a function to limit the charge. One possibility is checking the ev charge when I leave the car, then an app/script/automation that polls the smartlife app to see when it starts charging, determines how much charge has been added and then stops the charging. how could I do this?

## 2. EV Specifications

> EV is 40kwh battery. charger reports 233v, 24.2a, 5.641kw which fluctuates

## 3. Tuya Cloud Account Setup

> my add app account options are: tuya app account authorization and configure oauth2.0 authorization

## 4. Device Credential Discovery

> how to find local key? I see deviceID in the app and tuya.com

## 5. Running the TinyTuya Wizard

> python -m tinytuya wizard

## 6. Configuration Completed

> done

*(User filled in config.json with device_id, local_key, and ip_address obtained from the Tuya IoT Platform and tinytuya wizard.)*

## 7. Dry Run Test at Current SOC

> it's currently 55%

## 8. Web App and Notification Feature Request

> improvements: constant monitoring that generates alerts when the ev charger is plugged in and prompts for the SOC. how can this be done in a webpage or ios app

*(User selected Pushover as the notification method when prompted.)*

## 9. Idle Detection Tuning

> I'm seeing this logged message "  [17:27:47] Charger idle. Est SOC: 63.0%"

*(Idle threshold was increased from 5 to 20 consecutive readings before declaring the charger idle, and idle logging was added for diagnostics.)*
