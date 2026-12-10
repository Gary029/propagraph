# Propagraph scale benchmark

Machine: Windows AMD64, Python 3.13.14. Relate 1.6.0 (Python, embedded, single file).
Each row builds N independent copies of the Veridia world (own seed, own ids), runs the network
analysis, then times every product query (median of repeated runs). Reproduce with
`python -m propagraph bench --copies 1 10 50 --write`.

| Copies | Nodes | Relationships | Store | Load | Louvain + PageRank | trace (5-hop origin) | match (vector search + graph hop) | gaps (path existence per community) | rings (clusters + members) | influence (PageRank results) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 564 | 3,417 | 1.0 MB | 0.1 s | 0.0 s | 0.8 ms | 0.3 ms | 0.8 ms | 4.4 ms | 0.4 ms |
| 10 | 5,640 | 35,107 | 9.6 MB | 1.0 s | 0.5 s | 0.7 ms | 0.6 ms | 1.3 ms | 43.3 ms | 3.7 ms |
| 50 | 28,201 | 176,418 | 48.2 MB | 7.6 s | 3.4 s | 1.3 ms | 1.2 ms | 2.1 ms | 292.2 ms | 26.6 ms |

Coordinated clusters found per run: 1 copies: 1 of 2 clusters, 10 copies: 10 of 20 clusters, 50 copies: 50 of 101 clusters (one planted ring per copy).
