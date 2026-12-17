#!/usr/bin/env bash
#
# watch_live.sh — launch a live view of the LAN IP camera (host from watch_live.conf).
#
#   Uses GStreamer (gst-launch-1.0) for the lowest possible latency. The camera
#   serves HEVC/H.265 video plus G.711 A-law audio over RTSP. Stream definitions
#   live in watch_live.conf (two are configured: main 720×576 and sub 640×480).
#
# Usage:
#   ./watch_live.sh                  # default stream (main), with audio
#   ./watch_live.sh --sub            # sub stream (lower bandwidth)
#   ./watch_live.sh --stream main    # select a stream by name
#   ./watch_live.sh --list           # list configured streams
#   ./watch_live.sh --mute           # video only, no audio
#   ./watch_live.sh --config FILE    # use a different config file
#   ./watch_live.sh -H <camera-ip>   # override the host from watch_live.conf
#   ./watch_live.sh --url rtsp://<camera-ip>:554/av0_1
#
# GStreamer (gst-launch-1.0) is required. Install it via your package manager
# (e.g., `sudo apt install gstreamer1.0-tools gstreamer1.0-plugins-good
# gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-libav`).

set -u

# ---------------------------------------------------------------------------
# defaults (watch_live.conf overrides these)
# ---------------------------------------------------------------------------
HOST=""
PORT="554"
DEFAULT_STREAM="main"
STREAMS=(
  "main|av0_0|720x576 @ 25 fps - higher detail"
  "sub|av0_1|640x480 @ 25 fps - lower bandwidth"
)

MUTE=0
URL_OVERRIDE=""
SELECT_STREAM=""
CONFIG_FILE=""

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

usage() {
  sed -n '2,27p' "$0" | sed 's/^# \{0,1\}//'
  exit "${1:-0}"
}

# ---------------------------------------------------------------------------
# load config: --config FILE, else watch_live.conf next to the script.
# Sourced before argument parsing so the config supplies the defaults
# (HOST, PORT, STREAMS) and command-line options can override them.
# ---------------------------------------------------------------------------
# find a --config option in the args first (it must be known before sourcing)
i=1
while [ "$i" -le "$#" ]; do
  if [ "${!i}" = "--config" ]; then
    j=$((i + 1))
    CONFIG_FILE="${!j}"
    break
  fi
  i=$((i + 1))
done

if [ -z "$CONFIG_FILE" ]; then
  [ -f "$SCRIPT_DIR/watch_live.conf" ] && CONFIG_FILE="$SCRIPT_DIR/watch_live.conf"
fi

if [ -n "$CONFIG_FILE" ] && [ -f "$CONFIG_FILE" ]; then
  # shellcheck source=/dev/null
  . "$CONFIG_FILE"
fi

# ---------------------------------------------------------------------------
# argument parsing (command-line options override the config)
# ---------------------------------------------------------------------------
while [ $# -gt 0 ]; do
  case "$1" in
    -H|--host)     HOST="$2";            shift 2;;
    -p|--port)     PORT="$2";            shift 2;;
    --stream)      SELECT_STREAM="$2";   shift 2;;
    --main)        SELECT_STREAM="main"; shift;;
    --sub)         SELECT_STREAM="sub";  shift;;
    --config)      CONFIG_FILE="$2";     shift 2;;
    --url)         URL_OVERRIDE="$2";    shift 2;;
    --mute)        MUTE=1;               shift;;
    --list)        LIST_ONLY=1;          shift;;
    -h|--help)     usage 0;;
    *) echo "unknown option: $1" >&2; usage 1;;
  esac
done

if [ -z "$HOST" ]; then
  echo "error: HOST not set; add HOST=... to watch_live.conf or pass -H <ip>" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# build name -> path/description lookup from the STREAMS list
# ---------------------------------------------------------------------------
declare -A STREAM_PATH STREAM_DESC
for entry in "${STREAMS[@]}"; do
  name="${entry%%|*}"; rest="${entry#*|}"
  path="${rest%%|*}";  desc="${rest#*|}"
  STREAM_PATH["$name"]="$path"
  STREAM_DESC["$name"]="$desc"
done

list_streams() {
  echo "Configured streams (host ${HOST}:${PORT}):"
  for entry in "${STREAMS[@]}"; do
    name="${entry%%|*}"; rest="${entry#*|}"
    path="${rest%%|*}";  desc="${rest#*|}"
    mark=" "
    [ "$name" = "$DEFAULT_STREAM" ] && mark="*"
    printf "  %s %-6s rtsp://%s:%s/%s  (%s)\n" "$mark" "$name" "$HOST" "$PORT" "$path" "$desc"
  done
  echo "  * = default"
}

if [ "${LIST_ONLY:-0}" -eq 1 ]; then
  list_streams
  exit 0
fi

# ---------------------------------------------------------------------------
# resolve the stream URL
# ---------------------------------------------------------------------------
if [ -n "$URL_OVERRIDE" ]; then
  URL="$URL_OVERRIDE"
  LABEL="custom"
else
  sel="${SELECT_STREAM:-$DEFAULT_STREAM}"
  if [ -z "${STREAM_PATH[$sel]+x}" ]; then
    echo "error: unknown stream '$sel'" >&2
    list_streams >&2
    exit 1
  fi
  URL="rtsp://${HOST}:${PORT}/${STREAM_PATH[$sel]}"
  LABEL="$sel (${STREAM_DESC[$sel]})"
fi

echo "Stream: $LABEL"
echo "  URL:  $URL"

# ---------------------------------------------------------------------------
# build and run the GStreamer pipeline (low-latency, HEVC + G.711 A-law)
# ---------------------------------------------------------------------------
if ! command -v gst-launch-1.0 >/dev/null 2>&1; then
  echo "error: gst-launch-1.0 not found in PATH" >&2
  echo "       install GStreamer tools and plugins for your distribution" >&2
  exit 1
fi

# Base video branch (HEVC)
VIDEO_BRANCH="rtph265depay ! h265parse ! avdec_h265 ! videoconvert ! autovideosink sync=false"

# Optional audio branch (G.711 A-law)
AUDIO_BRANCH=""
if [ "$MUTE" -eq 0 ]; then
  AUDIO_BRANCH="src. ! queue ! rtppcmadepay ! alawdec ! audioconvert ! autoaudiosink sync=false"
fi

# Assemble the full pipeline
PIPELINE="rtspsrc location=\"${URL}\" latency=0 drop-on-latency=true buffer-mode=4 protocols=tcp name=src ! ${VIDEO_BRANCH}"
if [ -n "$AUDIO_BRANCH" ]; then
  PIPELINE="${PIPELINE} ${AUDIO_BRANCH}"
fi

echo "Launching GStreamer (low-latency)..."
exec gst-launch-1.0 -q ${PIPELINE}