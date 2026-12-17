#!/usr/bin/env python3
"""Bounded read-only appliance probes; output never includes credentials."""

import argparse
import datetime as dt
import fcntl
import json
import math
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import time
from urllib.parse import parse_qs


INTERSTITIAL_DIR = "/mnt/interstitials"
RECORDING_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".ts", ".flv"}


def read_json(path, default=None):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def expiry_info(text, now):
    try:
        config = json.loads(text)
    except ValueError:
        config = None
    if isinstance(config, dict):
        storage = config.get("azstorage", {})
        storage = storage if isinstance(storage, dict) else {}
        mode = storage.get("mode", storage.get("auth-type", "unknown"))
        mode = mode.lower() if isinstance(mode, str) else "unknown"
        value = storage.get("sas", storage.get("sas_token"))
    else:
        mode = re.search(r"^\s*(?:mode|auth-type):\s*['\"]?([A-Za-z_]+)", text, re.M)
        mode = mode.group(1).lower() if mode else "unknown"
        match = re.search(r"^\s*(?:sas|sas_token):\s*(.*?)\s*$", text, re.M)
        value = match.group(1) if match else None
    if mode in {"msi", "azcli", "workloadidentity"}:
        return {"severity": "ok", "reason": "Managed authentication; no SAS expiry", "mode": mode}
    if mode in {"key", "accountkey"}:
        return {"severity": "ok", "reason": "Account-key authentication; no SAS expiry", "mode": mode}
    if not isinstance(value, str):
        return {"severity": "unknown", "reason": "Blob credential expiry unavailable", "mode": mode}
    try:
        value = value.strip("'\"").lstrip("?")
        expires = parse_qs(value)["se"][0]
        parsed = dt.datetime.fromisoformat(expires.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError()
        remaining = parsed.timestamp() - now
        days = math.floor(remaining / 86400)
        return {"severity": "error" if remaining <= 7 * 86400 else "warn" if remaining <= 30 * 86400 else "ok",
                "reason": "Blob SAS expired" if remaining <= 0 else "Blob SAS expiry",
                "mode": "sas", "expires_at": parsed.astimezone(dt.timezone.utc).isoformat(),
                "days_remaining": days}
    except (KeyError, ValueError, OverflowError):
        return {"severity": "unknown", "reason": "Blob SAS expiry is missing or invalid", "mode": "sas"}


def storage_probe(root, run, directory, interstitial=False, playlist_config=None, recursive=False):
    kind = "Interstitial" if interstitial else "Recording"
    failure = "warn" if interstitial else "error"
    extensions = {".mp4"} if interstitial else RECORDING_EXTENSIONS
    lock_name = "interstitials" if interstitial else "storage"
    # The worker retains this lock even if blocked in FUSE after its parent times out.
    with (run / f"streamer-diagnostics-{lock_name}.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"severity": "unknown", "reason": f"Previous {kind.lower()} storage probe has not finished"}
        files = {}
        if recursive and not interstitial:
            recording_entries = runpy.run_path(str(Path(__file__).with_name("streamer-control.py")))["recording_entries"]
            try:
                files = {name: entry.stat(follow_symlinks=False).st_size
                         for name, entry in recording_entries(directory, True)}
            except ValueError:
                return {"severity": "unknown", "reason": "Storage listing limit reached"}
        else:
            with os.scandir(directory) as entries:
                for index, item in enumerate(entries):
                    if index >= 10000:
                        return {"severity": "unknown", "reason": "Storage listing limit reached"}
                    if Path(item.name).suffix.lower() in extensions and item.is_file(follow_symlinks=False):
                        metadata = item.stat(follow_symlinks=False)
                        if stat.S_ISREG(metadata.st_mode):
                            files[item.name] = metadata.st_size
        if not files:
            if interstitial:
                return {"severity": "ok", "reason": "Interstitial storage is accessible; no MP4 files listed",
                        "available_count": 0}
            return {"severity": "error", "reason": "No recordings discovered", "available_count": 0, "total_bytes": 0}
        enabled = []
        if not interstitial:
            config = read_json(playlist_config or root / "playlist-config.json", {}) or {}
            videos = config.get("videos", []) if isinstance(config, dict) else []
            videos = videos if isinstance(videos, list) else []
            enabled = [item["file"] for item in videos
                       if isinstance(item, dict) and item.get("enabled", True) and item.get("file") in files]
        selected = enabled[0] if enabled else next(iter(files))
        # A media open can download the entire blob on a BlobFuse file-cache miss.
        if not files[selected]:
            return {"severity": failure, "reason": f"{kind} is empty", "available_count": len(files)}
        result = {"severity": "ok", "reason": f"{kind} metadata available; media contents not checked",
                  "available_count": len(files), "remote_roundtrip_verified": False}
        if not interstitial:
            result.update(saved_enabled_count=len(enabled), total_bytes=sum(files.values()),
                          selection_source="saved_playlist" if enabled else "directory_scan")
        return result


def mounted_paths():
    return {re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), line.split()[4])
            for line in Path("/proc/self/mountinfo").read_text().splitlines()}


