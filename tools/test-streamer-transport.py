#!/usr/bin/env python3
"""Exercise the beta player through a real, single-connection RTMP receiver."""

import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
STREAMER = ROOT / "services/streamer"


def make_clip(path, color, size, seconds=3, rate=30, audio=True, audio_seconds=None, tail_at=None):
    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"color={color}:s={size}:r={rate}:d={seconds}",
         *(["-f", "lavfi", "-i", f"sine=r=44100:d={audio_seconds or seconds}", "-c:a", "aac"] if audio else []),
         *(["-vf", f"drawbox=color=white:t=fill:enable='gte(t,{tail_at})'"] if tail_at is not None else []),
         "-c:v", "libx264", "-threads", "1", "-color_range", "tv", "-colorspace", "bt709",
         "-color_trc", "bt709", "-color_primaries", "bt709", str(path)],
        check=True, timeout=12,
    )


def listen_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def ready(ports):
    table = Path("/proc/net/tcp").read_text().splitlines()[1:]
    listeners = {int(line.split()[1].split(":")[1], 16) for line in table if line.split()[3] == "0A"}
    return set(ports).issubset(listeners)


class ContinuousTests(unittest.TestCase):
    def test_slow_connected_encoder_recovers_without_expiring_publisher(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "source.flv"
            make_clip(input_path, "green", "64x64", seconds=2)
            source = input_path.read_bytes()
            port = listen_port()
            url = f"rtmp://127.0.0.1:{port}/onair/test"
            observed = root / "received.flv"
            local = root / "portrait.sock"
            done = local.with_suffix(".done")

            def wait_for(predicate, seconds=10):
                deadline = time.monotonic() + seconds
                while not predicate():
                    self.assertLess(time.monotonic(), deadline, "Expected transport state did not arrive")
                    time.sleep(0.05)

            def stop(process):
                if process.poll() is not None:
                    return
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)

            receiver = subprocess.Popen(
                ["ffmpeg", "-nostdin", "-v", "error", "-listen", "1", "-timeout", "20",
                 "-probesize", "32768", "-analyzeduration", "100000", "-i", url,
                 "-c", "copy", "-flush_packets", "1", str(observed)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            self.addCleanup(stop, receiver)
            wait_for(lambda: ready([port]))
            transport = subprocess.Popen(
                ["python3", str(STREAMER / "streamer-transport.py"), "--socket", str(local),
                 "--profile", "portrait", "--size", "64x64", "--bitrate", "400k",
                 "--bufsize", "800k", "--audio-bitrate", "96k"],
                env={**os.environ, "YT_RTMP_TARGET": url},
                stdout=subprocess.DEVNULL,
            )
            self.addCleanup(stop, transport)
            wait_for(local.is_socket)
            try:
                with socket.socket(socket.AF_UNIX) as producer:
                    producer.connect(str(local))
                    producer.sendall(source)
                wait_for(done.is_file)
                wait_for(lambda: observed.exists() and observed.stat().st_size > 0)
                done.unlink()
                with socket.socket(socket.AF_UNIX) as late:
                    late.connect(str(local))
                    late.sendall(source[:13])
                    time.sleep(2)
                    size = observed.stat().st_size
                    # Longer than the failed beta's 90-second publisher and 8-second input limits.
                    time.sleep(91)
                    self.assertGreater(observed.stat().st_size, size, "The connected slow source starved RTMP")
                    self.assertIsNone(receiver.poll(), "RTMP disconnected while awaiting the source")
                    late.sendall(source[13:])
                wait_for(done.is_file)
                self.assertIsNone(receiver.poll())
            finally:
                stop(transport)
                stop(receiver)

    def test_slow_transition_keeps_both_publishers_connected(self):
        self.exercise(portrait_only=False, delay=True)

    def test_prepared_portrait_clips_cut_directly_without_a_card(self):
        self.exercise(portrait_only=True, delay=False)

    def test_recording_source_loss_keeps_the_rtmp_connection(self):
        self.exercise(portrait_only=True, delay=False, failover="boundary")

    def test_mid_clip_mount_loss_does_not_bookmark_the_interrupted_recording(self):
        self.exercise(portrait_only=True, delay=False, failover="mid-clip")

    def exercise(self, portrait_only, delay, failover=None):
        mid_clip = failover == "mid-clip"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("bin", "etc/secrets", "run", "overlays", "media", "interstitials", "out"):
                (root / name).mkdir(parents=True)
            for name in ("streamer-control.py", "streamer-transport.py"):
                (root / "bin" / name).write_bytes((STREAMER / name).read_bytes())
            # Prefetch and the four-second lock must fire on different loop iterations.
            primary_seconds = 24.6 if mid_clip else 12.6
            make_clip(root / "media/A.mp4", "green", "160x90", seconds=primary_seconds,
                      audio_seconds=primary_seconds - 1.4, tail_at=primary_seconds - 2)
            make_clip(root / "media/B.mp4", "red" if mid_clip else "green", "160x90", seconds=6, rate=1, audio=False)
            make_clip(root / "interstitials/Welcome-landscape.mp4", "red", "160x90")
            make_clip(root / "interstitials/Welcome-portrait.mp4", "blue", "90x160")
            (root / "etc/mode").write_text("local\n")
            library = root / "etc"
            if portrait_only:
                # The selected local library must work with the old Blob path unavailable.
                directory = str(root / "media")
                mount, fs_type, source = subprocess.check_output(
                    ["findmnt", "--noheadings", "--raw", "--target", directory,
                     "--output", "TARGET,FSTYPE,SOURCE"], text=True, timeout=5,
                ).strip().split()
                library_id = "a" * 64
                library = root / "etc/recording-libraries" / library_id
                library.mkdir(parents=True)
                (root / "etc/local.conf").write_text(f"VIDEO_DIR={root}/offline-blob\n")
                config = {
                    "version": 1, "id": library_id, "source": "local", "directory": directory,
                    "localDirectory": directory, "legacyDirectory": str(root / "offline-blob"),
                    "blobDirectory": str(root / "offline-blob"), "mount": mount, "fsType": fs_type,
                    "mountSource": source,
                }
                if failover:
                    backup_id = "b" * 64
                    backup = root / "backup"
                    backup.mkdir()
                    (root / "etc/recording-libraries" / backup_id).mkdir()
                    (root / "media/B.mp4").replace(backup / "B.mp4")
                    primary = {key: config[key] for key in ("id", "source", "directory", "mount", "fsType", "mountSource")}
                    config.update(primary=primary, backups=[{**primary, "id": backup_id, "directory": str(backup)}])
                else:
                    nested = root / "media/Series 2026"
                    nested.mkdir()
                    (root / "media/B.mp4").replace(nested / "B.mp4")
                    config["includeSubdirectories"] = True
                (root / "etc/recording-storage.json").write_text(json.dumps(config))
            else:
                (root / "etc/local.conf").write_text(f"VIDEO_DIR={root}/media\n")
            (root / "etc/secrets/youtube-stream-key").write_text("land\n")
            (root / "etc/secrets/youtube-stream-key-portrait").write_text("port\n")
            (root / "etc/schedule.json").write_text(json.dumps({
                "streams": {profile: {"max_resolution": "144p"} for profile in ("landscape", "portrait")},
            }))
            (root / "etc/interstitials.json").write_text('{"enabled":true,"intervalMinutes":1,"clips":["Welcome"]}')
            for profile in (("portrait",) if portrait_only else ("landscape", "portrait")):
                (root / "run" / f"streamer-active-{profile}").touch()
            playlist = ((ROOT / "scripts/generate-playlist.sh").read_text().replace("/etc/yt", str(root / "etc"))
                        .replace("/usr/local/bin", str(root / "bin")))
            (root / "bin/generate-playlist.sh").write_text(playlist)
            land, port = listen_port(), listen_port()
            while port == land:
                port = listen_port()
            source = (STREAMER / "streamer.sh").read_text()
            for start, dest in (
                ("/etc/yt", root / "etc"), ("/run/streamer-", root / "run/streamer-"),
                ("/tmp/streamer-", root / "overlays/streamer-"), ("/opt/yt/web/frontend", root / "out"),
                ("/usr/local/bin", root / "bin"),
                ("rtmp://a.rtmp.youtube.com/live2/${LANDSCAPE_KEY}", f"rtmp://127.0.0.1:{land}/onair/${{LANDSCAPE_KEY}}"),
                ("rtmp://a.rtmp.youtube.com/live2/${PORTRAIT_KEY}", f"rtmp://127.0.0.1:{port}/onair/${{PORTRAIT_KEY}}"),
                ('CONTROL_COMMAND=(python3 "$CONTROL_HELPER")',
                 f'CONTROL_COMMAND=(python3 "$CONTROL_HELPER" --run "{root}/run" --etc "{root}/etc" '
                 f'--overlays "{root}/overlays" --interstitial-dir "{root}/interstitials")'),
                ('if playback_control lock-next; then',
                 f'if [[ "$VIDEO" == "{root}/media/A.mp4" ]]; then\n'
                 '  python3 -c \'import json,sys; p=sys.argv[1]; d=json.load(open(p)); '
                 'd["interstitialAnchor"]-=60; open(p,"w").write(json.dumps(d))\' '
                 f'"{root}/run/streamer-control-state.json"\n'
                 'fi\nif playback_control lock-next; then'),
                ('ffmpeg -y "${INPUT_FLAGS[@]}"',
                 'ffmpeg -nostdin -loglevel error -filter_complex_threads 1 -y "${INPUT_FLAGS[@]}"'),
            ):
                source = source.replace(str(start), str(dest))
            if delay:
                marker = "# Adopt playlist changes only after the current video finishes."
                source = source.replace(marker, marker + f'\n  if [[ "$VIDEO" == "{root}/media/A.mp4" ]]; then\n'
                                        f'    touch "{root}/run/slow-boundary"; sleep 4\n  fi')
            if failover == "boundary":
                marker = "# Adopt playlist changes only after the current video finishes."
                source = source.replace(marker, marker + f'\n  if [[ "$VIDEO" == "{root}/media/A.mp4" ]]; then\n'
                                        f'    mv "{root}/media" "{root}/offline-primary"\n  fi')
            (root / "streamer.sh").write_text(source)
            processes = []
            with (root / "log").open("w+") as log:
                try:
                    receivers = []
                    targets = [(port, "port")] if portrait_only else [(land, "land"), (port, "port")]
                    for index, name in targets:
                        proc = subprocess.Popen(
                            ["ffmpeg", "-nostdin", "-v", "error", "-listen", "1", "-timeout", "30",
                             "-probesize", "32768", "-analyzeduration", "100000",
                             "-i", f"rtmp://127.0.0.1:{index}/onair/{name}", "-c", "copy", "-flush_packets", "1", "-f", "flv",
                             str(root / f"{name}.flv")], stdout=log, stderr=log,
                        )
                        receivers.append(proc)
                        processes.append(proc)
                    deadline = time.monotonic() + 5
                    while not ready([index for index, _ in targets]):
                        self.assertLess(time.monotonic(), deadline, "RTMP test sinks never listened")
                        time.sleep(0.05)
                    player = subprocess.Popen(
                        ["bash", "-c", 'systemctl() { [[ "$*" == "stop --no-block streamer.service" ]]; }; '
                         'export -f systemctl; exec bash "$1"', "bash", str(root / "streamer.sh")],
                        env={**os.environ, "YT_CONTINUOUS_RTMP": "1", "YT_PREVIEW_FPS": "1",
                             "YT_NEXT_CLIP_LOCK_SECONDS": "4"},
                        stdout=log, stderr=log,
                    )
                    processes.append(player)
                    deadline = time.monotonic() + 36
                    state_path = root / "run/streamer-control-state.json"

                    def wait_state(predicate):
                        while time.monotonic() < deadline and player.poll() is None:
                            if state_path.exists():
                                state = json.loads(state_path.read_text())
                                if predicate(state):
                                    return state
                            time.sleep(0.05)
                        log.seek(0)
                        self.fail(log.read())

                    if mid_clip:
                        wait_state(lambda s: Path(s["current"]["file"]).name == "A.mp4" and s["current"].get("onAir"))
                        (root / "media").rename(root / "offline-primary")
                    else:
                        warmed = wait_state(lambda _: (root / "run/streamer-prefetched-inventory.json").exists())
                        self.assertFalse(warmed.get("nextLocked"), "File prefetch should finish before the later queue lock")
                        state = wait_state(lambda s: s.get("nextLocked"))
                        self.assertEqual(Path(state["current"]["file"]).name, "A.mp4")
                        command = {"session": state["session"], "revision": state["revision"], "id": "clear",
                                   "operation": "replace", "files": []}
                        tmp_request = root / "run/request.tmp"
                        tmp_request.write_text(json.dumps(command))
                        tmp_request.replace(root / "run/streamer-control-request.json")
                        rejected = wait_state(lambda s: any(action["id"] == "clear" and action["status"] == "rejected"
                                                             for action in s["actions"]))
                        self.assertFalse(rejected["explicitEmpty"])
                    if delay:
                        wait_state(lambda _: (root / "run/slow-boundary").exists())
                        time.sleep(1.7)
                        sizes = [(root / f"{name}.flv").stat().st_size for _, name in targets]
                        time.sleep(1)
                        self.assertTrue(all((root / f"{name}.flv").stat().st_size > size
                                            for (_, name), size in zip(targets, sizes)),
                                        "RTMP stopped sending while selection was blocked")
                    welcome = "Welcome-portrait.mp4" if portrait_only else "Welcome-landscape.mp4"
                    if not failover:
                        wait_state(lambda s: Path(s["current"]["file"]).name == welcome
                                   and s["current"].get("onAir"))
                    on_air = wait_state(lambda s: Path(s["current"]["file"]).name == "B.mp4"
                                        and s["current"].get("onAir"))
                    if portrait_only and not failover:
                        self.assertEqual(on_air["current"]["file"], str(nested / "B.mp4"))
                    if failover:
                        active = json.loads((root / "etc/recording-storage.json").read_text())
                        self.assertEqual(active["directory"], str(backup))
                        self.assertEqual(active["primary"]["directory"], str(root / "media"))
                        self.assertGreater(active["failedOverAt"], 0)
                    for filename in ("stream-preview-portrait.jpg",) if portrait_only else (
                        "stream-preview.jpg", "stream-preview-portrait.jpg"
                    ):
                        preview = root / "out" / filename
                        wait_state(lambda _: preview.exists() and preview.stat().st_size > 0)
                        image = json.loads(subprocess.check_output([
                            "ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=codec_name,color_range", "-of", "json", str(preview),
                        ], timeout=5))
                        self.assertEqual(image["streams"], [{"codec_name": "mjpeg", "color_range": "pc"}])
                    if mid_clip:
                        self.assertFalse((library / "playlist-state.json").exists(), "Interrupted clip was marked complete")
                    else:
                        bookmark = json.loads((library / "playlist-state.json").read_text())
                        self.assertEqual(Path(bookmark["file"]).name, "A.mp4")
                    if portrait_only:
                        self.assertFalse((root / "etc/playlist-state.json").exists(), "local playback changed the Blob bookmark")
                    self.assertTrue(all(proc.poll() is None for proc in receivers), "A boundary disconnected RTMP")
                    (root / "run/streamer-stop-after-current").touch()
                    try:
                        status = player.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        log.seek(0)
                        self.fail(log.read())
                    self.assertEqual(status, 0)
                    for proc in receivers:
                        proc.wait(timeout=10)
                    self.assertTrue((root / "run/streamer-manual-stop").exists())
                    self.assertFalse(list((root / "run").glob("streamer-rtmp.*")), "Transport leaked past Stop")
                    log.seek(0)
                    output = log.read()
                    if failover:
                        self.assertIn("using local backup", output)
                    else:
                        self.assertIn("Interstitial: Welcome (prepared)", output)
                        self.assertIn("Streaming: B.mp4 (prepared)", output)
                finally:
                    for proc in reversed(processes):
                        if proc.poll() is None:
                            proc.terminate()
                            try:
                                proc.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                proc.kill()
                                proc.wait(timeout=5)

            for name, dimensions, color in (
                ("land", (256, 144), "red"), ("port", (144, 256), "blue"),
            ):
                if name == "land" and portrait_only:
                    continue
                path = root / f"{name}.flv"
                data = json.loads(subprocess.check_output(
                    ["ffprobe", "-v", "error", "-show_streams", "-show_packets", "-of", "json", str(path)], timeout=12,
                ))
                video, audio = (next(s for s in data["streams"] if s["codec_type"] == kind)
                                for kind in ("video", "audio"))
                self.assertEqual((video["width"], video["height"]), dimensions)
                self.assertEqual((audio["sample_rate"], audio["channels"]), ("44100", 2))
                for stream in (video, audio):
                    stamps = [int(packet["dts"]) for packet in data["packets"] if packet["stream_index"] == stream["index"]]
                    self.assertGreater(len(stamps), 160 if mid_clip else 250)
                    gaps = [(a, b) for a, b in zip(stamps, stamps[1:]) if not 0 < b - a < (150 if delay else 85)]
                    if mid_clip and stream is audio:
                        # Killing the encoder can interrupt loudnorm's buffered audio, unlike a natural EOF.
                        self.assertLessEqual(len(gaps), 1)
                        self.assertTrue(all(0 < b - a < 3500 for a, b in gaps), f"Unbounded audio gap: {gaps}")
                    else:
                        self.assertFalse(gaps, f"{name} {stream['codec_type']} has timestamp gaps: {gaps[:20]}")
                pixels = subprocess.check_output(
                    ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path), "-vf",
                     "crop=2:2:iw/2:ih*5/8,scale=1:1,format=rgb24,setpts=N/30/TB",
                     "-fps_mode", "passthrough", "-f", "rawvideo", "-"], timeout=12,
                )
                colors = ["dark" if max(rgb) < 32 else "white" if min(rgb) > 170
                          else ("red", "green", "blue")[rgb.index(max(rgb))]
                          for i in range(0, len(pixels), 3) if (rgb := pixels[i:i+3])]
                runs = []
                for frame in colors:
                    if not runs or runs[-1][0] != frame:
                        runs.append([frame, 0])
                    runs[-1][1] += 1
                if runs[-1][0] == "dark":
                    self.assertLessEqual(runs.pop()[1], 30)
                if delay:
                    self.assertEqual([run[0] for run in runs], ["green", "white", "dark", color, "green"], f"{name}: {runs}")
                    self.assertGreaterEqual(runs.pop(2)[1], 60, "Missing filler during the delayed handoff")
                if failover:
                    runs = [run for run in runs if run[0] != "dark"]
                if mid_clip:
                    self.assertEqual(runs[-1], ["red", 180], f"{name}: backup recording did not play in full")
                    self.assertGreater(runs[0][1], 0)
                    self.assertEqual(runs[0][0], "green")
                    self.assertLess(sum(count for _, count in runs[:-1]), round(primary_seconds * 30))
                    continue
                interstitial = [] if failover else [[color, 90]]
                self.assertEqual(runs, [["green", 318], ["white", 60], *interstitial, ["green", 180]],
                                 f"{name}: a prepared cut showed a card or lost frames")


if __name__ == "__main__":
    unittest.main()
