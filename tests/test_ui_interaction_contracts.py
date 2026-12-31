"""Regression contracts for ALEX CORE navigation and interactive controls."""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class InterfaceParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.sections = set()
        self.nav_targets = set()
        self.buttons = []
        self.controls_without_ids = []
        self.forms = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        element_id = attrs.get("id")
        if element_id:
            self.ids.append(element_id)
        if tag == "section" and element_id:
            self.sections.add(element_id)
        if attrs.get("data-page"):
            self.nav_targets.add(attrs["data-page"])
        if tag == "button":
            self.buttons.append(attrs)
        if tag in {"input", "select", "textarea"} and not element_id:
            self.controls_without_ids.append(tag)
        if tag == "form":
            self.forms.append(attrs.get("id"))


class UIInteractionContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.parser = InterfaceParser()
        cls.parser.feed(cls.html)
        cls.scripts = "\n".join(
            match.group(1)
            for match in re.finditer(
                r"<script[^>]*>(.*?)</script>",
                cls.html,
                re.IGNORECASE | re.DOTALL,
            )
        )

    def test_every_navigation_target_has_a_real_section(self):
        self.assertTrue(self.parser.nav_targets)
        self.assertTrue(self.parser.nav_targets.issubset(self.parser.sections))
        self.assertTrue(
            {"dashboard", "chat", "projects", "memory", "files", "tools", "agents", "agenda", "settings", "sectors", "admin"}
            .issubset(self.parser.nav_targets)
        )

    def test_dom_ids_are_unique(self):
        duplicates = sorted({
            value for value in self.parser.ids
            if self.parser.ids.count(value) > 1
        })
        self.assertEqual(duplicates, [], "Duplicate DOM IDs break deterministic event targeting")

    def test_every_form_control_has_an_id(self):
        self.assertEqual(
            self.parser.controls_without_ids,
            [],
            "Every input/select/textarea needs a stable ID for validation and accessibility",
        )

    def test_enabled_buttons_are_wired_or_submit_a_form(self):
        missing = []
        for attrs in self.parser.buttons:
            if "disabled" in attrs:
                continue
            button_id = attrs.get("id")
            if attrs.get("type") == "submit":
                continue
            if not button_id:
                # These controls are intentionally wired by delegated data attributes.
                if any(key in attrs for key in ("data-page", "data-open-page", "data-prompt", "data-expression")):
                    continue
                missing.append("(button without id)")
                continue
            if button_id not in self.scripts and not attrs.get("onclick"):
                missing.append(button_id)
        self.assertEqual(
            missing,
            [],
            "Enabled buttons without an event binding: " + ", ".join(missing),
        )


    def test_navigation_exposes_current_page_and_hides_inactive_sections(self):
        self.assertIn('class="skip-link" href="#mainContent"', self.html)
        self.assertIn('id="mainContent" tabindex="-1"', self.html)
        self.assertIn("setAttribute('aria-current','page')", self.scripts)
        self.assertIn("setAttribute('aria-hidden',String(!active))", self.scripts)
        self.assertIn('id="companion"', self.html)
        self.assertIn('data-page="dashboard"', self.html)
        self.assertIn('id="dashboard"', self.html)
        self.assertNotIn('aria-controls="companion"', self.html)

    def test_status_and_toast_regions_are_announced_accessibly(self):
        self.assertIn('class="status-pill" role="status" aria-live="polite"', self.html)
        self.assertIn('id="toast" role="status" aria-live="polite" aria-atomic="true"', self.html)

    def test_core_forms_have_stable_ids(self):
        self.assertTrue(self.parser.forms)
        self.assertTrue(all(self.parser.forms))
        self.assertTrue(
            {"chatForm", "companionForm", "characterForm", "accessForm"}
            .issubset(set(self.parser.forms))
        )


if __name__ == "__main__":
    unittest.main()
