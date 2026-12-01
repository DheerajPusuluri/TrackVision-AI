import argparse

import cv2

from ai_engine.detector import PersonDetector
from ai_engine.visualizer import draw_detections


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Detect people in an image and save an annotated copy."
    )
    parser.add_argument("image_path", help="Path to a sample image")
    parser.add_argument(
        "--output",
        default="output.jpg",
        help="Output image path (default: output.jpg)",
    )
    args = parser.parse_args()

    image = cv2.imread(args.image_path)
    if image is None:
        raise SystemExit(f"Could not read image: {args.image_path}")

    detections = PersonDetector().detect(image)
    annotated_image = draw_detections(image, detections)
    if not cv2.imwrite(args.output, annotated_image):
        raise OSError(f"Could not save annotated image: {args.output}")

    print(f"Found {len(detections)} people; saved annotated image to {args.output}")


if __name__ == "__main__":
    main()
