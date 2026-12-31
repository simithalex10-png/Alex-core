import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "ACCOUNT_ACTIVATION.md"


class AccountActivationDocsTests(unittest.TestCase):
    def setUp(self):
        self.text = DOC.read_text(encoding="utf-8")

    def test_doc_names_required_variables_and_forbids_committing_values(self):
        self.assertIn("ALEX_USER_SESSION_SIGNING_KEY", self.text)
        self.assertIn("ALEX_USER_REGISTRATION_CODE", self.text)
        self.assertIn("Não cole o valor em commit", self.text)
        self.assertIn("não contém os valores de produção", self.text)
        self.assertNotRegex(self.text, r"ALEX_USER_SESSION_SIGNING_KEY\s*=\s*\S+")
        self.assertNotRegex(self.text, r"ALEX_USER_REGISTRATION_CODE\s*=\s*\S+")

    def test_doc_does_not_authorize_migration_or_render_changes_by_the_repo(self):
        self.assertIn("não altera o Render", self.text)
        self.assertIn("não executa migração", self.text)
        self.assertIn("OWNER_HISTORY_MIGRATION.md", self.text)


if __name__ == "__main__":
    unittest.main()
