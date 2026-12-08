
import xml.etree.ElementTree as ET

# Read original files
traffic_tree = ET.parse("belgaum_traffic_tls.rou.xml")
ambulance_tree = ET.parse("belgaum_three_junction.rou.xml")

traffic_root = traffic_tree.getroot()
ambulance_root = ambulance_tree.getroot()

# Check for duplicate vehicle IDs
traffic_ids = {
    element.get("id")
    for element in traffic_root.findall("vehicle")
}

ambulance_ids = {
    element.get("id")
    for element in ambulance_root.findall("vehicle")
}

duplicates = traffic_ids.intersection(ambulance_ids)

if duplicates:
    raise ValueError(f"Duplicate vehicle IDs: {duplicates}")

# Add ambulance definitions and route to traffic routes
for element in ambulance_root:
    traffic_root.append(element)

# Save as a new file
ET.indent(traffic_tree, space="    ")

traffic_tree.write(
    "belgaum_mixed_traffic.rou.xml",
    encoding="UTF-8",
    xml_declaration=True
)

print("MIXED TRAFFIC FILE CREATED")
print("Normal cars:", len(traffic_ids))
print("Ambulances:", len(ambulance_ids))
print("Total vehicles:", len(traffic_ids) + len(ambulance_ids))
print("Output: belgaum_mixed_traffic.rou.xml")

