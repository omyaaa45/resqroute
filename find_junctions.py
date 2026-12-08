import sumolib

files = [
    "network.net.xml",
    "network_tls.net.xml",
    r"Belgaum_Backup\belgaum_core.net.xml",
    r"Belgaum_Backup\belgaum_tls_test.net.xml",
    r"Belgaum_Backup\belgaum_urban.net.xml",
    r"five_junction\belgaum_five_junction.net.xml"
]

wanted = [
    "3413300425",
    "6860479866",
    "cluster_12837273272_1665441596",
    "cluster_3413300445_6861648760"
]

for filename in files:
    print("\nNETWORK:", filename)

    net = sumolib.net.readNet(filename)

    for jid in wanted:
        node = next(
            (n for n in net.getNodes() if n.getID() == jid),
            None
        )
        print(jid, "FOUND" if node else "NOT FOUND")
