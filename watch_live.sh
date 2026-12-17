#!/usr/bin/env bash
set -u

# ---------------------------------------------------------------------------
# defaults
# ---------------------------------------------------------------------------
HOST="192.168.7.53"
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
LIST_ONLY=0

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# ---------------------------------------------------------------------------
# locate --config first (without consuming args), then source config BEFORE
# argument parsing so CLI options can override config values
# ---------------------------------------------------------------------------
i=1
while [ "$i" -le "$#" ]; do
  if [ "${!i}" = "--config" ]; then
    j=$((i + 1)); CONFIG_FILE="${!j}"; break
  fi
  i=$((i + 1))
done
[ -z "$CONFIG_FILE" ] && [ -f "$SCRIPT_DIR/watch_live.conf" ] && CONFIG_FILE="$SCRIPT_DIR/watch_live.conf"
[ -n "$CONFIG_FILE" ] && [ -f "$CONFIG_FILE" ] && . "$CONFIG_FILE"

# Re-apply safe defaults in case the config left a variable empty
: "${MUTE:=0}"
: "${PORT:=554}"
: "${DEFAULT_STREAM:=main}"

# ---------------------------------------------------------------------------
# argument parsing (now genuinely overrides config)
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
    *) echo "unknown option: $1" >&2; exit 1;;
  esac
done

if [ -z "$HOST" ]; then
  echo "error: HOST not set; add HOST=... to watch_live.conf or pass -H <ip>" >&2
  exit 1
fi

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
    mark=" "; [ "$name" = "$DEFAULT_STREAM" ] && mark="*"
    printf "  %s %-6s rtsp://%s:%s/%s  (%s)\n" "$mark" "$name" "$HOST" "$PORT" "$path" "$desc"
  done
  echo "  * = default"
}

if [ "$LIST_ONLY" -eq 1 ]; then list_streams; exit 0; fi

# ---------------------------------------------------------------------------
# resolve URL
# ---------------------------------------------------------------------------
if [ -n "$URL_OVERRIDE" ]; then
  URL="$URL_OVERRIDE"; LABEL="custom"
else
  sel="${SELECT_STREAM:-$DEFAULT_STREAM}"
  if [ -z "${STREAM_PATH[$sel]+x}" ]; then
    echo "error: unknown stream '$sel'" >&2; list_streams >&2; exit 1
  fi
  URL="rtsp://${HOST}:${PORT}/${STREAM_PATH[$sel]}"
  LABEL="$sel (${STREAM_DESC[$sel]})"
fi

if [ -z "$URL" ]; then
  echo "error: resolved URL is empty; check HOST/PORT/STREAMS in watch_live.conf" >&2
  exit 1
fi

echo "Stream: $LABEL"
echo "  URL:  $URL"

# ---------------------------------------------------------------------------
# player — low-latency mpv with ffplay fallback
# ---------------------------------------------------------------------------
if command -v mpv >/dev/null 2>&1; then
  MPV_ARGS=(
    --profile=low-latency
    --cache=no
    --demuxer-readahead-secs=0
    --demuxer-lavf-o=rtsp_transport=tcp,fflags=+nobuffer+genpts,probesize=32,analyzeduration=0
    --vd-lavc-threads=1
    --hwdec=auto-safe
    --force-window=yes
    --title="Camera ${LABEL}"
  )
  if [ "$MUTE" -eq 1 ]; then
    MPV_ARGS+=( --no-audio --untimed --ao=null )
  else
    MPV_ARGS+=( --video-sync=desync )
  fi
  exec mpv "${MPV_ARGS[@]}" "$URL"

elif command -v ffplay >/dev/null 2>&1; then
  FF_ARGS=(
    -hide_banner
    -rtsp_transport tcp
    -fflags +nobuffer+genpts+discardcorrupt
    -flags low_delay
    -use_wallclock_as_timestamps 1
    -probesize 32
    -analyzeduration 0
    -threads 1
    -framedrop
    -sync video
    -hwaccel auto
    -i "$URL"
  )
  [ "$MUTE" -eq 1 ] && FF_ARGS+=( -an )
  exec ffplay "${FF_ARGS[@]}" -window_title "Camera ${LABEL}"
else
  echo "error: neither mpv nor ffplay found in PATH" >&2
  exit 1
fi