# IP Camera — Live View & ONVIF Control

A small toolkit for viewing and controlling a cheap network IP camera (an
IPCNet "Network Digital Video" DVR/camera) over **RTSP** and **ONVIF**.

The whole point is one thing: **get the lowest-latency live video this camera
can produce**, and be able to tune its encoder (resolution, frame rate, GOP,
quality) remotely — while working around the camera's quirks along the way.

## Why this exists

Cheap IP cameras are usually tuned for storage, not for live viewing: they use
long GOPs, high latency, and defaults that add seconds of delay. For a
drone-cam / FPV-style feed you want the opposite — frames arriving as fast as
possible, even if that costs bandwidth.

This camera also turned out to have several undocumented behaviours:

- it **ignores** the ONVIF `BitrateLimit` field (bitrate is derived, not settable),
- it reports **H.264** over ONVIF but is often mis-labelled **H.265** elsewhere,
- it has **no ONVIF auth** (open to anyone on the LAN),
- some settings **don't survive a reboot** despite `ForcePersistence=True`.

This repo is the result of reverse-engineering those behaviours: read-only
inspectors to discover what the camera can do, scripts to push the encoder into
low-latency mode, and low-latency viewers to watch it.

## What's in the box

| Tool | Type | What it does |
|---|---|---|
| `watch_live.sh` | viewer | Live RTSP view via **mpv** (falls back to ffplay), low-latency |
| `watch_live_gstreamer.sh` | viewer | Live RTSP view via **GStreamer** (lowest latency) |
| `onvif_probe.py` | read-only | Device identity, capabilities, profiles, stream URIs, network |
| `onvif_cam_params.py` | read-only | Dump **every** adjustable parameter and its allowed range |
| `onvif_set_fastest.py` | setter | Push encoders to **minimum latency** (GOP=1 all-intra) |
| `onvif_set_bitrate.py` | setter | Tune bitrate via the knobs that actually work (**Quality / GOP**) |
| `watch_live.conf` | config | Single source of truth: host, port, stream table |
| `cam_conf.py` | helper | Shared `HOST` reader used by all Python tools |

## Quick start

```bash
# 0. (one-time) create the venv
python3 -m venv .onvif-venv
.onvif-venv/bin/pip install -r requirements.txt

# 1. point everything at your camera — edit one line:
#    watch_live.conf  ->  HOST="192.168.x.x"

# 2. watch the live feed (low-latency)
./watch_live.sh --list        # see configured streams
./watch_live.sh               # play the default (sub) stream

# 3. make it as low-latency as the camera allows
./onvif_set_fastest.py

# 4. see what else the camera can do (safe, read-only)
./onvif_cam_params.py
./onvif_probe.py
```

## The core idea: latency ↔ bitrate tradeoff

The camera's *effective* bitrate is derived from a few encoder settings — you
**cannot** set `BitrateLimit` directly (it accepts the request and ignores it).
The knobs that matter are:

| Knob | Range | Effect |
|---|---|---|
| **GovLength (GOP)** | 1–400 | `1` = every frame is a keyframe (all-intra) → **lowest latency, highest bitrate**. Larger values add inter-frame compression → **lower bitrate, more latency**. |
| **Quality** | 0–5 | Quality-based rate control; exact bitrate mapping is vendor-specific. |
| **Frame rate** | 1–25 | Higher fps = shorter per-frame latency, more bandwidth. |
| **Resolution** | 720×576 / 640×480 | Smaller = less bandwidth, faster encode/decode. |

So "fastest" and "smallest bitrate" pull in opposite directions. The default
goal of this repo is **fastest** (GOP=1, all-intra); use `onvif_set_bitrate.py
--gop 25` (or higher) when you need to trade latency for bandwidth.

## Configuration

Everything reads the camera address from one place:

```bash
# watch_live.conf
HOST="192.168.7.47"     # the only line you normally edit
PORT="554"              # RTSP port
DEFAULT_STREAM="sub"    # stream played when no --stream/--main/--sub is given
STREAMS=(               # name | rtsp path | description
  "main|av0_0|720x576 @ 25 fps - higher detail"
  "sub|av0_1|640x480 @ 25 fps - lower bandwidth"
)
```

- Shell scripts source this file; `-H`/`--host` overrides it per-run.
- Python tools read its `HOST` via `cam_conf.py`; a `[host]` argument overrides it.

## Tools

### Viewers

**`watch_live.sh`** — mpv (fallback ffplay), tuned for low latency
(`--cache=no`, no read-ahead, TCP RTSP, `--untimed`).

```bash
./watch_live.sh                  # default stream, with audio
./watch_live.sh --sub            # sub stream (lower bandwidth)
./watch_live.sh --stream main    # select a stream by name
./watch_live.sh --mute           # video only
./watch_live.sh --list           # list configured streams
./watch_live.sh --url rtsp://<host>:554/av0_1   # override the whole URL
```

**`watch_live_gstreamer.sh`** — same interface, GStreamer backend for the
lowest possible latency. Requires `gst-launch-1.0` + codec plugins (see header).

### Read-only inspectors (safe to run anytime)

**`onvif_probe.py`** — device identity, capabilities, media profiles, stream
URIs, network interfaces.

