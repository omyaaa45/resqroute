import gzip
import xml.etree.ElementTree as ET

NET_FILE = r"D:\ResQRoute\simulation\2026-12-05-22-58-28\osm.net.xml.gz"

JUNCTION_ID = "3413300425"

with gzip.open(NET_FILE, "rb") as f:
    root = ET.parse(f).getroot()

junction = root.find(f"./junction[@id='{JUNCTION_ID}']")

if junction is None:
    print("Junction not found")
    exit()

print("\nJUNCTION:", JUNCTION_ID)
print("TYPE:", junction.get("type"))
print("INTERNAL LANES:", junction.get("intLanes"))

print("\n--- TRAFFIC SIGNAL CONNECTIONS ---")

for conn in root.findall(f"./connection[@tl='{JUNCTION_ID}']"):

    print(
        "Signal:", conn.get("linkIndex"),
        "| From:", conn.get("from"),
        "| FromLane:", conn.get("fromLane"),
        "| To:", conn.get("to"),
        "| ToLane:", conn.get("toLane"),
        "| Via:", conn.get("via")
    )

print("\n--- REQUEST INDICES ---")

for req in junction.findall("request"):
    print(
        "Index:", req.get("index"),
        "| Foes:", req.get("foes"),
        "| Response:", req.get("response")
    )