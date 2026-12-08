import xml.etree.ElementTree as ET

cars = ET.parse("belgaum_high_density_cars.rou.xml")
ambulance = ET.parse("belgaum_three_junction.rou.xml")

root = ET.Element("routes")

for tree in (cars, ambulance):
    for element in tree.getroot():
        root.append(element)

vehicles = [e for e in root if e.tag in ("vehicle", "trip", "flow")]
others = [e for e in root if e.tag not in ("vehicle", "trip", "flow")]

vehicles.sort(key=lambda e: float(e.get("depart", "0")))

root[:] = others + vehicles

ET.ElementTree(root).write(
    "belgaum_high_density.rou.xml",
    encoding="UTF-8",
    xml_declaration=True
)

print("High-density scenario created successfully.")
print("Normal vehicles:", sum(1 for e in vehicles if e.get("id", "").startswith("car")))
print("Ambulance:", sum(1 for e in vehicles if "ambulance" in e.get("id", "")))
