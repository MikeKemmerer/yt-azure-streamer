#!/usr/bin/env python3
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch


sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location(
    "streamer_control", Path(__file__).resolve().parents[1] / "services/streamer/streamer-control.py"
)
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


class StorageTests(unittest.TestCase):
    def test_recursive_playlist_and_resume_distinguish_equal_basenames(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            etc, run, overlays, video_dir = (root / name for name in ("etc", "run", "overlays", "media"))
            for path in (etc, run, overlays, video_dir):
                path.mkdir()
            (etc / "mode").write_text("local")
            for folder in ("2025", "2026's sermons"):
                media = video_dir / folder / "Sermon.mp4"
                media.parent.mkdir()
                media.write_bytes(b"fixture")
            (root / "outside.mp4").write_bytes(b"outside")
            (video_dir / "link.mp4").symlink_to(root / "outside.mp4")
            (video_dir / "alias").symlink_to(video_dir / "2025", target_is_directory=True)
            inactive = subprocess.CompletedProcess([], 0, stdout="inactive\n")
            with patch.object(control, "LOCAL_MEDIA_ROOTS", (root,)), \
                    patch.object(control.subprocess, "run", return_value=inactive):
                with self.assertRaisesRegex(ValueError, "No recordings"):
                    control.select_storage(etc, run, "local", str(video_dir), "legacy")
                config = control.select_storage(etc, run, "local", str(video_dir), "legacy",
                                                include_subdirectories=True)
            self.assertFalse(control.recursive_library({**config, "source": "blob"}))
            actor = control.Controller(run, etc, overlays)
            first, second = "2026's sermons/Sermon.mp4", "2025/Sermon.mp4"
            playlist_config = actor.library / "playlist-config.json"
            playlist = actor.library / "playlist.txt"
            control.atomic_json(playlist_config, {"videos": [
                {"file": "../outside.mp4"}, {"file": "alias/Sermon.mp4"},
                {"file": first, "title": "New title"}, {"file": second, "title": "Old title"},
            ]})
            script = Path(__file__).resolve().parents[1] / "scripts/generate-playlist.sh"
            subprocess.run(["bash", str(script), "--recursive", str(video_dir), str(playlist), str(playlist_config)],
                           capture_output=True, check=True, timeout=10)
            state = actor.init(0, os.getpid(), str(video_dir))
            self.assertEqual(list(actor.saved()), [str(video_dir / first), str(video_dir / second)])
            self.assertEqual(set(actor.available(state)), {first, second})
            self.assertIn("Old title", (overlays / "streamer-upnext.txt").read_text())
            generation = actor.prepare()
            self.assertTrue(actor.checkpoint({"elapsed": 16, "generation": generation, "at": time.time()}))
            self.assertEqual(control.read_json(actor.resume_file)["file"], first)
            resumed = actor.init(1, os.getpid(), str(video_dir))
            self.assertEqual(resumed["current"]["file"], str(video_dir / first))
            self.assertEqual(resumed["current"]["offsetSeconds"], 14)

    def test_backup_order_and_no_automatic_failback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            primary = {"id": "legacy", "source": "local", "directory": "/mnt/internal"}
            usb = {"id": "a" * 64, "source": "local", "directory": "/mnt/usb"}
            azure = {"id": "b" * 64, "source": "blob", "directory": "/mnt/yt-blob"}
            config = {**primary, "primary": primary, "backups": [usb, azure]}
            with patch.object(control, "probe_library", side_effect=["unavailable", "ready"]) as probe:
                active = control.recover_storage(root, root, config)
            self.assertEqual(active["id"], usb["id"])
            self.assertEqual([call.args[2] for call in probe.call_args_list], [primary["id"], usb["id"]])
            with patch.object(control, "probe_library", return_value="ready") as probe:
                self.assertEqual(control.recover_storage(root, root, active), active)
            probe.assert_called_once_with(root, root, usb["id"], None)
            (root / "streamer-stop-after-current").touch()
            with patch.object(control, "probe_library", return_value="unavailable") as probe:
                with self.assertRaisesRegex(ValueError, "operator stop"):
                    control.recover_storage(root, root, active)
            probe.assert_called_once_with(root, root, usb["id"], None)
            (root / "streamer-stop-after-current").unlink()
            with patch.object(control, "probe_library", side_effect=["unavailable", "ready"]) as probe:
                active = control.recover_storage(root, root, active)
            self.assertEqual(active["id"], azure["id"])
            self.assertEqual([call.args[2] for call in probe.call_args_list], [usb["id"], azure["id"]])
            with patch.object(control, "probe_library", return_value="unavailable") as probe:
                with self.assertRaisesRegex(ValueError, "no later backup"):
                    control.recover_storage(root, root, active)
            self.assertEqual(control.read_json(root / control.STORAGE_OUTAGE)["id"], azure["id"])
            probe.assert_called_once_with(root, root, azure["id"], None)

    def test_switching_keeps_each_directory_playlist_bookmark_and_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            etc, run, overlays, blob, local = (root / name for name in ("etc", "run", "overlays", "blob", "disk"))
            for path in (etc, run, overlays, blob, local):
                path.mkdir()
            (etc / "mode").write_text("local")
            (etc / "local.conf").write_text(f"VIDEO_DIR={blob}\nBLOB_VIDEO_DIR={blob}\n")
            for media in (blob, local):
                (media / "same.mp4").write_bytes(b"same size")
            actor = control.Controller(run, etc, overlays)

            def seed(state_dir, media, position, title):
                (state_dir / "playlist.txt").write_text(f"file '{media / 'same.mp4'}'\n")
                (state_dir / "playlist-config.json").write_text(json.dumps({"videos": [{"file": "same.mp4", "title": title}]}))
                (state_dir / "playlist-state.json").write_text(json.dumps({"file": str(media / "same.mp4")}))
                control.atomic_json(state_dir / "playback-resume.json", {
                    "version": 1, "file": "same.mp4", "position": position, "duration": 120,
                    "size": 9, "videoDir": str(media), "ordinary": True,
                })

            seed(etc, blob, 42, "Blob title")
            def mount(path):
                return (str(blob), "fuse.blobfuse2", "blobfuse2") if path == blob else (str(local), "ext4", "/dev/sdb1")

            inactive = subprocess.CompletedProcess([], 0, stdout="inactive\n")
            with patch.object(control, "LOCAL_MEDIA_ROOTS", (root,)), patch.object(control, "media_mount", side_effect=mount), \
                    patch.object(control.subprocess, "run", return_value=inactive):
                self.assertEqual(actor.init(0, os.getpid(), str(blob))["current"]["offsetSeconds"], 40)
                config = control.select_storage(etc, run, "local", str(local), "legacy")
                local_state = control.library_state_dir(etc, config)
                self.assertFalse((local_state / "playback-resume.json").exists(), "identical basenames cannot share checkpoints")
                seed(local_state, local, 22, "Local title")
                restored = control.Controller(run, etc, overlays)
                self.assertEqual(restored.init(0, os.getpid(), str(local))["current"]["offsetSeconds"], 20)
                self.assertEqual(restored.saved(), [str(local / "same.mp4")])
                with patch.object(control, "media_mount", return_value=("/", "ext4", "/dev/sda1")):
                    with self.assertRaisesRegex(ValueError, "drive"):
                        restored.next(completed=True)
                with self.assertRaisesRegex(RuntimeError, "changed"):
                    control.select_storage(etc, run, "blob", None, "legacy")
                control.select_storage(etc, run, "blob", None, config["id"])
                restored = control.Controller(run, etc, overlays)
                self.assertEqual(restored.init(0, os.getpid(), str(blob))["current"]["offsetSeconds"], 40)
                self.assertEqual(restored.saved(), [str(blob / "same.mp4")])
                self.assertEqual(control.select_storage(etc, run, "local", str(local), "legacy")["id"], config["id"])
                self.assertIn("Local title", (local_state / "playlist-config.json").read_text())
                self.assertIn("Blob title", (etc / "playlist-config.json").read_text())
                self.assertEqual(json.loads((local_state / "playlist-state.json").read_text())["file"], str(local / "same.mp4"))
                self.assertEqual(json.loads((etc / "playlist-state.json").read_text())["file"], str(blob / "same.mp4"))

    def test_storage_changes_reject_live_and_missing_or_unsafe_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "mode").write_text("local")
            for state in ("active", "activating", "deactivating", "failed", "inactive"):
                with self.subTest(state=state), patch.object(control.subprocess, "run",
                        return_value=subprocess.CompletedProcess([], 0, stdout=state)):
                    error = RuntimeError if state != "inactive" else ValueError
                    with self.assertRaises(error):
                        control.select_storage(root, root, "local", "/etc", "legacy")
                    self.assertFalse((root / control.STORAGE_CONFIG).exists())
            unavailable = root / "not-mounted"
            unavailable.mkdir()
            with patch.object(control, "LOCAL_MEDIA_ROOTS", (root,)), \
                    patch.object(control.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout="inactive")), \
                    patch.object(control, "media_mount", return_value=("/", "ext4", "/dev/sda1")):
                with self.assertRaisesRegex(ValueError, "No recordings"):
                    control.select_storage(root, root, "local", str(unavailable), "legacy")
            self.assertFalse((root / control.STORAGE_CONFIG).exists())


