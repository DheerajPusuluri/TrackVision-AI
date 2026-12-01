import unittest

from ultralytics.utils import YAML

from ai_engine.local_tracker import DEFAULT_BOTSORT_REID_CONFIG


class ReIDConfigTests(unittest.TestCase):
    def test_botsort_config_enables_native_reid(self) -> None:
        config = YAML.load(DEFAULT_BOTSORT_REID_CONFIG)

        self.assertEqual(config["tracker_type"], "botsort")
        self.assertTrue(config["with_reid"])
        self.assertEqual(config["model"], "auto")


if __name__ == "__main__":
    unittest.main()
