"""The official Neo4j Python driver, unchanged, querying Propagraph's Relate store over Bolt.

Start the server first:   python -m propagraph serve
Then run:                 python examples/neo4j_driver.py
"""
from neo4j import GraphDatabase

TRACE = """
MATCH p = (s:Post {id: 'post-001'})-[:CITES]->{0,20}(r:Post)
WHERE NOT (r)-[:CITES]->()
MATCH (src:Source)-[:PUBLISHED]->(r)
RETURN length(p) AS hops, src.name AS origin
"""

with GraphDatabase.driver("bolt://127.0.0.1:7687", auth=None) as driver:
    records, summary, _ = driver.execute_query(TRACE)
    for r in records:
        print(f"Neo4j driver -> {summary.server.agent}: {r['hops']} hops back to {r['origin']}")
