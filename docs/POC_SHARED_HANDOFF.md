# TrackVision AI — Shared POC Handoff

**Purpose:** Shared working reference for both developers during the 3-day POC. Keep implementation status evidence-based; update this document when the team confirms an interface or completes a test.

## 1. Project overview

TrackVision AI is a prototype for detecting people in multiple camera feeds, tracking them within each feed, and experimenting with cross-camera association. The backend owns final global identities; this POC does not promise reliable real-world identity matching.

## 2. Three-day POC objectives

- [ ] Detect people in prerecorded video using a pretrained YOLO model.
- [ ] Maintain local person track IDs independently for each camera.
- [ ] Process two prerecorded camera videos and show annotated output.
- [ ] Generate structured observations and agree on the backend integration contract.
- [ ] Demonstrate the integrated system; keep cross-camera matches unresolved when ambiguous.
- [ ] Attempt appearance features only if the core pipeline is working and time remains.

## 3. Team responsibilities

| Owner | Area | Responsibilities |
|---|---|---|
| Person 1 — AI/ML Engineer | `ai_engine/` | YOLO detection, ByteTrack local tracking, video processing, crops, optional appearance features, observation generation, and AI tests. |
| Person 2 — Backend + Frontend Engineer | `backend/`, `frontend/` | FastAPI, WebSocket communication, camera management/orchestration, global IDs, final cross-camera association, dashboard, and system integration. |

Person 1 owns camera-local IDs only. Person 2 owns global IDs and final association. Avoid editing the other owner's modules unless both agree it is needed for integration.

## 4. Repository folder structure

Current top-level structure and relevant files:

```text
ai_engine/
  detector.py
  local_tracker.py
  observation.py
  video_processor.py
  visualizer.py
  requirements.txt
  tests/
    test_detector.py
    test_local_tracker.py
    test_observation.py
    test_video_processor.py
  tracking_demo.py
config/
docs/
  event-contract.md
frontend/
  src/
sample-videos/
```

`local_tracker.py` implements camera-specific ByteTrack and experimental BoT-SORT tracking. `video_processor.py` processes one prerecorded video for one configured camera, saves an annotated video and local observation JSON, and does not send HTTP requests. Person crop extraction and end-to-end backend integration remain separate work.

## 5. Git branching workflow

| Developer | Working branch |
|---|---|
| Person 1 | `feature/ai-engine` |
| Person 2 | `feature/backend` |

- Keep work on the appropriate feature branch; do not push unfinished code directly to `main`.
- Commit and push to the feature branch, then coordinate integration through the team's agreed review/merge process.
- Agree on interface changes before either owner modifies the other's module.

## 6. Technology stack

| Technology | POC use | Current evidence/status |
|---|---|---|
| Python 3.11 | AI runtime | `.venv` runs Python 3.11.9. |
| OpenCV, NumPy | Frame/image handling | Installed in `.venv`; OpenCV is used by the detector's caller. |
| Ultralytics YOLO11n | Person detection | Implemented and exercised with pretrained weights. |
| PyTorch | YOLO runtime | Installed in `.venv` as CPU build. |
| ByteTrack | Per-camera tracking | Implemented and covered by AI tests; BoT-SORT + native ReID is experimental. |
| FastAPI, WebSocket | Backend API and communication | Listed in `backend/requirements.txt`; runtime behavior not verified in this handoff. |
| React + TypeScript | Dashboard | Declared in `frontend/package.json`; build/runtime not verified in this handoff. |

## 7. AI engine architecture

**Implemented:** `PersonDetector` in `ai_engine/detector.py` loads YOLO11n once per instance, requests class ID 0, and returns `Detection` values containing an XYXY box and confidence. Its confidence threshold is configurable. `LocalTracker` keeps independent tracker state per camera and supports ByteTrack and experimental BoT-SORT + native ReID. `Observation` converts camera-local tracks into JSON-serializable events.

**AI pipeline:**

```text
video frame -> person detector -> camera-specific local tracker
            -> observation
```

`VideoProcessor` processes one selected camera (`CAM_01`–`CAM_04`) and uses the existing detector, tracker, observation, and visualizer interfaces. It writes observations locally as JSON; HTTP transmission remains a separate integration layer. A local track ID is meaningful only with its camera ID. `Observation.to_dict()` leaves `appearance_embedding` null; do not assign global IDs in `ai_engine/`.

## 8. Backend architecture

