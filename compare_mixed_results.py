
import xml.etree.ElementTree as ET
from statistics import mean

FILES = {
    "Baseline": "belgaum_mixed_baseline.xml",
    "Priority": "belgaum_mixed_priority.xml"
}

results = {}

for scenario, filename in FILES.items():

    root = ET.parse(filename).getroot()

    cars = []
    ambulance = None

    for vehicle in root.findall("tripinfo"):

        data = {
            "id": vehicle.get("id"),
            "duration": float(vehicle.get("duration")),
            "waiting": float(vehicle.get("waitingTime")),
            "timeLoss": float(vehicle.get("timeLoss"))
        }

        if data["id"] == "belgaum_ambulance_01":
            ambulance = data
        else:
            cars.append(data)

    results[scenario] = {
        "cars": cars,
        "ambulance": ambulance
    }

    print("\n", scenario.upper())
    print("Completed cars:", len(cars))
    print("Ambulance:", ambulance)

    if cars:
        print("Average car duration:", round(
            mean(v["duration"] for v in cars), 2))
        print("Average car waiting:", round(
            mean(v["waiting"] for v in cars), 2))
        print("Average car time loss:", round(
            mean(v["timeLoss"] for v in cars), 2))

# Compare cars that completed in BOTH scenarios
baseline = {
    v["id"]: v for v in results["Baseline"]["cars"]
}
priority = {
    v["id"]: v for v in results["Priority"]["cars"]
}

common = sorted(set(baseline) & set(priority))

print("\nCOMMON COMPLETED CARS:", len(common))

if common:
    for metric in ["duration", "waiting", "timeLoss"]:
        a = mean(baseline[v][metric] for v in common)
        b = mean(priority[v][metric] for v in common)

        print(
            metric,
            "| Baseline:", round(a, 2),
            "| Priority:", round(b, 2),
            "| Difference:", round(b - a, 2)
        )