def collect_storage(root, run, directory, interstitial=False, playlist_config=None, recursive=False):
    kind = "Interstitial" if interstitial else "Recording"
    option = "--interstitial-worker" if interstitial else "--storage-worker"
    try:
        command = [sys.executable, str(Path(__file__).resolve()), option,
                   "--root", str(root), "--run", str(run), "--video-dir", directory]
        if playlist_config:
            command.extend(("--playlist-config", str(playlist_config)))
        if recursive:
            command.append("--include-subdirectories")
        worker = subprocess.Popen(command,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try:
            output, _ = worker.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            # Do not wait on a worker stuck uninterruptibly in the mount.
            worker.kill()
            worker.stdout.close()
            worker.poll()
            return {"severity": "unknown", "reason": f"{kind} storage probe timed out"}
        if worker.returncode == 0:
            return json.loads(output)
    except (OSError, ValueError):
        pass
    return {"severity": "unknown", "reason": f"{kind} storage probe unavailable"}


def collect(root, run, directory, mode, interstitial_dir=INTERSTITIAL_DIR, *,
            playlist_config=None, recording_mount=None, recording_source=None, recursive=False):
    now = time.time()
    result = {"observed_at": now}
    units = ["streamer.service", "scheduler.service", "web-backend.service", "caddy.service"]
    if mode == "local":
        units.append("youtube-sync.timer")
    else:
        units.extend(["schedule-sync.timer", "mnt-blobfuse2.mount"])
    try:
        reply = subprocess.run(["systemctl", "show", *units, "--property=Id,ActiveState,NRestarts"],
                               capture_output=True, text=True, timeout=3)
        services = {}
        for block in reply.stdout.strip().split("\n\n"):
            values = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
            if values.get("Id") in units:
                services[values["Id"]] = {"state": values.get("ActiveState", "unknown"),
                                           "restarts": int(values.get("NRestarts", 0))}
        result["services"] = services
    except (OSError, ValueError, subprocess.TimeoutExpired):
        result["services"] = {}
    config_paths = [root / "blobfuse2/onprem.yaml", root / "blobfuse2/blobfuse2.yaml",
                    root / "blobfuse2.yaml", root / "blobfuse2/config.yaml"]
    blob_config = next((p for p in config_paths if p.exists()), None)
    if recording_source == "local":
        blob_config = None
    result["auth"] = {"severity": "ok" if mode == "local" and not blob_config else "unknown",
                      "reason": "No Blob configuration discovered", "mode": "not_applicable" if not blob_config else "unknown"}
    if blob_config:
        try:
            result["auth"] = expiry_info(blob_config.read_text(), now)
        except OSError:
            result["auth"] = {"severity": "unknown", "reason": "Blob credential configuration unreadable", "mode": "unknown"}
    try:
        mounts = mounted_paths()
    except (OSError, IndexError):
        mounts = None
    recording_required = recording_mount is not None or mode == "azure" or blob_config is not None
    if mounts is None:
        result["storage"] = {"severity": "unknown", "reason": "Mount observation unavailable"}
    else:
        mounted = (recording_mount or directory) in mounts
        result["storage_mount"] = {"mounted": mounted, "required": recording_required}
        result["storage"] = ({"severity": "error", "reason": "Recording mount is absent"}
                             if recording_required and not mounted else
                             collect_storage(root, run, directory, playlist_config=playlist_config,
                                             recursive=recursive and recording_source == "local"))
    interstitial_required = (root / "blobfuse2/interstitials.yaml").exists()
    interstitial_mounted = mounts is not None and interstitial_dir in mounts
    settings = read_json(root / "interstitials.json")
    interstitial_enabled = isinstance(settings, dict) and settings.get("enabled") is True
    if interstitial_required or interstitial_mounted or interstitial_enabled:
        if mounts is None:
            observation = {"severity": "unknown", "reason": "Interstitial mount observation unavailable"}
        elif interstitial_required and not interstitial_mounted:
            observation = {"severity": "warn", "reason": "Interstitial mount is absent"}
        else:
            observation = collect_storage(root, run, interstitial_dir, interstitial=True)
            if interstitial_enabled and observation.get("available_count") == 0:
                observation = {"severity": "warn", "reason": "Interstitials are enabled but no MP4 files are listed",
                               "available_count": 0}
        result["interstitials"] = {**observation, "mount_point": interstitial_dir,
                                   "mount": {"mounted": interstitial_mounted, "required": interstitial_required}
                                   if mounts is not None else None}
    try:
        memory = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d+)", Path("/proc/meminfo").read_text(), re.M))
        disk = os.statvfs("/")
        temps = []
        for path in Path("/sys/class/thermal").glob("thermal_zone*/temp"):
            try:
                temps.append(int(path.read_text()) / 1000)
            except (OSError, ValueError):
                pass
        resources = {"load_1m": os.getloadavg()[0], "cpu_cores": os.cpu_count(),
                     "uptime_seconds": float(Path("/proc/uptime").read_text().split()[0]),
                     "memory_available_mb": int(memory["MemAvailable"]) // 1024,
                     "memory_total_mb": int(memory["MemTotal"]) // 1024,
                     "disk_available_bytes": disk.f_bavail * disk.f_frsize,
                     "disk_total_bytes": disk.f_blocks * disk.f_frsize,
                     "disk_used_bytes": (disk.f_blocks - disk.f_bfree) * disk.f_frsize,
                     "disk_available_percent": disk.f_bavail / disk.f_blocks * 100,
                     "temperature_c": max(temps) if temps else None}
        pressure = resources["memory_available_mb"] < 256 or resources["disk_available_percent"] < 5 or (
            resources["temperature_c"] is not None and resources["temperature_c"] >= 85)
        result["resources"] = dict(resources, severity="warn" if pressure else "ok",
                                   reason="Host resource pressure" if pressure else "Host resources available")
    except (OSError, ValueError, KeyError, ZeroDivisionError):
        result["resources"] = {"severity": "unknown", "reason": "Host resource metrics unavailable"}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("/etc/yt"))
    parser.add_argument("--run", type=Path, default=Path("/run"))
    parser.add_argument("--video-dir", required=True)
    parser.add_argument("--mode", choices=["local", "azure"], default="azure")
    parser.add_argument("--storage-worker", action="store_true")
    parser.add_argument("--interstitial-worker", action="store_true")
    parser.add_argument("--playlist-config", type=Path)
    parser.add_argument("--recording-mount")
    parser.add_argument("--recording-source", choices=("local", "blob"))
    parser.add_argument("--include-subdirectories", action="store_true")
    args = parser.parse_args()
    try:
        if args.storage_worker or args.interstitial_worker:
            try:
                data = storage_probe(args.root, args.run, args.video_dir, args.interstitial_worker,
                                     args.playlist_config, args.include_subdirectories)
            except OSError:
                data = ({"severity": "warn", "reason": "Interstitial listing or metadata check failed"}
                        if args.interstitial_worker else {"severity": "error", "reason": "Recording listing or metadata check failed"})
        else:
            data = collect(args.root, args.run, args.video_dir, args.mode, playlist_config=args.playlist_config,
                           recording_mount=args.recording_mount, recording_source=args.recording_source,
                           recursive=args.include_subdirectories)
    except Exception:
        data = {"severity": "unknown", "reason": "Diagnostic probe failed"}
    print(json.dumps(data))


if __name__ == "__main__":
    main()
