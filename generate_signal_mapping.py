
import gzip
import csv
import xml.etree.ElementTree as ET

NET_FILE = r"D:\ResQRoute\simulation\2026-12-05-22-58-28\osm.net.xml.gz"

JUNCTIONS = [
    "3413300425",
    "6860479866",
    "cluster_12837273272_1665441596",
    "cluster_3413300445_6861648760"
]


def find_terminal_lane(root, starting_lane):
    """Follow internal connection chains to the final internal lane."""

    current_lane = starting_lane
    visited = set()

    while current_lane and current_lane not in visited:
        visited.add(current_lane)

        edge_id, lane_number = current_lane.rsplit("_", 1)

        internal_connections = [
            c for c in root.findall("./connection")
            if c.get("from") == edge_id
            and c.get("fromLane") == lane_number
        ]

        if not internal_connections:
            return None

        # Internal lanes should have one continuation for this movement.
        next_lanes = {c.get("via") for c in internal_connections}

        if len(next_lanes) > 1:
            raise ValueError(
                f"Ambiguous internal chain from {current_lane}: {next_lanes}"
            )

        next_lane = next(iter(next_lanes))

        if not next_lane:
            return current_lane

        current_lane = next_lane

    return None


with gzip.open(NET_FILE, "rb") as f:
    root = ET.parse(f).getroot()


for jid in JUNCTIONS:

    junction = root.find(f"./junction[@id='{jid}']")

    if junction is None:
        print("\nJunction not found:", jid)
        continue

    int_lanes = junction.get("intLanes", "").split()

    requests = junction.findall("request")
    requests.sort(key=lambda r: int(r.get("index")))

    request_indices = [int(r.get("index")) for r in requests]

    # Build conflict matrix in request-index order.
    n = len(requests)
    request_matrix = [[0] * n for _ in range(n)]

    for request in requests:
        i = int(request.get("index"))
        foes = request.get("foes")

        for j in request_indices:
            if i != j and foes[-1-j] == "1":
                request_matrix[i][j] = 1

    # Map each traffic-light linkIndex to a request index.
    mapping = {}

    connections = root.findall(f"./connection[@tl='{jid}']")

    for conn in connections:

        signal_index = int(conn.get("linkIndex"))
        starting_lane = conn.get("via")

        terminal_lane = find_terminal_lane(root, starting_lane)

        if terminal_lane not in int_lanes:
            raise ValueError(
                f"{jid}: terminal lane {terminal_lane} "
                f"not found in intLanes for signal {signal_index}"
            )

        request_index = int_lanes.index(terminal_lane)

        mapping[signal_index] = {
            "request": request_index,
            "terminal_lane": terminal_lane,
            "from": conn.get("from"),
            "fromLane": conn.get("fromLane"),
            "to": conn.get("to"),
            "toLane": conn.get("toLane"),
            "via": starting_lane
        }

    expected = list(range(n))

    if sorted(mapping.keys()) != expected:
        raise ValueError(
            f"{jid}: signal indices {sorted(mapping.keys())} "
            f"do not match expected indices {expected}"
        )

    # Convert request-index matrix into signal-index matrix.
    signal_matrix = [[0] * n for _ in range(n)]

    for signal_a in range(n):
        request_a = mapping[signal_a]["request"]

        for signal_b in range(n):
            request_b = mapping[signal_b]["request"]

            signal_matrix[signal_a][signal_b] = (
                request_matrix[request_a][request_b]
            )

    # Verify symmetry.
    symmetric = all(
        signal_matrix[i][j] == signal_matrix[j][i]
        for i in range(n)
        for j in range(n)
    )

    print("\n" + "=" * 75)
    print("JUNCTION:", jid)
    print("MOVEMENTS:", n)
    print("MAPPED SIGNALS:", len(mapping))
    print("SYMMETRIC:", symmetric)

    print("\nSIGNAL TO REQUEST MAPPING")

    mapping_file = f"movement_mapping_{jid}.csv"

    with open(mapping_file, "w", newline="") as f:
        writer = csv.writer(f)

        writer.writerow([
            "SignalIndex", "RequestIndex",
            "From", "FromLane", "To", "ToLane",
            "StartingVia", "TerminalLane"
        ])

        for signal in sorted(mapping):
            m = mapping[signal]

            writer.writerow([
                signal, m["request"],
                m["from"], m["fromLane"],
                m["to"], m["toLane"],
                m["via"], m["terminal_lane"]
            ])

            print(
                f"Signal {signal} -> Request {m['request']}"
                f" | Terminal lane: {m['terminal_lane']}"
            )

    matrix_file = f"signal_conflict_{jid}.csv"

    with open(matrix_file, "w", newline="") as f:
        writer = csv.writer(f)

        writer.writerow(["SignalIndex"] + expected)

        for i in expected:
            writer.writerow([i] + signal_matrix[i])

    print("\nSaved:", mapping_file)
    print("Saved:", matrix_file)

    if not symmetric:
        print("WARNING: Matrix is not symmetric!")

print("\nALL JUNCTIONS PROCESSED")
