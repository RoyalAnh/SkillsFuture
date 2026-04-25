"""
LLM Integration via Anthropic Claude API
Handles: intent parsing (NL → structured params) + response formatting (graph data → NL)
"""

from __future__ import annotations
import json
import os
import re
from typing import Any

import anthropic

MODEL = "claude-sonnet-4-20250514"

import cohere
MODEL = "command-a-03-2025"

# ── Prompt templates ─────────────────────────────────────────────────────────

INTENT_SYSTEM = """You are an intent parser for a SkillsFuture learning platform.
Extract structured parameters from user queries. Always return valid JSON only — no prose, no markdown fences.

Available economies: Digital, Care, Green
Available job roles (use exact IDs):
{role_list}

Available skills (use exact IDs):
{skill_list}

Return one of these schemas based on the query intent:

1. role_skills  — "What skills do I need to become X?"
   {"intent": "role_skills", "target_role_id": "ROL-XX"}

2. learning_path  — "I know X, Y. What's the fastest path to Z?"
   {"intent": "learning_path", "current_skill_ids": ["SKL-XX", ...], "target_role_id": "ROL-XX"}

3. transferable  — "Which [economy] skills are transferable to [other economy]?"
   {"intent": "transferable", "from_economy": "Digital", "to_economy": "Green"}

4. gap_analysis  — gap between a profile and a role
   {"intent": "gap_analysis", "current_skill_ids": ["SKL-XX"], "target_role_id": "ROL-XX"}

5. unknown  — if none of the above fits
   {"intent": "unknown"}

If the user names a skill not in the list, match the closest one. Same for roles.
"""

RESPONSE_SYSTEM = """You are a helpful career advisor for Singapore's SkillsFuture platform.
Given structured graph query results, generate a clear, friendly, actionable response in 150-250 words.
Be concise. Use bullet points for lists. Start with a direct answer, then explain.
Do NOT mention internal IDs (SKL-XX, ROL-XX etc.) in your response — use names only.
"""


class LLMInterface:
    """Wraps Anthropic API for intent parsing and NL response generation."""

    def __init__(self, graph) -> None:
        self.graph = graph
        # self.client = anthropic.Anthropic()
        self._role_list  = self._build_role_list()
        self._skill_list = self._build_skill_list()

    def _build_role_list(self) -> str:
        roles = self.graph.nodes_by_type("JobRole")
        return "\n".join(f"  {r['id']}: {r['name']}" for r in roles)

    def _build_skill_list(self) -> str:
        skills = self.graph.nodes_by_type("Skill")
        return "\n".join(f"  {s['id']}: {s['name']}" for s in skills)

    # ── Intent Parsing ────────────────────────────────────────────────────────

    # def parse_intent(self, user_query: str) -> dict:
    #     """Use Claude to extract structured intent from a natural language query."""
    #     system = INTENT_SYSTEM.format(
    #         role_list=self._role_list,
    #         skill_list=self._skill_list,
    #     )
    #     resp = self.client.messages.create(
    #         model=MODEL,
    #         max_tokens=300,
    #         system=system,
    #         messages=[{"role": "user", "content": user_query}],
    #     )
    #     raw = resp.content[0].text.strip()
    #     # Strip any accidental markdown fences
    #     raw = re.sub(r"```(?:json)?|```", "", raw).strip()
    #     try:
    #         return json.loads(raw)
    #     except json.JSONDecodeError:
    #         return {"intent": "unknown", "raw": raw}

    def parse_intent(self, user_query: str) -> dict:
        system = INTENT_SYSTEM.replace("{role_list}", self._role_list).replace("{skill_list}", self._skill_list)
        
        client = cohere.ClientV2(api_key=os.environ.get("COHERE_API_KEY"))
        resp = client.chat(
            model=MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_query}
            ],
        )
        raw = resp.message.content[0].text.strip()
        raw = re.sub(r"```(?:json)?|```", "", raw).strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"intent": "unknown", "raw": raw}
        
    # ── Response Formatting ───────────────────────────────────────────────────

    # def format_response(self, user_query: str, graph_result: dict) -> str:
    #     """Use Claude to convert graph query results into a natural language answer."""
    #     prompt = (
    #         f"User question: {user_query}\n\n"
    #         f"Graph query result (JSON):\n{json.dumps(graph_result, indent=2)}\n\n"
    #         "Generate a friendly, actionable response based on this data."
    #     )
    #     resp = self.client.messages.create(
    #         model=MODEL,
    #         max_tokens=600,
    #         system=RESPONSE_SYSTEM,
    #         messages=[{"role": "user", "content": prompt}],
    #     )
    #     return resp.content[0].text.strip()

    def format_response(self, user_query: str, graph_result: dict) -> str:
        prompt = (
            f"User question: {user_query}\n\n"
            f"Graph query result (JSON):\n{json.dumps(graph_result, indent=2)}\n\n"
            "Generate a friendly, actionable response based on this data."
        )
        client = cohere.ClientV2(api_key=os.environ.get("COHERE_API_KEY"))
        resp = client.chat(
            model=MODEL,
            messages=[
                {"role": "system", "content": RESPONSE_SYSTEM},
                {"role": "user", "content": prompt}
            ],
        )
        return resp.message.content[0].text.strip()

    # ── Unified NL Query Pipeline ─────────────────────────────────────────────

    def query(self, user_query: str) -> dict[str, Any]:
        """
        Full pipeline:
          1. Parse intent (LLM)
          2. Execute structured graph query
          3. Format response (LLM)
        Returns dict with intent, graph_result, and nl_response.
        """
        intent = self.parse_intent(user_query)
        i = intent.get("intent", "unknown")
        graph_result: dict = {}

        if i == "role_skills":
            rid = intent.get("target_role_id", "")
            if rid in self.graph.G.nodes:
                skills = self.graph.skills_required_by_role(rid)
                graph_result = {
                    "role": self.graph.name(rid),
                    "required_skills": skills,
                }
            else:
                graph_result = {"error": f"Role not found: {rid}"}

        elif i == "learning_path":
            rid    = intent.get("target_role_id", "")
            sids   = intent.get("current_skill_ids", [])
            valid  = [s for s in sids if s in self.graph.G.nodes]
            if rid in self.graph.G.nodes:
                graph_result = self.graph.learning_path(valid, rid)
            else:
                graph_result = {"error": f"Role not found: {rid}"}

        elif i == "transferable":
            fe = intent.get("from_economy", "Digital")
            te = intent.get("to_economy", "Green")
            graph_result = self.graph.transferable_skills(fe, te)

        elif i == "gap_analysis":
            rid  = intent.get("target_role_id", "")
            sids = intent.get("current_skill_ids", [])
            valid = [s for s in sids if s in self.graph.G.nodes]
            if rid in self.graph.G.nodes:
                graph_result = self.graph.gap_analysis(valid, rid)
            else:
                graph_result = {"error": f"Role not found: {rid}"}

        else:
            graph_result = {
                "message": "I couldn't understand that query.",
                "tip": "Try: 'What skills do I need to become a Data Scientist?' "
                       "or 'I know Python. What's the fastest path to AI Engineer?'",
            }

        nl_response = self.format_response(user_query, graph_result)
        return {
            "query": user_query,
            "intent": intent,
            "graph_result": graph_result,
            "response": nl_response,
        }
