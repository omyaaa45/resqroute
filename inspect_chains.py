
import gzip
import xml.etree.ElementTree as ET

FILE = r"D:\ResQRoute\simulation\2026-12-05-22-58-28\osm.net.xml.gz"
JID = "3413300425"

prefix = ":" + JID + "_"

with gzip.open(FILE, "rb") as f:
    root = ET.parse(f).getroot()

print("\n--- INTERNAL CONNECTION CHAINS ---")

for c in root.findall("./connection"):

    from_edge = c.get("from", "")
    to_edge = c.get("to", "")
    via = c.get("via", "")

    if (
        from_edge.startswith(prefix)
        or to_edge.startswith(prefix)
        or via.startswith(prefix)
    ):
        print(
            "From:", from_edge,
            "| FromLane:", c.get("fromLane"),
            "| To:", to_edge,
            "| ToLane:", c.get("toLane"),
            "| Via:", via,
            "| TLS:", c.get("tl"),
            "| Link:", c.get("linkIndex")
        )
