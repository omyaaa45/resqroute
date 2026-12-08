
import xml.etree.ElementTree as ET

NETWORK = "network_tls.net.xml"

root = ET.parse(NETWORK).getroot()

junction = root.find(".//junction[@id='B1']")

if junction is None:
    print("B1 junction not found!")
    raise SystemExit

print("\n========== B1 JUNCTION ==========")
print("ID:", junction.get("id"))
print("Type:", junction.get("type"))
print("Internal lanes:", junction.get("intLanes"))

requests = junction.findall("request")

print("\n========== B1 REQUESTS ==========")
print("Total requests:", len(requests))

for req in requests:
    print(
        "Index:", req.get("index"),
        "| Foes:", req.get("foes"),
        "| Response:", req.get("response")
    )

print("\n========== B1 SIGNAL CONNECTIONS ==========")

for conn in root.findall("connection"):
    if conn.get("tl") == "B1":
        print(
            "From:", conn.get("from"),
            "| To:", conn.get("to"),
            "| FromLane:", conn.get("fromLane"),
            "| ToLane:", conn.get("toLane"),
            "| LinkIndex:", conn.get("linkIndex"),
            "| Via:", conn.get("via")
        )
