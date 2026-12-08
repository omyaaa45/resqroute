
import sumolib

net = sumolib.net.readNet("belgaum_tls_test.net.xml")

junctions = {
    "J1": "1104507209",
    "J2": "2111901800",
    "J3": "2118915437"
}

def find_route(source_name, target_name):
    source = net.getNode(junctions[source_name])
    target = net.getNode(junctions[target_name])

    best = None

    for start in source.getOutgoing():
        for end in target.getIncoming():
            result = net.getShortestPath(start, end)

            if result is not None:
                path, distance = result

                if best is None or distance < best[0]:
                    best = (distance, path)

    print(f"\n{source_name} -> {target_name}")

    if best:
        distance, path = best
        print("Distance:", round(distance, 2), "m")
        print("Edges:", len(path))
        print("First edge:", path[0].getID())
        print("Last edge:", path[-1].getID())
    else:
        print("No route found")

find_route("J1", "J3")
find_route("J3", "J2")
