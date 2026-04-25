# Design Document: SkillsFuture Skill & Competency Graph System

## 1. Graph Schema Design Choices

### Why a Directed Graph?

The domain is inherently directional: a Sector *contains* Tracks, a Track *contains* Skills, a Skill is *required by* a Role, and Skill A is a *prerequisite of* Skill B. A directed graph (NetworkX `DiGraph`) naturally captures these asymmetric relationships without requiring a separate edge-direction field.

### Node Types & Their Rationale

| Node Type | Why it's a node |
|-----------|----------------|
| **Sector** | Root of the hierarchy; anchors the economy classification (Digital/Care/Green). Drives the "transferable skills" query. |
| **SkillTrack** | Intermediate grouping that clusters skills thematically. Preserves the SkillsFuture framework's own ontology rather than flattening it. |
| **Skill** | Core entity. Carries `difficulty`, `transferability`, and `sdfe_priority` — all needed for ranking and path-finding. |
| **JobRole** | The learner's *destination*. Connected to Skills via `REQUIRED_BY` edges with an `importance` weight (Core/Supporting). |
| **Course** | The *actionable* output for learners. Connected to Skills via `TEACHES` edges. |

### Edge Types & Semantics

| Edge | Direction | Why this direction |
|------|-----------|-------------------|
| `HAS_TRACK` | Sector → Track | Sector is the parent; traversal discovers what a sector offers |
| `CONTAINS` | Track → Skill | Track is the grouping; traversal enumerates a track's skills |
| `REQUIRED_BY` | Skill → Role | Allows "given a role, find all in-edges" for gap analysis |
| `PREREQUISITE_OF` | Skill A → Skill B | "A must be learned before B"; topological sort gives path order |
| `TEACHES` | Course → Skill | "Given a skill, find in-edges" to recommend courses |

### Why NetworkX (not Neo4j)?

For this assignment, NetworkX is the right trade-off:

- **Zero infrastructure** — no Docker, no server, runs in any Python environment.
- **Full algorithmic access** — `nx.topological_sort`, `nx.shortest_path`, BFS/DFS are one-liners.
- **Sufficient scale** — 120 nodes + 237 edges fits comfortably in memory.
- **Easy testing** — graph state is a plain Python object; no mock DB needed.

Neo4j would be chosen for production (see Section 3).

---

## 2. Trade-offs Considered

### Learning Path Algorithm: Topological Sort vs. Shortest Path

**Chosen**: Topological sort on the prerequisite subgraph of missing skills.

**Alternative considered**: Dijkstra/BFS from current skills to target role in the full graph.

**Why topological sort wins here**:
- The primary constraint is *prerequisite ordering*, not *distance minimisation*. A learner must learn Python before Machine Learning — there is no shortcut.
- The "fastest path" interpretation in the dataset means "fewest missing skills in the correct order," which topological sort delivers directly.
- Dijkstra would require meaningful edge weights, which the dataset does not provide.

**Limitation**: If the prerequisite graph has cycles (possible in real-world messy data), topological sort fails. The implementation falls back to an unordered list and logs the issue.

### Gap Ranking: Importance then Difficulty

Gaps are sorted Core → Supporting, then Foundation → Intermediate → Advanced. This matches the mental model of a career advisor: fix the hard blockers (Core skills) first, starting from the easiest ones to build momentum.

Alternative (sort by transferability) was considered but rejected — a learner targeting a specific role cares more about role-fit than broad market value at the gap-filling stage.

### LLM Role: Intent Parser + Response Formatter (not Graph-as-Context)

**Chosen**: Two-call pipeline — (1) LLM extracts structured intent (JSON), (2) graph executes precise query, (3) LLM formats result as natural language.

**Alternative rejected**: Sending the full graph to the LLM as context and asking it to "answer" directly.

**Why the pipeline wins**:
- Graph queries are *deterministic and verifiable*. The LLM cannot hallucinate skill IDs or wrong prerequisites because it never executes the query.
- The intent-parsing prompt is compact and cheap (300 tokens max output).
- The LLM's strength (fluent language) is used only where it adds value — formatting the final answer.
- Separation of concerns: graph logic can be tested independently of LLM behaviour.

### In-memory vs. Persistent Storage

All graph state lives in RAM for this assignment. A consequence is that the graph is rebuilt on each API server start (~50ms). This is acceptable at this scale.

---

## 3. Scaling to the Full SkillsFuture Framework

The real SkillsFuture framework has **38 sectors, 119+ job roles, and 80+ skills** — roughly 3–5× the dataset used here. Here is how the system would scale:

### Graph Database: Neo4j

Replace NetworkX with Neo4j for:
- **Persistence** — no rebuild on restart; incremental updates via Cypher `MERGE`.
- **Native graph queries** — `MATCH (s:Skill)-[:REQUIRED_BY]->(r:JobRole)` is more readable and optimised for traversal than Python loops.
- **Index support** — full-text search on skill/role names; property indices on `economy`, `difficulty`, `transferability`.
- **Cypher path-finding** — `shortestPath()` and `allShortestPaths()` are built-in.

The `SkillGraph` class would swap its NetworkX calls for a `neo4j.Driver` session while keeping the same public API, minimising changes to the query logic and LLM integration.

### Data Ingestion Pipeline

At full scale, SkillsFuture data comes from multiple sources (SSG APIs, MySkillsFuture course directory, employer demand signals). The ingestion layer would:
- Use an ETL pipeline (Apache Airflow or a simple cron job) to pull data nightly.
- Validate schema with Pydantic models before loading.
- Use `MERGE` (upsert) semantics in Neo4j to handle incremental updates without full rebuilds.

### LLM Intent Parsing at Scale

The current prompt embeds the full role/skill list inline. At 119+ roles and 500+ skills this becomes unwieldy (~3,000 tokens just for lists). Solutions:
- **Vector similarity pre-filter**: embed role/skill names; retrieve top-10 candidates by cosine similarity before the LLM classifies among them.
- **Fine-tuned intent classifier**: a small model trained on labelled SkillsFuture queries would be cheaper and faster than a frontier LLM for intent parsing.
- **Structured outputs** (Anthropic `tool_use`): enforce JSON schema at the API level, eliminating regex post-processing.

### Multi-hop Queries

Real learners ask questions like "What is the quickest cross-sector path from Healthcare Data Analyst to Green Building Engineer, reusing as many existing skills as possible?" This requires:
- Weighted shortest-path across the full graph (weights = learning effort in hours from course data).
- Neo4j's `apoc.algo.dijkstra` or a custom BFS with priority queue.
- The architecture already supports this: the graph layer is decoupled from the query interface.

### Learner Profile Persistence

Currently profiles are static JSON fixtures. At scale:
- Store learner profiles in PostgreSQL (skills as a many-to-many relation).
- Expose a `/profile` CRUD API.
- Feed completed courses back as new acquired skills (closed-loop learning).
