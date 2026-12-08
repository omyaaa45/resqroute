
import xml.etree.ElementTree as ET

tree = ET.parse("belgaum_mixed_traffic.rou.xml")
root = tree.getroot()

# Keep definitions and routes before vehicles
vehicles = root.findall("vehicle")

for vehicle in vehicles:
    root.remove(vehicle)

vehicles.sort(key=lambda v: float(v.get("depart", "0")))

for vehicle in vehicles:
    root.append(vehicle)

ET.indent(tree, space="    ")

tree.write(
    "belgaum_mixed_traffic_sorted.rou.xml",
    encoding="UTF-8",
    xml_declaration=True
)

print("Sorted mixed traffic file created.")
print("Total vehicles:", len(vehicles))
print("First vehicle:", vehicles[0].get("id"))
print("First departure:", vehicles[0].get("depart"))
