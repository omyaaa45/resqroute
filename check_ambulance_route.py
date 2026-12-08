import sumolib

net = sumolib.net.readNet("belgaum_core.net.xml")

edges = [
    "371348617#3",
    "371348617#4",
    "371348617#5",
    "371348617#6"
]

for i in range(len(edges) - 1):
    current = net.getEdge(edges[i])
    following = net.getEdge(edges[i + 1])

    connected = following in current.getOutgoing()

    print(
        edges[i], "->", edges[i + 1],
        "| Connected:", connected
    )