# SkillsFuture

Finds the skills a learner is missing for a target job and builds a learning path with recommended courses, using a curated dataset from Singapore's SkillsFuture framework. The dataset connects 18 job roles, 52 skills, and 30 courses across the Digital, Care, and Green economies.

![SkillsFuture Web UI showing a Data Scientist gap analysis and the D3 skill graph](docs/images/ui-graph.png)

## Input / Output

| | |
| --- | --- |
| **Input** | [`data/skillsfuture_dataset.json`](data/skillsfuture_dataset.json), loaded automatically; a role ID (`ROL-01`), a learner ID (`LP-01` to `LP-03`), or a natural-language question. |
| **Output** | CLI gap analysis and ordered learning paths with courses; REST JSON responses; an interactive D3 skill graph in the browser. |

## Install

Requires Python 3.10+.

```bash
git clone https://github.com/RoyalAnh/SkillsFuture.git
cd SkillsFuture
python -m venv venv
source venv/bin/activate        # Windows PowerShell: venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## CLI

These commands run locally without an API key:

```bash
python cli.py stats          # node and edge counts
python cli.py roles          # list role IDs and names
python cli.py role ROL-01    # skills required for Data Scientist
python cli.py gap LP-01      # missing skills and recommended courses
python cli.py path LP-02     # ordered learning path
python cli.py path LP-03     # cross-sector learning path
```

| Learner | Current background | Target role |
| --- | --- | --- |
| `LP-01` | Marketing | Data Scientist (`ROL-01`) |
| `LP-02` | Junior development | AI / Machine Learning Engineer (`ROL-02`) |
| `LP-03` | Healthcare | Sustainability Consultant (`ROL-16`) |

Example: `python cli.py path LP-02`

```text
 Learner: Priya (Upskilling) — Junior developer moving into AI engineering
   Current skills: Python Programming, SQL & Database Management, Full-Stack Development, API Design & Development, DevOps & CI/CD

  Learning Path → AI / Machine Learning Engineer
───────────────────────────────────────────────────────
  6 skill(s) to acquire (in order):

  Step 01  [GAP ] [Intermediate  ] AI Ethics & Governance
            Responsible AI & Governance [] 24h
  Step 02  [PRE ] [Foundation    ] Statistical Analysis
            Applied Data Analytics with Python [] 40h
  ...
```

`GAP` marks a skill required by the target role; `PRE` marks a prerequisite. Passing a role ID, such as `python cli.py path ROL-01`, starts from an empty skill set.

### Natural-language questions

```bash
export COHERE_API_KEY="your-key"
python cli.py ask "I know Python and SQL. What is the fastest path to AI Engineer?"
```

Prints the detected intent and a Cohere-generated answer based on the graph query.

## Web UI and REST API

```bash
python api.py
```

Open [http://localhost:5000](http://localhost:5000), choose a sample learner, and click **Analyse Gaps**, or switch to **Learning Path** and click **Generate Path**. Set `COHERE_API_KEY` before starting the server to enable **NL Query**.

In another terminal:

```bash
curl -s http://localhost:5000/api/stats

curl -s http://localhost:5000/api/gap \
  -H "Content-Type: application/json" \
  -d '{"current_skills":["SKL-01","SKL-03"],"target_role_id":"ROL-01"}'

curl -s http://localhost:5000/api/path \
  -H "Content-Type: application/json" \
  -d '{"current_skills":["SKL-01","SKL-03"],"target_role_id":"ROL-02"}'
```

| Method | Endpoint | Result |
| --- | --- | --- |
| GET | `/api/stats` | Graph statistics |
| GET | `/api/roles` | Job roles |
| GET | `/api/graph` | All nodes and edges |
| GET | `/api/profiles` | Sample learner profiles |
| GET | `/api/role/<id>/skills` | Skills required by a role |
| POST | `/api/gap`, `/api/path` | Gap analysis or learning path |
| GET | `/api/transferable?from_economy=Digital&to_economy=Green` | Transferable skills |
| POST | `/api/ask` | Answer to `{"query":"..."}`; requires `COHERE_API_KEY` |

## Tests

```bash
python -m pytest tests/ -v
```

Expected result: `20 passed`.

See the [dataset documentation](docs/dataset_README.md) and [design document](docs/design_document.md) for the graph schema and algorithms.
