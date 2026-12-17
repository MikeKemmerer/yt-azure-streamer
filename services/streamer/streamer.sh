#!/usr/bin/env bash
set -euo pipefail

# Streamer service: plays videos from blobfuse2 in playlist order to YouTube
# RTMP, with bookmark-based resume and configurable max resolution.
#
# Supports dual-stream output: landscape (16:9) and portrait (9:16, 1080x1920)
# with independent stream keys and schedules. Both outputs play the same video
# in sync. The scheduler writes signal files to indicate which streams are active.
#
# Config is read from /etc/yt/schedule.json:
#   "stream": { "max_resolution": "720p" }                   (legacy settings)
#   "streams": { "landscape": {...}, "portrait": {...} }      (per-stream config)
#
# Supported resolutions: 144p 240p 360p 480p 720p 1080p 1440p 2160p
# Videos below max_resolution are NOT upsampled.

PREFIX=$(cat /etc/yt/nameprefix 2>/dev/null || echo "unknown")
MODE=$(cat /etc/yt/mode 2>/dev/null || echo "azure")

# --- Determine video directory ---
if [[ "$MODE" == "local" ]]; then
  VIDEO_DIR=$(grep '^VIDEO_DIR=' /etc/yt/local.conf 2>/dev/null | cut -d= -f2-)
  VIDEO_DIR="${VIDEO_DIR:-/mnt/videos}"
else
  KV_NAME="${PREFIX,,}-kv"
  VIDEO_DIR="/mnt/blobfuse2"
fi

PLAYLIST="/etc/yt/playlist.txt"
STATE_FILE="/etc/yt/playlist-state.json"
CONFIG_FILE="/etc/yt/schedule.json"
RUNTIME_PLAYLIST_FILE="/run/streamer-playlist.json"
SKIP_SIGNAL="/run/streamer-skip"
STOP_SIGNAL="/run/streamer-stop-after-current"
RESTART_SIGNAL="/run/streamer-restart-requested"
MANUAL_STOP="/run/streamer-manual-stop"
MANUAL_OVERRIDE="/run/streamer-manual-override"
CONTROL_HELPER="/usr/local/bin/streamer-control.py"
# Older updaters can deploy this script without installing its new helper.
if [[ ! -f "$CONTROL_HELPER" ]]; then
  install -m 755 "/opt/yt/services/streamer/streamer-control.py" "$CONTROL_HELPER"
fi
CONTROL_COMMAND=(python3 "$CONTROL_HELPER")
RECORDING_BACKUPS=0
RECORDING_RECURSIVE=0
load_recording_storage() {
  local selection
  local -a RECORDING_PATHS
  selection=$(timeout --kill-after=2s 25s "${CONTROL_COMMAND[@]}" storage-current --video-dir "$VIDEO_DIR" "$@") || return 1
  mapfile -t RECORDING_PATHS <<< "$selection"
  VIDEO_DIR="${RECORDING_PATHS[0]}"
  PLAYLIST="${RECORDING_PATHS[1]}/playlist.txt"
  STATE_FILE="${RECORDING_PATHS[1]}/playlist-state.json"
  RECORDING_BACKUPS="${RECORDING_PATHS[2]}"
  RECORDING_RECURSIVE="${RECORDING_PATHS[3]}"
  PLAYLIST_CONFIG="${RECORDING_PATHS[1]}/playlist-config.json"
}
if [[ "$MODE" == local ]]; then
  load_recording_storage || exit 1
fi
PLAYLIST_CONFIG="$(dirname "$PLAYLIST")/playlist-config.json"
CONTROL_REQUEST="/run/streamer-control-request.json"
ON_AIR_SIGNAL="/run/streamer-onair.json"
QUEUE_HOLD="/run/streamer-queue-hold"
PROGRESS_PORT_FILE="/run/streamer-progress-port.txt"
CONTROL_ENABLED=true
TELEMETRY_PID=""
PREFETCH_PID=""
TRANSPORT_DIR=""
STAGE_DIR=""
STAGE_PID=""
STAGE_READER=""
STAGE_GENERATION=""
CLIP_DIR=""
declare -A TRANSPORT_PIDS=()
CONTINUOUS_RTMP="${YT_CONTINUOUS_RTMP:-0}"
NEXT_LOCK_SECONDS="${YT_NEXT_CLIP_LOCK_SECONDS:-30}"
case "$CONTINUOUS_RTMP" in
  0|1) ;;
  *) echo "ERROR: YT_CONTINUOUS_RTMP must be 0 or 1" >&2; exit 1 ;;
esac
if [[ ! "$NEXT_LOCK_SECONDS" =~ ^[1-9][0-9]{0,2}$ || "$NEXT_LOCK_SECONDS" -gt 120 ]]; then
  echo "ERROR: YT_NEXT_CLIP_LOCK_SECONDS must be 1 to 120" >&2
  exit 1
fi
playback_control() { "${CONTROL_COMMAND[@]}" "$@"; }
cleanup_telemetry() {
  if [[ -n "$TELEMETRY_PID" ]]; then
    kill -TERM "$TELEMETRY_PID" 2>/dev/null || true
    wait "$TELEMETRY_PID" 2>/dev/null || true
    TELEMETRY_PID=""
  fi
  rm -f "$PROGRESS_PORT_FILE"
}
clean_clip_dir() {
  local dir="$1"
  [[ -n "$dir" ]] || return 0
  rm -f -- "$dir"/{plan.json,accepted,selection,profiles,metadata,reader.port,title,title-portrait,time,land.jpg,port.jpg,land.jpg.tmp,port.jpg.tmp}
  rmdir -- "$dir" || true
}
discard_lookahead() {
  if [[ -n "$STAGE_PID" ]]; then kill -KILL -- "-$STAGE_PID" 2>/dev/null || true; fi
  if [[ -n "$STAGE_READER" ]]; then kill -TERM "$STAGE_READER" 2>/dev/null || true; fi
  clean_clip_dir "$STAGE_DIR"
  STAGE_DIR="" STAGE_PID="" STAGE_READER="" STAGE_GENERATION=""
}
cleanup_stream() {
  local profile pid
  discard_lookahead
  for pid in "${FFMPEG_PID:-}" "$PREFETCH_PID" "${TRANSPORT_PIDS[@]}"; do
    if [[ -n "$pid" ]]; then kill -TERM "$pid" 2>/dev/null || true; fi
  done
  for pid in "${FFMPEG_PID:-}" "$PREFETCH_PID" "${TRANSPORT_PIDS[@]}"; do
    if [[ -n "$pid" ]]; then wait "$pid" 2>/dev/null || true; fi
  done
  cleanup_telemetry
  clean_clip_dir "$CLIP_DIR"
  if [[ -n "$TRANSPORT_DIR" ]]; then
    for profile in landscape portrait; do
      rm -f -- "$TRANSPORT_DIR/$profile.sock" "$TRANSPORT_DIR/$profile.done"
    done
    rm -f -- "$TRANSPORT_DIR/active.pid" "$TRANSPORT_DIR/active.tmp"
    rmdir -- "$TRANSPORT_DIR" || true
  fi
}
if [[ "$CONTINUOUS_RTMP" == 1 ]]; then
  trap cleanup_stream EXIT
  trap 'exit 0' TERM INT
else
  trap cleanup_telemetry EXIT
fi
rm -f "$SKIP_SIGNAL" "$QUEUE_HOLD"

# --- Resolution lookup tables ---
declare -A RES_HEIGHT=(
  [144p]=144 [240p]=240 [360p]=360 [480p]=480
  [720p]=720 [1080p]=1080 [1440p]=1440 [2160p]=2160
)
declare -A RES_BITRATE=(
  [144p]=400k  [240p]=700k  [360p]=1000k [480p]=1500k
  [720p]=3000k [1080p]=5000k [1440p]=8000k [2160p]=16000k
)
declare -A RES_BUFSIZE=(
  [144p]=800k   [240p]=1400k  [360p]=2000k  [480p]=3000k
  [720p]=6000k  [1080p]=10000k [1440p]=16000k [2160p]=32000k
)
declare -A RES_AUDIO=(
  [144p]=96k  [240p]=96k  [360p]=128k [480p]=128k
  [720p]=128k [1080p]=192k [1440p]=192k [2160p]=256k
)
OUTPUT_FPS=30
PREVIEW_FPS="${YT_PREVIEW_FPS:-1/10}"
case "$PREVIEW_FPS" in
  1/10|1) ;;
  *) echo "ERROR: YT_PREVIEW_FPS must be 1/10 or 1" >&2; exit 1 ;;
esac
GOP_SIZE=$((OUTPUT_FPS * 2))

echo "Streamer starting with prefix: $PREFIX"

# --- Read per-stream max resolution from config ---
LAND_MAX_RES="720p"
PORT_MAX_RES="1080p"
if [[ -f "$CONFIG_FILE" ]]; then
  eval "$(python3 -c "
