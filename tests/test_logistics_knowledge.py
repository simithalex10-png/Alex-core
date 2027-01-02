import unittest

import logistics_knowledge


class LogisticsKnowledgeTests(unittest.TestCase):
    def test_unrelated_question_returns_no_context(self):
        self.assertEqual(logistics_knowledge.build_logistics_context("Qual é a capital do Japão?"), "")

    def test_packing_question_includes_cubscan_and_cubage(self):
        context = logistics_knowledge.build_logistics_context("Como melhorar o Cubscan no packing?")
        self.assertIn("Cubscan", context)
        self.assertIn("CUBAGEM", context)

    def test_quality_question_includes_root_cause_methods(self):
        context = logistics_knowledge.build_logistics_context("Como fazer análise de causa raiz na qualidade?")
        self.assertIn("5 Porquês", context)
        self.assertIn("Ishikawa", context)

    def test_safety_context_prioritizes_safety(self):
        context = logistics_knowledge.build_logistics_context("Como aumentar produtividade sem comprometer segurança?")
        self.assertIn("Segurança vem antes de produtividade", context)

    def test_multiple_topics_are_combined(self):
        context = logistics_knowledge.build_logistics_context("Como reduzir erros no picking e packing?")
        self.assertIn("PICKING", context)
        self.assertIn("PACKING", context)


if __name__ == "__main__":
    unittest.main()
