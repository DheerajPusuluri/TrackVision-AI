import json
from pathlib import Path

from backend.models import Camera


CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "cameras.json"


class CameraManager:
    def __init__(self):
        self.cameras: dict[str, Camera] = {}
        self.load_cameras()

    def load_cameras(self):
        with open(CONFIG_PATH, "r", encoding="utf-8") as file:
            camera_data = json.load(file)

        self.cameras = {
            item["camera_id"]: Camera(**item)
            for item in camera_data
        }

    def get_all_cameras(self):
        return list(self.cameras.values())

    def get_camera(self, camera_id: str):
        return self.cameras.get(camera_id)

    def update_status(self, camera_id: str, status: str):
        camera = self.cameras.get(camera_id)
        if camera:
            camera.status = status
        return camera


camera_manager = CameraManager()
