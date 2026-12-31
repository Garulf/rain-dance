#!/usr/bin/env bash
set -euo pipefail

container=$(docker run --detach --rm --read-only --cap-drop ALL "$1")
trap 'docker stop "$container" >/dev/null' EXIT
docker exec -i "$container" python - <<'PY'
import json
import time
from urllib.request import Request, urlopen

base = "http://127.0.0.1:8080"
for attempt in range(60):
    try:
        with urlopen(base + "/api/health", timeout=3) as response:
            assert json.load(response)["status"] == "ok"
        break
    except OSError:
        if attempt == 59:
            raise
        time.sleep(1)
assert b"Rain Dance" in urlopen(base, timeout=5).read()
storm = dict(start=dict(x=.25, y=.72), end=dict(x=.75, y=.28), speed=30,
             volume=50, rain=75, thunder=60, wind=35, repeat=False, position=.5, sleep=3)
request = Request(base + "/api/play", data=json.dumps({"storm": storm}).encode(),
                  headers={"Content-Type": "application/json"})
for extension, magic in [("mp3", b"\xff"), ("flac", b"fLaC")]:
    stream = json.load(urlopen(request, timeout=5))["id"]
    data = urlopen(f"{base}/stream/{stream}.{extension}", timeout=10).read()
    assert data.startswith(magic) and len(data) > 16000
    print(f"Health, UI and {len(data)} bytes of {extension.upper()} audio verified")
PY