class QueueTests(unittest.TestCase):
    def test_automatic_display_title_cleanup(self):
        for value, expected in (
            ("2020-10-04 - October 4, 2020 - Love Beyond Fairness.mp4", "October 4, 2020 - Love Beyond Fairness"),
            ("2020-10-04_Title.MP4.mp4", "Title"),
            ("  Custom title.mp4  ", "Custom title"),
            ("October 4, 2020 - Love Beyond Fairness.mp4", "October 4, 2020 - Love Beyond Fairness"),
            ("Love in 2020-10-04.mp4", "Love in 2020-10-04"),
            ("Faith.mp4 and life.mp4", "Faith.mp4 and life"),
        ):
            self.assertEqual(control.display_title(value), expected)
        (self.actor.etc / "playlist-config.json").write_text(json.dumps({
            "videos": [{"file": "B.mp4", "title": "2020-10-04 - Love Beyond Fairness.mp4"}]
        }))
        self.actor.overlay(self.state)
        for name in ("streamer-upnext.txt", "streamer-upnext-portrait.txt"):
            self.assertEqual((self.actor.overlays / name).read_text(), "Up Next: Love Beyond Fairness")

    def test_portrait_titles_use_three_lines_without_losing_words(self):
        title = "January 4, 2025 - Repentance is the Beginning, Middle, and End to a Christian Way of Life"
        wrapped = control.wrap_overlay(title, 40, 3)
        self.assertEqual(len(wrapped.splitlines()), 3)
        self.assertEqual(" ".join(wrapped.splitlines()), title)
        self.assertLess(max(map(len, wrapped.splitlines())), 40)
        self.assertEqual(control.wrap_overlay("Short sermon", 40, 3), "Short sermon")
        self.assertEqual(control.wrap_overlay("A title that takes two lines", 40, 3), "A title that takes two lines")
        self.assertEqual(control.wrap_overlay("X" * 90, 40, 3).splitlines(), ["X" * 30] * 3)
        (self.actor.etc / "playlist-config.json").write_text(json.dumps({
            "videos": [{"file": "B.mp4", "title": title}]
        }))
        self.actor.overlay(self.state)
        portrait = (self.actor.overlays / "streamer-upnext-portrait.txt").read_text()
        landscape = (self.actor.overlays / "streamer-upnext.txt").read_text()
        self.assertEqual(len(portrait.splitlines()), 3)
        self.assertLessEqual(len(landscape.splitlines()), 2)
        self.assertEqual(" ".join(portrait.splitlines()), "Up Next: " + title)
        for shorter, expected_lines in (
            ("A concise sermon title", 1),
            ("February 16, 2025 - The Parable of the Prodigal Son", 2),
        ):
            (self.actor.etc / "playlist-config.json").write_text(json.dumps({
                "videos": [{"file": "B.mp4", "title": shorter}]
            }))
            self.actor.overlay(self.state)
            actual = (self.actor.overlays / "streamer-upnext-portrait.txt").read_text()
            self.assertEqual(len(actual.splitlines()), expected_lines)
            self.assertEqual(" ".join(actual.splitlines()), "Up Next: " + shorter)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        for name in ("run", "etc", "media", "overlays"):
            (root / name).mkdir()
        self.media = root / "media"
        self.files = [str(self.media / f"{name}.mp4") for name in "ABCD"]
        for filename in self.files:
            Path(filename).touch()
        (root / "etc/playlist.txt").write_text(
            "".join(f"file '{filename}'\n" for filename in self.files)
        )
        self.actor = control.Controller(root / "run", root / "etc", root / "overlays")
        self.state = self.actor.init(0, os.getpid(), str(self.media))
        self.available = self.actor.available(self.state)

    def command(self, operation, **values):
        return {
            "id": f"action-{len(self.state['actions'])}",
            "session": self.state["session"], "revision": self.state["revision"],
            "operation": operation, **values,
        }

    def apply(self, operation, **values):
        self.state, interrupted = control.apply_command(
            self.state, self.command(operation, **values), self.available, self.files
        )
        return interrupted

    def upcoming(self):
        return [Path(item["file"]).name for item in self.state["upcoming"]]

    def test_prefetch_warms_only_one_on_air_successor_without_editing_queue(self):
        self.state["current"]["onAir"] = True
        self.actor.save(self.state)
        Path(self.files[1]).write_bytes(b"sample video")
        existing_open = Path.open
        warmed = []

        def record_open(path, *args, **kwargs):
            if path.parent == self.media:
                warmed.append(path.name)
            return existing_open(path, *args, **kwargs)

        with patch.object(Path, "open", record_open), patch.object(control.os, "nice"), \
                patch.object(control, "probe_media", return_value=45):
            before = self.actor.state_file.read_bytes()
            self.actor.prefetch()
            self.assertEqual(warmed, ["B.mp4"])
            self.assertEqual(self.actor.state_file.read_bytes(), before)
            self.assertEqual(control.read_json(self.actor.prefetch_file)["duration"], 45)

            with patch.object(control, "PREFETCH_MAX_BYTES", 1):
                self.actor.prefetch()
            self.assertEqual(warmed, ["B.mp4"], "an oversized source must not be opened")

            self.state["interrupt"] = {"file": self.files[3]}
            self.actor.save(self.state)
            self.actor.prefetch()
            self.assertEqual(warmed, ["B.mp4"], "a pending interrupt takes precedence")

    def test_prefetched_inventory_removes_boundary_scan_but_checks_changes_and_deletions(self):
        self.state["current"]["onAir"] = True
        self.actor.save(self.state)
        with patch.object(control.os, "nice"):
            self.actor.prefetch()
        with patch.object(self.actor, "available", side_effect=AssertionError("unexpected boundary scan")):
            self.assertEqual(self.actor.next(completed=True)["current"]["file"], self.files[1])

        self.assertIsNone(self.actor.prefetched_inventory(control.read_json(self.actor.state_file)))
        self.actor.save(self.state)
        Path(self.files[1]).unlink()
        with patch.object(self.actor, "available", wraps=self.actor.available) as scan:
            self.assertEqual(self.actor.next(completed=True)["current"]["file"], self.files[2])
            scan.assert_called_once()

    def test_locked_queue_rejects_replacement_and_unlocks_on_new_generation(self):
        self.actor.lock_next()
        locked = control.read_json(self.actor.state_file)
        for operation, values in (("replace", {"files": []}), ("next", {"file": "C.mp4"}),
                                  ("now", {"file": "C.mp4"}), ("skip", {})):
            self.state = control.read_json(self.actor.state_file)
            control.atomic_json(self.actor.request_file, self.command(operation, **values))
            self.assertFalse(self.actor.command())
            after = control.read_json(self.actor.state_file)
            self.assertIn("locked", after["actions"][-1]["error"])
            self.assertEqual(after["revision"], locked["revision"])
            self.assertEqual(after["upcoming"], locked["upcoming"])
        self.actor.next(completed=True)
        self.actor.prepare()
        self.state = control.read_json(self.actor.state_file)
        self.assertNotIn("nextLocked", self.state)
        control.atomic_json(self.actor.request_file, self.command("replace", files=["D.mp4"]))
        self.actor.command()
        self.assertEqual(control.read_json(self.actor.state_file)["upcoming"][0]["file"], self.files[3])

    def test_locked_plan_pins_interstitial_but_rejects_replaced_media(self):
        interstitials = self.media.parent / "interstitials"
        interstitials.mkdir()
        welcome = interstitials / "Welcome-portrait.mp4"
        welcome.touch()
        self.actor.interstitial_dir = interstitials
        self.state["interstitialAnchor"] = time.monotonic() - 57
        for replaced in (False, True):
            with self.subTest(replaced=replaced):
                if welcome.exists():
                    welcome.unlink()
                welcome.touch()
                self.actor.save(self.state)
                self.actor.lock_next()
                config = self.actor.etc / "interstitials.json"
                control.atomic_json(config, {"enabled": True, "intervalMinutes": 1, "clips": ["Welcome"]})
                folder = self.actor.run / str(replaced)
                folder.mkdir()
                plan = folder / "plan.json"
                with patch.object(control, "probe_media", return_value=2):
                    before = self.actor.state_file.read_bytes()
                    predicted = self.actor.next(completed=True, profiles=("portrait",), plan_path=plan, ends_in=5)
                    self.assertEqual(predicted["current"]["file"], str(welcome))
                    self.assertEqual(self.actor.state_file.read_bytes(), before)
                    control.atomic_json(config, {"enabled": False})
                    if replaced:
                        welcome.write_bytes(b"replacement clip")
                    actual = self.actor.next(completed=True, profiles=("portrait",), plan_path=plan)
                self.assertEqual((folder / "accepted").exists(), not replaced)
                self.assertEqual(actual["current"]["file"], self.files[1] if replaced else str(welcome))

    def test_locked_refill_keeps_its_first_clip_when_saved_order_changes(self):
        state = self.actor.init(3, os.getpid(), str(self.media))
        state["upcoming"] = []
        self.actor.save(state)
        self.actor.lock_next()
        plan = self.actor.run / "plan.json"
        predicted = self.actor.next(completed=True, plan_path=plan, ends_in=5)
        first = predicted["current"]["file"]
        (self.actor.etc / "playlist.txt").write_text(f"file '{self.files[0]}'\nfile '{self.files[2]}'\n")
        actual = self.actor.next(completed=True, plan_path=plan)
        self.assertTrue((self.actor.run / "accepted").exists())
        self.assertEqual(actual["current"]["file"], first)
        self.assertEqual([item["file"] for item in actual["upcoming"]], [self.files[0], self.files[2]])

    def next(self):
        self.state = control.advance(self.state, self.files, set(self.files))
        return Path(self.state["current"]["file"]).name

    def checkpoint(self, elapsed=45, offset=0, ordinary=True):
        state = control.read_json(self.actor.state_file)
        state["current"].update(offsetSeconds=offset, ordinary=ordinary)
        self.actor.save(state)
        generation = self.actor.prepare()
        control.atomic_json(self.actor.run / "streamer-now.json", {
            "file": state["current"]["file"], "duration": 120,
        })
        sample = {"generation": generation, "elapsed": elapsed, "at": time.time(), "end": False}
        control.atomic_json(self.actor.progress_file, sample)
        self.assertTrue(self.actor.checkpoint())
        return sample

    def test_persistent_resume_restores_video_and_saved_rotation_after_reboot(self):
        self.actor.init(2, os.getpid(), str(self.media))
        self.checkpoint()
        bookmark = self.actor.etc / "playlist-state.json"
        bookmark.write_text('{"last_file":"A.mp4","last_index":0}')
        for filename in self.actor.run.iterdir():
            filename.unlink()
        restarted = self.actor.init(1, os.getpid(), str(self.media))
        self.assertEqual(restarted["current"]["file"], self.files[2])
        self.assertEqual(restarted["current"]["offsetSeconds"], 43)
        self.assertEqual([item["file"] for item in restarted["upcoming"]],
                         [self.files[3], self.files[0], self.files[1]])
        self.assertEqual(json.loads(bookmark.read_text())["last_file"], "A.mp4")

    def test_encoder_failure_is_retained_until_a_retry_goes_on_air(self):
        self.actor.init(0, os.getpid(), str(self.media))
        generation = self.actor.prepare()
        self.actor.encoder_failed(234)
        retry = self.actor.prepare()
        self.assertEqual(control.read_json(self.actor.state_file)["current"]["encoderExitStatus"], 234)
        control.atomic_json(self.actor.onair_file, {"generation": generation})
        self.actor.confirm()
        self.assertEqual(control.read_json(self.actor.state_file)["current"]["encoderExitStatus"], 234)
        control.atomic_json(self.actor.onair_file, {"generation": retry})
        self.actor.confirm()
        self.assertNotIn("encoderExitStatus", control.read_json(self.actor.state_file)["current"])

    def test_resumed_request_does_not_change_ordinary_bookmark_or_repeat_request(self):
        self.actor.init(3, os.getpid(), str(self.media))
        self.checkpoint(ordinary=False)
        restarted = self.actor.init(1, os.getpid(), str(self.media))
        self.assertFalse(restarted["current"]["ordinary"])
        self.assertEqual(restarted["current"]["file"], self.files[3])
        self.assertEqual([item["file"] for item in restarted["upcoming"]],
                         [self.files[1], self.files[2], self.files[0]])

    def test_resume_rejects_bad_positions_media_and_directory(self):
        self.checkpoint()
        original = control.read_json(self.actor.resume_file)
        for changes in (
            {"position": -1}, {"position": float("nan")}, {"position": float("inf")},
            {"position": True}, {"position": "45"}, {"position": 120},
            {"file": "../A.mp4"}, {"file": "missing.mp4"}, {"size": 1},
            {"videoDir": "/different/storage"}, {"duration": float("nan")},
            {"ordinary": "true"}, {"version": 99},
        ):
            with self.subTest(changes=changes):
                control.atomic_json(self.actor.resume_file, {**original, **changes})
                self.assertIsNone(self.actor.resume(str(self.media)))
        for content in ("not json", "[]", "null", '{"file":{}}'):
            self.actor.resume_file.write_text(content)
            self.assertIsNone(self.actor.resume(str(self.media)))
        control.atomic_json(self.actor.resume_file, original)
        (self.actor.etc / "playlist.txt").write_text(
            "".join(f"file '{filename}'\n" for filename in self.files[1:]))
        restarted = self.actor.init(0, os.getpid(), str(self.media))
        self.assertEqual(restarted["current"]["file"], self.files[1])
        self.assertNotIn("offsetSeconds", restarted["current"])

    def test_controlled_checkpoint_accumulates_seek_offset_and_retries(self):
        sample = self.checkpoint(elapsed=15, offset=30)
        self.assertEqual(self.actor.offset(), 43)
        self.assertFalse(self.actor.checkpoint(sample),
                         "old elapsed time must not be added to a newly selected seek offset")
        generation = self.actor.prepare()
        next_sample = {**sample, "generation": generation, "elapsed": 10, "at": time.time()}
        self.assertTrue(self.actor.checkpoint(next_sample))
        self.assertEqual(control.read_json(self.actor.resume_file)["position"], 53)
        self.assertFalse(self.actor.checkpoint({**next_sample, "elapsed": 8}))
        restarted = self.actor.init(0, os.getpid(), str(self.media))
        self.assertEqual(restarted["current"]["offsetSeconds"], 51)

    def test_completion_and_intentional_interrupts_cannot_resurrect_checkpoint(self):
        for operation in ("skip", "now", "complete"):
            with self.subTest(operation=operation):
                self.state = self.actor.init(0, os.getpid(), str(self.media))
                sample = self.checkpoint()
                if operation == "complete":
                    self.actor.discard_resume()
                else:
                    self.state = control.read_json(self.actor.state_file)
                    command = self.command(operation, **({"file": "D.mp4"} if operation == "now" else {}))
                    control.atomic_json(self.actor.request_file, command)
                    self.assertTrue(self.actor.command())
                self.assertFalse(self.actor.resume_file.exists())
                self.assertFalse(self.actor.checkpoint(sample))
                self.assertFalse(self.actor.resume_file.exists())

    def test_interstitial_gap_choice(self):
        for remaining, duration, expected in (
            (10, 21, True), (10, 19, False), (10, 20, False),
            (10, 0, False), (0, 0, True), (-4, 25, True),
        ):
            with self.subTest(remaining=remaining, duration=duration):
                self.assertEqual(control.interstitial_due(remaining, duration), expected)

    def test_interstitial_rotation_preserves_order_and_restarts_cadence(self):
        self.actor.interstitial_dir = self.media.parent / "interstitials"
        control.atomic_json(self.actor.etc / "interstitials.json", {
            "enabled": True, "intervalMinutes": 1, "clips": ["Second", "First"],
        })

        def duration(filename, deadline, profile=None):
            return 3 if profile else 25

        def boundary(elapsed, completed=True):
            with patch.object(control.time, "monotonic", return_value=elapsed):
                return self.actor.next(completed, ("landscape", "portrait"))

        with patch.object(control, "probe_media", side_effect=duration):
            with patch.object(control.time, "monotonic", return_value=0):
                self.actor.launched(os.getpid())
            sample = self.checkpoint()
            self.actor.complete(True)
            state = boundary(50)
            self.assertEqual(state["current"]["interstitial"], "Second")
            self.assertEqual(Path(state["current"]["secondInput"]).name, "Second-portrait.mp4")
            self.assertEqual([item["file"] for item in state["upcoming"]], self.files[1:])
            generation = self.actor.prepare()
            self.assertEqual(self.actor.offset(), 0)
            self.assertFalse(self.actor.checkpoint({**sample, "generation": generation}))
            self.assertFalse(self.actor.resume_file.exists())
            with patch.object(control.time, "monotonic", return_value=52):
                self.actor.launched(os.getpid())
                self.actor.complete(True)
            self.assertEqual(boundary(55)["current"]["file"], self.files[1])
            self.assertEqual(boundary(90)["current"]["file"], self.files[2])
            state = boundary(110)
            self.assertEqual(state["current"]["interstitial"], "First")
            self.actor.complete(False)
            self.assertEqual(boundary(111, completed=False)["current"]["file"], self.files[3])
            state = boundary(116)
            self.assertEqual(state["current"]["interstitial"], "Second")
            self.assertEqual(state["upcoming"][0]["file"], self.files[0])

        self.actor.init(0, os.getpid(), str(self.media))
        with patch.object(control, "probe_media") as probe:
            self.assertEqual(boundary(200)["current"]["file"], self.files[1])
            probe.assert_not_called()

    def test_interstitial_unavailable_and_explicit_empty_do_not_block_recordings(self):
        control.atomic_json(self.actor.etc / "interstitials.json", {
            "enabled": True, "intervalMinutes": 1, "clips": ["Unavailable", "Playable"],
        })
        self.state["interstitialAnchor"] = time.monotonic() - 70
        self.actor.save(self.state)
        with patch.object(control, "probe_media", side_effect=lambda file, *_: 5 if "Playable" in file else 0):
            state = self.actor.next(True, ("portrait",))
            self.assertEqual(Path(state["current"]["file"]).name, "Playable-portrait.mp4")
            self.assertEqual(state["current"]["secondInput"], "")
        self.assertEqual(self.actor.next(False, ("portrait",))["current"]["file"], self.files[1])
        with patch.object(control, "probe_media", return_value=0):
            self.assertEqual(self.actor.next(True, ("portrait",))["current"]["file"], self.files[2])
        for operation, values in (("now", {"file": "D.mp4"}), ("replace", {"files": []})):
            self.state = self.actor.init(0, os.getpid(), str(self.media))
            self.state["interstitialAnchor"] = time.monotonic() - 70
            self.apply(operation, **values)
            self.actor.save(self.state)
            with patch.object(control, "probe_media") as probe:
                state = self.actor.next(True, ("portrait",))
                if operation == "now":
                    self.assertEqual(state["current"]["file"], self.files[3])
                else:
                    self.assertTrue(state["stopped"])
                    self.assertTrue((self.actor.run / "streamer-queue-hold").exists())
                probe.assert_not_called()

    def test_interstitial_inventory_only_includes_named_regular_renditions(self):
        directory = self.media.parent / "interstitials"
        directory.mkdir()
        for name in ("Welcome-landscape.mp4", "Welcome-portrait.mp4", "Only one-portrait.mp4",
                     "not-paired.mp4", ".hidden-landscape.mp4", "partial-landscape.mp4.uploading"):
            (directory / name).touch()
        (directory / "folder-landscape.mp4").mkdir()
        (directory / "link-portrait.mp4").symlink_to(self.files[0])
        self.assertEqual(control.interstitial_library(directory), [
            {"name": "Only one", "profiles": ["portrait"]},
            {"name": "Welcome", "profiles": ["landscape", "portrait"]},
        ])
        self.assertIsNone(control.interstitial_library(directory, require_mount=True))

    def test_encoder_end_and_stale_samples_do_not_erase_restart_position(self):
        sample = self.checkpoint()
        for changes in (
            {"end": True}, {"generation": "old"}, {"at": time.time() - 11},
            {"elapsed": float("inf")}, {"elapsed": float("nan")},
        ):
            with self.subTest(changes=changes):
                self.assertFalse(self.actor.checkpoint({**sample, **changes}))
                self.assertEqual(control.read_json(self.actor.resume_file)["position"], 45)
        self.actor.resume_file.write_text("[]")
        self.assertTrue(self.actor.checkpoint(sample))

    def test_play_now_returns_to_ordinary_queue_without_duplicate(self):
        self.assertTrue(self.apply("now", file="D.mp4"))
        self.assertEqual(self.upcoming(), ["B.mp4", "C.mp4"])
        self.assertEqual([self.next(), self.next(), self.next()], ["D.mp4", "B.mp4", "C.mp4"])
        self.assertTrue(self.state["current"]["ordinary"])
        self.assertEqual(self.next(), "A.mp4")

    def test_next_moves_existing_and_preserves_current(self):
        self.assertFalse(self.apply("next", file="D.mp4"))
        self.assertEqual(self.upcoming(), ["D.mp4", "B.mp4", "C.mp4"])
        self.assertEqual(self.state["current"]["file"], self.files[0])
        self.assertEqual(self.next(), "D.mp4")
        self.assertFalse(self.state["current"]["ordinary"], "Queue Next is a temporary request, not a rotation bookmark")
        self.assertEqual(self.next(), "B.mp4")

    def test_bookmarked_rotation_refills_at_the_original_cycle_anchor(self):
        self.state = self.actor.init(2, os.getpid(), str(self.media))
        self.assertEqual([self.next() for _ in range(4)], ["D.mp4", "A.mp4", "B.mp4", "C.mp4"])

    def test_clear_is_not_natural_exhaustion(self):
        self.apply("replace", files=[])
        self.next()
        self.assertTrue(self.state["stopped"])
        state = self.actor.init(3, os.getpid(), str(self.media))
        state["upcoming"] = []
        state = control.advance(state, self.files, set(self.files))
        self.assertEqual(state["current"]["file"], self.files[3])
        self.assertFalse(state["stopped"])

    def test_reset_cancels_pending_empty(self):
        self.apply("replace", files=[])
        self.apply("reset")
        self.assertFalse(self.state["explicitEmpty"])
        self.assertEqual(self.upcoming(), ["B.mp4", "C.mp4", "D.mp4"])

    def test_unavailable_media_does_not_create_operator_stop_hold(self):
        for filename in self.files:
            Path(filename).unlink()
        state = self.actor.next()
        self.assertTrue(state["stopped"])
        self.assertFalse(state["explicitEmpty"])
        self.assertFalse((self.actor.run / "streamer-queue-hold").exists())

    def test_conflicts_duplicates_current_and_unavailable(self):
        for values in (
            {"session": "old"}, {"revision": 0},
            {"files": ["B.mp4", "B.mp4"]}, {"files": ["A.mp4"]},
            {"files": ["../B.mp4"]}, {"files": [[]]},
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                control.apply_command(
                    self.state, {**self.command("replace", files=["B.mp4"]), **values},
                    self.available, self.files,
                )

    def test_repeated_request_does_not_interrupt_twice(self):
        command = self.command("now", file="D.mp4")
        self.state, _ = control.apply_command(self.state, command, self.available, self.files)
        original = json.dumps(self.state)
        self.state, interrupted = control.apply_command(self.state, command, self.available, self.files)
        self.assertFalse(interrupted)
        self.assertEqual(json.dumps(self.state), original)
        with self.assertRaises(ValueError):
            control.apply_command(
                self.state, self.command("now", file="B.mp4"), self.available, self.files
            )

    def test_concat_single_quote_paths_are_preserved(self):
        filename = str(self.media / "Bob's sermon.mp4")
        Path(filename).touch()
        escaped = filename.replace("'", "'\\''")
        (self.actor.etc / "playlist.txt").write_text(f"file '{escaped}'\n")
        self.assertEqual(self.actor.saved(), [filename])

    def test_reset_during_one_off_excludes_current_request(self):
        self.apply("now", file="D.mp4")
        self.next()
        self.apply("reset")
        self.assertEqual(self.upcoming(), ["A.mp4", "B.mp4", "C.mp4"])

    def test_missing_requested_video_is_rejected_not_acknowledged_on_wrong_video(self):
        self.apply("now", file="D.mp4")
        self.state = control.advance(self.state, self.files, set(self.files[:-1]))
        self.assertEqual(Path(self.state["current"]["file"]).name, "B.mp4")
        self.assertEqual(self.state["actions"][-1]["status"], "rejected")

    def test_mailbox_ack_and_generation_match(self):
        control.atomic_json(self.actor.request_file, self.command("now", file="D.mp4"))
        self.assertTrue(self.actor.command())
        self.assertFalse(self.actor.request_file.exists())
        self.actor.next()
        self.actor.launched(os.getpid(), os.getpid())
        generation = self.actor.prepare()
        current = control.read_json(self.actor.state_file)["current"]
        self.assertFalse(any(key in current for key in ("encoderPid", "encoderStart", "telemetryPid", "telemetryStart")),
                         "preparing a retry must invalidate previous process identities")
        control.atomic_json(self.actor.onair_file, {"generation": "previous"})
        self.actor.confirm()
        self.assertEqual(control.read_json(self.actor.state_file)["actions"][-1]["status"], "starting")
        control.atomic_json(self.actor.onair_file, {"generation": generation})
        self.actor.confirm()
        self.assertEqual(control.read_json(self.actor.state_file)["actions"][-1]["status"], "applied")

    def test_restart_discards_queue_edits_without_writing_bookmark(self):
        self.apply("replace", files=["D.mp4"])
        self.actor.save(self.state)
        restored = self.actor.init(1, os.getpid(), str(self.media))
        self.assertEqual(restored["current"]["file"], self.files[1])
        self.assertNotEqual(restored["session"], self.state["session"])
        self.assertEqual(restored["actions"], [])
        self.assertFalse((self.actor.etc / "playlist-state.json").exists())

    def test_bad_mailbox_and_pending_stop_do_not_interrupt(self):
        self.actor.request_file.write_text("not json")
        self.assertFalse(self.actor.command())
        control.atomic_json(self.actor.request_file, self.command("now", file="D.mp4"))
        (self.actor.run / "streamer-stop-after-current").touch()
        self.assertFalse(self.actor.command())
        self.assertEqual(control.read_json(self.actor.state_file)["actions"][-1]["status"], "rejected")

    def test_invalid_optional_titles_do_not_block_queue_application(self):
        cases = [(None, "C"), (42, "C"), ({"invalid": "collection"}, "C"), ([
            {"file": [], "title": "invalid filename"},
            {"file": "C.mp4", "title": {"invalid": "title"}},
        ], "C"), ([{"file": "C.mp4", "title": "\ud800"}], "?")]
        for videos, title in cases:
            with self.subTest(videos=videos):
                control.atomic_json(self.actor.etc / "playlist-config.json", {"videos": videos})
                self.state = self.actor.init(0, os.getpid(), str(self.media))
                control.atomic_json(self.actor.request_file, self.command("replace", files=["C.mp4"]))
                self.assertFalse(self.actor.command())
                self.assertFalse(self.actor.request_file.exists())
                self.assertEqual(control.read_json(self.actor.state_file)["actions"][-1]["status"], "applied")
                self.assertEqual((self.actor.overlays / "streamer-upnext.txt").read_text(), f"Up Next: {title}")


if __name__ == "__main__":
    unittest.main()