```bash
.onvif-venv/bin/python onvif_probe.py          # host from watch_live.conf
.onvif-venv/bin/python onvif_probe.py <host>   # override the host
```

**`onvif_cam_params.py`** — dumps every adjustable parameter and its allowed
range/choices (video/audio encoders, imaging, PTZ, network, NTP). Never sends
a `Set*`, so it's the tool to run before changing anything.

```bash
./onvif_cam_params.py                          # re-execs under the venv
./onvif_cam_params.py --codec h264            # video encoders only, H.264
./onvif_cam_params.py --codec mjpeg           # -> ONVIF "JPEG" (alias)
./onvif_cam_params.py --codec hevc            # -> ONVIF "H265" (alias)
```

`--codec CODEC` (repeatable, case-insensitive) selects which codec to report
on. Common names are mapped to ONVIF tokens (`mjpeg`→`JPEG`, `hevc`→`H265`,
`avc`→`H264`). If the codec is the encoder's active Encoding, the full current
config is shown; if it is only **advertised** (not active), the advertised
options (resolutions / frame-rate range) are shown instead; if it is not
advertised at all, it exits non-zero and lists the active and advertised
codecs.

### Setters (change the camera — verify after running)

**`onvif_set_fastest.py`** — push both encoders to minimum-latency settings:
GOP=1 (all-intra), sub stream to 25 fps, and high bitrate limits.

```bash
./onvif_set_fastest.py
```

**`onvif_set_bitrate.py`** — tune bitrate via the knobs that actually work. It
sets the requested values and then re-reads to verify each one was applied
(exits non-zero if the camera ignored a change).

```bash
./onvif_set_bitrate.py --show                # read-only: current settings
./onvif_set_bitrate.py --gop 25              # larger GOP = lower bitrate, more latency
./onvif_set_bitrate.py --gop 25 --quality 1  # combine GOP + Quality
./onvif_set_bitrate.py --encoder V_ENC_001 --gop 25   # sub stream only
```

Options: `--quality N` (0–5), `--gop N` (1–400), `--bitrate N` (kept for
completeness — this camera ignores it), `--encoder TOK` (repeatable),
`--show` (read-only).

## Camera facts & quirks (learned the hard way)

**Device**

| Field | Value |
|---|---|
| Manufacturer / Model | IPCNet / "Network Digital Video" |
| Firmware | 2606241552.043 |
| Serial | SDVR0006HWNBUMH |
| Capabilities | Analytics, Events, Imaging, Media, PTZ |

**ONVIF**

- Device service: `http://<host>:8999/onvif/device_service` (port **8999**, not 80)
- Credentials: `admin` / `admin`
- ⚠️ **Auth is NOT enforced** — any password is accepted; the interface is open
  to the LAN. Keep it off untrusted networks.

**Video**

- Codec: **H.264 Baseline only** — no H.265, no MPEG4 (JPEG also listed).
- Resolutions: 720×576, 640×480, and 352×288 (⚠️ 352×288 is advertised but
  **rejected** on write).
- Frame rate 1–25, GOP 1–400, encoding interval 1–40, Quality 0–5.
- **Bitrate is read-only/derived** — `RateControl.BitrateLimit` has no
  advertised range and is silently ignored on write. Actual bitrate follows
  Quality / GOP / fps / resolution.
- Audio: fixed **G.711 A-law, 64 kbps, 8 kHz**.

**Streams**

| Profile | Encoder token | Resolution | URL |
|---|---|---|---|
| `PROFILE_000` (main) | `V_ENC_000` | 720×576 | `rtsp://<host>:554/av0_0` |
| `PROFILE_001` (sub) | `V_ENC_001` | 640×480 | `rtsp://<host>:554/av0_1` |

Address encoders by their **encoder token** (`V_ENC_000` / `V_ENC_001`), not
the profile token — querying with a profile token silently returns
`V_ENC_000`'s config.

**Persistence**

`SetVideoEncoderConfiguration(..., ForcePersistence=True)` is accepted, but
persistence across reboot is **unreliable**: the sub stream has been observed
reverting to factory settings (15 fps / GOP 60 / 368 kbps) after a reboot
while the main stream kept its GOP=1. Re-run the setter after a reboot if the
feed seems slow again.

**Identification**

`dvr_scan_*.txt` labels the device "D-Link DCS-932L", but ONVIF reports a
generic IPCNet "Network Digital Video" — the D-Link identity is a false
positive (misleading banner / MAC OUI).

**Codec discrepancy**

ONVIF reports **H.264 (Baseline)**, but `watch_live_gstreamer.sh` is currently
wired for **H.265** (`rtph265depay ! avdec_h265`). Verify against a live stream
— it may need `rtph264depay ! avdec_h264` instead.

## Setup (venv)

The Python tools need `python-onvif-zeep`, pinned in `requirements.txt`. Each
script re-execs itself under the project venv when run directly, so
`./onvif_*.py` just works after the one-time setup:

```bash
python3 -m venv .onvif-venv
.onvif-venv/bin/pip install -r requirements.txt
```
.onvif-venv/bin/python onvif_cam_params.py --codec mjpeg