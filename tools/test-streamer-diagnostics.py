#!/usr/bin/env python3
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
HELPER = Path(__file__).resolve().parents[1] / "services/streamer/streamer-diagnostics.py"
spec = importlib.util.spec_from_file_location("diagnostics", HELPER)
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


class DiagnosticsTests(unittest.TestCase):
    def test_expiry_is_sanitized_and_has_warning_boundaries(self):
        now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc).timestamp()
        for days, severity in ((90, "ok"), (30, "warn"), (7, "error"), (-1, "error")):
            expires = dt.datetime.fromtimestamp(now + days * 86400, dt.timezone.utc).isoformat().replace("+00:00", "Z")
            result = d.expiry_info(f"azstorage:\n  mode: sas\n  sas: 'sig=never-export-this&se={expires}'", now)
            self.assertEqual(result["severity"], severity)
            self.assertEqual(result["days_remaining"], days)
            self.assertNotIn("never-export-this", json.dumps(result))
            json_result = d.expiry_info(json.dumps({"azstorage": {
                "mode": "sas", "sas": f"sig=never-export-this&se={expires}"}}), now)
            self.assertEqual(json_result, result)
            self.assertNotIn("never-export-this", json.dumps(json_result))
        self.assertEqual(d.expiry_info("mode: msi", now)["severity"], "ok")
        self.assertEqual(d.expiry_info("auth-type: msi", now)["mode"], "msi")
        self.assertEqual(d.expiry_info("mode: sas\nsas: sig=private", now)["severity"], "unknown")
        self.assertEqual(d.expiry_info("mode: sas\nsas: se=invalid&sig=private", now)["severity"], "unknown")

    def test_probe_uses_metadata_without_opening_media(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sample = root / "sample.mp4"
            sample.write_bytes(b"media" * 2000)
            (root / "playlist-config.json").write_text(json.dumps({"videos": [{"file": sample.name, "enabled": True}]}))
            original_open = Path.open

            def no_media_open(path, *args, **kwargs):
                if path == sample:
                    self.fail("An automatic check must not open a media file")
                return original_open(path, *args, **kwargs)

            with patch.object(Path, "open", no_media_open), patch.object(d.os, "open",
                    side_effect=AssertionError("An automatic check must not open a media descriptor")):
                result = d.storage_probe(root, root, str(root))
                interstitial = d.storage_probe(root, root, str(root), interstitial=True)
            self.assertEqual(interstitial["severity"], "ok")
            self.assertNotIn("read_bytes", interstitial)
            self.assertEqual(result["severity"], "ok")
            self.assertEqual(result["available_count"], 1)
            self.assertEqual(result["saved_enabled_count"], 1)
            self.assertEqual(result["total_bytes"], 10000)
            self.assertFalse(result["remote_roundtrip_verified"])
            self.assertEqual((root / "sample.mp4").stat().st_size, 10000)
            with (root / "streamer-diagnostics-storage.lock").open("a") as lock:
                d.fcntl.flock(lock, d.fcntl.LOCK_EX | d.fcntl.LOCK_NB)
                self.assertEqual(d.storage_probe(root, root, str(root))["severity"], "unknown")

    def test_nonregular_entries_and_malformed_playlist_are_safe(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "directory.mp4").mkdir()
            (root / "link.mp4").symlink_to(root / "directory.mp4")
            os.mkfifo(root / "pipe.mp4")
            self.assertEqual(d.storage_probe(root, root, directory)["available_count"], 0)
            (root / "valid.mp4").write_bytes(b"small")
            for config in ([], {"videos": None}, {"videos": "invalid"}):
                (root / "playlist-config.json").write_text(json.dumps(config))
                result = d.storage_probe(root, root, directory)
                self.assertEqual(result["severity"], "ok")
                self.assertEqual(result["available_count"], 1)
                self.assertEqual(result["total_bytes"], 5)

    def test_azure_template_auth_and_absent_mount(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "blobfuse2").mkdir()
            (root / "blobfuse2/blobfuse2.yaml").write_text("azstorage:\n  auth-type: msi\n")
            reply = subprocess.CompletedProcess([], 0, stdout="", stderr="")
            with patch.object(d.subprocess, "run", return_value=reply) as command:
                result = d.collect(root, root, directory, "azure")
            self.assertEqual(command.call_count, 1, "missing mount must not trigger a storage probe")
            self.assertEqual(result["auth"]["mode"], "msi")
            self.assertEqual(result["storage"]["severity"], "error")
            self.assertTrue(result["storage_mount"]["required"])

    def test_real_cli_collects_without_mutating_playback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "sample.mp4").write_bytes(b"fixture media")
            (root / "streamer-control-state.json").write_text('{"session":"preserve-me"}')
            reply = subprocess.run([sys.executable, str(HELPER), "--root", directory, "--run", directory,
                                    "--mode", "local", "--video-dir", directory],
                                   capture_output=True, text=True, timeout=8, check=True)
            result = json.loads(reply.stdout)
            self.assertEqual(result["storage"]["severity"], "ok")
            self.assertNotIn("read_bytes", result["storage"])
            self.assertEqual(result["storage"]["total_bytes"], 13)
            self.assertGreater(result["resources"]["uptime_seconds"], 0)
            self.assertGreater(result["resources"]["disk_total_bytes"], 0)
            self.assertEqual(result["auth"]["mode"], "not_applicable")
            self.assertEqual((root / "streamer-control-state.json").read_text(), '{"session":"preserve-me"}')

    def test_empty_library_and_storage_timeout_are_not_healthy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(d.storage_probe(root, root, directory)["severity"], "error")
            reply = subprocess.CompletedProcess([], 0, stdout="", stderr="")
            with patch.object(d.subprocess, "run", return_value=reply), patch.object(d.subprocess, "Popen") as worker:
                running = worker.return_value
                running.communicate.side_effect = subprocess.TimeoutExpired([], 3)
                result = d.collect(root, root, directory, "local")
                running.communicate.assert_called_once_with(timeout=3)
                running.kill.assert_called_once()
                running.wait.assert_not_called()
            self.assertEqual(result["storage"]["severity"], "unknown")
            self.assertIn("timed out", result["storage"]["reason"])
            self.assertIn("observed_at", result)

    def test_zero_byte_media_is_reported_from_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "empty.mp4").touch()
            for interstitial, severity in ((False, "error"), (True, "warn")):
                result = d.storage_probe(root, root, directory, interstitial)
                self.assertEqual(result["severity"], severity)
                self.assertTrue(result["reason"].endswith("is empty"))

    def test_recursive_storage_uses_relative_playlist_ids_and_only_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "series").mkdir()
            (root / "Sermon.mp4").write_bytes(b"root")
            (root / "series/Sermon.mp4").write_bytes(b"nested")
            (root / "link").symlink_to(root / "series", target_is_directory=True)
            playlist = root / "playlist-config.json"
            playlist.write_text('{"videos":[{"file":"series/Sermon.mp4","enabled":true}]}')
            self.assertEqual(d.storage_probe(root, root, directory)["available_count"], 1)
            result = d.storage_probe(root, root, directory, recursive=True)
            self.assertEqual(result["available_count"], 2)
            self.assertEqual(result["saved_enabled_count"], 1)
            self.assertEqual(result["total_bytes"], 10)
            self.assertNotIn("read_bytes", result)

    def test_selected_local_storage_does_not_depend_on_blob_auth(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "blobfuse2").mkdir()
            (root / "blobfuse2/onprem.yaml").write_text("azstorage:\n  mode: sas\n")
            recordings = root / "disk/sermons"
            recordings.mkdir(parents=True)
            (recordings / "local.mp4").write_bytes(b"fixture")
            library = root / "saved.json"
            library.write_text('{"videos":[{"file":"local.mp4","enabled":true}]}')
            with patch.object(d, "mounted_paths", return_value={str(root / "disk")}):
                result = d.collect(root, root, str(recordings), "local", playlist_config=library,
                                   recording_source="local", recording_mount=str(root / "disk"))
            self.assertEqual(result["auth"]["mode"], "not_applicable")
            self.assertEqual(result["storage"]["severity"], "ok")
            self.assertEqual(result["storage"]["saved_enabled_count"], 1)

    def test_interstitial_mount_warns_without_failing_recordings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recordings = root / "recordings"
            interstitials = root / "interstitials"
            for path in (recordings, interstitials, root / "blobfuse2"):
                path.mkdir()
            (recordings / "sermon.mp4").write_bytes(b"recording")
            reply = subprocess.CompletedProcess([], 0, stdout="", stderr="")
            with patch.object(d.subprocess, "run", return_value=reply), patch.object(d, "mounted_paths") as mounts:
                mounts.return_value = set()

                def collect():
                    return d.collect(root, root, str(recordings), "local", str(interstitials))

                self.assertNotIn("interstitials", collect())

                (root / "interstitials.json").write_text('{"enabled":true}')
                local = collect()
                self.assertEqual(local["interstitials"]["severity"], "warn")
                self.assertEqual(local["interstitials"]["mount"], {"mounted": False, "required": False})

                config = root / "blobfuse2/interstitials.yaml"
                config.write_text("azstorage:\n  sas: never-export")
                missing = collect()
                self.assertEqual(missing["storage"]["severity"], "ok")
                self.assertEqual(missing["interstitials"]["reason"], "Interstitial mount is absent")
                self.assertNotIn("never-export", json.dumps(missing))

                mounts.return_value = {str(interstitials)}
                (root / "interstitials.json").unlink()
                empty = collect()
                self.assertEqual(empty["interstitials"]["severity"], "ok")
                self.assertEqual(empty["interstitials"]["available_count"], 0)
                (interstitials / "welcome-landscape.mp4").write_bytes(b"interstitial" * 1000)
                (interstitials / "directory-portrait.mp4").mkdir()
                (interstitials / "link-portrait.mp4").symlink_to(interstitials / "welcome-landscape.mp4")
                with (root / "streamer-diagnostics-storage.lock").open("a") as lock:
                    d.fcntl.flock(lock, d.fcntl.LOCK_EX | d.fcntl.LOCK_NB)
                    healthy = collect()
                self.assertEqual(healthy["storage"]["severity"], "unknown", "recordings worker must respect its own lock")
                self.assertEqual(healthy["interstitials"]["severity"], "ok")
                self.assertEqual(healthy["interstitials"]["available_count"], 1)
                self.assertNotIn("read_bytes", healthy["interstitials"])
                self.assertEqual(healthy["interstitials"]["mount"], {"mounted": True, "required": True})


if __name__ == "__main__":
    unittest.main()
