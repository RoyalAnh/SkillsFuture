#!/usr/bin/env python3
"""
Command-line interface for the Skill & Competency Graph System
Usage:
  python cli.py gap      LP-01
  python cli.py path     LP-02
  python cli.py ask      "What skills do I need to become a Data Scientist?"
  python cli.py stats
  python cli.py roles
  python cli.py role     ROL-01
"""

import argparse
import json
import os
import sys
from pathlib import Path

# Allow running from project root
sys.path.insert(0, str(Path(__file__).parent))
from src.graph import SkillGraph
from src.llm import LLMInterface

DATA = Path(__file__).parent / "data" / "skillsfuture_dataset.json"


def load_learner_profiles(raw: dict) -> dict:
    return {p["id"]: p for p in raw.get("sample_learner_profiles", [])}


def print_json(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def cmd_stats(graph: SkillGraph, _args):
    """Print graph statistics."""
    print("\n Graph Statistics")
    print("─" * 35)
    stats = graph.stats()
    for k, v in stats.items():
        print(f"  {k:<12}: {v}")


def cmd_roles(graph: SkillGraph, _args):
    """List all job roles."""
    print("\n Job Roles")
    print("─" * 50)
    for r in graph.nodes_by_type("JobRole"):
        print(f"  {r['id']}  {r['name']:<40} [{r.get('seniority','')}]  {r.get('economy','')}")


def cmd_role(graph: SkillGraph, args):
    """Show skills required by a role."""
    role_id = args.id.upper()
    if role_id not in graph.G.nodes:
        print(f" Role '{role_id}' not found.")
        return
    skills = graph.skills_required_by_role(role_id)
    print(f"\n Skills required for: {graph.name(role_id)}")
    print("─" * 55)
    for s in sorted(skills, key=lambda x: (0 if x["importance"]=="Core" else 1, x["name"])):
        marker = "x" if s["importance"] == "Core" else "·"
        print(f"  {marker} [{s['difficulty']:<14}] {s['name']}")
    print(f"\nTotal: {len(skills)} skills")


def cmd_gap(graph: SkillGraph, args, profiles: dict):
    """Gap analysis for a learner profile or custom input."""
    pid = args.profile_or_role.upper()

    if pid in profiles:
        p = profiles[pid]
        current = p["current_skills"]
        target  = p["target_role"]
        print(f"\n Learner: {p['name']} — {p['description']}")
    else:
        # Treat as role_id with empty skills
        current = []
        target  = pid

    result = graph.gap_analysis(current, target)
    print(f"\n Gap Analysis → {result['target_role']['name']}")
    print("─" * 55)
    print(f"  Required skills : {result['required_count']}")
    print(f"  Already have    : {result['have_count']}")
    print(f"  Gaps            : {result['gap_count']}")
    print("\nSkill Gaps (prioritised):")
    for g in result["gaps"]:
        tag = "CORE" if g["importance"] == "Core" else "supp"
        print(f"  [{tag}] {g['name']:<35} ({g.get('difficulty','')})")
        for c in g["courses"][:2]:
            print(f"          {c['name']} — {c.get('provider','')} [{c.get('mode','')}] {c.get('duration_hours','?')}h")


def cmd_path(graph: SkillGraph, args, profiles: dict):
    """Learning path for a learner profile."""
    pid = args.profile_or_role.upper()

    if pid in profiles:
        p = profiles[pid]
        current = p["current_skills"]
        target  = p["target_role"]
        print(f"\n Learner: {p['name']} — {p['description']}")
        print(f"   Current skills: {', '.join(graph.name(s) for s in current)}")
    else:
        current = []
        target  = pid

    result = graph.learning_path(current, target)
    print(f"\n  Learning Path → {result['target_role']['name']}")
    print("─" * 55)
    print(f"  {result['path_length']} skill(s) to acquire (in order):\n")
    for step in result["steps"]:
        tag = "GAP " if step["is_gap"] else "PRE "
        print(f"  Step {step['step']:02d}  [{tag}] [{step['difficulty']:<14}] {step['name']}")
        for c in step["courses"][:1]:
            print(f"            {c['name']} [{c.get('mode','')}] {c.get('duration_hours','?')}h")


def cmd_ask(graph: SkillGraph, args):
    """Natural language query via LLM."""
    api_key = os.environ.get("COHERE_API_KEY") # ANTHROPIC_API_KEY
    if not api_key:
        print(" COHERE_API_KEY not set.") # ANTHROPIC_API_KEY not set. 
        return

    llm = LLMInterface(graph)
    query = " ".join(args.query)
    print(f"\n Query: {query}")
    print("─" * 55)
    result = llm.query(query)
    print(f"\n Intent detected: {result['intent'].get('intent', 'unknown')}")
    print(f"\n Response:\n{result['response']}")


def main():
    with open(DATA) as f:
        raw = json.load(f)

    graph = SkillGraph().load(DATA)
    profiles = load_learner_profiles(raw)

    parser = argparse.ArgumentParser(
        description="SkillsFuture Skill & Competency Graph CLI"
    )
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("stats", help="Graph statistics")
    sub.add_parser("roles", help="List all job roles")

    p_role = sub.add_parser("role", help="Skills required for a role")
    p_role.add_argument("id", help="Role ID e.g. ROL-01")

    p_gap = sub.add_parser("gap", help="Gap analysis for a learner profile")
    p_gap.add_argument("profile_or_role", help="Learner profile ID (LP-01) or Role ID")

    p_path = sub.add_parser("path", help="Learning path for a learner profile")
    p_path.add_argument("profile_or_role", help="Learner profile ID (LP-01) or Role ID")

    p_ask = sub.add_parser("ask", help="Natural language query (requires ANTHROPIC_API_KEY)")
    p_ask.add_argument("query", nargs="+", help="Query string")

    args = parser.parse_args()

    if args.cmd == "stats":
        cmd_stats(graph, args)
    elif args.cmd == "roles":
        cmd_roles(graph, args)
    elif args.cmd == "role":
        cmd_role(graph, args)
    elif args.cmd == "gap":
        cmd_gap(graph, args, profiles)
    elif args.cmd == "path":
        cmd_path(graph, args, profiles)
    elif args.cmd == "ask":
        cmd_ask(graph, args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
