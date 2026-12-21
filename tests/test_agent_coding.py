import unittest
from agent_coding import validate_code_proposal, validate_relative_path, parse_code_proposal

class CodeProposalTests(unittest.TestCase):
    def proposal(self, **overrides):
        data={"summary":"Adicionar validação","files":[{"path":"module.py","content":"VALUE = 1\\n"}],"tests":["python -m unittest"]}
        data.update(overrides)
        return data

    def test_accepts_small_reviewable_proposal(self):
        result=validate_code_proposal(self.proposal())
        self.assertEqual(result["files"][0]["path"],"module.py")
        self.assertEqual(result["execution"],"not_executed")

    def test_rejects_path_traversal_and_absolute_paths(self):
        for path in ("../servidor.py","/etc/passwd","C:\\temp\\x.py","a/../b.py"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_relative_path(path)

    def test_rejects_secrets_and_environment_files(self):
        with self.assertRaises(ValueError):
            validate_code_proposal(self.proposal(files=[{"path":"settings.py","content":"API_KEY = 'ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890'"}]))
        with self.assertRaises(ValueError):
            validate_code_proposal(self.proposal(files=[{"path":".env","content":"KEY=x"}]))
        for path in (".ENV.production", ".github/Actions/CI.yml", "render.yaml", "requirements.txt"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_code_proposal(self.proposal(files=[{"path":path,"content":"KEY=x"}]))

    def test_rejects_workflow_changes_and_duplicate_files(self):
        with self.assertRaises(ValueError):
            validate_code_proposal(self.proposal(files=[{"path":".github/workflows/deploy.yml","content":"name: x"}]))
        with self.assertRaises(ValueError):
            validate_code_proposal(self.proposal(files=[{"path":"a.py","content":"x=1"},{"path":"a.py","content":"x=2"}]))

    def test_rejects_oversized_or_unbounded_payloads(self):
        with self.assertRaises(ValueError):
            validate_code_proposal(self.proposal(files=[{"path":"a.py","content":"x"*50001}]))
        with self.assertRaises(ValueError):
            validate_code_proposal(self.proposal(files=[{"path":"a.py","content":"x"}]*6))

    def test_parser_requires_valid_json(self):
        with self.assertRaises(ValueError):
            parse_code_proposal("not json")

if __name__=="__main__":
    unittest.main()
