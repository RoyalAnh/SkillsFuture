"""
Unit tests for the SkillGraph system
Run: python -m pytest tests/ -v
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import json
import pytest
from src.graph import SkillGraph

DATA = Path(__file__).parent.parent / "data" / "skillsfuture_dataset.json"


@pytest.fixture(scope="module")
def graph():
    return SkillGraph().load(DATA)


@pytest.fixture(scope="module")
def raw():
    with open(DATA) as f:
        return json.load(f)


# ── Part A: Ingestion ──────────────────────────────────────────────────────────

class TestIngestion:
    def test_node_counts(self, graph):
        stats = graph.stats()
        assert stats["sectors"]   == 8
        assert stats["tracks"]    == 12
        assert stats["skills"]    == 52
        assert stats["job_roles"] == 18
        assert stats["courses"]   == 30

    def test_edge_count(self, graph):
        stats = graph.stats()
        assert stats["edges"] > 100, "Expected >100 edges in graph"

    def test_sector_nodes_have_economy(self, graph):
        for s in graph.nodes_by_type("Sector"):
            assert "economy" in s, f"Sector {s['id']} missing economy"

    def test_skill_nodes_have_difficulty(self, graph):
        for s in graph.nodes_by_type("Skill"):
            assert "difficulty" in s, f"Skill {s['id']} missing difficulty"

    def test_job_roles_present(self, graph):
        roles = {r["id"] for r in graph.nodes_by_type("JobRole")}
        assert "ROL-01" in roles   # Data Scientist
        assert "ROL-02" in roles   # AI/ML Engineer

    def test_prerequisites_loaded(self, graph):
        # Python (SKL-01) is prerequisite of Machine Learning (SKL-04)
        prereqs = graph.prerequisites_of("SKL-04")
        assert "SKL-01" in prereqs or len(prereqs) > 0, "SKL-04 should have prerequisites"


# ── Part B: Gap Analysis ──────────────────────────────────────────────────────

class TestGapAnalysis:
    def test_gap_with_no_skills(self, graph):
        result = graph.gap_analysis([], "ROL-01")
        assert result["gap_count"] > 0
        assert result["required_count"] >= result["gap_count"]
        assert result["have_count"] == 0

    def test_gap_learner_alex(self, graph, raw):
        p = next(p for p in raw["sample_learner_profiles"] if p["id"] == "LP-01")
        result = graph.gap_analysis(p["current_skills"], p["target_role"])
        assert result["gap_count"] >= 0
        assert result["have_count"] >= 0
        assert result["have_count"] + result["gap_count"] == result["required_count"]

    def test_gap_core_skills_prioritised(self, graph):
        result = graph.gap_analysis([], "ROL-01")
        if result["gaps"]:
            importances = [g["importance"] for g in result["gaps"]]
            core_idx    = [i for i, imp in enumerate(importances) if imp == "Core"]
            supp_idx    = [i for i, imp in enumerate(importances) if imp == "Supporting"]
            if core_idx and supp_idx:
                assert max(core_idx) < min(supp_idx), "Core skills should come before Supporting"

    def test_gap_courses_suggested(self, graph):
        result = graph.gap_analysis([], "ROL-01")
        gaps_with_courses = [g for g in result["gaps"] if len(g["courses"]) > 0]
        assert len(gaps_with_courses) > 0, "At least some gaps should have course suggestions"

    def test_full_skill_set_no_gaps(self, graph):
        required = graph.skills_required_by_role("ROL-01")
        all_skills = [s["skill_id"] for s in required]
        result = graph.gap_analysis(all_skills, "ROL-01")
        assert result["gap_count"] == 0

    def test_gap_result_structure(self, graph):
        result = graph.gap_analysis([], "ROL-01")
        assert "target_role"     in result
        assert "required_count"  in result
        assert "have_count"      in result
        assert "gap_count"       in result
        assert "gaps"            in result


# ── Part B: Learning Path ─────────────────────────────────────────────────────

class TestLearningPath:
    def test_path_respects_prerequisites(self, graph):
        result = graph.learning_path([], "ROL-01")
        order = {s["skill_id"]: i for i, s in enumerate(result["steps"])}
        for src, dst, d in graph.G.edges(data=True):
            if d.get("rel") == "PREREQUISITE_OF":
                if src in order and dst in order:
                    assert order[src] < order[dst], \
                        f"Prereq {src} should come before {dst}"

    def test_path_learner_priya(self, graph, raw):
        p = next(p for p in raw["sample_learner_profiles"] if p["id"] == "LP-02")
        result = graph.learning_path(p["current_skills"], p["target_role"])
        assert "steps" in result
        assert result["path_length"] == len(result["steps"])

    def test_path_no_duplicates(self, graph):
        result = graph.learning_path([], "ROL-02")
        ids = [s["skill_id"] for s in result["steps"]]
        assert len(ids) == len(set(ids)), "No duplicate skills in path"

    def test_path_excludes_owned_skills(self, graph):
        required  = graph.skills_required_by_role("ROL-01")
        owned     = [required[0]["skill_id"]]  # give learner first required skill
        result    = graph.learning_path(owned, "ROL-01")
        path_ids  = [s["skill_id"] for s in result["steps"]]
        assert owned[0] not in path_ids, "Owned skills should not appear in path"

    def test_path_result_structure(self, graph):
        result = graph.learning_path([], "ROL-03")
        assert "target_role"   in result
        assert "current_skills" in result
        assert "path_length"   in result
        assert "steps"         in result
        if result["steps"]:
            step = result["steps"][0]
            assert "step"       in step
            assert "skill_id"   in step
            assert "name"       in step
            assert "difficulty" in step
            assert "courses"    in step


# ── Transferable Skills ────────────────────────────────────────────────────────

class TestTransferableSkills:
    def test_digital_to_green(self, graph):
        result = graph.transferable_skills("Digital", "Green")
        assert "transferable_skills" in result
        for s in result["transferable_skills"]:
            assert s["transferability"] == "High"
            assert s["economy"] == "Digital"

    def test_care_to_digital(self, graph):
        result = graph.transferable_skills("Care", "Digital")
        assert result["from_economy"] == "Care"
        assert result["to_economy"]   == "Digital"

    def test_same_economy_returns_results(self, graph):
        result = graph.transferable_skills("Digital", "Digital")
        assert isinstance(result["transferable_skills"], list)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
