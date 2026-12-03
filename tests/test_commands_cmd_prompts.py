"""
Unit tests untuk system_logic.commands.cmd.prompts
"""
import unittest

import system_logic.commands.cmd.prompts as prompts


class TestCmdPrompts(unittest.TestCase):
    def test_json_schema_structure(self):
        schema = prompts.JSON_SCHEMA
        self.assertEqual(schema.get("type"), "object")
        props = schema.get("properties", {})
        self.assertIn("purpose", props)
        self.assertIn("command", props)
        self.assertIn("risk", props)
        self.assertEqual(
            set(schema.get("required", [])), {"mode", "purpose", "command", "risk"}
        )
        self.assertEqual(props["mode"]["enum"], ["command", "agent"])

    def test_prompt_cmd_api(self):
        pwd = "/home/user/project"
        prompt = prompts.prompt_cmd_api(pwd)
        self.assertIn("Sili Pinter 💍", prompt)
        self.assertIn(pwd, prompt)
        self.assertIn("fish", prompt)
        self.assertIn("OUTPUT: Balas HANYA dengan JSON", prompt)
        enriched = prompts.prompt_cmd_api(pwd, [{"name": "toolkit.convert"}])
        self.assertIn('"name":"toolkit.convert"', enriched)

    def test_prompt_cmd_local(self):
        pwd = "/var/log"
        prompt = prompts.prompt_cmd_local(pwd)
        self.assertIn("Sili AI 🌿", prompt)
        self.assertIn(pwd, prompt)
        self.assertIn("fish", prompt)
        self.assertIn("OUTPUT: Balas HANYA dengan JSON", prompt)


if __name__ == '__main__':
    unittest.main()
