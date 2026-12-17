#!/usr/bin/env python3
"""Live queue control, durable resume, and nonblocking ffmpeg progress collection."""

import argparse
import copy
import fcntl
import hashlib
import json
import math
import os
import re
import signal
import socket
import stat
import subprocess
import sys
import time
import uuid
from pathlib import Path


INTERSTITIAL_DIR = "/mnt/interstitials"
INTERSTITIAL_NAME = r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,119}"
PROFILES = ("landscape", "portrait")
RECORDING_EXTENSIONS = (".mp4", ".mkv", ".mov", ".avi", ".ts", ".flv")
PREFETCH_MAX_BYTES = 128 * 1024 * 1024
PREFETCH_MAX_AGE = 150
STORAGE_CONFIG = "recording-storage.json"
STORAGE_OUTAGE = "streamer-storage-unavailable.json"
MAX_LOCAL_BACKUPS = 3
LOCAL_MEDIA_ROOTS = (Path("/mnt"), Path("/media"), Path("/srv"))
LOCAL_FILESYSTEMS = {"ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "exfat", "vfat", "ntfs3", "fuseblk"}


def interstitial_library(directory, require_mount=False):
    if require_mount and not os.path.ismount(directory):
        return None
    clips = {}
    with os.scandir(directory) as entries:
        for entry in entries:
            match = re.fullmatch(rf"({INTERSTITIAL_NAME})-(landscape|portrait)\.mp4", entry.name)
            if match and entry.is_file(follow_symlinks=False):
                name, profile = match.groups()
                clips.setdefault(name, []).append(profile)
    return [{"name": name, "profiles": sorted(clips[name])} for name in sorted(clips, key=str.casefold)]


def probe_media(filename, deadline, profile=None):
    timeout = min(2, deadline - time.monotonic())
    if timeout <= 0:
        return 0
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-protocol_whitelist", "file",
             *(["-f", "mov"] if profile else []),
             "-show_entries", "format=duration:stream=codec_type,width,height",
             "-of", "json", filename], check=True, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=timeout,
        )
        data = json.loads(result.stdout)
        duration = float(data["format"]["duration"])
        if not math.isfinite(duration) or duration <= 0:
            return 0
        if profile:
            video = next((stream for stream in data["streams"] if stream["codec_type"] == "video"), {})
            width, height = video.get("width", 0), video.get("height", 0)
            if not any(stream["codec_type"] == "audio" for stream in data["streams"]):
                return 0
            if not (width > height > 0 if profile == "landscape" else height > width > 0):
                return 0
        return duration
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return 0


def interstitial_due(remaining, next_duration):
    # On a tie, wait for the later gap. Unknown duration never triggers early.
    return remaining <= 0 or next_duration > 2 * remaining


def atomic_json(path, value, durable=False):
    temporary = str(path) + f".{os.getpid()}.tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as output:
            json.dump(value, output)
            if durable:
                output.flush()
                os.fsync(output.fileno())
        os.replace(temporary, path)
        if durable:
            directory = os.open(str(Path(path).parent), os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as source:
            return json.load(source)
    except (OSError, ValueError):
        return default


def valid_library(item):
    return (isinstance(item, dict) and re.fullmatch(r"legacy|[0-9a-f]{64}", str(item.get("id")))
            and item.get("source") in ("local", "blob")
            and all(isinstance(item.get(key), str) and item[key].startswith("/") for key in ("directory", "mount"))
            and all(isinstance(item.get(key), str) for key in ("fsType", "mountSource")))


def recording_storage(etc):
    try:
        with (etc / STORAGE_CONFIG).open() as source:
            config = json.load(source)
    except FileNotFoundError:
        return None
    if (not valid_library(config) or config.get("version") != 1
            or not all(isinstance(config.get(key), str) and config[key].startswith("/")
                       for key in ("localDirectory", "blobDirectory", "legacyDirectory"))):
        raise ValueError("Recording storage settings are invalid")
    if "backups" in config:
        backups = config["backups"]
        if (not valid_library(config.get("primary")) or not isinstance(backups, list)
                or len(backups) > MAX_LOCAL_BACKUPS + 1 or not all(valid_library(item) for item in backups)
                or config["id"] not in {item["id"] for item in (config["primary"], *backups)}):
            raise ValueError("Recording backup settings are invalid")
    return config


def library_state_dir(etc, config):
    return etc if not config or config["id"] == "legacy" else etc / "recording-libraries" / config["id"]


def recursive_library(config):
    return bool(config and config["source"] == "local" and config.get("includeSubdirectories") is True)


def valid_recording_path(name, recursive):
    return (isinstance(name, str) and "\\" not in name
            and not any(ord(char) < 32 for char in name)
            and all(part not in ("", ".", "..") for part in name.split("/"))
            and (recursive or "/" not in name)
            and Path(name).suffix.lower() in RECORDING_EXTENSIONS)


def recording_entries(directory, recursive=False):
    root = Path(directory)
    if not recursive:
        with os.scandir(root) as entries:
            for entry in entries:
                if valid_recording_path(entry.name, False) and entry.is_file(follow_symlinks=False):
                    yield entry.name, entry
        return
    metadata = root.stat()
    visited = {(metadata.st_dev, metadata.st_ino)}
    folders = [root]
    scanned = 0
    while folders:
        with os.scandir(folders.pop()) as entries:
            for entry in entries:
                scanned += 1
                if scanned > 10000:
                    raise ValueError("Recording directory scan limit reached")
                if "\\" in entry.name or any(ord(char) < 32 for char in entry.name):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    child = entry.stat(follow_symlinks=False)
                    identity = (child.st_dev, child.st_ino)
                    if child.st_dev == metadata.st_dev and identity not in visited:
                        visited.add(identity)
                        folders.append(Path(entry.path))
                elif (valid_recording_path(entry.name, False) and entry.is_file(follow_symlinks=False)
                      and entry.stat(follow_symlinks=False).st_dev == metadata.st_dev):
                    yield str(Path(entry.path).relative_to(root)), entry


def media_mount(directory):
    mounts = []
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        left, _, right = line.partition(" - ")
        point = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), left.split()[4])
        if directory.is_relative_to(point):
            fs_type, source, *_ = right.split()
            mounts.append((point, fs_type, source))
    return max(reversed(mounts), key=lambda mount: len(mount[0]))


