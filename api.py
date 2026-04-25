"""
REST API + Static file server for the SkillsFuture Graph System - http://localhost:5000
"""

import json
import os
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from src.graph import SkillGraph
from src.llm import LLMInterface

DATA = Path(__file__).parent / "data" / "skillsfuture_dataset.json"

app = Flask(__name__, static_folder="static")

# Load graph once at startup
graph = SkillGraph().load(DATA)

with open(DATA) as f:
    _raw = json.load(f)
_profiles = {p["id"]: p for p in _raw.get("sample_learner_profiles", [])}

# ── Graph data endpoints ──────────────────────────────────────────────────────

@app.route("/api/stats")
def stats():
    return jsonify(graph.stats())

@app.route("/api/graph")
def graph_data():
    """Return nodes + edges for D3 force graph."""
    nodes = []
    links = []

    for nid in graph.G.nodes:
        n = dict(graph.G.nodes[nid])
        nodes.append({"id": nid, **n})

    for src, dst, d in graph.G.edges(data=True):
        links.append({"source": src, "target": dst, "rel": d.get("rel", "")})

    return jsonify({"nodes": nodes, "links": links})

@app.route("/api/roles")
def roles():
    return jsonify(graph.nodes_by_type("JobRole"))

@app.route("/api/role/<role_id>/skills")
def role_skills(role_id):
    skills = graph.skills_required_by_role(role_id)
    return jsonify({
        "role": {"id": role_id, "name": graph.name(role_id)},
        "skills": skills,
    })

@app.route("/api/gap", methods=["POST"])
def gap():
    body = request.json or {}
    current = body.get("current_skills", [])
    target  = body.get("target_role_id", "")
    if not target:
        return jsonify({"error": "target_role_id required"}), 400
    result = graph.gap_analysis(current, target)
    return jsonify(result)

@app.route("/api/path", methods=["POST"])
def learning_path():
    body = request.json or {}
    current = body.get("current_skills", [])
    target  = body.get("target_role_id", "")
    if not target:
        return jsonify({"error": "target_role_id required"}), 400
    result = graph.learning_path(current, target)
    return jsonify(result)

@app.route("/api/transferable")
def transferable():
    fe = request.args.get("from_economy", "Digital")
    te = request.args.get("to_economy", "Green")
    result = graph.transferable_skills(fe, te)
    return jsonify(result)

@app.route("/api/profiles")
def profiles():
    return jsonify(list(_profiles.values()))

# ── LLM endpoint ──────────────────────────────────────────────────────────────

@app.route("/api/ask", methods=["POST"])
def ask():
    api_key = os.environ.get("COHERE_API_KEY") # ANTHROPIC_API_KEY
    if not api_key:
        return jsonify({"error": "COHERE_API_KEY not set on server"}), 503 # ANTHROPIC_API_KEY not set on server
    try:
        body  = request.json or {}
        query = body.get("query", "")
        if not query:
            return jsonify({"error": "query required"}), 400
        llm    = LLMInterface(graph)
        result = llm.query(query)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ── Serve static frontend ─────────────────────────────────────────────────────

@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve(path):
    static_dir = Path(__file__).parent / "static"
    if path and (static_dir / path).exists():
        return send_from_directory(static_dir, path)
    return send_from_directory(static_dir, "index.html")


if __name__ == "__main__":
    app.run(debug=True, port=5000)
