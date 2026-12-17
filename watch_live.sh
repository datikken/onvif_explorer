#!/usr/bin/env bash
#
# watch_live.sh — launch a live view of the LAN IP camera (192.168.55.85).
#
#   Uses mpv (falls back to ffplay). The camera serves HEVC/H.265 video plus
#   G.711 A-law audio over RTSP. Stream definitions live in watch_live.conf
#   (two are configured: main 720×576 and sub 640×480).
#
# Usage:
#   ./watch_live.sh                  # default stream (main), with audio
#   ./watch_live.sh --sub            # sub stream (lower bandwidth)
#   ./watch_live.sh --stream main    # select a stream by name
#   ./watch_live.sh --list           # list configured streams
#   ./watch_live.sh --mute           # video only, no audio
#   ./watch_live.sh --config FILE    # use a different config file
#   ./watch_live.sh -H 192.168.55.85
#   ./watch_live.sh --url rtsp://192.168.55.85:554/av0_1
#
# mpv keys:
#   q / ESC        quit          f        fullscreen
#   p / space      pause         m        mute
#   s              screenshot    [ ]      prev/next video track

set -u

# ---------------------------------------------------------------------------
# defaults (watch_live.conf overrides these)
# ---------------------------------------------------------------------------
HOST="192.168.55.85"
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
# argument parsing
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

# ---------------------------------------------------------------------------
# load config: --config FILE, else watch_live.conf next to the script
# ---------------------------------------------------------------------------
if [ -z "$CONFIG_FILE" ]; then
  [ -f "$SCRIPT_DIR/watch_live.conf" ] && CONFIG_FILE="$SCRIPT_DIR/watch_live.conf"
fi

if [ -n "$CONFIG_FILE" ] && [ -f "$CONFIG_FILE" ]; then
  # shellcheck source=/dev/null
  . "$CONFIG_FILE"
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
# pick a player: mpv preferred, ffplay as fallback
# ---------------------------------------------------------------------------
if command -v mpv >/dev/null 2>&1; then
  MPV_ARGS=(
    --profile=low-latency          # minimal buffering, fastest start
    --cache=no
    --demuxer-readahead-secs=0     # mpv default is 1s read-ahead = +1s latency
    --untimed                      # display frames as they arrive, ignore PTS sync
    --demuxer-lavf-o=rtsp_transport=tcp,fflags=+nobuffer+genpts,probesize=32,analyzeduration=0
    --force-window=yes
    --title="Camera ${LABEL}"
  )
  [ "$MUTE" -eq 1 ] && MPV_ARGS+=( --no-audio )

  exec mpv "${MPV_ARGS[@]}" "$URL"

elif command -v ffplay >/dev/null 2>&1; then
  FF_ARGS=(
    -hide_banner
    -rtsp_transport tcp
    -fflags +nobuffer+genpts
    -flags low_delay
    -use_wallclock_as_timestamps 1
    -probesize 32
    -analyzeduration 0
    -i "$URL"
  )
  [ "$MUTE" -eq 1 ] && FF_ARGS+=( -an )

  exec ffplay "${FF_ARGS[@]}" -window_title "Camera ${LABEL}"

else
  echo "error: neither mpv nor ffplay found in PATH" >&2
  echo "       install one of: mpv, ffmpeg" >&2
  exit 1
fi