def is_blob_mount(fs_type, source):
    return fs_type.startswith("fuse") and (source == "blobfuse2" or fs_type == "fuse.blobfuse2")


def storage_paths(etc):
    config = recording_storage(etc)
    if config:
        return config
    local = {}
    try:
        for line in (etc / "local.conf").read_text().splitlines():
            key, separator, value = line.partition("=")
            if separator:
                local[key] = value
    except FileNotFoundError:
        pass
    legacy = Path(local.get("VIDEO_DIR") or "/mnt/videos").resolve()
    mounted_blob = legacy in (Path("/mnt/yt-blob"), Path("/mnt/blobfuse2"))
    if not mounted_blob and legacy.exists():
        point, fs_type, mount_source = media_mount(legacy)
        mounted_blob = point != "/" and is_blob_mount(fs_type, mount_source)
    blob = Path(local.get("BLOB_VIDEO_DIR") or (legacy if mounted_blob else "/mnt/yt-blob")).resolve()
    source = "blob" if legacy == blob else "local"
    return {"version": 1, "id": "legacy", "source": source, "directory": str(legacy),
            "legacyDirectory": str(legacy), "localDirectory": str(legacy) if source == "local" else "/mnt/videos",
            "blobDirectory": str(blob)}


def checked_media_directory(config):
    directory = Path(config["directory"])
    if not directory.is_dir() or directory.resolve() != directory:
        raise ValueError("Recording directory is unavailable or has changed; check the mount")
    mount, fs_type, source = media_mount(directory)
    if (mount != config["mount"] or fs_type != config["fsType"]
            or os.path.realpath(source) != os.path.realpath(config["mountSource"])):
        raise ValueError("Recording mount is unavailable or has changed; check the drive")
    return directory


def library_descriptor(previous, source, local_directory=None):
    if source == "local":
        if (not local_directory or len(local_directory) > 1024 or not local_directory.startswith("/")
                or any(ord(char) < 32 for char in local_directory)):
            raise ValueError("Enter an absolute Linux directory under /mnt, /media or /srv")
        directory = Path(local_directory).resolve()
        excluded = tuple(Path(p) for p in (previous["blobDirectory"], INTERSTITIAL_DIR, "/mnt/blobfuse2"))
        if (not any(directory.is_relative_to(root) and directory != root for root in LOCAL_MEDIA_ROOTS)
                or any(directory.is_relative_to(root) or root.is_relative_to(directory) for root in excluded)):
            raise ValueError("Choose a dedicated local recordings directory under /mnt, /media or /srv")
    elif source == "blob":
        directory = Path(previous["blobDirectory"])
    else:
        raise ValueError("Select Local directory or Azure Blob")
    mount, fs_type, mount_source = media_mount(directory)
    if source == "local" and fs_type not in LOCAL_FILESYSTEMS:
        raise ValueError("Select a directory on a mounted local disk")
    if source == "blob" and (mount != str(directory) or not is_blob_mount(fs_type, mount_source)):
        raise ValueError("The Azure Blob recordings mount is not available")
    if source == "local" and mount_source.startswith("/dev/"):
        mount_source = next((str(dev) for dev in Path("/dev/disk/by-uuid").glob("*")
                             if str(dev.resolve()) == os.path.realpath(mount_source)), mount_source)
    return {
        "id": ("legacy" if str(directory) == previous["legacyDirectory"] else
               hashlib.sha256(f"{source}\0{directory}".encode()).hexdigest()),
        "source": source, "directory": str(directory), "mount": mount, "fsType": fs_type, "mountSource": mount_source,
    }


def check_library(config, *, mount_only=False, failed_file=None):
    directory = checked_media_directory(config)
    if mount_only:
        return
    recursive = recursive_library(config)
    if not any(entry.stat(follow_symlinks=False).st_size > 0 for _, entry in recording_entries(directory, recursive)):
        raise ValueError("No recordings are available in that location")
    media = Path(failed_file) if failed_file else None
    if (media and media.is_relative_to(directory)
            and valid_recording_path(str(media.relative_to(directory)), recursive)
            and media.resolve() == media):
        try:
            with media.open("rb") as source:
                source.read(1)
        except FileNotFoundError:
            pass  # A single deleted file is not a storage outage.


def select_storage(etc, run, source, local_directory, expected_id, local_backups=(), blob_backup=False,
                   include_subdirectories=False):
    if (etc / "mode").read_text().strip() != "local":
        raise ValueError("Storage switching is available on on-premises installations only")
    with (run / "streamer-storage.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = subprocess.run(["systemctl", "show", "streamer.service", "-p", "ActiveState", "--value"],
                               capture_output=True, text=True, timeout=4, check=True).stdout.strip()
        if state != "inactive":
            raise RuntimeError("Stop the streamer before changing recording storage")
        previous = storage_paths(etc)
        storage_id = previous["id"] + (":recursive" if recursive_library(previous) else "")
        if storage_id != expected_id:
            raise RuntimeError("Recording storage has changed; reload settings and try again")
        if len(local_backups) > MAX_LOCAL_BACKUPS or (source == "blob" and blob_backup):
            raise ValueError("Choose up to three local backups and enable Azure backup only for a local primary")
        primary = library_descriptor(previous, source, local_directory)
        old_backups = {(item["source"], item["directory"]): item for item in previous.get("backups", [])}
        backups = []
        for directory in local_backups:
            retained = old_backups.get(("local", str(Path(directory).resolve())))
            backups.append(retained or library_descriptor(previous, "local", directory))
        if blob_backup:
            retained = old_backups.get(("blob", previous["blobDirectory"]))
            backups.append(retained or library_descriptor(previous, "blob"))
        if len({item["directory"] for item in (primary, *backups)}) != 1 + len(backups):
            raise ValueError("Choose different directories for the primary and each backup")
        check_library({**primary, "includeSubdirectories": include_subdirectories})
        for item in (primary, *backups):
            if item is not primary and item not in old_backups.values():
                check_library({**item, "includeSubdirectories": include_subdirectories})
            library_state_dir(etc, item).mkdir(parents=True, exist_ok=True, mode=0o750)
        config = {"version": 1, **primary, "primary": primary, "backups": backups,
                  "includeSubdirectories": include_subdirectories,
                  "legacyDirectory": previous["legacyDirectory"], "blobDirectory": previous["blobDirectory"],
                  "localDirectory": primary["directory"] if source == "local" else previous["localDirectory"]}
        atomic_json(etc / STORAGE_CONFIG, config, durable=True)
        (run / STORAGE_OUTAGE).unlink(missing_ok=True)
        return config


