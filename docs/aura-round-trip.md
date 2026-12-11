# Aura round trip (run against a real Neo4j AuraDB Free instance, 10 Dec 2026)

1. **Push** the investigation desk's findings with their evidence (`python -m propagraph aura push`):
   257 rows in 11 statements, 95 KB, 3.4 s. Every label merges on a Relate uniqueness constraint
   (`Finding.key`, `Analyst.name`, `Post.id`, `Narrative.id`, `Community.id`, `Cluster.id`).
2. **Push again:** 0 created, 257 updated. The push is idempotent; no duplicates.
3. **Pull** only the origin findings back into a fresh local file (`python -m propagraph aura pull --kind origin`):
   81 nodes and 136 relationships into [`aura-mirror.rl`](../aura-mirror.rl): 20 origin findings carrying 26
   confirmations, so the six findings both tracers confirmed come back intact.

**What the round trip taught us.** The first push included the posts' vector properties. Aura stores them as
lists of 64-bit numbers, and on the pull Relate refused to narrow them back into its 32-bit vector type
("vector coordinate -0.01499 loses precision in FLOAT32"), which is the right call for a database. Vectors are a
local search index, so the share step now pushes a vector-free copy made with `relate clone`, and uses
`--nodes-update Post=replace` so the vectors from the first push were removed from Aura too.

Second-run table: [aura-push-second-run.txt](aura-push-second-run.txt). Plan: [aura-push-dry-run.txt](aura-push-dry-run.txt).

**Re-synced 11 Dec 2026** after a data fix (39 demo posts had been dated before the post they cite): the desk was
rebuilt and pushed again. 257 rows: 0 created, 257 updated (posts replaced in place, no duplicates). The pull came
back identical: 81 nodes, 136 relationships, 20 origin findings with 26 confirmations.