import json
try:
  cfg = json.load(open('$CONFIG_FILE'))
  stream = cfg.get('stream', {})
  streams = cfg.get('streams', {})
  l = streams.get('landscape', {})
  p = streams.get('portrait', {})
  land_res = l.get('max_resolution') or stream.get('max_resolution', '720p')
  port_res = p.get('max_resolution') or '1080p'
  print(f\"LAND_MAX_RES='{land_res}'\")
  print(f\"PORT_MAX_RES='{port_res}'\")
except: pass
" 2>/dev/null)"
fi
# Validate resolutions
if [[ -z "${RES_HEIGHT[$LAND_MAX_RES]+x}" ]]; then LAND_MAX_RES="720p"; fi
if [[ -z "${RES_HEIGHT[$PORT_MAX_RES]+x}" ]]; then PORT_MAX_RES="1080p"; fi
LAND_MAX_H="${RES_HEIGHT[$LAND_MAX_RES]}"
LAND_MAXRATE="${RES_BITRATE[$LAND_MAX_RES]}"
LAND_BUFSIZE="${RES_BUFSIZE[$LAND_MAX_RES]}"
LAND_AUDIO_BR="${RES_AUDIO[$LAND_MAX_RES]}"
PORT_MAX_H="${RES_HEIGHT[$PORT_MAX_RES]}"
PORT_MAXRATE="${RES_BITRATE[$PORT_MAX_RES]}"
PORT_BUFSIZE="${RES_BUFSIZE[$PORT_MAX_RES]}"
PORT_AUDIO_BR="${RES_AUDIO[$PORT_MAX_RES]}"
# Input scaling uses the higher resolution
if [[ "$LAND_MAX_H" -ge "$PORT_MAX_H" ]]; then
  MAX_H="$LAND_MAX_H"
else
  MAX_H="$PORT_MAX_H"
fi
echo "Landscape max: $LAND_MAX_RES (${LAND_MAX_H}p, maxrate=$LAND_MAXRATE)"
echo "Portrait max: $PORT_MAX_RES (${PORT_MAX_H}p, maxrate=$PORT_MAXRATE)"

# --- Portrait dimensions (9:16 — width=PORT_MAX_H, height=PORT_MAX_H*16/9) ---
PORT_W="$PORT_MAX_H"
PORT_H=$(( PORT_MAX_H * 16 / 9 ))
if [[ "$CONTINUOUS_RTMP" == 1 ]]; then PORT_H=$(( (PORT_H + 1) / 2 * 2 )); fi
LAND_W=$(( (LAND_MAX_H * 16 + 9) / 18 * 2 ))
# Video pad offset: center video vertically in the portrait frame
# 16:9 video at PORT_W wide → video height = PORT_W * 9 / 16 = MAX_H * 9 / 16
PORT_VID_H=$(( PORT_W * 9 / 16 ))
PORT_PAD_Y=$(( (PORT_H - PORT_VID_H) / 2 + PORT_VID_H / 10 ))
# Font sizes scaled proportionally (base: 1080 wide)
PORT_FONT_CHURCH=$(( 42 * PORT_W / 1080 ))
PORT_FONT_LOCATION=$(( 32 * PORT_W / 1080 ))
PORT_FONT_TITLE=$(( 42 * PORT_W / 1080 ))
# Text Y positions scaled proportionally (pushed down to clear YouTube nav)
PORT_Y_CHURCH=$(( 360 * PORT_H / 1920 ))
PORT_Y_LOCATION=$(( 420 * PORT_H / 1920 ))
PORT_Y_TITLE=$(( 480 * PORT_H / 1920 ))
# Position just below the video for time display and progress bar
PORT_VID_BOTTOM=$(( PORT_PAD_Y + PORT_VID_H ))
PORT_FONT_TIME=$(( 24 * PORT_W / 1080 ))
echo "Portrait: ${PORT_W}x${PORT_H}"

# --- Read per-stream config ---
LANDSCAPE_KEY_NAME="youtube-stream-key"
PORTRAIT_KEY_NAME="youtube-stream-key-portrait"
BRANDING_NAME=""
BRANDING_LOCATION=""
LANDSCAPE_STREAM_NAME="Main Stream"
PORTRAIT_STREAM_NAME="Shorts / Vertical"
LAND_WATERMARK=false
PORT_WATERMARK=false
if [[ -f "$CONFIG_FILE" ]]; then
  eval "$(python3 -c "
import json
try:
  cfg = json.load(open('$CONFIG_FILE'))
  stream = cfg.get('stream', {})
  streams = cfg.get('streams', {})
  l = streams.get('landscape', {})
  p = streams.get('portrait', {})
  # Escape single quotes for bash
  def esc(s): return str(s).replace(\"'\", \"'\\\\\\\"'\\\\\\\"'\")
  print(f\"LANDSCAPE_KEY_NAME='{esc(l.get('stream_key_name', 'youtube-stream-key'))}'\")
  print(f\"PORTRAIT_KEY_NAME='{esc(p.get('stream_key_name', 'youtube-stream-key-portrait'))}'\")
  # Branding: prefer stream-level, fall back to portrait-level for backward compat
  bn = stream.get('branding_name') or p.get('church_name', '')
  bl = stream.get('branding_location') or p.get('church_location', '')
  print(f\"BRANDING_NAME='{esc(bn)}'\")
  print(f\"BRANDING_LOCATION='{esc(bl)}'\")
  print(f\"LANDSCAPE_STREAM_NAME='{esc(l.get('name', 'Main Stream'))}'\")
  print(f\"PORTRAIT_STREAM_NAME='{esc(p.get('name', 'Shorts / Vertical'))}'\")
  # Per-stream watermark (lower third toggle)
  lw = l.get('watermark', stream.get('watermark', False))
  pw = p.get('watermark', False)
  print(f\"LAND_WATERMARK={'true' if lw else 'false'}\")
  print(f\"PORT_WATERMARK={'true' if pw else 'false'}\")
except: pass
" 2>/dev/null)"
fi
# Set portrait variables from branding
PORTRAIT_CHURCH_NAME="$BRANDING_NAME"
PORTRAIT_CHURCH_LOCATION="$BRANDING_LOCATION"
echo "Landscape key name: $LANDSCAPE_KEY_NAME ($LANDSCAPE_STREAM_NAME)"
echo "Portrait key name: $PORTRAIT_KEY_NAME ($PORTRAIT_STREAM_NAME)"
echo "Lower third: landscape=$LAND_WATERMARK portrait=$PORT_WATERMARK"
if [[ -n "$BRANDING_NAME" ]]; then
  echo "Branding: $BRANDING_NAME — $BRANDING_LOCATION"
fi

# --- Fetch YouTube stream keys ---
fetch_stream_key() {
  local key_name="$1"
  local display_name="$2"
  if [[ "$MODE" == "local" ]]; then
    local key_file="/etc/yt/secrets/$key_name"
    local key
    key=$(cat "$key_file" 2>/dev/null | tr -d '[:space:]')
    if [[ -z "$key" ]]; then
      echo "WARNING: Stream key not found at $key_file ($display_name)" >&2
      return 1
    fi
    echo "$key"
  else
    local key
    key=$(az keyvault secret show \
      --vault-name "$KV_NAME" \
      --name "$key_name" \
      --query value \
      -o tsv 2>/dev/null || true)
    if [[ -z "$key" ]]; then
      echo "WARNING: '$key_name' secret not found in Key Vault '$KV_NAME' ($display_name)" >&2
      return 1
    fi
    echo "$key"
  fi
}

if [[ "$MODE" != "local" ]]; then
  echo "Logging in with managed identity..."
  az login --identity >/dev/null 2>&1
fi

LANDSCAPE_KEY=""
PORTRAIT_KEY=""
LANDSCAPE_KEY=$(fetch_stream_key "$LANDSCAPE_KEY_NAME" "$LANDSCAPE_STREAM_NAME") || true
PORTRAIT_KEY=$(fetch_stream_key "$PORTRAIT_KEY_NAME" "$PORTRAIT_STREAM_NAME") || true

if [[ -z "$LANDSCAPE_KEY" && -z "$PORTRAIT_KEY" ]]; then
  echo "ERROR: No stream keys available. At least one stream key is required."
  exit 1
fi

LANDSCAPE_RTMP=""
PORTRAIT_RTMP=""
[[ -n "$LANDSCAPE_KEY" ]] && LANDSCAPE_RTMP="rtmp://a.rtmp.youtube.com/live2/${LANDSCAPE_KEY}"
[[ -n "$PORTRAIT_KEY" ]] && PORTRAIT_RTMP="rtmp://a.rtmp.youtube.com/live2/${PORTRAIT_KEY}"

echo "Landscape RTMP: ${LANDSCAPE_RTMP:+configured}${LANDSCAPE_RTMP:-NOT AVAILABLE}"
echo "Portrait RTMP: ${PORTRAIT_RTMP:+configured}${PORTRAIT_RTMP:-NOT AVAILABLE}"

# --- Read shuffle config ---
SHUFFLE_FLAG=""
if [[ -f "$CONFIG_FILE" ]]; then
  SHUFFLE=$(python3 -c "
import json, sys
try:
  cfg = json.load(open('$CONFIG_FILE'))
  print(cfg.get('stream', {}).get('shuffle', False))
except: pass
" 2>/dev/null || true)
  if [[ "$SHUFFLE" == "True" ]]; then
    SHUFFLE_FLAG="--shuffle"
  fi
fi

# Overlay fonts
WM_FONT_SERIF="/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
if [[ ! -f "$WM_FONT_SERIF" ]]; then
  WM_FONT_SERIF="/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
fi
WM_FONT_SANS="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
if [[ ! -f "$WM_FONT_SANS" ]]; then
  WM_FONT_SANS="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
fi

# --- Generate playlist ---
prepare_library() {
  local saved_index saved_file index
  local -a options=()
  local -a bookmark
  if [[ -n "$SHUFFLE_FLAG" ]]; then options+=("$SHUFFLE_FLAG"); fi
  if [[ "$RECORDING_RECURSIVE" == 1 ]]; then options+=(--recursive); fi
  bash /usr/local/bin/generate-playlist.sh "${options[@]}" "$VIDEO_DIR" "$PLAYLIST" "$PLAYLIST_CONFIG" || return 1
  # Unescape ffmpeg concat quoting so bookmarks match the actual paths.
  mapfile -t VIDEOS < <(grep "^file " "$PLAYLIST" | sed "s/^file '//;s/'$//" | sed "s/'\\\\''/'/g")
  NUM_VIDEOS=${#VIDEOS[@]}
  if [[ $NUM_VIDEOS -eq 0 ]]; then
    echo "ERROR: No videos in playlist"
    return 1
  fi
  echo "Playlist: $NUM_VIDEOS videos"
  START_INDEX=0
  if [[ -f "$STATE_FILE" ]]; then
    mapfile -t bookmark < <(python3 -c '
import json, sys
with open(sys.argv[1]) as f:
    state = json.load(f)
    index = state.get("index")
    print(index if type(index) is int and index >= 0 else 0)
    print(state.get("file", ""))
' "$STATE_FILE" 2>/dev/null)
    saved_index=${bookmark[0]:-0}
    saved_file=${bookmark[1]:-}
    if [[ -n "$saved_file" ]]; then
      if [[ "$saved_index" -lt "$NUM_VIDEOS" && "${VIDEOS[$saved_index]}" == "$saved_file" ]]; then
        START_INDEX=$(( (saved_index + 1) % NUM_VIDEOS ))
        echo "Resuming after bookmark: starting at $START_INDEX"
        return 0
      fi
      for index in "${!VIDEOS[@]}"; do
        if [[ "${VIDEOS[$index]}" == "$saved_file" ]]; then
          START_INDEX=$(( (index + 1) % NUM_VIDEOS ))
          echo "Resuming after bookmark: starting at $START_INDEX"
          break
        fi
      done
    fi
  fi
}
prepare_library || exit 1

# --- Build ffmpeg scale filter ---
# Downscale videos above max resolution; never upscale.
# scale=-2:N ensures width is divisible by 2 (required by libx264).
SCALE_FILTER="scale=-2:'min(ih,${MAX_H})':force_original_aspect_ratio=decrease"

PREVIEW_LANDSCAPE="/opt/yt/web/frontend/stream-preview.jpg"
PREVIEW_PORTRAIT="/opt/yt/web/frontend/stream-preview-portrait.jpg"
NORMALIZE_AUDIO="loudnorm=I=-14:TP=-1:LRA=11,aresample=44100:async=1000:first_pts=0"
LAND_FRAME=""
PORT_GEOMETRY="scale=${PORT_W}:-2:force_original_aspect_ratio=decrease,pad=${PORT_W}:${PORT_H}:(ow-iw)/2:${PORT_PAD_Y}:black"
SOURCE_OUTPUT_ARGS=()
SOURCE_PACE=(-re)
if [[ "$CONTINUOUS_RTMP" == 1 ]]; then
  LAND_FRAME="scale=${LAND_W}:${LAND_MAX_H}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=${LAND_W}:${LAND_MAX_H}:(ow-iw)/2:(oh-ih)/2,setsar=1,"
  PORT_GEOMETRY="scale=${PORT_W}:${PORT_H}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=${PORT_W}:${PORT_H}:(ow-iw)/2:min(${PORT_PAD_Y}\,oh-ih):black,setsar=1"
  SOURCE_OUTPUT_ARGS=(-tune zerolatency -ac 2 -flush_packets 1 -flvflags no_duration_filesize+no_sequence_end)
  # Let the encoder fill its audio lookahead without waiting six seconds on the air.
  SOURCE_PACE=(-re -readrate_initial_burst 6)
fi

prepare_recording() {
  local display_duration remaining_duration
  BASENAME=$(basename "$VIDEO")
  TITLE="${BASENAME%.*}"  # filename without extension (default)

  # Check for custom display title in playlist config
  CUSTOM_TITLE=$(python3 -c "
import json, sys
try:
    cfg = json.load(open(sys.argv[2]))
    for v in cfg.get('videos', []):
        if v.get('file') == sys.argv[1] and v.get('title'):
            print(v['title'])
            break
except: pass
" "${VIDEO#"${VIDEO_DIR%/}/"}" "$PLAYLIST_CONFIG" 2>/dev/null || true)
  if [[ -n "$CUSTOM_TITLE" ]]; then
    TITLE="$CUSTOM_TITLE"
  fi
  TITLE=$(playback_control title --text "$TITLE")

  echo "[$INDEX/$((NUM_VIDEOS-1))] Streaming: $BASENAME"
  echo "  Title: $TITLE"

  # Probe the input resolution to decide whether to scale
  INPUT_SIZE=$(ffprobe -v error -select_streams v:0 \
    -show_entries stream=width,height -of csv=p=0:s=x "$VIDEO" 2>/dev/null || echo "0x0")
  INPUT_W=${INPUT_SIZE%x*}
  INPUT_H=${INPUT_SIZE#*x}
  [[ "$INPUT_W" =~ ^[0-9]+$ && "$INPUT_H" =~ ^[0-9]+$ ]] || { INPUT_W=0; INPUT_H=0; }
  PORT_CONTENT_H=$PORT_VID_H
  if [[ "$INPUT_W" -gt 0 ]]; then
    PORT_CONTENT_H=$(( ((INPUT_H * PORT_W + INPUT_W) / (2 * INPUT_W)) * 2 ))
  fi
  PORT_TIME_Y=$(( PORT_PAD_Y + PORT_CONTENT_H + 10 ))
  if [[ "$PORT_TIME_Y" -gt $((PORT_H - PORT_FONT_TIME - 20)) ]]; then
    PORT_TIME_Y=$(( PORT_H - PORT_FONT_TIME - 20 ))
  fi

  # Build video filter chain
  # SCALE_VF: common scaling (applied to all outputs)
  # LANDSCAPE_WM: landscape-only watermark/HUD (NOT applied to portrait)
  SCALE_VF=()
  if [[ "$INPUT_H" -gt "$MAX_H" ]]; then
    echo "  Input ${INPUT_H}p > max ${MAX_H}p — downscaling"
    SCALE_VF+=("$SCALE_FILTER")
  else
    echo "  Input ${INPUT_H}p <= max ${MAX_H}p — no scaling"
  fi
  # YouTube ingest requires a steady cadence. Duplicate sparse source frames
  # (including the historical 1 fps static-image videos) before output splits,
  # then pace those duplicates so the FLV muxer does not release them in bursts.
  if [[ "${CONTINUOUS_RTMP:-0}" == 1 ]]; then
    SCALE_VF+=("fps=${OUTPUT_FPS}:start_time=0")
  else
    SCALE_VF+=("fps=${OUTPUT_FPS}:start_time=0" "realtime")
  fi

  # --- Prepare title/upnext text files (used by landscape watermark and portrait overlays) ---
  MAX_LINE=55
  TITLE_FILE="/tmp/streamer-title.txt"
  if [[ -n "${CLIP_DIR:-}" ]]; then TITLE_FILE="$CLIP_DIR/title"; fi
  NUM_LINES=1
  if [[ ${#TITLE} -gt $MAX_LINE ]]; then
    NUM_LINES=2
  fi
  if [[ $NUM_LINES -eq 2 ]]; then
    TARGET=$(( ${#TITLE} / 2 ))
    BEST=-1
    for ((d=0; d < ${#TITLE}; d++)); do
      FWD=$((TARGET + d))
      BWD=$((TARGET - d))
      if [[ $FWD -lt ${#TITLE} && "${TITLE:FWD:1}" == " " ]]; then
        BEST=$FWD; break
      fi
      if [[ $BWD -gt 0 && "${TITLE:BWD:1}" == " " ]]; then
        BEST=$BWD; break
      fi
    done
    if [[ $BEST -gt 0 ]]; then
      printf '%s\n%s' "${TITLE:0:BEST}" "${TITLE:BEST+1}" > "$TITLE_FILE"
    else
      printf '%s' "$TITLE" > "$TITLE_FILE"
    fi
  else
    printf '%s' "$TITLE" > "$TITLE_FILE"
  fi

  UPNEXT_FILE="/tmp/streamer-upnext.txt"
  NEXT_INDEX=$(( (INDEX + 1) % NUM_VIDEOS ))
  NEXT_BASENAME=$(basename "${VIDEOS[$NEXT_INDEX]}")
  NEXT_DISPLAY="${NEXT_BASENAME%.*}"
  NEXT_CUSTOM=$(python3 -c "
import json, sys
try:
    cfg = json.load(open(sys.argv[2]))
    for v in cfg.get('videos', []):
        if v.get('file') == sys.argv[1] and v.get('title'):
            print(v['title'])
            break
except: pass
" "${VIDEOS[$NEXT_INDEX]#"${VIDEO_DIR%/}/"}" "$PLAYLIST_CONFIG" 2>/dev/null || true)
  if [[ -n "$NEXT_CUSTOM" ]]; then
    NEXT_DISPLAY="$NEXT_CUSTOM"
  fi
  NEXT_DISPLAY=$(playback_control title --text "$NEXT_DISPLAY")
  NEXT_TITLE="Up Next: ${NEXT_DISPLAY}"
  if [[ -n "${CLIP_DIR:-}" ]]; then
    : # A prepared encoder reads the live Up Next overlays without changing them.
  elif [[ ${#NEXT_TITLE} -gt $MAX_LINE ]]; then
    TARGET=$(( ${#NEXT_TITLE} / 2 ))
    BEST=-1
    for ((d=0; d < ${#NEXT_TITLE}; d++)); do
      FWD=$((TARGET + d))
      BWD=$((TARGET - d))
      if [[ $FWD -lt ${#NEXT_TITLE} && "${NEXT_TITLE:FWD:1}" == " " ]]; then
        BEST=$FWD; break
      fi
      if [[ $BWD -gt 0 && "${NEXT_TITLE:BWD:1}" == " " ]]; then
        BEST=$BWD; break
      fi
    done
    if [[ $BEST -gt 0 ]]; then
      printf '%s\n%s' "${NEXT_TITLE:0:BEST}" "${NEXT_TITLE:BEST+1}" > "$UPNEXT_FILE"
    else
      printf '%s' "$NEXT_TITLE" > "$UPNEXT_FILE"
    fi
  else
    printf '%s' "$NEXT_TITLE" > "$UPNEXT_FILE"
  fi

  # Alpha expressions for 41s cycle: 33s main visible, 0.5s crossfade, 7s up-next, 0.5s crossfade
  ALPHA_MAIN='if(lt(mod(t\,41)\,32.5)\,1\,if(lt(mod(t\,41)\,33)\,(33-mod(t\,41))/0.5\,if(lt(mod(t\,41)\,40)\,0\,(mod(t\,41)-40)/0.5)))'
  ALPHA_NEXT='if(lt(mod(t\,41)\,32.5)\,0\,if(lt(mod(t\,41)\,33)\,(mod(t\,41)-32.5)/0.5\,if(lt(mod(t\,41)\,40)\,1\,(41-mod(t\,41))/0.5)))'

  # --- Portrait title files (tighter wrap for larger font) ---
  PORT_MAX_LINE=40
  PORT_TITLE_FILE="/tmp/streamer-title-portrait.txt"
  if [[ -n "${CLIP_DIR:-}" ]]; then PORT_TITLE_FILE="$CLIP_DIR/title-portrait"; fi
  playback_control wrap --text "$TITLE" --width "$PORT_MAX_LINE" --lines 3 > "$PORT_TITLE_FILE"
  PORT_UPNEXT_FILE="/tmp/streamer-upnext-portrait.txt"
  if [[ -z "${CLIP_DIR:-}" ]]; then
    playback_control wrap --text "$NEXT_TITLE" --width "$PORT_MAX_LINE" --lines 3 > "$PORT_UPNEXT_FILE"
  fi

  LANDSCAPE_WM=()
  if [[ "$LAND_WATERMARK" == true && -f "$WM_FONT_SANS" ]]; then
    TITLE_FONTSIZE="h/22"
    if [[ ${#TITLE} -gt $((MAX_LINE * 2)) ]]; then
      TITLE_FONTSIZE="h/28"
    fi
    UPNEXT_FONTSIZE="h/22"
    if [[ ${#NEXT_TITLE} -gt $((MAX_LINE * 2)) ]]; then
      UPNEXT_FONTSIZE="h/28"
    fi

    # Broadcast-style lower third:
    # Single semi-transparent background bar, church name always visible,
    # title and "up next" crossfade on a 41s cycle
    LANDSCAPE_LOWER_THIRD="${BRANDING_NAME}"
    if [[ -n "$BRANDING_LOCATION" ]]; then
      LANDSCAPE_LOWER_THIRD="${LANDSCAPE_LOWER_THIRD} - ${BRANDING_LOCATION}"
    fi
    LANDSCAPE_WM+=("drawbox=x=0:y=ih-ih/6:w=iw:h=ih/6:color=black@0.5:t=fill")
    if [[ -n "$LANDSCAPE_LOWER_THIRD" ]]; then
      LANDSCAPE_WM+=("drawtext=fontfile=${WM_FONT_SERIF}:text='${LANDSCAPE_LOWER_THIRD}':fontsize=h/32:fontcolor=white@0.9:shadowcolor=black@0.6:shadowx=2:shadowy=2:x=w/30:y=h-h/7")
    fi
    LANDSCAPE_WM+=("drawtext=fontfile=${WM_FONT_SANS}:textfile=${TITLE_FILE}:fontsize=${TITLE_FONTSIZE}:fontcolor=white:shadowcolor=black@0.8:shadowx=3:shadowy=3:x=w/30:y=h-h/7+h/26:alpha=${ALPHA_MAIN}")
    LANDSCAPE_WM+=("drawtext=fontfile=${WM_FONT_SANS}:textfile=${UPNEXT_FILE}:reload=${OUTPUT_FPS}:fontsize=${UPNEXT_FONTSIZE}:fontcolor=white:shadowcolor=black@0.8:shadowx=3:shadowy=3:x=w/30:y=h-h/7+h/26:alpha=${ALPHA_NEXT}")
  fi

  # Build -vf argument as an array (avoids word-splitting issues with spaces in text)
  # Probe video duration and write "now playing" state for the web UI
  DURATION=$(ffprobe -v error -show_entries format=duration \
    -of csv=p=0 "$VIDEO" 2>/dev/null || echo "0")
  [[ "$DURATION" =~ ^[0-9]+([.][0-9]+)?$ ]] || DURATION=0
  display_duration=${DURATION%%.*}

  # Elapsed/duration time display (bottom right)
  if [[ "$display_duration" -gt 0 ]]; then
    # Build time display: MM:SS if duration < 1h, else H:MM:SS
    # Use textfile= instead of text= to avoid filter graph escaping issues entirely.
    # File content is read directly by drawtext — colons/commas are literal.
    TIME_FILE="/tmp/streamer-time.txt"
    if [[ -n "${CLIP_DIR:-}" ]]; then TIME_FILE="$CLIP_DIR/time"; fi
    if [[ -f "$WM_FONT_SANS" ]]; then
      if [[ "$display_duration" -ge 3600 ]]; then
        DUR_H=$((display_duration/3600))
        DUR_M=$(( (display_duration%3600)/60 ))
        DUR_S=$((display_duration%60))
        DUR_FMT=$(printf '%d:%02d:%02d' "$DUR_H" "$DUR_M" "$DUR_S")
        printf '%%{eif:trunc(min(t+%s,%d)/3600):d}:%%{eif:mod(trunc(min(t+%s,%d)/60),60):d:2}:%%{eif:mod(trunc(min(t+%s,%d)),60):d:2} / %s' \
          "$RESUME_SECONDS" "$display_duration" "$RESUME_SECONDS" "$display_duration" "$RESUME_SECONDS" "$display_duration" "$DUR_FMT" > "$TIME_FILE"
      else
        DUR_M=$((display_duration/60))
        DUR_S=$((display_duration%60))
        DUR_FMT=$(printf '%d:%02d' "$DUR_M" "$DUR_S")
        printf '%%{eif:trunc(min(t+%s,%d)/60):d}:%%{eif:mod(trunc(min(t+%s,%d)),60):d:2} / %s' \
          "$RESUME_SECONDS" "$display_duration" "$RESUME_SECONDS" "$display_duration" "$DUR_FMT" > "$TIME_FILE"
      fi
      LANDSCAPE_WM+=("drawtext=fontfile=${WM_FONT_SANS}:textfile=${TIME_FILE}:fontsize=h/40:fontcolor=white@0.8:shadowcolor=black@0.6:shadowx=1:shadowy=1:x=w-tw-w/30:y=h-h/20")
    fi
  fi

  # --- Portrait HUD: time display just below video ---
  PORTRAIT_HUD=""
  if [[ "$PORT_WATERMARK" == true && "$display_duration" -gt 0 && -f "$WM_FONT_SANS" ]]; then
    PORTRAIT_HUD=",drawtext=fontfile=${WM_FONT_SANS}:textfile=${TIME_FILE}:fontsize=${PORT_FONT_TIME}:fontcolor=white@0.8:box=1:boxcolor=black@0.6:boxborderw=4:shadowcolor=black@0.6:shadowx=1:shadowy=1:x=w-tw-w/15:y=${PORT_TIME_Y}"
  fi

  # --- Portrait branding chain (organization name + location above video) ---
  PORTRAIT_BRANDING=""
  if [[ "$PORT_WATERMARK" == true && -n "$PORTRAIT_CHURCH_NAME" && -f "$WM_FONT_SERIF" ]]; then
    PORTRAIT_BRANDING="${PORTRAIT_BRANDING},drawtext=fontfile=${WM_FONT_SERIF}:text='${PORTRAIT_CHURCH_NAME}':fontsize=${PORT_FONT_CHURCH}:fontcolor=white:x=(w-tw)/2:y=${PORT_Y_CHURCH}"
  fi
  if [[ "$PORT_WATERMARK" == true && -n "$PORTRAIT_CHURCH_LOCATION" && -f "$WM_FONT_SANS" ]]; then
    PORTRAIT_BRANDING="${PORTRAIT_BRANDING},drawtext=fontfile=${WM_FONT_SANS}:text='${PORTRAIT_CHURCH_LOCATION}':fontsize=${PORT_FONT_LOCATION}:fontcolor=white@0.85:x=(w-tw)/2:y=${PORT_Y_LOCATION}"
  fi

  # --- Portrait title/upnext overlays (cycling text) ---
  PORTRAIT_TITLE_OVERLAYS=""
  if [[ "$PORT_WATERMARK" == true && -f "$WM_FONT_SANS" ]]; then
    PORTRAIT_TITLE_OVERLAYS=",drawtext=fontfile=${WM_FONT_SANS}:textfile=${PORT_TITLE_FILE}:fontsize=${PORT_FONT_TITLE}:fontcolor=white:shadowcolor=black@0.8:shadowx=2:shadowy=2:x=(w-tw)/2:y=${PORT_Y_TITLE}:alpha=${ALPHA_MAIN}"
    PORTRAIT_TITLE_OVERLAYS="${PORTRAIT_TITLE_OVERLAYS},drawtext=fontfile=${WM_FONT_SANS}:textfile=${PORT_UPNEXT_FILE}:reload=${OUTPUT_FPS}:fontsize=${PORT_FONT_TITLE}:fontcolor=white@0.85:shadowcolor=black@0.8:shadowx=2:shadowy=2:x=(w-tw)/2:y=${PORT_Y_TITLE}:alpha=${ALPHA_NEXT}"
  fi

  # Common VF string (scale only — for portrait and pre-split in dual mode)
  COMMON_VF_STRING=""
  if [[ ${#SCALE_VF[@]} -gt 0 ]]; then
    COMMON_VF_STRING="$(IFS=,; echo "${SCALE_VF[*]}"),"
  fi

  # Full landscape VF string (scale + watermark — for landscape-only mode)
  ALL_LANDSCAPE=("${SCALE_VF[@]}" "${LANDSCAPE_WM[@]}")
  LANDSCAPE_VF_STRING=""
  if [[ ${#ALL_LANDSCAPE[@]} -gt 0 ]]; then
    LANDSCAPE_VF_STRING="$(IFS=,; echo "${ALL_LANDSCAPE[*]}"),"
  fi

  # Landscape watermark chain (applied after split in dual mode)
  LANDSCAPE_WM_CHAIN="null"
  if [[ ${#LANDSCAPE_WM[@]} -gt 0 ]]; then
    LANDSCAPE_WM_CHAIN="$(IFS=,; echo "${LANDSCAPE_WM[*]}")"
  fi

  # Check if input has an audio stream
  HAS_AUDIO=$(ffprobe -v error -select_streams a:0 \
    -show_entries stream=codec_type -of csv=p=0 "$VIDEO" 2>/dev/null || echo "")

  EXTRA_INPUTS=()
  if [[ -z "$HAS_AUDIO" || "$CONTINUOUS_RTMP" == 1 ]]; then
    remaining_duration=$(python3 -c 'import sys; print(f"{max(0, float(sys.argv[1])-float(sys.argv[2])):.6f}")' "$DURATION" "$RESUME_SECONDS")
  fi
  if [[ -z "$HAS_AUDIO" ]]; then
    echo "  No audio stream — generating silence"
    EXTRA_INPUTS=("-f" "lavfi" "-t" "$remaining_duration" "-i" "anullsrc=r=44100:cl=stereo")
    if [[ "${CONTINUOUS_RTMP:-0}" == 1 ]]; then EXTRA_INPUTS=("${SOURCE_PACE[@]}" "${EXTRA_INPUTS[@]}"); fi
    AUDIO_FILTER="[1:a]aresample=44100:async=1000:first_pts=0[audio]"
  else
    AUDIO_FILTER="[0:a:0]${NORMALIZE_AUDIO}"
    if [[ "$CONTINUOUS_RTMP" == 1 ]]; then
      # Some recordings end their audio track before the last video frames.
      AUDIO_FILTER+=",apad=whole_dur=${remaining_duration}"
    fi
    AUDIO_FILTER+="[audio]"
  fi
}

active_profiles() {
  STREAM_LANDSCAPE=false
  STREAM_PORTRAIT=false
  if [[ -f /run/streamer-active-landscape && -n "$LANDSCAPE_RTMP" ]]; then
    STREAM_LANDSCAPE=true
  fi
  if [[ -f /run/streamer-active-portrait && -n "$PORTRAIT_RTMP" ]]; then
    STREAM_PORTRAIT=true
  fi

  # Fallback: only when NO signal files exist (before scheduler first runs)
  if [[ ! -f /run/streamer-active-landscape && ! -f /run/streamer-active-portrait ]]; then
    if [[ -n "$LANDSCAPE_RTMP" ]]; then
      STREAM_LANDSCAPE=true
    elif [[ -n "$PORTRAIT_RTMP" ]]; then
      STREAM_PORTRAIT=true
    fi
  fi
  ACTIVE_PROFILES=()
  if [[ "$STREAM_LANDSCAPE" == true ]]; then ACTIVE_PROFILES+=(landscape); fi
  if [[ "$STREAM_PORTRAIT" == true ]]; then ACTIVE_PROFILES+=(portrait); fi
}

transport_setup() {
  local profile pid size bitrate bufsize audio target attempt
  local helper=/usr/local/bin/streamer-transport.py
  if [[ ! -r "$helper" ]]; then helper=/opt/yt/services/streamer/streamer-transport.py; fi
  [[ -r "$helper" ]] || { echo "ERROR: Continuous RTMP helper not installed"; return 1; }
  if [[ -z "$TRANSPORT_DIR" ]]; then
    TRANSPORT_DIR=$(mktemp -d "$(dirname "$PROGRESS_PORT_FILE")/streamer-rtmp.XXXXXX")
  fi
  for profile in "${!TRANSPORT_PIDS[@]}"; do
    if [[ " ${ACTIVE_PROFILES[*]} " != *" $profile "* ]]; then
      pid="${TRANSPORT_PIDS[$profile]}"
      kill -TERM "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
      unset 'TRANSPORT_PIDS[$profile]'
    fi
  done
  for profile in "${ACTIVE_PROFILES[@]}"; do
    if [[ -z "${TRANSPORT_PIDS[$profile]:-}" ]]; then
      if [[ "$profile" == landscape ]]; then
        size="${LAND_W}x${LAND_MAX_H}" bitrate="$LAND_MAXRATE" bufsize="$LAND_BUFSIZE" audio="$LAND_AUDIO_BR"
        target="$LANDSCAPE_RTMP"
      else
        size="${PORT_W}x${PORT_H}" bitrate="$PORT_MAXRATE" bufsize="$PORT_BUFSIZE" audio="$PORT_AUDIO_BR"
        target="$PORTRAIT_RTMP"
      fi
      YT_RTMP_TARGET="$target" python3 "$helper" --profile "$profile" --socket "$TRANSPORT_DIR/$profile.sock" \
        --gate "$TRANSPORT_DIR/active.pid" --size "$size" --bitrate "$bitrate" --bufsize "$bufsize" --audio-bitrate "$audio" &
      TRANSPORT_PIDS[$profile]=$!
    fi
  done
  for profile in "${ACTIVE_PROFILES[@]}"; do
    for attempt in {1..210}; do
      kill -0 "${TRANSPORT_PIDS[$profile]}" 2>/dev/null || return 1
      if [[ -S "$TRANSPORT_DIR/$profile.sock" ]]; then break; fi
      sleep 0.1
    done
    [[ -S "$TRANSPORT_DIR/$profile.sock" ]] || return 1
    rm -f -- "$TRANSPORT_DIR/$profile.done"
  done
  LAND_TARGET="unix://$TRANSPORT_DIR/landscape.sock"
  PORT_TARGET="unix://$TRANSPORT_DIR/portrait.sock"
}

transport_alive() {
  local pid
  for pid in "${TRANSPORT_PIDS[@]}"; do kill -0 "$pid" 2>/dev/null || return 1; done
}

transport_drained() {
  local profile drained expected="$1"
  for profile in "${ACTIVE_PROFILES[@]}"; do
    [[ -f "$TRANSPORT_DIR/$profile.done" ]] || return 1
    drained=""
    read -r drained < "$TRANSPORT_DIR/$profile.done" || true
    [[ "$drained" == "$expected" ]] || return 1
  done
}

read_clip_identity() {
  VIDEO="${CONTROL_PLAYBACK[0]}"
  CURRENT_ORDINARY="${CONTROL_PLAYBACK[1]}"
  INDEX="${CONTROL_PLAYBACK[2]}"
  CURRENT_INTERSTITIAL=false
  if [[ ${#CONTROL_PLAYBACK[@]} -eq 6 ]]; then CURRENT_INTERSTITIAL=true; fi
}

prepare_clip() {
  INPUT_FLAGS=()
  INPUT_PACE=("${SOURCE_PACE[@]}")
  if [[ "$CURRENT_INTERSTITIAL" == true ]]; then
    RESUME_SECONDS=0
    DURATION="${CONTROL_PLAYBACK[5]}"
    INPUT_FLAGS=(-xerror -protocol_whitelist file -f mov)
    EXTRA_INPUTS=()
    PORTRAIT_INPUT=0
    if [[ -n "${CONTROL_PLAYBACK[4]}" ]]; then
      EXTRA_INPUTS=("${SOURCE_PACE[@]}" -protocol_whitelist file -f mov -i "${CONTROL_PLAYBACK[4]}")
      PORTRAIT_INPUT=1
    fi
    CLIP_VIDEO="fps=${OUTPUT_FPS}:start_time=0,trim=duration=${DURATION},realtime"
    if [[ "$CONTINUOUS_RTMP" == 1 ]]; then CLIP_VIDEO="${CLIP_VIDEO%,realtime}"; fi
    CLIP_LAND="scale=-2:'min(ih,${LAND_MAX_H})':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1,${CLIP_VIDEO}"
    if [[ -n "$LAND_FRAME" ]]; then CLIP_LAND="${LAND_FRAME}${CLIP_VIDEO}"; fi
    CLIP_PORT="scale=${PORT_W}:${PORT_H}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=${PORT_W}:${PORT_H}:(ow-iw)/2:(oh-ih)/2,setsar=1,${CLIP_VIDEO}"
    AUDIO_FILTER="[0:a:0]atrim=duration=${DURATION},${NORMALIZE_AUDIO}[audio]"
    echo "  Interstitial: ${CONTROL_PLAYBACK[3]}"
  else
    prepare_recording
  fi

  # --- Build filter_complex and output args based on active streams ---
  OUTPUT_ARGS=()
  local land_preview="$PREVIEW_LANDSCAPE" port_preview="$PREVIEW_PORTRAIT"
  # JPEG requires full-range YUV even when the stream uses limited range.
  local -a preview_flags=(-c:v mjpeg -threads:v 1 -pix_fmt yuvj420p -color_range pc)
  if [[ -n "$CLIP_DIR" ]]; then
    land_preview="$CLIP_DIR/land.jpg" port_preview="$CLIP_DIR/port.jpg"
    preview_flags+=(-atomic_writing 1)
  fi

  if [[ "$STREAM_LANDSCAPE" == true && "$STREAM_PORTRAIT" == true ]]; then
    if [[ "$CURRENT_INTERSTITIAL" == true ]]; then
      FILTER_COMPLEX="[0:v]${CLIP_LAND},split=2[land][prev_land_src];\
[prev_land_src]fps=${PREVIEW_FPS},scale=640:-2:out_range=full[preview_land];\
[${PORTRAIT_INPUT}:v]${CLIP_PORT},split=2[portrait][prev_port_src];\
[prev_port_src]fps=${PREVIEW_FPS},scale=-2:480:out_range=full[preview_port];\
${AUDIO_FILTER};[audio]asplit=2[audio_land][audio_port]"
    else
      # Dual output: scale before split, watermark on landscape branch only
      FILTER_COMPLEX="[0:v]${COMMON_VF_STRING}split=3[land_src][port_src][prev_land_src];\
[land_src]${LAND_FRAME}${LANDSCAPE_WM_CHAIN}[land];\
[prev_land_src]${LAND_FRAME}fps=${PREVIEW_FPS},scale=640:-2:out_range=full[preview_land];\
[port_src]${PORT_GEOMETRY}${PORTRAIT_BRANDING}${PORTRAIT_TITLE_OVERLAYS}${PORTRAIT_HUD},\
split=2[portrait][prev_port_src];\
[prev_port_src]fps=${PREVIEW_FPS},scale=-2:480:out_range=full[preview_port];\
${AUDIO_FILTER};\
[audio]asplit=2[audio_land][audio_port]"
    fi
    OUTPUT_ARGS+=(
      -map "[land]" -map "[audio_land]"
      -c:v libx264 -preset veryfast -r "$OUTPUT_FPS" -fps_mode cfr
      -b:v "$LAND_MAXRATE" -minrate "$LAND_MAXRATE" -maxrate "$LAND_MAXRATE" -bufsize "$LAND_BUFSIZE"
      -g "$GOP_SIZE" -keyint_min "$GOP_SIZE" -sc_threshold 0
      -x264-params "nal-hrd=cbr:force-cfr=1" -pix_fmt yuv420p
      -c:a aac -b:a "$LAND_AUDIO_BR" -ar 44100
      "${SOURCE_OUTPUT_ARGS[@]}" -f flv "$LAND_TARGET"
      -map "[portrait]" -map "[audio_port]"
      -c:v libx264 -preset veryfast -r "$OUTPUT_FPS" -fps_mode cfr
      -b:v "$PORT_MAXRATE" -minrate "$PORT_MAXRATE" -maxrate "$PORT_MAXRATE" -bufsize "$PORT_BUFSIZE"
      -g "$GOP_SIZE" -keyint_min "$GOP_SIZE" -sc_threshold 0
      -x264-params "nal-hrd=cbr:force-cfr=1" -pix_fmt yuv420p
      -c:a aac -b:a "$PORT_AUDIO_BR" -ar 44100
      "${SOURCE_OUTPUT_ARGS[@]}" -f flv "$PORT_TARGET"
      -map "[preview_land]"
      -update 1 "${preview_flags[@]}" -q:v 3 "$land_preview"
      -map "[preview_port]"
      -update 1 "${preview_flags[@]}" -q:v 3 "$port_preview"
    )
  elif [[ "$STREAM_LANDSCAPE" == true ]]; then
    # Landscape only (original behavior)
    if [[ -z "$CLIP_DIR" ]]; then rm -f "$PREVIEW_PORTRAIT"; fi
    LAND_FILTER="${LANDSCAPE_VF_STRING:-}"
    if [[ -n "$LAND_FRAME" ]]; then LAND_FILTER="${COMMON_VF_STRING}${LAND_FRAME}${LANDSCAPE_WM_CHAIN},"; fi
    if [[ "$CURRENT_INTERSTITIAL" == true ]]; then LAND_FILTER="${CLIP_LAND},"; fi
    FILTER_COMPLEX="[0:v]${LAND_FILTER}split=2[stream][prev];[prev]fps=${PREVIEW_FPS},scale=640:-2:out_range=full[preview];${AUDIO_FILTER}"
    OUTPUT_ARGS+=(
      -map "[stream]" -map "[audio]"
      -c:v libx264 -preset veryfast -r "$OUTPUT_FPS" -fps_mode cfr
      -b:v "$LAND_MAXRATE" -minrate "$LAND_MAXRATE" -maxrate "$LAND_MAXRATE" -bufsize "$LAND_BUFSIZE"
      -g "$GOP_SIZE" -keyint_min "$GOP_SIZE" -sc_threshold 0
      -x264-params "nal-hrd=cbr:force-cfr=1" -pix_fmt yuv420p
      -c:a aac -b:a "$LAND_AUDIO_BR" -ar 44100
      "${SOURCE_OUTPUT_ARGS[@]}" -f flv "$LAND_TARGET"
      -map "[preview]"
      -update 1 "${preview_flags[@]}" -q:v 3 "$land_preview"
    )
  elif [[ "$STREAM_PORTRAIT" == true ]]; then
    # Portrait only (no landscape watermark — portrait has its own overlays)
    if [[ -z "$CLIP_DIR" ]]; then rm -f "$PREVIEW_LANDSCAPE"; fi
    if [[ "$CURRENT_INTERSTITIAL" == true ]]; then
      PORT_FILTER="$CLIP_PORT"
    else
      PORT_FILTER="${COMMON_VF_STRING}${PORT_GEOMETRY}${PORTRAIT_BRANDING}${PORTRAIT_TITLE_OVERLAYS}${PORTRAIT_HUD}"
    fi
    FILTER_COMPLEX="[0:v]${PORT_FILTER},\
split=2[portrait][prev_port];\
[prev_port]fps=${PREVIEW_FPS},scale=-2:480:out_range=full[preview];\
${AUDIO_FILTER}"
    OUTPUT_ARGS+=(
      -map "[portrait]" -map "[audio]"
      -c:v libx264 -preset veryfast -r "$OUTPUT_FPS" -fps_mode cfr
      -b:v "$PORT_MAXRATE" -minrate "$PORT_MAXRATE" -maxrate "$PORT_MAXRATE" -bufsize "$PORT_BUFSIZE"
      -g "$GOP_SIZE" -keyint_min "$GOP_SIZE" -sc_threshold 0
      -x264-params "nal-hrd=cbr:force-cfr=1" -pix_fmt yuv420p
      -c:a aac -b:a "$PORT_AUDIO_BR" -ar 44100
      "${SOURCE_OUTPUT_ARGS[@]}" -f flv "$PORT_TARGET"
      -map "[preview]"
      -update 1 "${preview_flags[@]}" -q:v 3 "$port_preview"
    )
  fi
}

progress_args() {
  local file="$1" port attempt
  PROGRESS_ARGS=()
  for attempt in {1..100}; do
    read -r port < "$file" || true
    if [[ "$port" =~ ^[0-9]+$ ]]; then
      PROGRESS_ARGS=(-progress "udp://127.0.0.1:${port}?pkt_size=1024&connect=0")
      return
    fi
    sleep 0.05
  done
  echo "WARNING: Playback telemetry unavailable; timestamp recovery may be stale."
}

stage_lookahead() {
  local ends_in="$1"
  STAGE_DIR=$(mktemp -d "$TRANSPORT_DIR/clip.XXXXXX")
  STAGE_GENERATION=$(tr -d '-' < /proc/sys/kernel/random/uuid)
  : > "$STAGE_DIR/reader.port"
  "${CONTROL_COMMAND[@]}" telemetry --staged --generation "$STAGE_GENERATION" > "$STAGE_DIR/reader.port" &
  STAGE_READER=$!
  printf '%s\n' "${ACTIVE_PROFILES[*]}" > "$STAGE_DIR/profiles"
  set -m
  (
    set +m
    CLIP_DIR="$STAGE_DIR"
    playback_control lookahead --ends-in "$ends_in" --plan "$CLIP_DIR/plan.json" \
      --profiles "${ACTIVE_PROFILES[@]}" > "$CLIP_DIR/selection"
    mapfile -t CONTROL_PLAYBACK < "$CLIP_DIR/selection"
    [[ -s "$CLIP_DIR/plan.json" && ( ${#CONTROL_PLAYBACK[@]} -eq 3 || ${#CONTROL_PLAYBACK[@]} -eq 6 ) ]] || exit 0
    read_clip_identity
    RESUME_SECONDS=0
    prepare_clip >/dev/null
    progress_args "$CLIP_DIR/reader.port"
    printf '%s\n' "$DURATION" > "$CLIP_DIR/metadata"
    exec nice -n 8 ffmpeg -y "${INPUT_FLAGS[@]}" "${INPUT_PACE[@]}" -ss "$RESUME_SECONDS" -i "$VIDEO" "${EXTRA_INPUTS[@]}" \
      "${PROGRESS_ARGS[@]}" -filter_complex "$FILTER_COMPLEX" "${OUTPUT_ARGS[@]}" </dev/null
  ) &
  STAGE_PID=$!
  set +m
}

publish_preview() {
  local source="$1" output="$2"
  if [[ -s "$source" && "$source" -nt "$output" ]]; then
    cp -p -- "$source" "$output.stage" && mv -f -- "$output.stage" "$output"
  fi
}

init_library_queue() {
  mapfile -t CONTROL_PLAYBACK < <(playback_control init --index "$START_INDEX" --owner "$$" --video-dir "$VIDEO_DIR")
  [[ ${#CONTROL_PLAYBACK[@]} -eq 3 ]]
}

switch_recording_library() {
  local previous="$VIDEO_DIR"
  [[ ${RECORDING_BACKUPS:-0} -gt 0 && ! -f "$MANUAL_STOP" && ! -f "$QUEUE_HOLD" &&
     ! -f "$STOP_SIGNAL" && ! -f "$RESTART_SIGNAL" ]] || return 1
  load_recording_storage "$@" || return 1
  [[ "$VIDEO_DIR" != "$previous" ]] || return 1
  discard_lookahead
  if [[ -n "$PREFETCH_PID" ]]; then kill -TERM "$PREFETCH_PID" 2>/dev/null || true; PREFETCH_PID=""; fi
  if ! prepare_library || ! init_library_queue; then
    echo "ERROR: Could not initialize playback on the backup recording library"
    exit 1
  fi
}

# --- Stream loop ---
if ! init_library_queue; then
  echo "ERROR: Could not initialize playback controls"
  exit 1
fi
while true; do
  read_clip_identity
  active_profiles
  if [[ "$STREAM_LANDSCAPE" == false && "$STREAM_PORTRAIT" == false ]]; then
    echo "  WARNING: No active streams — signal files present but stream keys unavailable"
    sleep 10
    continue
  fi
  echo "  Active streams: landscape=$STREAM_LANDSCAPE portrait=$STREAM_PORTRAIT"
  LAND_TARGET="$LANDSCAPE_RTMP"
  PORT_TARGET="$PORTRAIT_RTMP"
  if [[ "$CONTINUOUS_RTMP" == 1 ]] && ! transport_setup; then
    echo "ERROR: RTMP transport unavailable; restarting from the playback checkpoint."
    exit 1
  fi

  USE_STAGED=false
  if [[ -n "$STAGE_PID" && -f "$STAGE_DIR/accepted" && -s "$STAGE_DIR/metadata" ]] && kill -0 "$STAGE_PID" 2>/dev/null \
      && cmp -s "$STAGE_DIR/profiles" <(printf '%s\n' "${ACTIVE_PROFILES[*]}") \
      && cmp -s <(sed '3d' "$STAGE_DIR/selection") <(printf '%s\n' "${CONTROL_PLAYBACK[@]}" | sed '3d'); then
    USE_STAGED=true
    CLIP_DIR="$STAGE_DIR"
    read -r DURATION < "$CLIP_DIR/metadata"
    RESUME_SECONDS=0
    if [[ "$CURRENT_INTERSTITIAL" == true ]]; then
      echo "  Interstitial: ${CONTROL_PLAYBACK[3]} (prepared)"
    else
      echo "[$INDEX/$((NUM_VIDEOS-1))] Streaming: $(basename "$VIDEO") (prepared)"
    fi
  else
    discard_lookahead
    RESUME_SECONDS=$(playback_control offset)
    prepare_clip
  fi

  NOW_FILE="/run/streamer-now.json"
  python3 -c "
import json, os, sys
temporary = '$NOW_FILE.tmp'
with open(temporary, 'w') as f:
    json.dump({'file': sys.argv[1], 'startedAt': int(sys.argv[2]), 'duration': float(sys.argv[3]), 'offsetSeconds': float(sys.argv[4])}, f)
os.replace(temporary, '$NOW_FILE')
" "$VIDEO" "$(date +%s)" "${DURATION:-0}" "$RESUME_SECONDS"

  # Always re-encode at 30 fps CFR with a fixed two-second GOP.
  if [[ "${USE_STAGED:-false}" == true ]]; then
    GENERATION=$(playback_control prepare --generation "$STAGE_GENERATION")
    FFMPEG_PID="$STAGE_PID"
    TELEMETRY_PID="$STAGE_READER"
    STAGE_DIR="" STAGE_PID="" STAGE_READER="" STAGE_GENERATION=""
  else
    PROGRESS_ARGS=()
    if [[ "${CONTROL_ENABLED:-false}" == true ]]; then
      GENERATION=$(playback_control prepare)
      : > "$PROGRESS_PORT_FILE"
      "${CONTROL_COMMAND[@]}" telemetry --generation "$GENERATION" > "$PROGRESS_PORT_FILE" &
      TELEMETRY_PID=$!
      progress_args "$PROGRESS_PORT_FILE"
    fi
    ffmpeg -y "${INPUT_FLAGS[@]}" "${INPUT_PACE[@]}" -ss "${RESUME_SECONDS:-0}" -i "$VIDEO" "${EXTRA_INPUTS[@]}" \
      "${PROGRESS_ARGS[@]}" \
      -filter_complex "$FILTER_COMPLEX" \
      "${OUTPUT_ARGS[@]}" </dev/null &
    FFMPEG_PID=$!
  fi
  set +e
  if [[ "${CONTROL_ENABLED:-false}" == true ]]; then
    playback_control launched --encoder-pid "$FFMPEG_PID" --telemetry-pid "${TELEMETRY_PID:-0}" || true
  fi
  if [[ "${CONTINUOUS_RTMP:-0}" == 1 ]]; then
    printf '%s\n' "$FFMPEG_PID" > "$TRANSPORT_DIR/active.tmp"
    mv -f -- "$TRANSPORT_DIR/active.tmp" "$TRANSPORT_DIR/active.pid" || exit 1
  fi
  SKIPPED=false
  STORAGE_LOST=false
  STORAGE_CHECK_AT=$((SECONDS + 5))
  PREFETCH_AT=0
  STAGE_AT=0
  if [[ "${CONTINUOUS_RTMP:-0}" == 1 && "${DURATION%.*}" -gt 0 ]]; then
    EXPECTED_END=$((SECONDS + ${DURATION%.*} - ${RESUME_SECONDS%.*}))
    PREFETCH_AT=$((EXPECTED_END - 60))
    STAGE_AT=$((EXPECTED_END - NEXT_LOCK_SECONDS))
    if [[ $PREFETCH_AT -lt $((SECONDS + 2)) ]]; then PREFETCH_AT=$((SECONDS + 2)); fi
    if [[ $STAGE_AT -lt $((SECONDS + 1)) ]]; then STAGE_AT=$((SECONDS + 1)); fi
  fi
  FFMPEG_STATUS=""
  while true; do
    if ! kill -0 "$FFMPEG_PID" 2>/dev/null; then
      if [[ -z "$FFMPEG_STATUS" ]]; then
        wait "$FFMPEG_PID"
        FFMPEG_STATUS=$?
        DRAIN_UNTIL=$((SECONDS + 10))
      fi
      # Short clips can finish encoding while the publisher still has seconds left to send.
      if [[ "${CONTINUOUS_RTMP:-0}" != 1 || $FFMPEG_STATUS -ne 0 || $SECONDS -ge $DRAIN_UNTIL ]] \
          || transport_drained "$FFMPEG_PID"; then break; fi
    fi
    if [[ -z "$FFMPEG_STATUS" && ${RECORDING_BACKUPS:-0} -gt 0 && $SECONDS -ge $STORAGE_CHECK_AT &&
          "${CURRENT_INTERSTITIAL:-false}" == false ]]; then
      STORAGE_CHECK_AT=$((SECONDS + 5))
      if timeout --kill-after=1s 6s "${CONTROL_COMMAND[@]}" storage-check 2>/dev/null; then
        :
      elif [[ $? -eq 2 ]] && kill -TERM "$FFMPEG_PID" 2>/dev/null; then
        STORAGE_LOST=true
        break
      fi
    fi
    if [[ "${CONTINUOUS_RTMP:-0}" == 1 ]]; then
      if ! transport_alive; then
        echo "ERROR: RTMP publisher exited; restarting from the playback checkpoint."
        exit 1
      fi
      if [[ $PREFETCH_AT -gt 0 && $SECONDS -ge $PREFETCH_AT && ! -f "$STOP_SIGNAL" && ! -f "$RESTART_SIGNAL" ]]; then
        if [[ -z "$PREFETCH_PID" ]] || ! kill -0 "$PREFETCH_PID" 2>/dev/null; then
          timeout --kill-after=2s 25s "${CONTROL_COMMAND[@]}" prefetch &
          PREFETCH_PID=$!
          PREFETCH_AT=0
        fi
      fi
      if [[ $STAGE_AT -gt 0 && $SECONDS -ge $STAGE_AT && ! -f "$STOP_SIGNAL" && ! -f "$RESTART_SIGNAL" ]]; then
        STAGE_AT=0
        if playback_control lock-next; then
          stage_lookahead "$((EXPECTED_END > SECONDS ? EXPECTED_END - SECONDS : 0))"
        fi
      fi
      if [[ -n "$CLIP_DIR" ]]; then
        publish_preview "$CLIP_DIR/land.jpg" "$PREVIEW_LANDSCAPE"
        publish_preview "$CLIP_DIR/port.jpg" "$PREVIEW_PORTRAIT"
      fi
    fi
    if [[ "${CONTROL_ENABLED:-false}" == true && -f "$CONTROL_REQUEST" ]]; then
      if [[ "$(playback_control command)" == interrupt ]]; then
        SKIPPED=true
        kill -TERM "$FFMPEG_PID" 2>/dev/null
        break
      fi
    fi
    if [[ "${CONTROL_ENABLED:-false}" == true && -f "$ON_AIR_SIGNAL" ]]; then
      playback_control confirm || true
    fi
    if [[ -f "$SKIP_SIGNAL" ]]; then
      rm -f "$SKIP_SIGNAL"
      SKIPPED=true
      kill -TERM "$FFMPEG_PID" 2>/dev/null
      break
    fi
    if [[ "${CONTINUOUS_RTMP:-0}" == 1 ]]; then sleep 0.1; else sleep 1; fi
  done
  if [[ -z "$FFMPEG_STATUS" ]]; then
    wait "$FFMPEG_PID"
    FFMPEG_STATUS=$?
  fi
  if [[ "${STORAGE_LOST:-false}" == true && $FFMPEG_STATUS -eq 0 ]]; then FFMPEG_STATUS=1; fi
  FINISHED_ENCODER_PID="$FFMPEG_PID"
  FFMPEG_PID=""
  set -e
  if [[ "${CONTROL_ENABLED:-false}" == true ]]; then cleanup_telemetry; fi

  if [[ "${CONTROL_ENABLED:-false}" == true && -f "$ON_AIR_SIGNAL" ]]; then
    playback_control confirm || true
  fi
  if [[ "${CONTROL_ENABLED:-false}" == true && -f "$CONTROL_REQUEST" ]]; then
    if [[ "$(playback_control command)" == interrupt ]]; then SKIPPED=true; fi
  fi

  # Consume a request that arrived just as ffmpeg finished.
  if [[ -f "$SKIP_SIGNAL" ]]; then
    rm -f "$SKIP_SIGNAL"
    SKIPPED=true
  fi
  if [[ "${CONTINUOUS_RTMP:-0}" == 1 && "$FFMPEG_STATUS" == 0 && "$SKIPPED" == false ]] && \
      ! transport_drained "$FINISHED_ENCODER_PID"; then
    echo "ERROR: RTMP publisher did not drain the recording; restarting from the playback checkpoint."
    exit 1
  fi
  if [[ "${CONTINUOUS_RTMP:-0}" == 1 ]]; then
    clean_clip_dir "$CLIP_DIR"
    CLIP_DIR=""
    if [[ "$SKIPPED" == true || $FFMPEG_STATUS -ne 0 ]]; then discard_lookahead; fi
  fi

  if [[ "$SKIPPED" == true ]]; then
    echo "  Skip requested — advancing to the next video"
  elif [[ $FFMPEG_STATUS -ne 0 && "${CURRENT_INTERSTITIAL:-false}" == true ]]; then
    echo "  WARNING: Interstitial failed; resuming the recording queue"
  elif [[ $FFMPEG_STATUS -ne 0 ]]; then
    if [[ ! -f "$STOP_SIGNAL" && ! -f "$RESTART_SIGNAL" ]]; then
      if [[ ${RECORDING_BACKUPS:-0} -gt 0 ]] && switch_recording_library --failed-file "$VIDEO"; then continue; fi
      echo "  ERROR: ffmpeg exited with status $FFMPEG_STATUS — retrying the same video in 10 seconds"
      if [[ "${CONTROL_ENABLED:-false}" == true ]]; then
        playback_control encoder-failed --exit-status "$FFMPEG_STATUS" || true
      fi
      sleep 10
      continue
    fi
    echo "  ERROR: ffmpeg exited with status $FFMPEG_STATUS — handling pending stop/restart"
  fi
  BOUNDARY_ARGS=()
  if [[ "$SKIPPED" == false && $FFMPEG_STATUS -eq 0 ]]; then
    BOUNDARY_ARGS=(--completed)
  fi
  if [[ "${CONTROL_ENABLED:-false}" == true && ( "$SKIPPED" == true || $FFMPEG_STATUS -eq 0 ) ]]; then
    playback_control complete "${BOUNDARY_ARGS[@]}"
  fi

  # Failed playback must retain its bookmark so a restart retries the same video.
  if [[ ( $FFMPEG_STATUS -eq 0 || "$SKIPPED" == true ) && "${CURRENT_ORDINARY:-true}" == true ]]; then
    python3 -c "
import json, os, sys
temporary = '$STATE_FILE.tmp'
with open(temporary, 'w') as f:
    json.dump({'index': int(sys.argv[1]), 'file': sys.argv[2]}, f)
os.replace(temporary, '$STATE_FILE')
" "$INDEX" "$VIDEO"
    echo "  Bookmark saved: index $INDEX"
  fi

  # An explicit stop job suppresses Restart=always; the marker keeps the scheduler stopped.
  if [[ -f "$STOP_SIGNAL" ]]; then
    touch "$MANUAL_STOP"
    rm -f "$MANUAL_OVERRIDE" "$STOP_SIGNAL" "$RESTART_SIGNAL"
    echo "Stop-after-current signal detected — stopping streamer."
    systemctl stop --no-block streamer.service
    exit 0
  fi

  # Check for graceful restart signal (set by web UI after an update)
  if [[ -f "$RESTART_SIGNAL" ]]; then
    rm -f "$RESTART_SIGNAL"
    echo "Restart signal detected — exiting for service restart."
    exit 0
  fi

  # Adopt playlist changes only after the current video finishes.
  active_profiles
  if [[ -n "${STAGE_DIR:-}" ]]; then BOUNDARY_ARGS+=(--plan "$STAGE_DIR/plan.json"); fi
  mapfile -t CONTROL_PLAYBACK < <(playback_control next "${BOUNDARY_ARGS[@]}" --profiles "${ACTIVE_PROFILES[@]}")
  if [[ "${CONTROL_PLAYBACK[0]:-}" == STOP ]]; then
    touch "$QUEUE_HOLD"
    rm -f "$MANUAL_OVERRIDE"
    echo "Upcoming queue exhausted by operator — stopping until manual start."
    systemctl stop --no-block streamer.service
    exit 0
  fi
  if [[ ${#CONTROL_PLAYBACK[@]} -ne 3 && ${#CONTROL_PLAYBACK[@]} -ne 6 ]]; then
    if [[ ${RECORDING_BACKUPS:-0} -gt 0 ]] && switch_recording_library; then continue; fi
    echo "ERROR: Could not select the next video"
    exit 1
  fi
done

