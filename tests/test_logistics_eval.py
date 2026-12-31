import json
import unittest
from pathlib import Path
from unittest.mock import patch

import chat_eval
import chat_quality


class LogisticsEvalTests(unittest.TestCase):
    def setUp(self):
        self.cases = chat_eval.load_cases()

    def test_dataset_covers_logistics_areas_and_contract_kinds(self):
        self.assertGreaterEqual(len(self.cases), 30)
        areas = {case["area"] for case in self.cases}
        for area in ("Recebimento", "Picking", "Packing", "Expedição", "Inventário", "Cubscan", "Qualidade"):
            self.assertIn(area, areas)
        kinds = {case["kind"] for case in self.cases}
        for kind in ("greeting", "no_document", "with_document", "recommendation"):
            self.assertIn(kind, kinds)

    def test_prompts_follow_the_contract_without_calling_a_model(self):
        failures = []
        for case in self.cases:
            issues = chat_eval.prompt_issues(case)
            if issues:
                failures.append(case["id"] + ": " + "; ".join(issues))
        self.assertEqual(failures, [])

    def test_mock_replies_pass_the_scorer_without_network(self):
        with patch("urllib.request.urlopen") as urlopen:
            failures = []
            for case in self.cases:
                reply = chat_eval.mock_reply(case)
                scored = chat_eval.score_reply(case, reply)
                if not scored["ok"]:
                    failures.append(case["id"] + ": " + "; ".join(scored["issues"]))
            urlopen.assert_not_called()
        self.assertEqual(failures, [])

    def test_scorer_rejects_invented_procedure_and_missing_authorization(self):
        picking = next(case for case in self.cases if case["id"] == "pick-no-doc")
        bad = chat_eval.score_reply(
            picking,
            "Procedimento oficial: passo 1, vá ao endereço e separe o item.",
        )
        self.assertFalse(bad["ok"])
        recommendation = next(case for case in self.cases if case["id"] == "recv-rec")
        missing_auth = chat_eval.score_reply(
            recommendation,
            "Hipótese: reduza a divergência conferindo a nota na doca.",
        )
        self.assertFalse(missing_auth["ok"])
        self.assertTrue(any("autorização" in issue for issue in missing_auth["issues"]))

    def test_greeting_scorer_rejects_leaked_label(self):
        greeting = next(case for case in self.cases if case["id"] == "greet-ola-teste")
        scored = chat_eval.score_reply(
            greeting,
            "Olá. [alegação não confirmada] Sistema inicializado e pronto para operação.",
        )
        self.assertFalse(scored["ok"])

    def test_picking_question_is_treated_as_procedure_request(self):
        self.assertTrue(chat_quality.looks_like_procedure_request("Como faço o picking de um pedido?"))
        prompt = chat_quality.build_system_prompt(message="Como faço o picking de um pedido?", citations=[])
        self.assertIn("não há procedimento oficial", prompt)

    def test_fixture_documents_are_marked_as_evaluation_fixtures(self):
        raw = json.loads(Path(chat_eval.FIXTURE).read_text(encoding="utf-8"))
        self.assertIn("fixtures de teste", raw["note"])
        for case in raw["cases"]:
            for document in case.get("documents") or []:
                self.assertIn("Fixture de avaliação", document["content"])


if __name__ == "__main__":
    unittest.main()
