#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
WORK_DIR=$(mktemp -d)
REQUESTER=""
cleanup() {
  if [[ -n "$REQUESTER" ]]; then kill -TERM "$REQUESTER" 2>/dev/null || true; fi
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT
mkdir -p "$WORK_DIR"/{bin,etc/secrets,run,overlays,media,interstitials,out}

make_video() {
  local output="$1" color="$2" dimensions="$3" rate="$4" duration="$5"
  ffmpeg -nostdin -loglevel error -f lavfi -i "color=$color:s=$dimensions:r=$rate:d=$duration" \
    -f lavfi -i "sine=r=44100:d=$duration" -c:v libx264 -threads 1 -c:a aac "$output"
}

# After a three-second recording, the next boundary is farther past one minute
# than the current gap is before it. This exercises early insertion in real time.
make_video "$WORK_DIR/media/A.mp4" green 160x90 30 3
ffmpeg -nostdin -loglevel error -f lavfi -i color=green:s=160x90:r=1:d=124 \
  -c:v libx264 -threads 1 "$WORK_DIR/media/B.mp4"
make_video "$WORK_DIR/interstitials/Welcome-landscape.mp4" red 160x90 30 3
make_video "$WORK_DIR/interstitials/Welcome-portrait.mp4" blue 90x160 30 3

printf '%s\n' local > "$WORK_DIR/etc/mode"
printf 'VIDEO_DIR=%s/media\n' "$WORK_DIR" > "$WORK_DIR/etc/local.conf"
printf '%s\n' land.flv > "$WORK_DIR/etc/secrets/youtube-stream-key"
printf '%s\n' port.flv > "$WORK_DIR/etc/secrets/youtube-stream-key-portrait"
printf '%s\n' '{"streams":{"landscape":{"max_resolution":"144p"},"portrait":{"max_resolution":"144p"}}}' > "$WORK_DIR/etc/schedule.json"
printf '%s\n' '{"enabled":true,"intervalMinutes":1,"clips":["Missing","Welcome"]}' > "$WORK_DIR/etc/interstitials.json"
touch "$WORK_DIR/run/streamer-active-landscape" "$WORK_DIR/run/streamer-active-portrait"
cp "$ROOT_DIR/services/streamer/streamer-control.py" "$WORK_DIR/bin/"
sed "s@/etc/yt@$WORK_DIR/etc@g" "$ROOT_DIR/scripts/generate-playlist.sh" > "$WORK_DIR/bin/generate-playlist.sh"
sed -e "s@/etc/yt@$WORK_DIR/etc@g" -e "s@/run/streamer-@$WORK_DIR/run/streamer-@g" \
    -e "s@/tmp/streamer-@$WORK_DIR/overlays/streamer-@g" \
    -e "s@/opt/yt/web/frontend@$WORK_DIR/out@g" -e "s@/usr/local/bin@$WORK_DIR/bin@g" \
    -e "s@rtmp://a.rtmp.youtube.com/live2/@$WORK_DIR/out/@g" \
    -e '/^CONTROL_COMMAND=/s/)$/ --run "$WORK_DIR\/run" --etc "$WORK_DIR\/etc" --overlays "$WORK_DIR\/overlays" --interstitial-dir "$WORK_DIR\/interstitials")/' \
    "$ROOT_DIR/services/streamer/streamer.sh" > "$WORK_DIR/streamer.sh"

ffmpeg() {
  local segment=B arg
  local -a arguments=()
  for arg; do
    case "$arg" in
      "$WORK_DIR/interstitials/"*.mp4) segment=clip ;;
      "$WORK_DIR/media/A.mp4") segment=A ;;
      "$WORK_DIR/out/"*.flv) arg="$WORK_DIR/out/$segment-${arg##*/}" ;;
    esac
    arguments+=("$arg")
  done
  exec ffmpeg -nostdin -loglevel error -filter_complex_threads 1 "${arguments[@]}"
}
systemctl() { [[ "$*" == 'stop --no-block streamer.service' ]]; }
export -f ffmpeg systemctl
export WORK_DIR YT_PREVIEW_FPS=1

python3 - "$WORK_DIR" <<'PY' &
import json
import os
import sys
import time
from pathlib import Path

root = Path(sys.argv[1])
state_path = root / "run/streamer-control-state.json"
deadline = time.monotonic() + 25

def on_air(name):
    while time.monotonic() < deadline:
        if state_path.exists():
            state = json.loads(state_path.read_text())
            if Path(state["current"]["file"]).name == name and state["current"].get("onAir"):
                return state
        time.sleep(0.05)
    raise AssertionError(f"{name} never came on air")

on_air("A.mp4")
state = on_air("Welcome-landscape.mp4")
assert [Path(item["file"]).name for item in state["upcoming"]] == ["B.mp4"]
assert state["current"]["interstitial"] == "Welcome"
bookmark = root / "etc/playlist-state.json"
assert Path(json.loads(bookmark.read_text())["file"]).name == "A.mp4"
assert not (root / "etc/playback-resume.json").exists()
state = on_air("B.mp4")
assert Path(json.loads(bookmark.read_text())["file"]).name == "A.mp4"
command = {"session": state["session"], "revision": state["revision"], "id": "clear",
           "operation": "replace", "files": []}
temporary = root / "run/request.tmp"
temporary.write_text(json.dumps(command))
os.replace(temporary, root / "run/streamer-control-request.json")
while time.monotonic() < deadline:
    if json.loads(state_path.read_text())["explicitEmpty"]:
        (root / "run/streamer-skip").touch()
        break
    time.sleep(0.05)
else:
    raise AssertionError("Queue clear was not acknowledged")
PY
REQUESTER=$!
timeout --kill-after=3s 30s bash "$WORK_DIR/streamer.sh"
wait "$REQUESTER"
REQUESTER=""
[[ -f "$WORK_DIR/run/streamer-queue-hold" ]]

python3 - "$WORK_DIR/out" <<'PY'
import json
import subprocess
import sys
from pathlib import Path

directory = Path(sys.argv[1])
for name, dimensions, channel in (
    ("A-land.flv", (160, 90), 1),
    ("clip-land.flv", (160, 90), 0),
    ("clip-port.flv", (144, 256), 2),
):
    path = directory / name
    data = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-count_frames", "-show_streams", "-of", "json", str(path),
    ]))
    video = next(stream for stream in data["streams"] if stream["codec_type"] == "video")
    audio = next(stream for stream in data["streams"] if stream["codec_type"] == "audio")
    assert (video["width"], video["height"]) == dimensions, video
    assert abs(int(video["nb_read_frames"]) - 90) <= 1, video
    assert audio["sample_rate"] == "44100", audio
    pixel = subprocess.check_output([
        "ffmpeg", "-v", "error", "-ss", "1", "-i", str(path),
        "-vf", "crop=2:2,scale=1:1,format=rgb24", "-frames:v", "1", "-f", "rawvideo", "-",
    ])
    assert pixel[channel] > 100 and sum(pixel) - pixel[channel] < 30, (name, pixel)
print("Interstitial played at the earlier gap on both outputs; recording frames and queue were preserved.")
PY
