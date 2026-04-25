"""
Skill & Competency Graph: Data Ingestion + Core Query Logic
Uses NetworkX (in-memory) for portability. Each node stores full metadata.
"""

from __future__ import annotations
import json
from pathlib import Path
from typing import Any
import networkx as nx


# ── Node-type constants ──────────────────────────────────────────────────────
T_SECTOR  = "Sector"
T_TRACK   = "SkillTrack"
T_SKILL   = "Skill"
T_ROLE    = "JobRole"
T_COURSE  = "Course"

# ── Edge-type constants ──────────────────────────────────────────────────────
E_HAS_TRACK   = "HAS_TRACK"
E_CONTAINS    = "CONTAINS"
E_REQUIRED_BY = "REQUIRED_BY"
E_PREREQ      = "PREREQUISITE_OF"
E_TEACHES     = "TEACHES"


class SkillGraph:
    """In-memory directed multigraph representing the SkillsFuture framework."""

    def __init__(self) -> None:
        self.G: nx.DiGraph = nx.DiGraph()
        self._index: dict[str, dict] = {}  # id → raw node dict for fast lookup

    # ── Ingestion ─────────────────────────────────────────────────────────────

    def load(self, json_path: str | Path) -> "SkillGraph":
        """Load the SkillsFuture JSON dataset into the graph."""
        with open(json_path) as f:
            data = json.load(f)

        # ── Nodes ────────────────────────────────────────────────────────────
        for sector in data["sectors"]:
            self._add_node(sector["id"], T_SECTOR, sector)

        for track in data["skill_tracks"]:
            self._add_node(track["id"], T_TRACK, track)

        for skill in data["skills"]:
            self._add_node(skill["id"], T_SKILL, skill)

        for role in data["job_roles"]:
            self._add_node(role["id"], T_ROLE, role)

        for course in data["courses"]:
            self._add_node(course["id"], T_COURSE, course)

        # ── Edges ────────────────────────────────────────────────────────────
        edges = data["edges"]

        # Sector → Track
        for e in edges["sector_has_track"]:
            self.G.add_edge(e["source"], e["target"], rel=E_HAS_TRACK)

        # Skill REQUIRED_BY Role
        for e in edges["skill_required_by_role"]:
            self.G.add_edge(e["source"], e["target"],
                            rel=E_REQUIRED_BY,
                            importance=e.get("importance", "Supporting"))

        # Skill PREREQUISITE_OF Skill
        for e in edges["skill_prerequisite_of"]:
            self.G.add_edge(e["source"], e["target"], rel=E_PREREQ)

        # Track → Skill (embedded in skill.track_ids)
        for skill in data["skills"]:
            for tid in skill.get("track_ids", []):
                self.G.add_edge(tid, skill["id"], rel=E_CONTAINS)

        # Course → Skill (embedded in course.skill_ids)
        for course in data["courses"]:
            for sid in course.get("skill_ids", []):
                self.G.add_edge(course["id"], sid, rel=E_TEACHES)

        return self

    def _add_node(self, nid: str, ntype: str, data: dict) -> None:
        self.G.add_node(nid, type=ntype, **data)
        self._index[nid] = data

    # ── Helpers ───────────────────────────────────────────────────────────────

    def node(self, nid: str) -> dict:
        return self.G.nodes[nid]

    def name(self, nid: str) -> str:
        return self.G.nodes[nid].get("name", nid)

    def nodes_by_type(self, ntype: str) -> list[dict]:
        return [
            {"id": n, **self.G.nodes[n]}
            for n in self.G.nodes
            if self.G.nodes[n].get("type") == ntype
        ]

    def skills_required_by_role(self, role_id: str) -> list[dict]:
        """Return all skills required by a given job role, with importance."""
        result = []
        for src, dst, data in self.G.edges(data=True):
            if dst == role_id and data.get("rel") == E_REQUIRED_BY:
                result.append({
                    "skill_id": src,
                    "name": self.name(src),
                    "importance": data.get("importance", "Supporting"),
                    **{k: v for k, v in self.G.nodes[src].items()
                       if k not in ("id", "name")},
                })
        return result

    def prerequisites_of(self, skill_id: str) -> list[str]:
        """Return direct prerequisites of a skill."""
        return [
            src for src, dst, d in self.G.edges(data=True)
            if dst == skill_id and d.get("rel") == E_PREREQ
        ]

    def all_prerequisites(self, skill_id: str) -> set[str]:
        """Return the full transitive prerequisite set for a skill."""
        prereqs: set[str] = set()
        queue = list(self.prerequisites_of(skill_id))
        while queue:
            p = queue.pop()
            if p not in prereqs:
                prereqs.add(p)
                queue.extend(self.prerequisites_of(p))
        return prereqs

    def courses_for_skill(self, skill_id: str) -> list[dict]:
        """Return courses that teach a given skill."""
        result = []
        for src, dst, d in self.G.edges(data=True):
            if dst == skill_id and d.get("rel") == E_TEACHES:
                n = dict(self.G.nodes[src])
                n["id"] = src
                result.append(n)
        return result

    # ── Part B: Gap Analysis ──────────────────────────────────────────────────

    def gap_analysis(
        self, current_skills: list[str], target_role_id: str
    ) -> dict[str, Any]:
        """
        Given acquired skills and a target role, return:
        - required_skills: all skills the role needs
        - gaps: skills the learner is missing
        - gap_details: enriched gap info with courses, importance, difficulty
        """
        required = self.skills_required_by_role(target_role_id)
        req_ids  = {s["skill_id"] for s in required}
        have_ids = set(current_skills)
        gap_ids  = req_ids - have_ids

        # Enrich gaps
        importance_order = {"Core": 0, "Supporting": 1}
        difficulty_order = {"Foundation": 0, "Intermediate": 1, "Advanced": 2}

        gap_details = []
        for s in required:
            if s["skill_id"] in gap_ids:
                entry = dict(s)
                entry["courses"] = self.courses_for_skill(s["skill_id"])
                gap_details.append(entry)

        # Sort: Core first, then by difficulty
        gap_details.sort(key=lambda x: (
            importance_order.get(x["importance"], 9),
            difficulty_order.get(x.get("difficulty", ""), 9),
        ))

        role_name = self.name(target_role_id)
        return {
            "target_role": {"id": target_role_id, "name": role_name},
            "required_count": len(required),
            "have_count": len(have_ids & req_ids),
            "gap_count": len(gap_ids),
            "gaps": gap_details,
        }

    # ── Part B: Learning Path ─────────────────────────────────────────────────

    def learning_path(
        self, current_skills: list[str], target_role_id: str
    ) -> dict[str, Any]:
        """
        Compute a topologically-ordered sequence of skills to acquire,
        respecting prerequisites. Only returns skills the learner doesn't have.
        """
        gap_result = self.gap_analysis(current_skills, target_role_id)
        gap_ids    = {g["skill_id"] for g in gap_result["gaps"]}
        have_ids   = set(current_skills)

        # Expand gaps with their prerequisites (if also missing)
        all_needed: set[str] = set()
        for gid in gap_ids:
            all_needed.add(gid)
            for prereq in self.all_prerequisites(gid):
                if prereq not in have_ids:
                    all_needed.add(prereq)

        # Build a subgraph of prerequisite edges among needed skills
        sub = nx.DiGraph()
        for nid in all_needed:
            sub.add_node(nid)
        for src, dst, d in self.G.edges(data=True):
            if d.get("rel") == E_PREREQ and src in all_needed and dst in all_needed:
                sub.add_edge(src, dst)  # src is prereq of dst

        # Topological sort (foundation → advanced)
        try:
            order = list(nx.topological_sort(sub))
        except nx.NetworkXUnfeasible:
            order = list(all_needed)  # fallback if cycle

        # Annotate each step
        difficulty_order = {"Foundation": 0, "Intermediate": 1, "Advanced": 2}
        steps = []
        for i, sid in enumerate(order, 1):
            n = dict(self.G.nodes.get(sid, {}))
            steps.append({
                "step": i,
                "skill_id": sid,
                "name": self.name(sid),
                "difficulty": n.get("difficulty", "Unknown"),
                "is_gap": sid in gap_ids,
                "is_prerequisite_only": sid not in gap_ids,
                "courses": self.courses_for_skill(sid),
                "transferability": n.get("transferability", ""),
            })

        return {
            "target_role": {"id": target_role_id, "name": self.name(target_role_id)},
            "current_skills": [
                {"id": s, "name": self.name(s)} for s in current_skills
            ],
            "path_length": len(steps),
            "steps": steps,
        }

    # ── Part C: Transferable Skills Query ────────────────────────────────────

    def transferable_skills(
        self, from_economy: str, to_economy: str
    ) -> dict[str, Any]:
        """
        Find skills from `from_economy` that are High transferability and also
        appear in (or are relevant to) the `to_economy`.
        """
        from_skills = [
            {"id": n, **self.G.nodes[n]}
            for n in self.G.nodes
            if self.G.nodes[n].get("type") == T_SKILL
            and self.G.nodes[n].get("economy") == from_economy
            and self.G.nodes[n].get("transferability") == "High"
        ]

        to_skill_ids = {
            n for n in self.G.nodes
            if self.G.nodes[n].get("type") == T_SKILL
            and self.G.nodes[n].get("economy") == to_economy
        }

        # Mark which from-skills also show up in to-economy sectors
        for s in from_skills:
            s["also_in_target"] = s["id"] in to_skill_ids
            s["courses"] = self.courses_for_skill(s["id"])

        from_skills.sort(key=lambda x: (
            0 if x["also_in_target"] else 1,
            0 if x.get("sdfe_priority") else 1,
        ))

        return {
            "from_economy": from_economy,
            "to_economy": to_economy,
            "transferable_skills": from_skills,
        }

    # ── Stats ─────────────────────────────────────────────────────────────────

    def stats(self) -> dict:
        return {
            "nodes": self.G.number_of_nodes(),
            "edges": self.G.number_of_edges(),
            "sectors": len(self.nodes_by_type(T_SECTOR)),
            "tracks": len(self.nodes_by_type(T_TRACK)),
            "skills": len(self.nodes_by_type(T_SKILL)),
            "job_roles": len(self.nodes_by_type(T_ROLE)),
            "courses": len(self.nodes_by_type(T_COURSE)),
        }
