#!/usr/bin/env python3
"""Keep one FLV/RTMP publisher alive while the player starts successive encoders."""

import argparse
from collections import deque
import os
from pathlib import Path
import select
import signal
import socket
import struct
import subprocess
import sys
import threading
import time


FLV_HEADER = b"FLV\x01\x05\x00\x00\x00\x09\x00\x00\x00\x00"
MAX_TAG = 8 * 1024 * 1024
HEADER_TIMEOUT = 0.15
BRIDGE_DELAY = 1.5
STALL_DELAY = 15
PUBLISH_TIMEOUT = 8
TRACK_LEAD_LIMIT_MS = 64


class Tags:
    def __init__(self):
        self.buffer = bytearray()
        self.header_read = False

    def take(self):
        data = self.buffer
        if not self.header_read:
            if len(data) < len(FLV_HEADER):
                return None
            if data[:4] != b"FLV\x01" or data[5:13] != FLV_HEADER[5:13]:
                raise ValueError("Invalid FLV header")
            del data[:len(FLV_HEADER)]
            self.header_read = True
        if len(data) < 11:
            return None
        size = int.from_bytes(data[1:4], "big")
        length = size + 15
        if size > MAX_TAG:
            raise ValueError("Oversize FLV tag")
        if len(data) < length:
            return None
        if int.from_bytes(data[length - 4:length], "big") != length - 4:
            raise ValueError("Invalid FLV tag length")
        tag = data[:length]
        del data[:length]
        return tag


def tag_type(tag):
    if tag[0] == 9 and len(tag) >= 17 and tag[11] & 15 == 7:  # H.264
        return {0: "header", 1: "media"}.get(tag[12])
    if tag[0] == 8 and len(tag) >= 17 and tag[11] >> 4 == 10:  # AAC
        return {0: "header", 1: "media"}.get(tag[12])
    return None


def timestamp(tag):
    return int.from_bytes(tag[4:7], "big") | (tag[7] << 24)


class Segment:
    def __init__(self, publisher):
        self.bases = {track: max(publisher.next_track.get(track, publisher.next_ms),
                                 publisher.next_ms - TRACK_LEAD_LIMIT_MS) for track in (8, 9)}
        self.origin = {}

    def offset(self, tag):
        stamp = timestamp(tag)
        if tag_type(tag) == "media":
            # FLV muxers shift video for AAC priming, and their audio tails don't end on a video frame.
            stamp = self.origin.setdefault(tag[0], stamp)
        return self.bases[tag[0]] - stamp


def bridge_tags(args):
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    filters = []
    if Path(font).is_file():
        filters = ["-vf", f"drawtext=fontfile={font}:text=Next video starting shortly:"
                   "fontcolor=white:fontsize=h/24:x=(w-tw)/2:y=(h-th)/2"]
    command = ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
               f"color=c=black:s={args.size}:r=30", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
               *filters, "-t", "1", "-c:v", "libx264", "-threads:v", "2", "-preset", "veryfast",
               "-tune", "zerolatency", "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
               "-b:v", args.bitrate, "-minrate", args.bitrate, "-maxrate", args.bitrate,
               "-bufsize", args.bufsize, "-x264-params", "nal-hrd=cbr:force-cfr=1", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", args.audio_bitrate, "-f", "flv", "pipe:1"]
    output = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
    parser = Tags()
    parser.buffer.extend(output.stdout)
    tags = []
    while (tag := parser.take()) is not None:
        if tag_type(tag):
            tags.append(tag)
    if {tag[0] for tag in tags if tag_type(tag) == "media"} != {8, 9}:
        raise ValueError("Missing bridge media")
    return tags


