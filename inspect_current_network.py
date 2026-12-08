
import xml.etree.ElementTree as ET

NETWORK = "network_tls.net.xml"

root = ET.parse(NETWORK).getroot()

print("\n========== TRAFFIC LIGHT JUNCTIONS ==========\n")

for junction in root.findall("junction"):
    if junction.get("type") == "traffic_light":
        print("Junction ID:", junction.get("id"))
        print("Internal lanes:", junction.get("intLanes"))

print("\n========== TRAFFIC LIGHT SIGNAL INDICES ==========\n")

for connection in root.findall("connection"):
    if connection.get("tl") is not None:
        print(
            "TLS:", connection.get("tl"),
            "| From:", connection.get("from"),
            "| To:", connection.get("to"),
            "| Link Index:", connection.get("linkIndex"),
            "| Via:", connection.get("via")
        )

