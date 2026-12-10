CREATE RANGE INDEX `account_id` FOR (n:`Account`) ON (n.`id`);
CREATE RANGE INDEX `analyst_name` FOR (n:`Analyst`) ON (n.`name`);
CREATE RANGE INDEX `finding_key` FOR (n:`Finding`) ON (n.`key`);
CREATE RANGE INDEX `narrative_id` FOR (n:`Narrative`) ON (n.`id`);
CREATE VECTOR INDEX `post_embedding` FOR (n:`Post`) ON (n.`embedding`) OPTIONS {indexConfig: {`vector.default_search_expansion_factor`: 3.0,`vector.dimensions`: 256,`vector.hnsw.ef_construction`: 100,`vector.hnsw.m`: 16,`vector.quantization.type`: 'BINARY',`vector.similarity_function`: 'COSINE'}};
CREATE RANGE INDEX `post_id` FOR (n:`Post`) ON (n.`id`);
CREATE VECTOR INDEX `post_semantic` FOR (n:`Post`) ON (n.`semantic`) OPTIONS {indexConfig: {`vector.default_search_expansion_factor`: 3.0,`vector.dimensions`: 384,`vector.hnsw.ef_construction`: 100,`vector.hnsw.m`: 16,`vector.quantization.type`: 'BINARY',`vector.similarity_function`: 'COSINE'}};
CREATE RANGE INDEX `source_id` FOR (n:`Source`) ON (n.`id`);
