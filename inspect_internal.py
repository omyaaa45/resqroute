
import gzip
import xml.etree.ElementTree as ET

FILE = r"D:\ResQRoute\simulation\2026-12-05-22-58-28\osm.net.xml.gz"
JID = "3413300425"

with gzip.open(FILE, "rb") as f:
    root = ET.parse(f).getroot()

print("\n--- INTERNAL EDGES AND LANES ---")

for edge in root.findall("./edge[@function='internal']"):
    if edge.get("id", "").startswith(":" + JID + "_"):
        for lane in edge.findall("lane"):
            print(
                "Edge:", edge.get("id"),
                "| Lane:", lane.get("id"),
                "| Length:", lane.get("length")
            )

print("\n--- ALL CONNECTIONS AT JUNCTION ---")

for c in root.findall(f"./connection[@tl='{JID}']"):
    print(
        "Link:", c.get("linkIndex"),
        "| Via:", c.get("via"),
        "| From:", c.get("from"),
        "| To:", c.get("to")
    )
