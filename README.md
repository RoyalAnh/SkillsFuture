# SkillsFuture Skill & Competency Graph System

An AI-powered skill graph system built on Singapore's SkillsFuture framework.  
Covers all required parts: **A** (Graph Ingestion) · **B** (Query Interface) · **C** (LLM Integration) · **D** (Visualisation).

---

## Quick Start (≤ 5 minutes)

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the CLI (no API key needed for Parts A + B)

```bash
# Graph statistics
python cli.py stats

# List all job roles
python cli.py roles

# Skills required for a role
python cli.py role ROL-01

# Gap analysis — learner profile LP-01 (Alex, career switcher)
python cli.py gap LP-01

# Learning path — learner profile LP-02 (Priya, junior dev → AI Engineer)
python cli.py path LP-02

# Cross-economy transferable skills
python cli.py path LP-03
```

### 3. Natural language queries (requires Anthropic/Cohere API key)

```bash
export ANTHROPIC_API_KEY=...
export COHERE_API_KEY=...


python cli.py ask "What skills do I need to become a Data Scientist?"
python cli.py ask "I know Python and SQL. What is the fastest path to AI Engineer?"
python cli.py ask "Which Digital skills are most transferable to the Green economy?"
```

### 4. Web UI + REST API (with interactive graph visualisation)

```bash
export ANTHROPIC_API_KEY=...   # optional, needed for /api/ask
export COHERE_API_KEY=...

python api.py
# Open: http://localhost:5000
```

### 5. Run tests

```bash
python -m pytest tests/ -v
# Expected: 20 passed
```

---


## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Query Interfaces                      │
│   CLI (cli.py)          REST API (api.py)               │
│   python cli.py gap     POST /api/gap                   │
└──────────────┬──────────────────┬───────────────────────┘
               │                  │
               ▼                  ▼
┌─────────────────────────────────────────────────────────┐
│                  src/graph.py                           │
│   SkillGraph (NetworkX DiGraph)                         │
│   ┌────────────┐ ┌─────────────┐ ┌──────────────────┐  │
│   │ gap_analysis│ │learning_path│ │transferable_skills│  │
│   └────────────┘ └─────────────┘ └──────────────────┘  │
└──────────────┬──────────────────────────────────────────┘
               │  (graph results as dict)
               ▼
┌─────────────────────────────────────────────────────────┐
│                  src/llm.py  (Part C)                   │
│   LLMInterface                                          │
│   1. parse_intent(query) → structured JSON (Claude)     │
│   2. execute graph query                                │
│   3. format_response(result) → NL answer (Claude)       │
└─────────────────────────────────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────────────────────┐
│             static/index.html  (Part D)                 │
│   D3.js force graph + Gap Analysis + Learning Path UI   │
└─────────────────────────────────────────────────────────┘
```

---

## Graph Schema

### Node Types (120 total)

| Type | Count | Key Properties |
|------|-------|----------------|
| Sector | 8 | `id`, `name`, `economy` (Digital/Care/Green) |
| SkillTrack | 12 | `id`, `name`, `sector_id` |
| Skill | 52 | `id`, `name`, `difficulty`, `transferability`, `economy`, `sdfe_priority` |
| JobRole | 18 | `id`, `name`, `seniority`, `economy` |
| Course | 30 | `id`, `name`, `provider`, `duration_hours`, `mode` |

### Edge Types (237 total)

| Relationship | Direction | Count |
|---|---|---|
| `HAS_TRACK` | Sector → SkillTrack | 12 |
| `CONTAINS` | SkillTrack → Skill | 52 |
| `REQUIRED_BY` | Skill → JobRole | 74 |
| `PREREQUISITE_OF` | Skill → Skill | 30 |
| `TEACHES` | Course → Skill | 69 |

---

## REST API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/stats` | Graph statistics |
| GET | `/api/roles` | All job roles |
| GET | `/api/graph` | All nodes + edges (for D3) |
| GET | `/api/profiles` | Sample learner profiles |
| GET | `/api/role/<id>/skills` | Skills required by a role |
| POST | `/api/gap` | Gap analysis `{"current_skills":[],"target_role_id":"ROL-01"}` |
| POST | `/api/path` | Learning path (same body as gap) |
| GET | `/api/transferable?from_economy=Digital&to_economy=Green` | Transferable skills |
| POST | `/api/ask` | NL query `{"query":"..."}` — requires API key |

---

## LLM Integration (Part C)

The LLM pipeline uses a **two-call architecture**:

1. **Intent Parser** — Claude extracts structured parameters from free-text (returns JSON):
   - `role_skills`: "What skills do I need to become X?"
   - `learning_path`: "I know X. What's the fastest path to Y?"
   - `transferable`: "Which Digital skills transfer to Green?"
   - `gap_analysis`: custom gap queries

2. **Response Formatter** — Claude receives graph query results (JSON) and produces a friendly, actionable natural language answer.

This keeps graph logic deterministic and testable while leveraging LLM fluency only for language tasks.

### Example NL Query Flow

```
User: "I know Python and SQL. What's the fastest path to AI Engineer?"
       │
       ▼ parse_intent() → Claude
{"intent": "learning_path", "current_skill_ids": ["SKL-01","SKL-03"], "target_role_id": "ROL-02"}
       │
       ▼ graph.learning_path(["SKL-01","SKL-03"], "ROL-02")
{steps: [{step:1, name:"Statistical Analysis",...}, {step:2, name:"Machine Learning",...}, ...]}
       │
       ▼ format_response() → Claude
"Great news — you already have a strong foundation with Python and SQL! 
To become an AI/ML Engineer, you'll need to acquire 6 more skills in this order:
1. Statistical Analysis (Foundation) — 40h course at NUS-ISS..."
```

---

## Sample Learner Profiles

| ID | Name | Scenario | Target Role |
|----|------|----------|-------------|
| LP-01 | Alex | Marketing → Data Science (career switch) | ROL-01 Data Scientist |
| LP-02 | Priya | Junior Dev → AI Engineer (upskilling) | ROL-02 AI/ML Engineer |
| LP-03 | Wei Ming | Healthcare → Sustainability (cross-sector) | ROL-16 Sustainability Consultant |

---

## Design Decisions & Scaling

See [`docs/design_document.md`](docs/design_document.md) for:
- Graph schema rationale (directed edges, node type choices)
- Algorithm trade-offs (topological sort vs. shortest path)
- LLM architecture decisions
- Scaling plan for full SkillsFuture framework (38 sectors, 119+ roles)

---

## Technology Stack

| Component | Technology | Reason |
|-----------|-----------|--------|
| Graph engine | NetworkX | Zero-infra, full algorithm access, easy testing |
| LLM | Anthropic Claude (claude-sonnet-4) | Structured JSON output, reliable intent parsing |
| REST API | Flask | Lightweight, zero boilerplate |
| Visualisation | D3.js v7 | Force-directed graph, interactive exploration |
| Tests | pytest | 20 tests, 100% pass |
| Language | Python 3.10+ | Per assignment preference |
