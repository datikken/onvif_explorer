#!/usr/bin/env bash
# Low-latency live view of the LAN IP camera (HEVC/H.265 + G.711 A-law).
# Usage: old.sh [PI_IP]
#
# The camera serves HEVC/H.265 over RTSP even though ONVIF mis-labels it as
# H.264. This uses mpv (FFmpeg), which tolerates this camera's non-standard
# SDP; GStreamer's rtspsrc does not associate its streams ("ignoring unknown
# stream") and never emits a stream pad, so a gst-launch pipeline would just
# sit at PLAYING with no video. The host defaults to HOST from watch_live.conf
# next to this script and can be overridden with [PI_IP].
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# Host precedence: [PI_IP] argument > watch_live.conf HOST > built-in default.
PI_IP="${1:-}"
if [ -z "$PI_IP" ]; then
  CONF="$SCRIPT_DIR/watch_live.conf"
  if [ -f "$CONF" ]; then
    # shellcheck disable=SC1090
    . "$CONF"
  fi
  PI_IP="${HOST:-192.168.7.47}"
fi

echo "Low-latency live stream from $PI_IP (sub stream av0_1, 640x480 @ 25 fps)"
echo "Close this window or press Ctrl+C to exit."

URL="rtsp://$PI_IP:554/av0_1"

# Player — low-latency mpv with ffplay fallback.
if command -v mpv >/dev/null 2>&1; then
  exec mpv \
    --profile=low-latency \
    --cache=no \
    --demuxer-readahead-secs=0 \
    --demuxer-lavf-o=rtsp_transport=tcp,fflags=+nobuffer+genpts,probesize=32,analyzeduration=0 \
    --vd-lavc-threads=1 \
    --hwdec=auto-safe \
    --force-window=yes \
    --video-sync=desync \
    --title="Camera $PI_IP av0_1" \
    "$URL"
elif command -v ffplay >/dev/null 2>&1; then
  exec ffplay \
    -hide_banner \
    -rtsp_transport tcp \
    -fflags +nobuffer+genpts+discardcorrupt \
    -flags low_delay \
    -use_wallclock_as_timestamps 1 \
    -probesize 32 \
    -analyzeduration 0 \
    -threads 1 \
    -framedrop \
    -sync video \
    -hwaccel auto \
    -i "$URL" \
    -window_title "Camera $PI_IP av0_1"
else
  echo "error: neither mpv nor ffplay found in PATH" >&2
  exit 1
fi
