import json
import unittest
from agent_autonomy import parse_audit_decision, validate_replan_payload


class MissionAuditTests(unittest.TestCase):
    def test_complete_requires_evidence(self):
        raw=json.dumps({"decision":"complete","reason":"Objetivo atendido.","evidence_gaps":[],"findings":[]})
        with self.assertRaises(ValueError):
            parse_audit_decision(raw, [])

    def test_complete_rejected_when_gaps_remain(self):
        raw=json.dumps({"decision":"complete","reason":"Ok.","evidence_gaps":["Falta fonte"],"findings":[]})
        with self.assertRaises(ValueError):
            parse_audit_decision(raw, ["research"])

    def test_auditor_waits_for_human_evidence(self):
        raw=json.dumps({"decision":"awaiting_evidence","reason":"Precisa de autorização.","evidence_gaps":["Aprovação humana"],"findings":[]})
        result=parse_audit_decision(raw, ["research"])
        self.assertEqual(result["decision"],"awaiting_evidence")

    def test_invalid_audit_json_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_audit_decision("complete", ["research"])

    def test_replan_steps_are_validated(self):
        raw=json.dumps({"steps":[{"id":"verify","title":"Verificar","tool":"search_web","agent_id":"researcher","arguments":{"query":"fonte oficial"},"depends_on":[]}]})
        self.assertEqual(validate_replan_payload(raw)[0]["id"],"verify")

    def test_replan_rejects_unknown_tool(self):
        raw=json.dumps({"steps":[{"id":"bad","title":"Shell","tool":"shell","agent_id":"developer","arguments":{"command":"id"}}]})
        with self.assertRaises(ValueError):
            validate_replan_payload(raw)


if __name__ == "__main__":
    unittest.main()
