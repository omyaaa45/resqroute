import sumolib

net = sumolib.net.readNet(
    r"D:\ResQRoute\simulation\2026-12-05-22-58-28\osm.net.xml.gz"
)

junctions = [
    "3413300425",
    "6860479866",
    "cluster_12837273272_1665441596",
    "cluster_3413300445_6861648760"
]

for jid in junctions:
    node = next(
        (n for n in net.getNodes() if n.getID() == jid),
        None
    )

    print(jid, "FOUND" if node else "NOT FOUND")
