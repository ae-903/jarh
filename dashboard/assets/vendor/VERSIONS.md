# Vendored front-end libraries

Served locally so the dashboard makes no third-party network requests.
All are MIT-licensed (licences in this folder).

| File | Package | Version | SHA-256 |
|------|---------|---------|---------|
| chart.umd.min.js | chart.js (dist/chart.umd.js) | 4.4.7 | 2812cb8825fdc57469eb2f7bb055e9429244e599920511ee477e828499b632cb |
| cytoscape.min.js | cytoscape (dist/cytoscape.min.js) | 3.30.4 | 1bb5340e549511e111b31e5684872c949ad33d40ea5dba0ad8e7d90c62c7b3b9 |
| dagre.min.js | dagre (dist/dagre.min.js) | 0.8.5 | 62eb9787ccfdbdf4148d4d99d31dbf9ee4770eafee81e637d759b52aac22cd51 |
| cytoscape-dagre.js | cytoscape-dagre | 2.5.0 | bf70fe402991dcbff33e05a7e4a5271c78020bb75e85d1c80ab7538e4157112e |

To upgrade: `npm pack <package>@<version>`, copy the file listed above, update this table.
