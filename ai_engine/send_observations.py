
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

API_URL = "http://127.0.0.1:8000/api/observations"
OBSERVATIONS_FILE = Path("sample-videos/observations.json")


def send_observations():
    with OBSERVATIONS_FILE.open("r", encoding="utf-8") as file:
        observations = json.load(file)

    total = len(observations)
    successful = 0
    failed = 0

    print(f"Uploading {total} observations...")

    for index, observation in enumerate(observations, start=1):
        payload = json.dumps(observation).encode("utf-8")

        request = Request(
            API_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=10) as response:
                if response.status == 200:
                    successful += 1

        except (HTTPError, URLError, TimeoutError) as error:
            failed += 1
            print(f"Failed observation {index}: {error}")

        if index % 100 == 0:
            print(f"Progress: {index}/{total}")

    print("\nUpload completed!")
    print(f"Successful: {successful}")
    print(f"Failed: {failed}")


if __name__ == "__main__":
    send_observations()
