#!/usr/bin/env python3
"""
onvif_set_bitrate.py — set video bitrate per encoder configuration and
persist (ForcePersistence).

Targets are half of the camera's original bitrates:
    V_ENC_000 (main, 720x576)   2000 -> 1000 kbps
    V_ENC_001 (sub,  640x480)    368 ->  184 kbps

Usage:
  .onvif-venv/bin/python onvif_set_bitrate.py <host> [port] [user] [passwd]
"""
import sys
from onvif import ONVIFCamera

host = sys.argv[1] if len(sys.argv) > 1 else "192.168.55.85"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 8999
user = sys.argv[3] if len(sys.argv) > 3 else "admin"
passwd = sys.argv[4] if len(sys.argv) > 4 else "admin"

# Half of the original values (main 2000, sub 368).
TARGETS = {
    "V_ENC_000": 1000,
    "V_ENC_001": 184,
}

cam = ONVIFCamera(host, port, user, passwd)
media = cam.create_media_service()

# NOTE: use GetVideoEncoderConfigurations(), not the profile token — the
# camera's encoder-config tokens are V_ENC_000 / V_ENC_001 and it silently
# returns V_ENC_000 when queried with a profile token.
encs = media.GetVideoEncoderConfigurations()
for e in encs:
    token = e.token
    if token not in TARGETS:
        print(f"Skipping {token} (no target set); current bitrate={e.RateControl.BitrateLimit}")
        continue
    old = e.RateControl.BitrateLimit
    new = TARGETS[token]
    e.RateControl.BitrateLimit = new
    print(f"{token}: {e.Encoding} {e.Resolution.Width}x{e.Resolution.Height} "
          f"@{e.RateControl.FrameRateLimit}fps  bitrate {old} -> {new} kbps")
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
          f"bitrate={e.RateControl.BitrateLimit} kbps")
