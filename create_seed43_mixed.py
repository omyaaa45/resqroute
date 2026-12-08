
import xml.etree.ElementTree as ET

traffic = ET.parse("belgaum_traffic_seed43.rou.xml")
ambulance = ET.parse("belgaum_three_junction.rou.xml")

root = traffic.getroot()
amb_root = ambulance.getroot()

# Append ambulance definitions and vehicle
for element in amb_root:
    root.append(element)

# Sort all vehicles by departure time
vehicles = root.findall("vehicle")

for vehicle in vehicles:
    root.remove(vehicle)

vehicles.sort(key=lambda v: float(v.get("depart", "0")))

for vehicle in vehicles:
    root.append(vehicle)

ET.indent(traffic, space="    ")

traffic.write(
    "belgaum_mixed_seed43.rou.xml",
    encoding="UTF-8",
    xml_declaration=True
)

print("Seed 43 mixed route created")
print("Total vehicles:", len(vehicles))
print("First vehicle:", vehicles[0].get("id"))
print("First departure:", vehicles[0].get("depart"))

