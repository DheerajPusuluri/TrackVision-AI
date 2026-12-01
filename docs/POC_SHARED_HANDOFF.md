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
  requirements.txt
  tests/
    test_detector.py
    test_local_tracker.py
    test_observation.py
  tests/test_detector.py
backend/
  camera_manager.py
  camera_reader.py
  event_manager.py
  global_matcher.py
  main.py
  models.py
  topology.py
config/
docs/
  event-contract.md
frontend/
  src/
sample-videos/
```

`local_tracker.py` implements camera-specific ByteTrack and BoT-SORT tracking; `tracking_demo.py` processes a prerecorded video and saves annotated output. `observation.py` converts local tracks into JSON-serializable observations. The proposed observation contract still needs confirmation from both developers. No dedicated `video_processor.py`, crop extractor, or feature extractor is present. Backend/frontend integration is not verified here. `docs/event-contract.md` is an existing placeholder; this handoff does not replace it.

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
| ByteTrack | Per-camera tracking | Planned; not yet integrated. |
| FastAPI, WebSocket | Backend API and communication | Listed in `backend/requirements.txt`; runtime behavior not verified in this handoff. |
| React + TypeScript | Dashboard | Declared in `frontend/package.json`; build/runtime not verified in this handoff. |

## 7. AI engine architecture

**Implemented:** `PersonDetector` in `ai_engine/detector.py` loads YOLO11n once per instance, requests class ID 0, and returns `Detection` values containing an XYXY box and confidence. Its confidence threshold is configurable. `LocalTracker` keeps independent tracker state per camera and supports ByteTrack and experimental BoT-SORT + native ReID. `Observation` converts camera-local tracks into JSON-serializable events.

**AI pipeline:**

```text
video frame -> person detector -> camera-specific local tracker
            -> observation
```

Use independent tracker state per camera. A local track ID is meaningful only with its camera ID. `Observation.to_dict()` includes the proposed JSON fields and leaves `appearance_embedding` null; do not assign global IDs in `ai_engine/`.

## 8. Backend architecture

Person 2 owns the FastAPI/WebSocket boundary, camera orchestration, global ID assignment, final cross-camera association, and frontend integration. Existing backend source files are present, but this document does not assert that these components are complete or define their current interfaces. Confirm the transport and message handling with Person 2 before implementation.

## 9. Observation JSON contract

> **Proposed — not yet confirmed by both developers.** Treat this as a discussion baseline, not a finalized API.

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
- `camera_id` scopes `local_track_id`. Identical local ID numbers from different cameras do **not** identify the same person.
- Person 2 assigns global tracking IDs and decides whether a cross-camera association is valid. Ambiguous matches remain unresolved.
- `timestamp_utc` is UTC; the exact producer and `frame_id` semantics need agreement.
- `appearance_embedding` is optional and should be `null` when unavailable. Its encoding and use require agreement before enabling it.
- Confirm that boxes are source-frame pixel coordinates in `[x1, y1, x2, y2]` order and agree on any normalization/conversion at the backend boundary.

## 10. Integration workflow

1. Person 1 implements and tests the AI stages, then emits observations conforming to the confirmed schema.
2. Both developers confirm the event transport, envelope, and camera/frame metadata before wiring the producer to the consumer.
3. Person 2 consumes observations and owns global ID assignment and cross-camera decisions.
4. Test with two prerecorded videos, verifying independent local tracker state and backend handling of observations.
5. Keep uncertain cross-camera associations unresolved; do not equate appearance similarity with identity.

**Decisions to confirm with Person 2:** exact field names/types and nullability; camera ID format; timestamp and frame ID ownership/semantics; bbox coordinate convention; transport/message envelope; embedding serialization and whether ReID is in scope.

## 11. Environment setup

On Windows, from the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r ai_engine\requirements.txt
```

The current `.venv` is Python 3.11.9 and has the AI requirements installed. On first YOLO use, Ultralytics may download `yolo11n.pt`; keep model weights out of Git. Backend and frontend use separate manifests (`backend/requirements.txt` and `frontend/package.json`); their environments are managed by Person 2.

## 12. Commands to run and test the AI engine

From the repository root with `.venv` active:

```powershell
python -m unittest discover -s ai_engine\tests -v
```

Run the current detector on a local image (replace the path with an existing image):

```powershell
python -c "import cv2; from ai_engine.detector import PersonDetector; frame=cv2.imread(r'C:\path\to\image.jpg'); print(PersonDetector().detect(frame))"
```

The detector tests are automated; real-image inference was also run during this POC. Video processing and a full AI application entry point do not exist yet, so there is no video-pipeline run command at this stage.

## 13. Completed tasks

- [x] Python 3.11.9 virtual environment and required AI packages are available.
- [x] YOLO11n person detector implemented with configurable confidence and invalid-frame checks.
- [x] Four detector unit tests pass with `unittest`.
- [x] Real-image inference returned four person detections; a blank-frame inference returned no detections.
- [x] ByteTrack and BoT-SORT tracker options and camera-isolated tracker instances are covered by AI tests.
- [x] Tracking demo processed the sample MP4 and saved annotated videos for both tracker options.
- [x] Camera-scoped observation generation and JSON serialization are implemented and covered by AI unit tests; the backend contract remains proposed.

The inference results above were verified on 2026-12-01. They do not verify tracking, video processing, or backend integration.

## 14. Pending tasks

- [ ] Confirm the proposed observation schema with Person 2 and integrate observation delivery with the backend.
- [ ] Add bounded person crop extraction.
- [ ] Run and record a two-camera end-to-end demonstration.
- [ ] Consider appearance embeddings only after core acceptance criteria pass.

## 15. Known issues and limitations

- Backend delivery and end-to-end multi-camera integration remain unverified.
- `walking.mp4` is available for the tracking demo; the two-camera acceptance test has not been run end to end.
- First-use YOLO weight download requires access to the model host; weights must not be committed.
- The observation schema and delivery mechanism remain proposed/unconfirmed.
- A successful detector test does not establish backend, frontend, or system integration status.

## 16. Daily progress log

Update this table at the end of each workday. Keep planned work distinct from verified completion.

| Day | Verified progress | Next focus / blockers |
|---|---|---|
| 1 — 2026-12-01 | YOLO detection, visualization, camera-specific ByteTrack/BoT-SORT, annotated tracking demo, observation generation, and AI unit tests. | Confirm observation contract with Person 2; integrate with backend and run the two-camera acceptance test. |
| 2 | To be updated by the team. | Tracker, video pipeline, and initial integration. |
| 3 | To be updated by the team. | Two-camera acceptance run, fixes, and demo readiness. |

## 17. Final POC acceptance criteria

- [x] Pretrained YOLO detects people in an image.
- [x] ByteTrack maintains camera-specific local IDs (unit-tested).
- [ ] Two prerecorded camera videos are processed independently.
- [x] Bounding boxes and local IDs are visible in annotated output.
- [ ] Person crops can be extracted.
- [ ] Structured observations match the contract confirmed by both developers.
- [ ] Backend consumes observations and owns global ID assignment.
- [ ] Integrated POC runs in the Python 3.11 environment.

Only the image-detection criterion is currently verified. Check off the remaining criteria after recording the corresponding test or demo evidence.
