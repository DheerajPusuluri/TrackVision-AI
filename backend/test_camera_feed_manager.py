import unittest

import numpy as np

from backend.camera_feed_manager import CameraFeed, CameraFeedManager
from backend.camera_manager import CameraManager


class FakeFeed:
    def __init__(
        self,
        track_ids: list[int],
        appearances: dict[int, list[float]] | None = None,
    ):
        self.visible_tracks = []
        for track_id in track_ids:
            track = {
                "local_track_id": track_id,
                "last_seen_at": "2026-12-02T00:00:00+00:00",
            }
            appearance = (appearances or {}).get(track_id)
            if appearance is not None:
                track["_appearance"] = appearance
            self.visible_tracks.append(track)
        self.input_type = "rtsp"
        self.current_status = "online"

    def tracks(self) -> list[dict]:
        return [dict(track) for track in self.visible_tracks]

    def refresh_frame(self) -> None:
        pass

    def status(self) -> str:
        return self.current_status


class CameraFeedManagerTests(unittest.TestCase):
    def setUp(self):
        self.manager = CameraFeedManager(CameraManager())
        self.manager._feeds["CAM_01"] = FakeFeed([1, 2])
        self.manager._feeds["CAM_02"] = FakeFeed([8])

    def test_requires_manual_association_to_link_camera_tracks(self):
        target = self.manager.create_identity("CAM_01", 1)

        self.assertEqual(len(self.manager.active_tracks()[0]["observations"]), 1)

        association = self.manager.associate(
            target["global_track_id"],
            "CAM_02",
            8,
        )

        self.assertEqual(association["camera_id"], "CAM_02")
        self.assertEqual(
            len(self.manager.active_tracks()[0]["observations"]),
            2,
        )

    def test_rejects_an_invisible_or_already_assigned_local_track(self):
        first_target = self.manager.create_identity("CAM_01", 1)
        second_target = self.manager.create_identity("CAM_01", 2)

        with self.assertRaises(ValueError):
            self.manager.associate(
                first_target["global_track_id"],
                "CAM_01",
                2,
            )

        with self.assertRaises(ValueError):
            self.manager.associate(
                second_target["global_track_id"],
                "CAM_03",
                99,
            )

    def test_replaces_a_target_track_after_the_previous_one_is_lost(self):
        target = self.manager.create_identity("CAM_01", 1)
        self.manager._feeds["CAM_01"].visible_tracks = [
            {
                "local_track_id": 3,
                "last_seen_at": "2026-12-02T00:00:01+00:00",
            }
        ]

        self.manager.associate(target["global_track_id"], "CAM_01", 3)

        observations = self.manager.active_tracks()[0]["observations"]
        self.assertEqual([item["local_track_id"] for item in observations], [3])

    def test_auto_associates_a_unique_high_confidence_appearance_match(self):
        appearance = [0.0] * (18 * 8 * 2)
        appearance[0] = 1.0
        appearance[18 * 8] = 1.0
        self.manager._feeds["CAM_01"] = FakeFeed([1], {1: appearance})
        self.manager._feeds["CAM_02"] = FakeFeed([8], {8: appearance})

        target = self.manager.create_identity("CAM_01", 1)
        self.manager.auto_associate(
            "CAM_02",
            self.manager._feeds["CAM_02"].tracks(),
        )

        observations = self.manager.active_tracks()[0]["observations"]
        self.assertEqual(len(observations), 2)
        self.assertEqual(
            self.manager.global_id_for("CAM_02", 8),
            target["global_track_id"],
        )

    def test_auto_association_leaves_ambiguous_candidates_unlinked(self):
        appearance = [0.0] * (18 * 8 * 2)
        appearance[0] = 1.0
        appearance[18 * 8] = 1.0
        self.manager._feeds["CAM_01"] = FakeFeed([1], {1: appearance})
        self.manager._feeds["CAM_02"] = FakeFeed(
            [8, 9],
            {8: appearance, 9: appearance},
        )

        self.manager.create_identity("CAM_01", 1)
        self.manager.auto_associate(
            "CAM_02",
            self.manager._feeds["CAM_02"].tracks(),
        )

        self.assertIsNone(self.manager.global_id_for("CAM_02", 8))
        self.assertIsNone(self.manager.global_id_for("CAM_02", 9))

    def test_auto_association_leaves_low_similarity_unlinked(self):
        first_appearance = [0.0] * (18 * 8 * 2)
        first_appearance[0] = 1.0
        first_appearance[18 * 8] = 1.0
        other_appearance = [0.0] * (18 * 8 * 2)
        other_appearance[1] = 1.0
        other_appearance[18 * 8 + 1] = 1.0
        self.manager._feeds["CAM_01"] = FakeFeed([1], {1: first_appearance})
        self.manager._feeds["CAM_02"] = FakeFeed([8], {8: other_appearance})

        self.manager.create_identity("CAM_01", 1)
        self.manager.auto_associate(
            "CAM_02",
            self.manager._feeds["CAM_02"].tracks(),
        )

        self.assertIsNone(self.manager.global_id_for("CAM_02", 8))

    def test_extracts_normalized_upper_and_lower_appearance_histograms(self):
        frame = np.zeros((100, 100, 3), dtype=np.uint8)

        descriptor = CameraFeed._appearance_descriptor(
            frame,
            (10.0, 10.0, 90.0, 90.0),
        )

        self.assertIsNotNone(descriptor)
        self.assertEqual(len(descriptor), 18 * 8 * 2)
        self.assertAlmostEqual(sum(descriptor[: 18 * 8]), 1.0)
        self.assertAlmostEqual(sum(descriptor[18 * 8 :]), 1.0)

    def test_video_history_returns_relative_boxes_and_segments(self):
        feed = CameraFeed("CAM_01", "unused.mp4", "upload", self.manager, 1)
        feed._video_metadata = {
            "fps": 10.0,
            "duration_seconds": 1.0,
        }
        feed._history = [
            {
                "time_seconds": 0.0,
                "tracks": [
                    {
                        "local_track_id": 1,
                        "bbox_xyxy": [1.0, 2.0, 3.0, 4.0],
                        "confidence": 0.9,
                    }
                ],
            },
            {
                "time_seconds": 0.2,
                "tracks": [
                    {
                        "local_track_id": 1,
                        "bbox_xyxy": [2.0, 3.0, 4.0, 5.0],
                        "confidence": 0.8,
                    }
                ],
            },
            {"time_seconds": 0.6, "tracks": []},
        ]

        observations = feed.tracks_at(0.18)
        segments = feed.segments_for_track(1)

        self.assertEqual(observations[0]["bbox_xyxy"], [2.0, 3.0, 4.0, 5.0])
        self.assertEqual(len(segments), 1)
        self.assertAlmostEqual(segments[0][0], 0.0)
        self.assertAlmostEqual(segments[0][1], 0.3)

    def test_timeline_uses_association_order_and_reports_processing(self):
        feed = CameraFeed("CAM_01", "unused.mp4", "upload", self.manager, 1)
        feed._video_metadata = {"fps": 10.0, "duration_seconds": 1.0}
        feed._history = [
            {"time_seconds": 0.0, "tracks": [{"local_track_id": 1}]},
            {"time_seconds": 0.2, "tracks": [{"local_track_id": 1}]},
        ]
        feed._status = "online"
        self.manager._feeds["CAM_01"] = feed
        self.manager._associations["GT-0001"] = {"CAM_01": 1}
        self.manager._local_to_global[("CAM_01", 1)] = "GT-0001"
        self.manager._association_orders[("CAM_01", 1)] = 1

        timeline = self.manager.track_timeline("GT-0001")

        self.assertTrue(timeline["processing"])
        self.assertFalse(timeline["synchronized"])
        self.assertEqual(timeline["sequence_basis"], "global-association-order")
        self.assertEqual(len(timeline["segments"]), 1)
        self.assertAlmostEqual(timeline["total_duration_seconds"], 0.3)
