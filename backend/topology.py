CAMERA_CONNECTIONS = {
    "CAM_01": ["CAM_02"],
    "CAM_02": ["CAM_01", "CAM_03"],
    "CAM_03": ["CAM_02", "CAM_04"],
    "CAM_04": ["CAM_03"],
}


def get_connected_cameras(camera_id: str):
    return CAMERA_CONNECTIONS.get(camera_id, [])


def are_cameras_connected(source_camera: str, target_camera: str):
    return target_camera in get_connected_cameras(source_camera)
