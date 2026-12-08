
import sumolib

net = sumolib.net.readNet("belgaum_tls_test.net.xml")

j1 = net.getNode("1104507209")
j2 = net.getNode("2111901800")
j3 = net.getNode("2118915437")

j3_incoming = {e.getID() for e in j3.getIncoming()}
j3_outgoing = {e.getID() for e in j3.getOutgoing()}

best = None

for start in j1.getOutgoing():
    for end in j2.getIncoming():

        result = net.getShortestPath(start, end)

        if result is None:
            continue

        path, distance = result
        edge_ids = [e.getID() for e in path]

        passes_j3 = any(
            edge_ids[i] in j3_incoming
            and edge_ids[i + 1] in j3_outgoing
            for i in range(len(edge_ids) - 1)
        )

        if passes_j3 and (best is None or distance < best[0]):
            best = (distance, edge_ids)

if best:
    print("CONTINUOUS ROUTE FOUND: J1 -> J3 -> J2")
    print("Road distance:", round(best[0], 2), "metres")
    print("Number of edges:", len(best[1]))
    print("Route:")
    print(" -> ".join(best[1]))
else:
    print("No continuous shortest-path candidate through J3 found.")

