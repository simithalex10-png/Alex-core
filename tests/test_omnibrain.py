import unittest
import knowledge_core
import creative_core
import creator_core
import evolution_core
import research_core
import model_hub


class OmniBrainModuleTests(unittest.TestCase):
    def test_knowledge_normalizes_and_deduplicates(self):
        a = knowledge_core.normalize_document("  Projeto   ALEX CORE ")
        b = knowledge_core.normalize_document("projeto alex core")
        self.assertEqual(a["digest"], b["digest"])

    def test_knowledge_retrieval_ranks_relevant_documents(self):
        rows = [{"content": "PostgreSQL memória persistente"}, {"content": "Arte e desenho"}]
        self.assertEqual(knowledge_core.rank_documents("PostgreSQL memória", rows)[0]["content"], rows[0]["content"])

    def test_adult_creative_domain_is_explicit(self):
        self.assertIn("adultos", creative_core.build_creative_context("adult_private"))
        with self.assertRaises(ValueError):
            creative_core.build_creative_context("unknown")

    def test_creator_context_does_not_claim_execution(self):
        self.assertIn("Não alegue", creator_core.build_creator_context())

    def test_evolution_requires_approval(self):
        proposal = evolution_core.propose_evolution("Criar novo módulo")
        self.assertTrue(proposal["requires_approval"])
        self.assertEqual(proposal["status"], "proposal_only")

    def test_research_requires_question(self):
        with self.assertRaises(ValueError):
            research_core.build_research_brief("")

    def test_model_hub_lists_configured_providers(self):
        self.assertTrue(any(item["id"] == "gemini" for item in model_hub.list_models()))