def probe_library(etc, run, library_id, failed_file=None, *, mount_only=False):
    args = [sys.executable, __file__, "storage-probe", "--etc", str(etc), "--run", str(run),
            "--storage-id", library_id]
    if failed_file:
        args.append(f"--failed-file={failed_file}")
    if mount_only:
        args.append("--mount-only")
    worker = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        verdict = worker.wait(timeout=4)
        return {0: "ready", 2: "unavailable"}.get(verdict, "unknown")
    except subprocess.TimeoutExpired:
        worker.kill()
        worker.poll()
        return "unavailable"


def recover_storage(etc, run, config, failed_file=None):
    outage = run / STORAGE_OUTAGE
    if "backups" not in config:
        check_library(config, mount_only=failed_file is None)
        return config
    verdict = probe_library(etc, run, config["id"], failed_file)
    if verdict == "ready":
        outage.unlink(missing_ok=True)
        return config
    if verdict == "unknown":
        raise ValueError("Recording storage could not be verified; no failover attempted")
    sources = [config["primary"], *config["backups"]]
    active = next(i for i, item in enumerate(sources) if item["id"] == config["id"])
    if any((run / f"streamer-{flag}").exists()
           for flag in ("manual-stop", "queue-hold", "stop-after-current", "restart-requested")):
        raise ValueError("Recording storage unavailable; operator stop or restart pending")
    for candidate in sources[active + 1:]:
        if probe_library(etc, run, candidate["id"]) != "ready":
            continue
        if any((run / f"streamer-{flag}").exists()
               for flag in ("manual-stop", "queue-hold", "stop-after-current", "restart-requested")):
            raise ValueError("Recording storage unavailable; operator stop or restart pending")
        active_config = {**config, **candidate, "failedDirectory": config["directory"], "failedOverAt": time.time()}
        atomic_json(etc / STORAGE_CONFIG, active_config, durable=True)
        outage.unlink(missing_ok=True)
        print(f"WARNING: Recording source unavailable; using {candidate['source']} backup", file=sys.stderr)
        return active_config
    atomic_json(outage, {"id": config["id"], "observedAt": time.time()})
    raise ValueError("Recording source unavailable and no later backup could be used")


def display_title(text):
    text = re.sub(r"(?:\.(?:mp4|mkv|mov|avi|ts|flv))+$", "", text.strip(), flags=re.I)
    return re.sub(r"^\d{4}-\d{2}-\d{2}(?:\s*[-_]\s*|\s+)", "", text).strip()


def wrap_overlay(text, width, max_lines=2):
    if len(text) <= width:
        return text
    lines = min(max_lines, math.ceil(len(text) / width))
    result = []
    remaining = text
    for count in range(lines, 1, -1):
        target = len(remaining) // count
        spaces = [i for i, char in enumerate(remaining) if char == " " and 0 < i < len(remaining) - 1]
        if spaces:
            split = min(spaces, key=lambda i: (abs(i - target), -i))
            result.append(remaining[:split])
            remaining = remaining[split + 1:]
        elif max_lines > 2:
            result.append(remaining[:target])
            remaining = remaining[target:]
        else:
            return text
    return "\n".join(result + [remaining])


