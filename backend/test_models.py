import unittest

from pydantic import ValidationError

from backend.models import ObservationEvent


class ObservationEventTests(unittest.TestCase):
    def test_accepts_four_bounding_box_coordinates(self):
        observation = ObservationEvent(
            camera_id="CAM_01",
            local_track_id=7,
            bbox_xyxy=[10, 20, 30, 40],
            detector_confidence=0.9,
            frame_id=1,
        )

        self.assertEqual(observation.bbox_xyxy, [10, 20, 30, 40])

    def test_rejects_bounding_box_with_wrong_number_of_coordinates(self):
        with self.assertRaises(ValidationError):
            ObservationEvent(
                camera_id="CAM_01",
                local_track_id=7,
                bbox_xyxy=[10, 20, 30],
                detector_confidence=0.9,
                frame_id=1,
            )


if __name__ == "__main__":
    unittest.main()
