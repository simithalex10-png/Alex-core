"""Gap coverage for OmniBrain helpers that existing tests only touch lightly."""
import os
import unittest
from unittest.mock import patch

import creative_core
import creator_core
import evolution_core
import knowledge_core
import model_hub
import research_core


PROVIDER_ENV_KEYS = tuple(item.env_key for item in model_hub.PROVIDERS) + ("Key.grmini", "gemini.ia")


def isolated_provider_env(**overrides):
    values = {key: "" for key in PROVIDER_ENV_KEYS}
    values.update(overrides)
    return patch.dict(os.environ, values, clear=False)


class KnowledgeCoreGapTests(unittest.TestCase):
    def test_empty_document_is_rejected(self):
        with self.assertRaises(ValueError):
            knowledge_core.normalize_document("   \n\t  ")
        with self.assertRaises(ValueError):
            knowledge_core.normalize_document(None)

    def test_limit_is_clamped_and_whitespace_is_collapsed(self):
        short = knowledge_core.normalize_document("  ALEX   CORE  ", limit=10)
        self.assertEqual(short["content"], "ALEX CORE")
        oversized = knowledge_core.normalize_document("x" * 150, limit=10)
        self.assertEqual(len(oversized["content"]), 100)
        capped = knowledge_core.normalize_document("y" * 120, limit=10**9)
        self.assertEqual(len(capped["content"]), 120)

    def test_ranking_skips_invalid_rows_and_zero_score_matches(self):
        rows = [
            "not-a-dict",
            {"content": "   "},
            {"content": "Arte e desenho"},
            {"content": "PostgreSQL memória persistente"},
            {"title": "sem conteúdo"},
        ]
        ranked = knowledge_core.rank_documents("PostgreSQL memória", rows, limit=8)
        self.assertEqual([item["content"] for item in ranked], ["PostgreSQL memória persistente"])

    def test_ranking_returns_empty_when_query_has_no_usable_terms(self):
        rows = [{"content": "PostgreSQL memória persistente"}]
        self.assertEqual(knowledge_core.rank_documents("a de", rows), [])
        self.assertEqual(knowledge_core.rank_documents("", rows), [])

    def test_ranking_limit_is_clamped_between_one_and_fifty(self):
        rows = [{"content": "memória persistente " + str(index)} for index in range(60)]
        self.assertEqual(len(knowledge_core.rank_documents("memória persistente", rows, limit=0)), 1)
        self.assertEqual(len(knowledge_core.rank_documents("memória persistente", rows, limit=80)), 50)


class ModelHubGapTests(unittest.TestCase):
    def test_legacy_gemini_env_keys_count_as_configured(self):
        with isolated_provider_env(**{"Key.grmini": "legacy-gemini-key"}):
            models = {item["id"]: item for item in model_hub.list_models()}
        self.assertTrue(models["gemini"]["configured"])
        self.assertFalse(models["openai"]["configured"])
        self.assertEqual(models["gemini"]["model"], "gemini-3.5-flash-lite")

    def test_auto_selection_picks_first_configured_capable_provider(self):
        with isolated_provider_env(OPENAI_API_KEY="openai-key", GROQ_API_KEY="groq-key"):
            selected = model_hub.select_provider("vision", "auto")
        self.assertEqual(selected["id"], "openai")
        self.assertIn("vision", selected["capabilities"])

    def test_preferred_provider_must_be_configured_and_capable(self):
        with isolated_provider_env(GROQ_API_KEY="groq-key"):
            with self.assertRaises(ValueError):
                model_hub.select_provider("text", "openai")
            with self.assertRaises(ValueError):
                model_hub.select_provider("vision", "groq")
            selected = model_hub.select_provider("tools", "groq")
        self.assertEqual(selected["id"], "groq")

    def test_auto_selection_fails_when_no_provider_supports_the_task(self):
        with isolated_provider_env(GROQ_API_KEY="groq-key"):
            with self.assertRaises(RuntimeError):
                model_hub.select_provider("vision", "auto")
        with isolated_provider_env():
            with self.assertRaises(RuntimeError):
                model_hub.select_provider("text", "auto")


class CreativeResearchEvolutionGapTests(unittest.TestCase):
    def test_general_creative_domain_includes_safety_constraints(self):
        context = creative_core.build_creative_context("general")
        self.assertIn("Criação original", context)
        self.assertIn("Não sexualize menores", context)
        self.assertIn("Não sexualize menores", creative_core.build_creative_context())

    def test_creator_context_requires_approval_for_critical_operations(self):
        context = creator_core.build_creator_context()
        self.assertIn("ALEX CORE", context)
        self.assertIn("Exija aprovação", context)
        self.assertIn("Não alegue ferramentas", context)

    def test_research_brief_truncates_question_and_sources(self):
        brief = research_core.build_research_brief("  Qual o estado do backup?  ", ["fonte"] * 25)
        self.assertEqual(brief["question"], "Qual o estado do backup?")
        self.assertEqual(len(brief["sources"]), 20)
        self.assertIn("não invente referências", brief["instruction"])
        long_brief = research_core.build_research_brief("q" * 2000, ["s" * 1500])
        self.assertEqual(len(long_brief["question"]), 1500)
        self.assertEqual(len(long_brief["sources"][0]), 1000)

    def test_evolution_rejects_empty_goal_and_never_applies_changes(self):
        with self.assertRaises(ValueError):
            evolution_core.propose_evolution("   ")
        proposal = evolution_core.propose_evolution("  Melhorar testes  ", ["c" * 250] * 12)
        self.assertEqual(proposal["goal"], "Melhorar testes")
        self.assertEqual(len(proposal["constraints"]), 10)
        self.assertEqual(len(proposal["constraints"][0]), 200)
        self.assertEqual(proposal["status"], "proposal_only")
        self.assertTrue(proposal["requires_approval"])
        self.assertIn("nenhuma alteração de produção", proposal["message"])


if __name__ == "__main__":
    unittest.main()