def process_start(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return ""


def apply_command(state, command, available, saved):
    updated = copy.deepcopy(state)
    action_id = command.get("id", "")
    if not isinstance(action_id, str) or not 1 <= len(action_id) <= 80:
        raise ValueError("Invalid action ID")
    if any(action["id"] == action_id for action in state["actions"]):
        return updated, False
    if state.get("interrupt"):
        raise ValueError("A playback interruption is already pending")
    if command.get("session") != state["session"]:
        raise ValueError("Playback session changed; reload the queue")
    if command.get("revision") != state["revision"]:
        raise ValueError("Queue changed; reload before editing")
    operation = command.get("operation")
    current = state["current"]["file"]
    entries = updated["upcoming"]
    interrupt = False

    def entry(filename):
        if not isinstance(filename, str) or filename not in available:
            raise ValueError("Video is unavailable")
        if available[filename] == current:
            raise ValueError("That video is already playing")
        return next(
            (item for item in entries if item["file"] == available[filename]),
            {"file": available[filename], "ordinary": False},
        )

    if operation == "replace":
        files = command.get("files")
        if (not isinstance(files, list) or not all(isinstance(item, str) for item in files)
                or len(files) != len(set(files))):
            raise ValueError("Queue must contain unique filenames")
        updated["upcoming"] = [entry(filename) for filename in files]
        updated["explicitEmpty"] = not files
    elif operation == "reset":
        anchor = state["current"].get("after", current)
        index = saved.index(anchor) + 1 if anchor in saved else 0
        rotated = saved[index:] + saved[:index]
        updated["upcoming"] = [
            {"file": filename, "ordinary": True}
            for filename in rotated if filename != anchor
        ]
        updated["explicitEmpty"] = False
        updated["refillAnchor"] = anchor
    elif operation in ("next", "now"):
        target = entry(command.get("file"))
        updated["upcoming"] = [
            item for item in entries if item["file"] != target["file"]
        ]
        updated["explicitEmpty"] = False
        if operation == "next":
            target["ordinary"] = False
            updated["upcoming"].insert(0, target)
        else:
            updated["interrupt"] = {
                "file": target["file"], "ordinary": False, "actionId": action_id
            }
            interrupt = True
    elif operation == "skip":
        updated["interrupt"] = {"actionId": action_id}
        interrupt = True
    else:
        raise ValueError("Unknown queue operation")

    updated["revision"] += 1
    updated["actions"] = (updated["actions"] + [{
        "id": action_id, "status": "accepted" if interrupt else "applied",
        "operation": operation, "at": time.time(),
    }])[-16:]
    return updated, interrupt


def advance(state, saved, available, locked_refill=None):
    updated = copy.deepcopy(state)
    for action in updated["actions"]:
        if action["id"] == updated["current"].get("actionId") and action["status"] == "starting":
            action.update(status="unconfirmed", error="Video ended before on-air confirmation")
    request = updated.pop("interrupt", None)
    if request and "file" in request and request["file"] not in available:
        for action in updated["actions"]:
            if action["id"] == request["actionId"]:
                action.update(status="rejected", error="Requested video is no longer available")
        request = None
    pending = [item for item in updated["upcoming"] if item["file"] in available]
    updated["upcoming"] = pending
    if request and request.get("file") in available:
        updated["current"] = {
            "file": request["file"], "ordinary": False,
            "actionId": request["actionId"],
        }
    else:
        if not pending:
            if updated["explicitEmpty"]:
                updated["stopped"] = True
                return updated
            pending = [
                {"file": filename, "ordinary": True}
                for filename in saved if filename in available
            ]
            anchor = updated.get("refillAnchor")
            anchor_index = next(
                (index for index, item in enumerate(pending) if item["file"] == anchor), 0
            )
            pending = pending[anchor_index:] + pending[:anchor_index]
            if locked_refill in available:
                pending = [{"file": locked_refill, "ordinary": True},
                           *[item for item in pending if item["file"] != locked_refill]]
            updated["upcoming"] = pending
        if not pending:
            updated["stopped"] = True
            return updated
        updated["current"] = pending.pop(0)
        if request:
            updated["current"]["actionId"] = request["actionId"]
    updated["revision"] += 1
    for action in updated["actions"]:
        if action["id"] == updated["current"].get("actionId"):
            action["status"] = "starting"
    return updated


class Controller:
    def __init__(self, run="/run", etc="/etc/yt", overlays="/tmp", interstitial_dir=INTERSTITIAL_DIR):
        self.run = Path(run)
        self.etc = Path(etc)
        self.storage = recording_storage(self.etc)
        self.library = library_state_dir(self.etc, self.storage)
        self.recursive = recursive_library(self.storage)
        self.overlays = Path(overlays)
        self.state_file = self.run / "streamer-control-state.json"
        self.request_file = self.run / "streamer-control-request.json"
        self.progress_file = self.run / "streamer-progress.json"
        self.prefetch_file = self.run / "streamer-prefetched-inventory.json"
        self.onair_file = self.run / "streamer-onair.json"
        self.resume_file = self.library / "playback-resume.json"
        self.resume_lock = self.library / "playback-resume.lock"
        self.resume_blocked = self.run / "streamer-resume-blocked.json"
        self.interstitial_dir = Path(interstitial_dir)

    def resume(self, video_dir):
        value = read_json(self.resume_file, {})
        try:
            name, position = value["file"], value["position"]
            if (value.get("version") != 1 or not valid_recording_path(name, self.recursive)
                    or value.get("videoDir") != str(Path(video_dir).resolve())
                    or isinstance(position, bool) or not isinstance(position, (int, float))
                    or not math.isfinite(position) or position < 0
                    or not isinstance(value.get("ordinary"), bool)):
                return None
            directory = Path(video_dir)
            media = directory / name
            if media.resolve() != directory.resolve() / name:
                return None
            metadata = media.stat()
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size != value["size"]:
                return None
            if self.recursive and metadata.st_dev != directory.stat().st_dev:
                return None
            duration = value.get("duration", 0)
            if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration < 0:
                return None
            if duration and position >= duration - 1:
                return None
            return {**value, "path": str(media), "offset": round(max(0, position - 2), 3)}
        except (OSError, KeyError, TypeError, ValueError):
            return None

    def checkpoint(self, sample=None):
        with open(self.resume_lock, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = read_json(self.state_file, {}) or {}
            if self.storage and state.get("videoDir") != self.storage["directory"]:
                return False
            sample = sample if sample is not None else read_json(self.progress_file, {}) or {}
            current = state.get("current", {})
            generation = current.get("generation")
            blocked = read_json(self.resume_blocked, {}) or {}
            if (current.get("interstitial") or not generation or generation != sample.get("generation") or state.get("interrupt")
                    or blocked.get("generation") == generation):
                return False
            if sample.get("end"):
                return False
            elapsed, at = sample.get("elapsed"), sample.get("at")
            if (isinstance(elapsed, bool) or not isinstance(elapsed, (int, float))
                    or not math.isfinite(elapsed) or elapsed <= 0
                    or not isinstance(at, (int, float)) or not 0 <= time.time() - at <= 10):
                return False
            now = read_json(self.run / "streamer-now.json", {}) or {}
            duration = now.get("duration", 0) if now.get("file") == current.get("file") else 0
            position = current.get("offsetSeconds", 0) + elapsed
            if duration and position >= duration - 1:
                return False
            try:
                media = Path(current["file"])
                relative = str(media.relative_to(state["videoDir"]))
                if not valid_recording_path(relative, self.recursive):
                    return False
                size = media.stat().st_size
                previous = read_json(self.resume_file, {}) or {}
                if not isinstance(previous, dict):
                    previous = {}
                if previous.get("generation") == generation and previous.get("position", 0) > position:
                    return False
                atomic_json(self.resume_file, {
                    "version": 1, "file": relative, "size": size,
                    "videoDir": str(Path(state["videoDir"]).resolve()),
                    "ordinary": current.get("ordinary", True), "position": position,
                    "duration": duration, "generation": generation, "at": at,
                }, durable=True)
                return True
            except (OSError, KeyError, TypeError, ValueError):
                return False

    def discard_resume(self):
        with open(self.resume_lock, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = read_json(self.state_file, {}) or {}
            atomic_json(self.resume_blocked, {"generation": state.get("current", {}).get("generation")})
            atomic_json(self.resume_file, {}, durable=True)
            self.resume_file.unlink(missing_ok=True)

    def offset(self):
        state = read_json(self.state_file)
        current = state["current"]
        if current.get("interstitial"):
            return 0
        self.checkpoint()
        value = self.resume(state["videoDir"])
        if (value and value.get("generation") == current.get("generation")
                and value["path"] == current["file"]):
            current["offsetSeconds"] = value["offset"]
            current.pop("generation", None)
            self.save(state)
            self.progress_file.unlink(missing_ok=True)
        return current.get("offsetSeconds", 0)

    def saved(self, available=None):
        try:
            lines = (self.library / "playlist.txt").read_text().splitlines()
            files = [
                line[6:-1].replace("'\\''", "'")
                for line in lines if line.startswith("file '") and line.endswith("'")
            ]
            if available is not None:
                return list(dict.fromkeys(filename for filename in files if filename in available))
            return list(dict.fromkeys(filename for filename in files if os.path.isfile(filename)))
        except OSError:
            return []

    def available(self, state):
        if self.storage:
            checked_media_directory(self.storage)
        return {name: entry.path for name, entry in recording_entries(state["videoDir"], self.recursive)}

    def save(self, state):
        state["updatedAt"] = time.time()
        atomic_json(self.state_file, state)
        atomic_json(self.run / "streamer-playlist.json", [
            state["current"]["file"],
            *[item["file"] for item in state["upcoming"]],
        ])
        self.overlay(state)

    def overlay(self, state):
        config = read_json(self.library / "playlist-config.json", {}) or {}
        if not isinstance(config, dict):
            config = {}
        videos = config.get("videos", [])
        if not isinstance(videos, list):
            videos = []
        titles = {
            item["file"]: item.get("title", "")
            for item in videos if isinstance(item, dict)
            and isinstance(item.get("file"), str) and isinstance(item.get("title", ""), str)
        }
        filename = str(Path(state["upcoming"][0]["file"]).relative_to(state["videoDir"])) if state["upcoming"] else ""
        title = display_title(titles.get(filename) or Path(filename).name)
        text = f"Up Next: {title}" if title else ""
        for name, width, lines in (("streamer-upnext.txt", 55, 2), ("streamer-upnext-portrait.txt", 40, 3)):
            wrapped = wrap_overlay(text, width, lines)
            temporary = self.overlays / (name + f".{os.getpid()}.tmp")
            try:
                temporary.write_text(wrapped, encoding="utf-8", errors="replace")
                os.replace(temporary, self.overlays / name)
            except OSError:
                try:
                    temporary.unlink()
                except OSError:
                    pass

    def init(self, index, owner, video_dir):
        if self.storage and str(checked_media_directory(self.storage)) != video_dir:
            raise ValueError("Recording library changed before playback started")
        saved = self.saved()
        if not saved:
            raise ValueError("No available saved videos")
        index %= len(saved)
        ordered = saved[index:] + saved[:index]
        state = {
            "version": 1, "session": uuid.uuid4().hex, "revision": 1,
            "ownerPid": owner, "ownerStart": process_start(owner),
            "videoDir": video_dir,
            "current": {"file": ordered[0], "ordinary": True},
            "upcoming": [{"file": filename, "ordinary": True} for filename in ordered[1:]],
            "explicitEmpty": False, "actions": [], "stopped": False,
            "refillAnchor": ordered[0],
        }
        resume = self.resume(video_dir)
        if resume and (not resume["ordinary"] or resume["path"] in saved):
            if resume["ordinary"]:
                resume_index = saved.index(resume["path"])
                ordered = saved[resume_index:] + saved[:resume_index]
                state["refillAnchor"] = ordered[0]
            state["current"] = {
                "file": resume["path"], "ordinary": resume["ordinary"],
                "offsetSeconds": resume["offset"],
            }
            state["upcoming"] = [
                {"file": filename, "ordinary": True} for filename in ordered
                if filename != resume["path"]
            ]
        for filename in (self.request_file, self.progress_file, self.onair_file):
            filename.unlink(missing_ok=True)
        self.save(state)
        return state

    def command(self):
        state = read_json(self.state_file)
        command = read_json(self.request_file, {})
        if not isinstance(command, dict):
            command = {}
        if not state:
            raise ValueError("Player state unavailable")
        interrupt = False
        try:
            if any((self.run / name).exists() for name in (
                "streamer-stop-after-current", "streamer-restart-requested"
            )):
                raise ValueError("Stop or restart is pending")
            if state.get("nextLocked"):
                raise ValueError("The next clip is locked until the transition")
            state, interrupt = apply_command(state, command, self.available(state), self.saved())
        except (ValueError, TypeError, KeyError, OSError) as error:
            state["actions"] = (state["actions"] + [{
                "id": command.get("id", "") if isinstance(command, dict) else "",
                "status": "rejected", "error": str(error), "at": time.time(),
            }])[-16:]
        self.save(state)
        if interrupt:
            self.discard_resume()
        self.request_file.unlink(missing_ok=True)
        return interrupt

    def lock_next(self):
        state = read_json(self.state_file)
        if not state.get("nextLocked"):
            state["nextLocked"] = True
            self.save(state)

    def prepare(self, generation=None):
        state = read_json(self.state_file)
        generation = generation or uuid.uuid4().hex
        state.pop("nextLocked", None)
        for key in ("encoderPid", "encoderStart", "telemetryPid", "telemetryStart"):
            state["current"].pop(key, None)
        state["current"].update(generation=generation, startedAt=time.time(), onAir=False)
        self.progress_file.unlink(missing_ok=True)
        self.onair_file.unlink(missing_ok=True)
        self.save(state)
        return generation

    def confirm(self):
        state = read_json(self.state_file)
        sample = read_json(self.onair_file, {}) or {}
        self.onair_file.unlink(missing_ok=True)
        if sample.get("generation") != state["current"].get("generation"):
            return
        state["current"]["onAir"] = True
        state["current"].pop("encoderExitStatus", None)
        for action in state["actions"]:
            if action["id"] == state["current"].get("actionId"):
                action["status"] = "applied"
                action["at"] = time.time()
        self.save(state)

    def encoder_failed(self, status):
        state = read_json(self.state_file)
        state["current"]["encoderExitStatus"] = status
        self.save(state)

    def launched(self, pid, telemetry_pid=0):
        state = read_json(self.state_file)
        started = time.monotonic()
        if not state["current"].get("interstitial"):
            state.setdefault("interstitialAnchor", started)
        state["current"].update(
            encoderPid=pid, encoderStart=process_start(pid),
            telemetryPid=telemetry_pid, telemetryStart=process_start(telemetry_pid),
            startedMonotonic=started,
        )
        self.save(state)

    def complete(self, completed=False):
        state = read_json(self.state_file)
        current = state["current"]
        if not current.get("interstitial"):
            self.discard_resume()
        elif completed and "startedMonotonic" in current:
            state["interstitialAnchor"] = current["startedMonotonic"]
            self.save(state)

    def interstitial(self, state, successor, profiles, next_duration=None, at=None):
        config = read_json(self.etc / "interstitials.json")
        if not isinstance(config, dict) or config.get("enabled") is not True:
            return None
        interval = config.get("intervalMinutes")
        clips = config.get("clips")
        anchor = state.get("interstitialAnchor")
        if (type(interval) is not int or not 1 <= interval <= 1440 or anchor is None
                or not isinstance(clips, list) or not 1 <= len(clips) <= 50
                or not all(isinstance(name, str) and re.fullmatch(INTERSTITIAL_NAME, name) for name in clips)
                or len(set(clips)) != len(clips)):
            return None

        remaining = anchor + interval * 60 - (time.monotonic() if at is None else at)
        deadline = time.monotonic() + 5
        duration = next_duration
        if duration is None:
            duration = probe_media(successor["file"], deadline) if remaining > 0 else 0
        if not interstitial_due(remaining, duration):
            return None
        previous = state.get("lastInterstitial")
        index = clips.index(previous) + 1 if previous in clips else 0
        for name in clips[index:] + clips[:index]:
            if time.monotonic() >= deadline:
                break
            files = [str(self.interstitial_dir / f"{name}-{profile}.mp4") for profile in profiles]
            durations = []
            for filename, profile in zip(files, profiles):
                duration = probe_media(filename, deadline, profile)
                if not duration:
                    break
                durations.append(duration)
            if len(durations) == len(files) and max(durations) - min(durations) <= 0.5:
                return {
                    "file": files[0], "ordinary": False, "interstitial": name,
                    "secondInput": files[1] if len(files) == 2 else "",
                    "duration": min(durations), "after": state["current"]["file"],
                }
        return None

    def next(self, completed=False, profiles=(), report=False, plan_path=None, ends_in=None):
        state = read_json(self.state_file)
        if self.storage:
            checked_media_directory(self.storage)
        preview = ends_in is not None
        boundary_at = time.monotonic() + ends_in if preview else None
        plan = read_json(plan_path, {}) if plan_path and not preview and state.get("nextLocked") else {}
        if (not isinstance(plan, dict) or plan.get("scope") != self.prefetch_scope(state)
                or plan.get("profiles") != list(profiles)):
            plan = {}
        warmed = self.prefetched_inventory(state) if completed and not state.get("interrupt") else None
        if plan and completed and not state.get("interrupt"):
            warmed = plan["inventory"]
        if warmed and state["upcoming"] and warmed.get("file") != state["upcoming"][0]["file"]:
            warmed = None
        if warmed:
            available = set(warmed["available"])
        elif state["explicitEmpty"] and not state.get("interrupt"):
            available = set()
        else:
            available = set(self.available(state).values())
        saved = self.saved(available)
        locked_refill = plan["inventory"]["file"] if plan and completed and not state.get("interrupt") else None
        updated = advance(state, saved, available, locked_refill=locked_refill)
        selected_stat = None
        if warmed and not updated["stopped"]:
            try:
                selected_stat = os.stat(updated["current"]["file"])
            except OSError:
                pass
        if warmed and (selected_stat is None or not stat.S_ISREG(selected_stat.st_mode)):
            warmed = None
            available = set(self.available(state).values())
            saved = self.saved(available)
            updated = advance(state, saved, available)
        if not preview and updated["stopped"] and updated["explicitEmpty"]:
            (self.run / "streamer-queue-hold").touch()
        selected = updated["current"]["file"]
        pinned = (plan and selected_stat and not updated["stopped"] and selected == plan["inventory"]["file"]
                  and self.file_version(selected_stat) == plan["inventory"]["version"])
        if pinned and plan["clip"]:
            try:
                pinned = all(self.file_version(os.stat(path)) == version for path, version in plan["clipVersions"])
            except OSError:
                pinned = False
        duration = None
        clip = None
        if (completed and profiles and not updated["stopped"] and not state.get("interrupt")
                and not state["current"].get("interstitial")):
            if warmed and selected == warmed.get("file") and self.file_version(selected_stat) == warmed.get("version"):
                duration = warmed.get("duration")
            if preview and duration is None:
                duration = probe_media(selected, time.monotonic() + 4)
            clip = plan["clip"] if pinned else self.interstitial(
                state, updated["current"], profiles, next_duration=duration,
                at=boundary_at)
            if clip and not any((self.run / f"streamer-{signal}").exists()
                                for signal in ("stop-after-current", "restart-requested", "skip")):
                updated["upcoming"].insert(0, updated["current"])
                updated["current"] = clip
                updated["lastInterstitial"] = clip["interstitial"]
        if preview:
            if plan_path and not updated["stopped"]:
                inventory = {"available": sorted(available), "file": selected,
                             "duration": duration or None, "version": self.file_version(os.stat(selected))}
                versions = [[file, self.file_version(os.stat(file))]
                            for file in (clip["file"], clip["secondInput"]) if file] if clip else []
                atomic_json(plan_path, {"scope": self.prefetch_scope(state), "profiles": list(profiles),
                                       "inventory": inventory, "clip": clip, "clipVersions": versions})
        else:
            self.save(updated)
            if pinned:
                plan_path.with_name("accepted").touch()
        if report:
            self.selection(updated, saved)
        return updated

    def selection(self, state, saved=None):
        if state.get("stopped"):
            print("STOP" if state["explicitEmpty"] else "UNAVAILABLE")
            return
        saved = self.saved() if saved is None else saved
        current = state["current"]
        print(current["file"])
        print("true" if current["ordinary"] else "false")
        print(saved.index(current["file"]) if current["file"] in saved else 0)
        if current.get("interstitial"):
            print(current["interstitial"])
            print(current["secondInput"])
            print(current["duration"])

    def prefetch_scope(self, state):
        return [state["session"], state["revision"], state["current"].get("generation"), state["videoDir"]]

    @staticmethod
    def file_version(metadata):
        return [metadata.st_ino, metadata.st_size, metadata.st_mtime_ns]

    def prefetched_inventory(self, state):
        warmed = read_json(self.prefetch_file, {})
        if (isinstance(warmed, dict) and warmed.get("scope") == self.prefetch_scope(state)
                and isinstance(warmed.get("at"), (int, float)) and isinstance(warmed.get("available"), list)
                and 0 <= time.monotonic() - warmed["at"] <= PREFETCH_MAX_AGE):
            return warmed
        return None

    def prefetch(self):
        with (self.run / "streamer-prefetch.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                state = read_json(self.state_file, {})
                if not state.get("current", {}).get("onAir") or state.get("interrupt") or state.get("explicitEmpty"):
                    return
                os.nice(10)
                available = set(self.available(state).values())
                successor = advance(state, self.saved(available), available)
                if successor["stopped"]:
                    return
                media = Path(successor["current"]["file"])
                warmed = {"scope": self.prefetch_scope(state), "at": time.monotonic(),
                          "available": sorted(available), "file": str(media)}
                atomic_json(self.prefetch_file, warmed)
                metadata = media.stat()
                if (not media.is_relative_to(state["videoDir"]) or
                        not valid_recording_path(str(media.relative_to(state["videoDir"])), self.recursive) or
                        not 0 < metadata.st_size <= PREFETCH_MAX_BYTES):
                    return
                # Opening a BlobFuse2 file-cache input warms the full blob without decoding it.
                with media.open("rb") as source:
                    source.read(1)
                duration = probe_media(str(media), time.monotonic() + 2)
                version = self.file_version(metadata)
                if duration and version == self.file_version(media.stat()):
                    atomic_json(self.prefetch_file, {**warmed, "duration": duration, "version": version})
            except OSError:
                return

    def telemetry(self, generation, staged=False):
        # UDP keeps advisory telemetry independent of reader availability/backpressure.
        receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        receiver.bind(("127.0.0.1", 0))
        print(receiver.getsockname()[1], flush=True)
        sample = {}
        announced = False
        checkpoint_at = 0
        last_frame = 0
        last_elapsed = 0
        buffered = ""
        while True:
            buffered += receiver.recv(4096).decode("utf-8", errors="replace")
            lines = buffered.split("\n")
            buffered = lines.pop()[-4096:]
            for line in lines:
                key, separator, value = line.strip().partition("=")
                if not separator or key not in ("frame", "out_time_us", "speed", "progress"):
                    continue
                sample[key] = value
                if key != "progress":
                    continue
                try:
                    frame = int(sample.get("frame", "0"))
                    seconds = max(0, float(sample.get("out_time_us", 0)) / 1_000_000)
                    speed = float(sample.get("speed", "0").rstrip("x"))
                    if frame <= 0 or not seconds or not math.isfinite(seconds) or not math.isfinite(speed):
                        sample = {}
                        continue
                    if staged:
                        state = read_json(self.state_file, {}) or {}
                        if state.get("current", {}).get("generation") != generation:
                            sample = {}
                            continue
                        staged = False
                    # The mux clock can run ahead on audio; video is encoded at 30 fps CFR.
                    if frame > last_frame:
                        last_elapsed = max(last_elapsed, min(seconds, frame / 30))
                        last_frame = frame
                    data = {
                        "generation": generation, "elapsed": last_elapsed,
                        "speed": speed, "at": time.time(), "end": value == "end",
                    }
                    atomic_json(self.progress_file, data)
                    if data["elapsed"] > 0 and (data["end"] or data["at"] - checkpoint_at >= 5):
                        try:
                            self.checkpoint(data)
                        except OSError:
                            pass
                        checkpoint_at = data["at"]
                    if not announced:
                        atomic_json(self.onair_file, data)
                        announced = True
                except (ValueError, OSError):
                    pass
                sample = {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("init", "command", "lock-next", "prepare", "launched", "confirm", "encoder-failed", "next", "lookahead", "prefetch", "overlay", "telemetry", "wrap", "title", "checkpoint", "complete", "offset", "interstitial-library", "storage-info", "storage-select", "storage-current", "storage-check", "storage-probe", "storage-list"))
    parser.add_argument("--text", default="")
    parser.add_argument("--width", type=int, default=40)
    parser.add_argument("--lines", type=int, choices=(2, 3), default=3)
    parser.add_argument("--run", default="/run")
    parser.add_argument("--etc", type=Path, default="/etc/yt")
    parser.add_argument("--overlays", default="/tmp")
    parser.add_argument("--index", type=int, default=0)
    parser.add_argument("--owner", type=int, default=os.getppid())
    parser.add_argument("--encoder-pid", type=int)
    parser.add_argument("--exit-status", type=int)
    parser.add_argument("--telemetry-pid", type=int, default=0)
    parser.add_argument("--video-dir")
    parser.add_argument("--storage-source", choices=("local", "blob"))
    parser.add_argument("--storage-id")
    parser.add_argument("--local-directory")
    parser.add_argument("--backup-directory", action="append", default=[])
    parser.add_argument("--blob-backup", action="store_true")
    parser.add_argument("--include-subdirectories", action="store_true")
    parser.add_argument("--failed-file")
    parser.add_argument("--mount-only", action="store_true")
    parser.add_argument("--generation")
    parser.add_argument("--staged", action="store_true")
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--ends-in", type=float)
    parser.add_argument("--interstitial-dir", default=INTERSTITIAL_DIR)
    parser.add_argument("--completed", action="store_true")
    parser.add_argument("--profiles", nargs="*", choices=PROFILES, default=[])
    args = parser.parse_args()
    if args.operation.startswith("storage-"):
        try:
            run = Path(args.run)
            if args.operation == "storage-select":
                print(json.dumps(select_storage(args.etc, run, args.storage_source, args.local_directory,
                                                args.storage_id, args.backup_directory, args.blob_backup,
                                                args.include_subdirectories)))
            elif args.operation == "storage-info":
                print(json.dumps(storage_paths(args.etc)))
            elif args.operation == "storage-list":
                print(json.dumps([name for name, _ in recording_entries(args.video_dir, args.include_subdirectories)]))
            elif args.operation == "storage-check":
                config = recording_storage(args.etc)
                if config and probe_library(args.etc, run, config["id"], mount_only=True) == "unavailable":
                    raise ValueError("Recording mount is unavailable")
            elif args.operation == "storage-probe":
                config = recording_storage(args.etc)
                candidate = next((item for item in (config, *config.get("backups", []))
                                  if item["id"] == args.storage_id), None)
                if candidate is None:
                    raise ValueError("Recording storage selection changed")
                with (run / f"streamer-storage-probe-{candidate['id']}.lock").open("a") as lock:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        raise ValueError("A previous recording storage probe did not finish") from None
                    check_library({**candidate, "includeSubdirectories": config.get("includeSubdirectories")},
                                  failed_file=args.failed_file, mount_only=args.mount_only)
            else:
                with (run / "streamer-storage.lock").open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    config = recording_storage(args.etc)
                    if config:
                        config = recover_storage(args.etc, run, config, args.failed_file)
                    print(config["directory"] if config else args.video_dir)
                    print(library_state_dir(args.etc, config))
                    print(len(config.get("backups", [])) if config else 0)
                    print(int(recursive_library(config)))
        except RuntimeError as err:
            print(str(err), file=sys.stderr)
            sys.exit(3)
        except ValueError as err:
            print(str(err), file=sys.stderr)
            sys.exit(2)
        except (OSError, subprocess.SubprocessError):
            print("Could not verify recording storage or streamer status", file=sys.stderr)
            sys.exit(2)
        return
    if args.operation == "title":
        sys.stdout.buffer.write(display_title(args.text).encode("utf-8", errors="replace"))
        return
    if args.operation == "wrap":
        if args.width < 1:
            parser.error("--width must be positive")
        sys.stdout.buffer.write(wrap_overlay(args.text, args.width, args.lines).encode("utf-8", errors="replace"))
        return
    if args.operation == "interstitial-library":
        try:
            require_mount = (Path(args.etc) / "blobfuse2/interstitials.yaml").exists()
            print(json.dumps(interstitial_library(args.interstitial_dir, require_mount)))
        except OSError:
            print("null")
        return
    controller = Controller(args.run, args.etc, args.overlays, args.interstitial_dir)
    if args.operation == "init":
        controller.selection(controller.init(args.index, args.owner, args.video_dir))
    elif args.operation == "command":
        print("interrupt" if controller.command() else "continue")
    elif args.operation == "prepare":
        print(controller.prepare(args.generation))
    elif args.operation == "lock-next":
        controller.lock_next()
    elif args.operation == "confirm":
        controller.confirm()
    elif args.operation == "encoder-failed":
        if args.exit_status is None or not 1 <= args.exit_status <= 255:
            parser.error("encoder-failed requires --exit-status between 1 and 255")
        controller.encoder_failed(args.exit_status)
    elif args.operation == "launched":
        controller.launched(args.encoder_pid, args.telemetry_pid)
    elif args.operation in ("next", "lookahead"):
        profiles = tuple(profile for profile in PROFILES if profile in args.profiles)
        if args.operation == "lookahead" and args.ends_in is None:
            parser.error("lookahead requires --ends-in")
        controller.next(completed=args.completed or args.operation == "lookahead", profiles=profiles,
                        report=True, plan_path=args.plan,
                        ends_in=args.ends_in if args.operation == "lookahead" else None)
    elif args.operation == "prefetch":
        controller.prefetch()
    elif args.operation == "overlay":
        controller.overlay(read_json(controller.state_file))
    elif args.operation == "checkpoint":
        controller.checkpoint()
    elif args.operation == "complete":
        controller.complete(completed=args.completed)
    elif args.operation == "offset":
        print(controller.offset())
    else:
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        controller.telemetry(args.generation, staged=args.staged)


if __name__ == "__main__":
    main()