class Publisher:
    def __init__(self, target):
        self.target = target
        self.process = None
        self.clock = None
        self.next_ms = 0
        self.next_track = {}
        self.last_source = None
        self.errors = deque(maxlen=6)
        self.error_reader = None

    def start(self):
        self.process = subprocess.Popen(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "flv", "-probesize", "32768",
             "-analyzeduration", "100000", "-fpsprobesize", "0", "-i", "pipe:0",
             "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-flush_packets", "1",
             "-flvflags", "no_duration_filesize+no_sequence_end", "-rw_timeout", "10000000",
             "-f", "flv", self.target],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, bufsize=0,
        )
        self.error_reader = threading.Thread(target=self.read_errors, daemon=True)
        self.error_reader.start()
        os.set_blocking(self.process.stdin.fileno(), False)
        self.clock = time.monotonic()
        self.write(FLV_HEADER)

    def read_errors(self):
        # Do not log FFmpeg's raw error text: it can contain the stream key.
        with self.process.stderr as pipe:
            while line := pipe.readline():
                line = line.lower()
                for phrase, reason in (
                    (b"badname", "ingest rejected the stream name"),
                    (b"invalid stream key", "ingest rejected the stream key"),
                    (b"authorization", "ingest authorization failed"),
                    (b"server error", "RTMP server returned an error"),
                    (b"handshake", "RTMP handshake failed"),
                    (b"operation not permitted", "publisher operation not permitted"),
                    (b"already publishing", "stream is already being published"),
                    (b"connection refused", "ingest connection refused"),
                    (b"connection reset", "ingest connection reset"),
                    (b"error opening output", "could not open RTMP output"),
                    (b"input/output error", "publisher I/O error"),
                    (b"connection timed out", "ingest connection timed out"),
                    (b"invalid data found", "publisher could not read FLV input"),
                    (b"invalid argument", "invalid FLV stream or publisher option"),
                    (b"dimensions not set", "missing video dimensions"),
                    (b"could not write header", "could not write RTMP header"),
                ):
                    if phrase in line and reason not in self.errors:
                        self.errors.append(reason)

    def write(self, data):
        pipe = self.process.stdin.fileno()
        deadline = time.monotonic() + PUBLISH_TIMEOUT
        data = memoryview(data)
        while data:
            _, ready, _ = select.select([], [pipe], [], max(0, deadline - time.monotonic()))
            if not ready:
                raise TimeoutError("Publisher pipe stopped accepting media")
            data = data[os.write(pipe, data):]

    def send(self, tag, base, source=False):
        kind = tag_type(tag)
        if kind is None:
            return
        stamp = base + timestamp(tag)
        if kind == "media":
            time.sleep(max(0, self.clock + stamp / 1000 - time.monotonic()))
        encoded = bytearray(tag)
        encoded[4:7] = (stamp & 0xFFFFFF).to_bytes(3, "big")
        encoded[7] = (stamp >> 24) & 0xFF
        self.write(encoded)
        if kind == "media":
            self.next_track[tag[0]] = stamp + (33 if tag[0] == 9 else 23)
            self.next_ms = max(self.next_ms, self.next_track[tag[0]])
            if source:
                self.last_source = time.monotonic()

    def close(self):
        if self.process:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.error_reader.join(timeout=1)
            if self.process.returncode:
                details = ", ".join(self.errors)
                print(f"RTMP publisher exited ({self.process.returncode}){': ' + details if details else ''}",
                      file=sys.stderr, flush=True)


def serve(args, target):
    bridge = bridge_tags(args)
    done = args.socket.with_suffix(".done")
    publisher = Publisher(target)
    peer = None
    peer_pid = None
    gate = args.gate
    previous_peer = None
    parser = None
    headers = {}
    segment = None
    bridging = False
    require_keyframe = False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(args.socket))
            listener.listen(1)
            listener.setblocking(False)
            while True:
                if publisher.process and publisher.process.poll() is not None:
                    raise BrokenPipeError("Publisher exited")
                if peer is None:
                    allowed = None
                    if gate:
                        try:
                            allowed = int(gate.read_text())
                        except (OSError, ValueError):
                            pass
                    if gate and (allowed is None or allowed == previous_peer):
                        if not bridging:
                            time.sleep(0.03)
                    elif select.select([listener], [], [], 0 if bridging else HEADER_TIMEOUT)[0]:
                        peer, _ = listener.accept()
                        peer_pid, _, _ = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                        if gate and peer_pid != allowed:
                            peer.close()
                            peer = None
                            continue
                        parser = Tags()
                        headers = {}
                        segment = None
                        require_keyframe = False
                        continue
                else:
                    eof = False
                    try:
                        tag = parser.take()
                    except ValueError:
                        tag = None
                        eof = True
                    if tag is not None:
                        kind = tag_type(tag)
                        if kind == "header":
                            headers[tag[0]] = tag
                        elif kind == "media" and segment is None and len(headers) == 2 and (
                            not require_keyframe or (tag[0] == 9 and tag[11] >> 4 == 1)
                        ):
                            if bridging:
                                print(f"RTMP {args.profile}: source ready", flush=True)
                                bridging = False
                            if publisher.process is None:
                                publisher.start()
                            segment = Segment(publisher)
                            for header in headers.values():
                                publisher.send(header, segment.offset(header))
                        if segment is not None and kind is not None:
                            publisher.send(tag, segment.offset(tag), source=kind == "media")
                        continue
                    if not eof and select.select([peer], [], [], 0 if bridging else HEADER_TIMEOUT)[0]:
                        try:
                            chunk = peer.recv(65536)
                        except ConnectionError:
                            chunk = b""
                        if chunk:
                            parser.buffer.extend(chunk)
                            continue
                        eof = True
                    if eof:
                        peer.close()
                        peer = None
                        done.write_text(str(peer_pid) + "\n")
                        previous_peer = peer_pid
                        segment = None
                delay = STALL_DELAY if segment is not None else BRIDGE_DELAY
                if publisher.last_source is not None and time.monotonic() - publisher.last_source >= delay:
                    if segment is not None:
                        # The source can still recover. Resume it at a decodable frame after the card.
                        require_keyframe = True
                        segment = None
                    if not bridging:
                        print(f"RTMP {args.profile}: bridging between sources", flush=True)
                        bridging = True
                    fill = Segment(publisher)
                    for tag in bridge:
                        publisher.send(tag, fill.offset(tag))
    finally:
        if peer is not None:
            peer.close()
        args.socket.unlink(missing_ok=True)
        done.unlink(missing_ok=True)
        publisher.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument("--gate", type=Path)
    parser.add_argument("--profile", choices=("landscape", "portrait"), required=True)
    parser.add_argument("--size", required=True)
    parser.add_argument("--bitrate", required=True)
    parser.add_argument("--bufsize", required=True)
    parser.add_argument("--audio-bitrate", required=True)
    args = parser.parse_args()
    target = os.environ.pop("YT_RTMP_TARGET")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        serve(args, target)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"RTMP {args.profile}: transport failed ({type(error).__name__})", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
