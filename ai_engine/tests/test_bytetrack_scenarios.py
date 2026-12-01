import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
from ultralytics.engine.results import Boxes
from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.utils import YAML


TRACKER_CONFIG_PATH = Path(__file__).parents[1] / "config" / "bytetrack.yaml"


def create_tracker() -> BYTETracker:
    config = YAML.load(TRACKER_CONFIG_PATH)
    return BYTETracker(SimpleNamespace(**config))


def update_tracker(
    tracker: BYTETracker, detections: list[tuple[float, float]]
) -> np.ndarray:
    data = np.array(
        [
            [x, y, x + 20, y + 30, 0.9, 0]
            for x, y in detections
        ],
        dtype=np.float32,
    ).reshape(-1, 6)
    results = Boxes(torch.from_numpy(data), (120, 120)).numpy()
    frame = np.zeros((120, 120, 3), dtype=np.uint8)
    return tracker.update(results, frame)


class ByteTrackScenarioTests(unittest.TestCase):
    def test_recovers_track_after_temporary_occlusion(self) -> None:
        tracker = create_tracker()
        first = update_tracker(tracker, [(10, 20)])
        update_tracker(tracker, [(10, 20)])

        for _ in range(35):
            self.assertEqual(len(update_tracker(tracker, [])), 0)

        recovered = update_tracker(tracker, [(10, 20)])

        self.assertEqual(len(first), 1)
        self.assertEqual(len(recovered), 1)
        self.assertEqual(int(first[0, 4]), int(recovered[0, 4]))

    def test_keeps_motion_consistent_ids_through_crossing_paths(self) -> None:
        tracker = create_tracker()
        frames = [
            [(10, 5), (70, 5)],
            [(20, 10), (60, 12)],
            [(30, 15), (50, 19)],
            [(40, 20), (40, 26)],
            [(50, 25), (30, 33)],
            [(60, 30), (20, 40)],
            [(70, 35), (10, 47)],
        ]

        first = update_tracker(tracker, frames[0])
        first_left_id = int(first[np.argmin(first[:, 0]), 4])
        for detections in frames[1:]:
            tracks = update_tracker(tracker, detections)

        final_right_id = int(tracks[np.argmax(tracks[:, 0]), 4])
        self.assertEqual(first_left_id, final_right_id)


if __name__ == "__main__":
    unittest.main()
