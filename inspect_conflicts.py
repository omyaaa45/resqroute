import gzip
import xml.etree.ElementTree as ET

NET_FILE = r"D:\ResQRoute\simulation\2026-12-05-22-58-28\osm.net.xml.gz"

junctions = [
    "3413300425",
    "6860479866",
    "cluster_12837273272_1665441596",
    "cluster_3413300445_6861648760"
]

with gzip.open(NET_FILE, "rb") as f:
    root = ET.parse(f).getroot()

for jid in junctions:
    print("\n" + "=" * 65)
    print("JUNCTION:", jid)

    node = root.find(f"./junction[@id='{jid}']")

    if node is None:
        print("JUNCTION NOT FOUND")
        continue

    print("TYPE:", node.get("type"))

    print("\nSUMO REQUEST / FOES INFORMATION:")
    for request in node.findall("request"):
        print(
            "Index:", request.get("index"),
            "| Foes:", request.get("foes"),
            "| Response:", request.get("response")
        )

    print("\nTRAFFIC SIGNAL CONNECTIONS:")
    for conn in root.findall("connection"):
        if conn.get("tl") is not None:
            via = conn.get("via", "None")

            if via.startswith(":" + jid + "_"):
                print(
                    "TLS:", conn.get("tl"),
                    "| Signal:", conn.get("linkIndex"),
                    "| From:", conn.get("from"),
                    "| To:", conn.get("to"),
                    "| Via:", via
                )
