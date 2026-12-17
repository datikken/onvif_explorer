#!/usr/bin/env python3
"""
onvif_set_fastest.py — push the camera's video encoders to minimum-latency
settings and persist them (ForcePersistence=True).

Latency is prioritised over image quality:

    V_ENC_000 (main) 720x576 @ 25 fps   GovLength  60 -> 1   (all intra)
    V_ENC_001 (sub)  640x480 @ 25 fps   GovLength  60 -> 1   (all intra, 15->25 fps)

Notes:
  * GovLength is the GOP / keyframe interval. 1 = every frame is a keyframe,
    which removes inter-frame dependencies and any GOP-level buffering -> the
    lowest achievable stream latency (at the cost of much higher bitrate and
    therefore heavier blocking at a fixed bitrate limit).
  * The sub stream is raised to 25 fps (higher fps = shorter per-frame
    latency). NOTE: the camera advertises 352x288 as available but actually
    REJECTS SetVideoEncoderConfiguration for it, so the sub stays at 640x480.
  * Bitrate limits are raised so the encoder does not starve when producing
    all-intra frames (all-intra needs far more bits than inter-coded).
  * EncodingInterval is already 1 on both and is left alone.

Usage:
  ./onvif_set_fastest.py                          # re-execs under the venv
  .onvif-venv/bin/python onvif_set_fastest.py [host] [port] [user] [passwd]

Default host comes from the HOST variable in watch_live.conf.
"""
import os
import sys

# Re-exec under the project venv if onvif-zeep is not importable here
# (the system python3 does not have it).
try:
    from onvif import ONVIFCamera
except ImportError:
    here = os.path.dirname(os.path.abspath(__file__))
    venv_py = os.path.join(here, ".onvif-venv", "bin", "python")
    if os.path.exists(venv_py) and os.path.abspath(venv_py) != sys.executable:
        os.execv(venv_py, [venv_py, __file__] + sys.argv[1:])
    sys.exit("ERROR: onvif-zeep not found; create .onvif-venv (see dvr/README.md)")

from cam_conf import conf_host

host = sys.argv[1] if len(sys.argv) > 1 else conf_host()
if not host:
    sys.exit("ERROR: no host given; set HOST in watch_live.conf or pass it as an argument")
port = int(sys.argv[2]) if len(sys.argv) > 2 else 8999
user = sys.argv[3] if len(sys.argv) > 3 else "admin"
passwd = sys.argv[4] if len(sys.argv) > 4 else "admin"

# encoder token -> (width, height, fps, govlength, bitrate_kbps)
TARGETS = {
    "V_ENC_000": (720, 576, 25, 1, 2000),
    "V_ENC_001": (640, 480, 25, 1, 800),
}

cam = ONVIFCamera(host, port, user, passwd)
media = cam.create_media_service()

encs = media.GetVideoEncoderConfigurations()
for e in encs:
    token = e.token
    if token not in TARGETS:
        print(f"Skipping {token} (no target); current GovLength={e.H264.GovLength}")
        continue

    w, h, fps, gop, br = TARGETS[token]
    old = (e.Resolution.Width, e.Resolution.Height,
           e.RateControl.FrameRateLimit, e.H264.GovLength,
           e.RateControl.BitrateLimit)

    e.Resolution.Width = w
    e.Resolution.Height = h
    e.RateControl.FrameRateLimit = fps
    e.RateControl.EncodingInterval = 1
    e.H264.GovLength = gop
    e.RateControl.BitrateLimit = br

    print(f"{token}: {e.Encoding} {old[0]}x{old[1]}@{old[2]}fps GOP{old[3]} {old[4]}kbps"
          f"  ->  {w}x{h}@{fps}fps GOP{gop} {br}kbps")
    media.SetVideoEncoderConfiguration({
        "Configuration": e,
        "ForcePersistence": True,
    })
    print(f"  SetVideoEncoderConfiguration sent (ForcePersistence=True)")

# ---------------------------------------------------------------------------
# verify: fresh read of every encoder config
# ---------------------------------------------------------------------------
print("\n=== Verification (fresh read) ===")
for e in media.GetVideoEncoderConfigurations():
    print(f"  {e.token}: {e.Encoding} {e.Resolution.Width}x{e.Resolution.Height} "
          f"@{e.RateControl.FrameRateLimit}fps "
          f"interval={e.RateControl.EncodingInterval} "
          f"GovLength={e.H264.GovLength} "
          f"bitrate={e.RateControl.BitrateLimit} kbps")
