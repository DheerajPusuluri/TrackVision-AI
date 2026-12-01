import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import torch

from ai_engine.detector import Detection, PersonDetector


class PersonDetectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.yolo_patcher = patch("ai_engine.detector.YOLO")
        self.yolo = self.yolo_patcher.start()
        self.addCleanup(self.yolo_patcher.stop)
        self.model = self.yolo.return_value
        self.frame = np.zeros((32, 32, 3), dtype=np.uint8)

    def test_detect_returns_person_boxes_and_confidence(self) -> None:
        person = SimpleNamespace(
            cls=torch.tensor([0.0]),
            xyxy=torch.tensor([[1.0, 2.0, 20.0, 30.0]]),
            conf=torch.tensor([0.94]),
        )
        non_person = SimpleNamespace(
            cls=torch.tensor([2.0]),
            xyxy=torch.tensor([[5.0, 6.0, 10.0, 12.0]]),
            conf=torch.tensor([0.88]),
        )
        self.model.predict.return_value = [SimpleNamespace(boxes=[person, non_person])]
        detector = PersonDetector(confidence_threshold=0.4)

        detections = detector.detect(self.frame)

        self.assertEqual(len(detections), 1)
        self.assertEqual(detections[0].bbox_xyxy, (1.0, 2.0, 20.0, 30.0))
        self.assertAlmostEqual(detections[0].confidence, 0.94)
        self.model.predict.assert_called_once_with(
            source=self.frame,
            conf=0.4,
            classes=[0],
            verbose=False,
        )

    def test_detect_returns_empty_list_when_no_people_are_found(self) -> None:
        self.model.predict.return_value = [SimpleNamespace(boxes=[])]
        detector = PersonDetector()

        self.assertEqual(detector.detect(self.frame), [])

    def test_detect_rejects_invalid_frames(self) -> None:
        detector = PersonDetector()

        with self.assertRaises(TypeError):
            detector.detect(None)
        with self.assertRaises(ValueError):
            detector.detect(np.zeros((32, 32), dtype=np.uint8))
        with self.assertRaises(ValueError):
            detector.detect(np.zeros((0, 32, 3), dtype=np.uint8))

    def test_confidence_threshold_must_be_between_zero_and_one(self) -> None:
        with self.assertRaises(ValueError):
            PersonDetector(confidence_threshold=1.1)


if __name__ == "__main__":
    unittest.main()