Person 2 owns camera orchestration, global ID assignment, final cross-camera association, and frontend integration. The confirmed observation upload endpoint is HTTP `POST /api/observations`; `/ws/events` is for backend-to-client broadcasts, not AI uploads. The video processor does not hardcode a backend URL or implement transmission. The backend also accepts uploaded video at `POST /api/cameras/upload` and RTSP/RTSPS sources at `POST /api/cameras/live`, and runs per-camera tracking. Uploaded videos use range-enabled HTML video playback in All Feeds and a single target player in Follow Target. Global IDs are created from a selected local track; high-confidence appearance matches are linked automatically, while ambiguous matches can be manually confirmed.

## 9. Observation JSON contract

> **Confirmed core contract:** Person 2 confirmed the event type, UTC timestamp, camera IDs, camera-scoped local IDs, and HTTP upload route. The processor currently serializes the following fields; confirm any remaining field semantics with Person 2 before full integration.

```json
{
  "event_type": "observation",
  "camera_id": "CAM_01",
  "timestamp_utc": "2026-12-01T09:30:00Z",
  "local_track_id": 5,
  "bbox_xyxy": [120, 80, 260, 420],
  "detector_confidence": 0.94,
  "frame_id": 150,
  "appearance_embedding": null
}
```

- Person 1 generates one observation per tracked person per processed frame; Person 2 consumes it.
- Upload observations with HTTP `POST /api/observations`. Do not use `/ws/events` for AI uploads.
- `camera_id` scopes `local_track_id`. Identical local ID numbers from different cameras do **not** identify the same person.
- Person 2 assigns global tracking IDs and decides whether a cross-camera association is valid. Ambiguous matches remain unresolved.
- `timestamp_utc` is ISO 8601 UTC. `VideoProcessor` currently uses UTC timestamps and zero-based `frame_id` values.
- `bbox_xyxy` is serialized as source-frame pixel coordinates in `[x1, y1, x2, y2]` order.
- `appearance_embedding` is `null` when unavailable; no embedding is generated by the observation module.

## 10. Integration workflow

1. Person 1 runs `VideoProcessor` for one camera and verifies the annotated video and local JSON output.
2. A separate integration layer uploads observations with HTTP `POST /api/observations`; no backend URL is embedded in the video processor.
3. Person 2 owns global ID assignment and cross-camera decisions; `/ws/events` remains backend-to-client.
4. Test with two prerecorded videos, verifying independent local tracker state and backend handling of observations.
5. Keep uncertain cross-camera associations unresolved; do not equate appearance similarity with identity.

**Still confirm during integration:** backend expectations for zero-based `frame_id`, bounding-box pixel coordinates, and whether/when appearance embeddings should be added.

## 11. Environment setup

