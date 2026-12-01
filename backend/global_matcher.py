from backend.topology import are_cameras_connected


class GlobalMatcher:
    def find_candidate(self, source_camera: str, target_camera: str):
        if are_cameras_connected(source_camera, target_camera):
            return {
                "status": "candidate",
                "source_camera": source_camera,
                "target_camera": target_camera,
                "reason": "camera_topology"
            }

        return {
            "status": "unresolved",
            "source_camera": source_camera,
            "target_camera": target_camera,
            "reason": "cameras_not_connected"
        }


global_matcher = GlobalMatcher()
