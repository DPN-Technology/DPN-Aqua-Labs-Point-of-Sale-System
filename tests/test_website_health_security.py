import ast
import unittest
from pathlib import Path


class WebsiteHealthSecurityTests(unittest.TestCase):
    def test_health_failure_response_cannot_embed_internal_exception_text(self):
        source_path = Path(__file__).resolve().parents[1] / "website" / "app.py"
        source = source_path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        health = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "health"
        )

        constants = {
            node.value for node in ast.walk(health)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        self.assertIn("Service unavailable", constants)

        str_calls = [
            call for call in ast.walk(health)
            if isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and call.func.id == "str"
        ]
        self.assertEqual(str_calls, [])

        rendered = ast.unparse(health)
        self.assertIn("_LOG.warning", rendered)
        self.assertIn("status_code=503", rendered)
        self.assertNotIn("str(exc)", rendered)
        self.assertNotIn("str(ex)", rendered)


if __name__ == "__main__":
    unittest.main()