On Windows, from the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r ai_engine\requirements.txt
```

The current `.venv` is Python 3.11.9 and has the AI requirements installed. On first YOLO use, Ultralytics may download `yolo11n.pt`; this POC is also using a local weights file. Backend and frontend use separate manifests (`backend/requirements.txt` and `frontend/package.json`); their environments are managed by Person 2.

## 12. Commands to run and test the AI engine

From the repository root with `.venv` active:

```powershell
python -m unittest discover -s ai_engine\tests -v
```

Run the current detector on a local image (replace the path with an existing image):

```powershell
python -c "import cv2; from ai_engine.detector import PersonDetector; frame=cv2.imread(r'C:\path\to\image.jpg'); print(PersonDetector().detect(frame))"
```

Run the video processor for a local MP4 (adjust paths and camera ID):

```powershell
python -c "from ai_engine.video_processor import VideoProcessor; p=VideoProcessor('CAM_01'); print(p.process_video(r'sample-videos\walking.mp4', r'sample-videos\annotated_cam_01.mp4', r'sample-videos\observations_cam_01.json'))"
```

The report includes processing status, frame and observation counts, processing FPS, dimensions, and an error message on failure. HTTP upload is not part of this command.

## 13. Completed tasks

- [x] Python 3.11.9 virtual environment and required AI packages are available.
- [x] YOLO11n person detector implemented with configurable confidence and invalid-frame checks.
- [x] Four detector unit tests pass with `unittest`.
- [x] Real-image inference returned four person detections; a blank-frame inference returned no detections.
- [x] ByteTrack and BoT-SORT tracker options and camera-isolated tracker instances are covered by AI tests.
- [x] Tracking demo processed the sample MP4 and saved annotated videos for both tracker options.
- [x] Camera-scoped observation generation and JSON serialization are implemented and covered by AI unit tests; the backend-confirmed core contract is documented.
- [x] `VideoProcessor` reads prerecorded video, saves annotated output and observations JSON, and reports processing status and metrics.
- [x] Backend feed API accepts uploaded videos and RTSP/RTSPS URLs; per-camera workers stream YOLO/ByteTrack annotations to the dashboard.
- [x] Dashboard shows only configured feeds and synchronizes person highlighting by Global Track ID.
- [x] Uploaded-video players support seeking, play/pause, fullscreen, and video-relative detection overlays.
- [x] Follow Target provides one player and one timeline across observed target segments, ordered by global association order.
- [x] Ambiguous appearance matches are not automatically linked; manual association remains available.
- [x] Two uploaded camera feeds were processed and manually associated through the API using `test_video.mp4` (verified 2026-12-02).

The image-inference results above were verified on 2026-12-01. The uploaded-video integration was verified on 2026-12-02. Backend unit tests cover range responses, history segments, timeline order/status, and conservative appearance matching; the frontend production build passes. Browser interaction with the new uploaded-video players and automatic handoff still needs verification. A physical RTSP camera has not been verified.

## 14. Pending tasks

- [ ] Implement a separate HTTP integration layer for `POST /api/observations`.
- [ ] Add bounded person crop extraction.
- [ ] Verify and record browser playback, seeking, fullscreen, Global Track ID synchronization, and a multi-segment Follow Target handoff using distinct recordings.
- [ ] Verify and record a physical RTSP source.
- [ ] Confirm `frame_id` and bbox interpretation with Person 2 during integration.

## 15. Known issues and limitations

- The video processor writes JSON locally but does not upload it to the backend.
- `VideoProcessor` calls both `PersonDetector` and `LocalTracker`; the current tracker runs its own YOLO inference, so a frame is inferred twice.
- `walking.mp4` is available for the single-camera demo. Two uploaded feeds using the same recording were verified; distinct recordings and physical RTSP cameras still need testing.
- First-use YOLO weight download requires access to the model host when the local weights file is unavailable.
- The standalone `VideoProcessor` still writes observation JSON locally; it does not post per-frame observations to `POST /api/observations`.
- Camera-feed registrations and manual cross-camera associations are in memory. Uploaded source files remain under the ignored `backend/uploads/` directory.
- Appearance matching uses upper/lower clothing-color histograms, not a trained ReID model or identity verification. Similar outfits can cause false matches; changed lighting or viewpoints can leave true matches unresolved.
- Uploaded-video tracking history is sampled at approximately 0.2-second intervals. Detection overlays and segment boundaries therefore have that sampling granularity.
- Follow Target orders matched segments by Global Track ID association order and uses video-relative positions. It does not establish synchronized real-world camera handoff times; transitions are best-effort.
- RTSP previews remain live MJPEG feeds; the unified seekable timeline applies to uploaded recordings.
- A successful feed API test does not verify physical camera connectivity or the full frontend interaction on a deployed system.

## 16. Daily progress log

Update this table at the end of each workday. Keep planned work distinct from verified completion.

| Day | Verified progress | Next focus / blockers |
|---|---|---|
| 1 — 2026-12-01 | YOLO detection, visualization, camera-specific ByteTrack/BoT-SORT, annotated tracking demo, observation generation, and AI unit tests. | Add separate HTTP upload integration and run the two-camera end-to-end acceptance test. |
| 2 — 2026-12-02 | Added frontend upload and RTSP feed controls, backend per-camera processing, conservative appearance matching, independent uploaded-video playback, Global Track ID selection synchronization, and the single-player target timeline. Backend unit tests and frontend production build pass; two uploaded feeds were previously verified through the API. | Browser acceptance test with distinct recordings and physical RTSP; connect standalone observation generation to the API. |
| 3 | To be updated by the team. | Two-camera acceptance run, fixes, and demo readiness. |

## 17. Final POC acceptance criteria

- [x] Pretrained YOLO detects people in an image.
- [x] ByteTrack maintains camera-specific local IDs (unit-tested).
- [x] Two uploaded camera feeds were processed independently and manually associated through the backend API.
- [x] All Feeds uploaded-video player controls and range seeking are implemented; API range behavior is unit-tested.
- [x] Follow Target uses one player and a continuous timeline of observed segments, with unsynchronized video-relative positions.
- [x] Global Track ID matching and highlighting are synchronized across associated feeds.
- [x] Bounding boxes and local IDs are visible in annotated output.
- [ ] Person crops can be extracted.
- [x] Structured observations include confirmed core fields and are JSON serializable.
- [ ] Backend consumes observations and owns global ID assignment.
- [ ] Integrated POC runs in the Python 3.11 environment.

Uploaded-video feed processing and manual identity association were verified through the backend API. Standalone observation delivery, person crops, physical RTSP camera input, and the complete frontend workflow still need verification.
