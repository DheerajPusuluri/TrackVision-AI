import json
import threading
from pathlib import Path

from backend.models import Camera


CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "cameras.json"


class CameraManager:
    def __init__(self):
        self.cameras: dict[str, Camera] = {}
        self._lock = threading.RLock()
        self.load_cameras()

    def load_cameras(self):
        with open(CONFIG_PATH, "r", encoding="utf-8") as file:
            camera_data = json.load(file)

        with self._lock:
            self.cameras = {
                item["camera_id"]: Camera(**item)
                for item in camera_data
            }

    def get_all_cameras(self):
        with self._lock:
            return [camera.model_copy(deep=True) for camera in self.cameras.values()]

    def get_camera(self, camera_id: str):
        with self._lock:
            camera = self.cameras.get(camera_id)
            return camera.model_copy(deep=True) if camera else None

    def create_or_update(
        self,
        camera_id: str | None,
        name: str,
        location: str,
        input_type: str,
    ) -> Camera:
        with self._lock:
            if camera_id is None:
                index = 1
                while f"CAM_{index:02d}" in self.cameras:
                    index += 1
                camera_id = f"CAM_{index:02d}"
            elif camera_id not in self.cameras:
                raise KeyError(f"Unknown camera_id: {camera_id}")

            camera = Camera(
                camera_id=camera_id,
                name=name,
                location=location,
                status="starting",
                input_type=input_type,
            )
            self.cameras[camera_id] = camera
            return camera.model_copy(deep=True)

    def update_status(
        self,
        camera_id: str,
        status: str,
        error: str | None = None,
    ) -> Camera | None:
        with self._lock:
            camera = self.cameras.get(camera_id)
            if camera:
                camera.status = status
                camera.error = error
                return camera.model_copy(deep=True)
            return None

    def mark_unconfigured(self, camera_id: str) -> Camera | None:
        with self._lock:
            camera = self.cameras.get(camera_id)
            if camera:
                camera.status = "offline"
                camera.input_type = "unconfigured"
                camera.error = None
                return camera.model_copy(deep=True)
            return None


camera_manager = CameraManager()
