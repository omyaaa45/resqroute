
import xml.etree.ElementTree as ET

BASELINE = "belgaum_mixed_baseline_tripinfo_v2.xml"
PRIORITY = "belgaum_mixed_priority_tripinfo.xml"

def read_cars(filename):
    root = ET.parse(filename).getroot()
    result = {}

    for item in root.findall("tripinfo"):
        vehicle_id = item.get("id", "")

        if vehicle_id.startswith("car"):
            result[vehicle_id] = {
                "duration": float(item.get("duration")),
                "waiting": float(item.get("waitingTime")),
                "timeLoss": float(item.get("timeLoss"))
            }

    return result

baseline = read_cars(BASELINE)
priority = read_cars(PRIORITY)

common = sorted(set(baseline) & set(priority))

print("\nRESQROUTE FAIR CAR COMPARISON")
print("Common completed cars:", len(common))

for metric in ["duration", "waiting", "timeLoss"]:

    old_avg = sum(baseline[x][metric] for x in common) / len(common)
    new_avg = sum(priority[x][metric] for x in common) / len(common)

    print(f"\n{metric}")
    print("Baseline:", round(old_avg, 2))
    print("Priority:", round(new_avg, 2))
    print("Difference:", round(new_avg - old_avg, 2))

print("\nCOMPARISON COMPLETED")
