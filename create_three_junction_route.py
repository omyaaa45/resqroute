
import sumolib
import xml.etree.ElementTree as ET

# ==========================================
# RESQROUTE - THREE JUNCTION AMBULANCE ROUTE
# ==========================================

NETWORK_FILE = "belgaum_tls_test.net.xml"
OUTPUT_FILE = "belgaum_three_junction.rou.xml"

J1_ID = "1104507209"
J3_ID = "2118915437"
J2_ID = "2111901800"

AMBULANCE_ID = "belgaum_ambulance_3j"

print("\nRESQROUTE THREE-JUNCTION ROUTE GENERATOR")
print("----------------------------------------")

# Load SUMO network
net = sumolib.net.readNet(NETWORK_FILE)

# ------------------------------------------
# STEP 1: Define ambulance starting route
# ------------------------------------------

route_edges = [
    "371348617#3",
    "371348617#4",
    "371348617#5"
]

print("Starting route prepared: J1 approach")

# ------------------------------------------
# STEP 2: Find route from J1 to J3
# ------------------------------------------

print("\nCalculating J1 to J3 route...")

path13 = net.getShortestPath(
    net.getEdge("371348617#5"),
    net.getEdge("840853042")
)

if path13 is None:
    raise RuntimeError("No route found from J1 to J3")

edges13 = [edge.getID() for edge in path13[0]]

# Keep all edges returned by the path.
# The first edge is already present in route_edges.
if edges13[0] != route_edges[-1]:
    raise RuntimeError(
        "J1-J3 route does not start at the expected edge"
    )

route_edges.extend(edges13[1:])

print("J1 to J3 distance:", round(path13[1], 2), "metres")
print("J1 to J3 edges:", len(edges13))

# ------------------------------------------
# STEP 3: Find route from J3 to J2
# ------------------------------------------

print("\nCalculating J3 to J2 route...")

path32 = net.getShortestPath(
    net.getEdge("-840853042"),
    net.getEdge("-840895222#0")
)

if path32 is None:
    raise RuntimeError("No route found from J3 to J2")

edges32 = [edge.getID() for edge in path32[0]]

# IMPORTANT:
# Keep the first edge because it is the road
# leaving J3 in the opposite direction.
route_edges.extend(edges32)

print("J3 to J2 distance:", round(path32[1], 2), "metres")
print("J3 to J2 edges:", len(edges32))

# ------------------------------------------
# STEP 4: Add outgoing road after J2
# ------------------------------------------

FINAL_EDGE = "201231602#0"

route_edges.append(FINAL_EDGE)

# ------------------------------------------
# STEP 5: Remove consecutive duplicates
# ------------------------------------------

clean_route = []

for edge in route_edges:
    if not clean_route or clean_route[-1] != edge:
        clean_route.append(edge)

route_edges = clean_route

# ------------------------------------------
# STEP 6: Validate all edges
# ------------------------------------------

print("\nChecking road connectivity...")

for edge_id in route_edges:
    try:
        net.getEdge(edge_id)
    except Exception:
        raise RuntimeError(
            f"Road edge does not exist: {edge_id}"
        )

for index in range(len(route_edges) - 1):

    current_edge = net.getEdge(route_edges[index])
    next_edge = net.getEdge(route_edges[index + 1])

    connected_edges = current_edge.getOutgoing()

    if next_edge not in connected_edges:
        raise RuntimeError(
            "Disconnected route:\n"
            f"{route_edges[index]} -> "
            f"{route_edges[index + 1]}"
        )

print("All consecutive road connections verified!")

# ------------------------------------------
# STEP 7: Create SUMO route XML
# ------------------------------------------

root = ET.Element("routes")

ET.SubElement(
    root,
    "vType",
    id="ambulance",
    vClass="emergency",
    color="1,0,0",
    accel="2.6",
    decel="4.5",
    maxSpeed="25",
    length="5",
    minGap="2.5"
)

ET.SubElement(
    root,
    "route",
    id="three_junction_route",
    edges=" ".join(route_edges)
)

ET.SubElement(
    root,
    "vehicle",
    id=AMBULANCE_ID,
    type="ambulance",
    route="three_junction_route",
    depart="0"
)

ET.indent(root)

tree = ET.ElementTree(root)

tree.write(
    OUTPUT_FILE,
    encoding="utf-8",
    xml_declaration=True
)

# ------------------------------------------
# STEP 8: Display final result
# ------------------------------------------

print("\n========================================")
print("THREE-JUNCTION ROUTE CREATED SUCCESSFULLY")
print("========================================")

print("Ambulance ID:", AMBULANCE_ID)
print("Total road edges:", len(route_edges))
print("Starting edge:", route_edges[0])
print("Ending edge:", route_edges[-1])

print("\nTraffic signal sequence:")
print("J1:", J1_ID)
print("J3:", J3_ID)
print("J2:", J2_ID)

print("\nOutput file:", OUTPUT_FILE)
print("========================================")
