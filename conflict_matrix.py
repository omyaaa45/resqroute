
import sumolib
import math

NET_FILE = r"D:\ResQRoute\simulation\Belgaum_Backup\belgaum_tls_test.net.xml"

net = sumolib.net.readNet(NET_FILE)

junctions = [
    "3413300425",
    "6860479866",
    "cluster_12837273272_1665441596",
    "cluster_3413300445_6861648760"
]

def get_path_points(connection):
    """Get the geometry of a vehicle movement."""
    via = connection.getViaLane()

    if via:
        return via.getShape()

    return (
        connection.getFromLane().getShape()[-1:1]
        + connection.getToLane().getShape()[:2]
    )

def orientation(a, b, c):
    return ((b[0] - a[0]) * (c[1] - a[1])
            - (b[1] - a[1]) * (c[0] - a[0]))

def segments_intersect(a, b, c, d):
    o1 = orientation(a, b, c)
    o2 = orientation(a, b, d)
    o3 = orientation(c, d, a)
    o4 = orientation(c, d, b)

    return o1 * o2 < 0 and o3 * o4 < 0

def paths_conflict(path1, path2):
    for i in range(len(path1) - 1):
        for j in range(len(path2) - 1):
            if segments_intersect(
                path1[i], path1[i + 1],
                path2[j], path2[j + 1]
            ):
                return True
    return False

for jid in junctions:

    print("\n" + "=" * 60)
    print("JUNCTION:", jid)

    node = net.getNode(jid)
    connections = node.getConnections()

    movements = []

    for conn in connections:
        movements.append({
            "from": conn.getFromLane().getID(),
            "to": conn.getToLane().getID(),
            "path": get_path_points(conn)
        })

    n = len(movements)
    matrix = [[0] * n for _ in range(n)]

    for i in range(n):
        for j in range(i + 1, n):
            if paths_conflict(
                movements[i]["path"],
                movements[j]["path"]
            ):
                matrix[i][j] = 1
                matrix[j][i] = 1

    print("\nCONFLICT MATRIX")
    print("   ", *range(n))

    for i, row in enumerate(matrix):
        print(i, row)
