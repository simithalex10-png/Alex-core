import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "docs" / "OWNER_HISTORY_MIGRATION.md"


class OwnerHistoryMigrationPlanTests(unittest.TestCase):
    def setUp(self):
        self.text = PLAN.read_text(encoding="utf-8")

    def test_plan_is_documentation_only_and_forbids_execution(self):
        self.assertIn("não executa a migração", self.text)
        self.assertIn("Não executar este plano", self.text)
        self.assertNotIn("scripts/migrate_owner", self.text)

    def test_plan_copies_without_deleting_legacy_owner_rows(self):
        self.assertIn("Copiar. Não fazer `UPDATE` em linha `owner_id = 'owner'`", self.text)
        self.assertIn("Não apagar a linha legada", self.text)
        self.assertIn("owner_id = 'owner'", self.text)

    def test_plan_includes_rollback_that_keeps_legacy_rows(self):
        self.assertIn("## Rollback", self.text)
        self.assertIn("não apaga `owner_id = 'owner'`", self.text)
        self.assertIn("livro de migração", self.text)
        self.assertIn("alex_training_items", self.text)
        self.assertIn("alex_incidents", self.text)
        self.assertIn("chave primária é só `id`", self.text)


if __name__ == "__main__":
    unittest.main()
