import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "discover_live", Path(__file__).parents[1] / "scripts" / "discover_live.py"
)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class TitleFilterTests(unittest.TestCase):
    def test_accepts_explicit_gameplay(self):
        self.assertTrue(module.classify_title("GTA 6 full gameplay walkthrough")[0])

    def test_rejects_countdown_even_with_gameplay_word(self):
        self.assertFalse(module.classify_title("GTA VI gameplay countdown")[0])

    def test_rejects_gta_v(self):
        self.assertFalse(module.classify_title("GTA V gameplay live")[0])

    def test_rejects_giveaway(self):
        self.assertFalse(module.classify_title("GTA 6 gameplay giveaway")[0])

    def test_rejects_generic_hype(self):
        self.assertFalse(module.classify_title("GTA VI is coming soon")[0])

    def test_rejects_title_without_play_signal(self):
        self.assertFalse(module.classify_title("GTA VI live stream")[0])


if __name__ == "__main__":
    unittest.main()
