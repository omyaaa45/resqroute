
import gzip
import xml.etree.ElementTree as ET

NET_FILE = r"D:\ResQRoute\simulation\2026-12-05-22-58-28\osm.net.xml.gz"
JID = "3413300425"

with gzip.open(NET_FILE, "rb") as f:
    root = ET.parse(f).getroot()

junction = root.find(f"./junction[@id='{JID}']")

internal_lanes = junction.get("intLanes", "").split()

print("\nINTERNAL LANE ORDER")
for index, lane in enumerate(internal_lanes):
    print("Request index:", index, "| Lane:", lane)

print("\nSIGNAL TO REQUEST MAPPING")

for conn in root.findall(f"./connection[@tl='{JID}']"):
    via = conn.get("via")
    link = conn.get("linkIndex")

    if via in internal_lanes:
        request_index = internal_lanes.index(via)
    else:
        request_index = "NOT FOUND"

    print(
        "Signal:", link,
        "| Request index:", request_index,
        "| Via:", via,
        "| From:", conn.get("from"),
        "| To:", conn.get("to")
    )
