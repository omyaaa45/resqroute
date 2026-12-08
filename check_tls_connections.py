
import sumolib

net = sumolib.net.readNet("belgaum_tls_test.net.xml")

junctions = {
    "J1": "1104507209",
    "J2": "2111901800",
    "J3": "2118915437"
}

for source_name, source_id in junctions.items():

    source = net.getNode(source_id)

    for target_name, target_id in junctions.items():

        if source_name == target_name:
            continue

        target = net.getNode(target_id)

        best_path = None
        best_distance = float("inf")

        for start_edge in source.getOutgoing():
            for end_edge in target.getIncoming():

                result = net.getShortestPath(
                    start_edge,
                    end_edge
                )

                if result is not None:
                    path, distance = result

                    if distance < best_distance:
                        best_path = path
                        best_distance = distance

        print(f"\n{source_name} -> {target_name}")

        if best_path:
            print("Road distance:", round(best_distance, 2), "m")
            print("Number of edges:", len(best_path))
            print("Route:")
            print(" -> ".join(e.getID() for e in best_path))
        else:
            print("No connected route found")
