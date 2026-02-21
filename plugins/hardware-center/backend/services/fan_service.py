from typing import List, Dict
import subprocess
import glob
import os

# Optional: try to import psutil
try:
    import psutil
except ImportError:
    psutil = None

class FanService:
    @staticmethod
    def get_fan_data() -> List[Dict]:
        """
        Liefert eine Liste von Lüfterwerten (sofern möglich).
        Versucht sensors (lm-sensors), dann /sys/class/hwmon/, dann psutil.
        """
        # 1. Versuch: sensors (lm-sensors)
        try:
            output = subprocess.check_output(["sensors"], text=True, timeout=2)
            fans = []
            for line in output.splitlines():
                if "fan" in line.lower() and any(x in line for x in [":", ":\t"]):
                    parts = line.split(":")
                    if len(parts) >= 2:
                        label = parts[0].strip()
                        value = parts[1].strip().split()[0]
                        try:
                            value = int(value)
                        except Exception:
                            value = None
                        fans.append({"label": label, "current": value, "source": "lm-sensors"})
            if fans:
                return fans
        except Exception:
            pass

        # 2. Versuch: /sys/class/hwmon/*/fan*_input
        try:
            fan_files = glob.glob("/sys/class/hwmon/hwmon*/fan*_input")
            fans = []
            for fan_file in fan_files:
                try:
                    with open(fan_file) as f:
                        value = int(f.read().strip())
                    label_file = fan_file.replace("_input", "_label")
                    if os.path.exists(label_file):
                        with open(label_file) as lf:
                            label = lf.read().strip()
                    else:
                        label = os.path.basename(fan_file)
                    fans.append({"label": label, "current": value, "source": "/sys/hwmon"})
                except Exception:
                    continue
            if fans:
                return fans
        except Exception:
            pass

        # 3. Versuch: psutil (falls verfügbar)
        if psutil and hasattr(psutil, "sensors_fans"):
            try:
                fans = psutil.sensors_fans()
                result = []
                for name, entries in fans.items():
                    for entry in entries:
                        result.append({
                            "label": entry.label or name,
                            "current": entry.current,
                            "high": getattr(entry, "high", None),
                            "critical": getattr(entry, "critical", None),
                            "source": "psutil"
                        })
                if result:
                    return result
            except Exception:
                pass

        # Fallback: Keine Daten
        return [{
            "label": "N/A",
            "current": None,
            "note": "Keine Lüfterdaten gefunden (weder sensors, noch /sys, noch psutil)",
            "source": "none"
        }]
