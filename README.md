# IP Camera / DVR — ONVIF Notes

Tools and notes for probing and controlling the IP camera on the local
network with [`python-onvif-zeep`](https://github.com/FalkTannhaeuser/python-onvif-zeep).

## Cameras on the network

| Host | Status | Device |
|---|---|---|
| `192.168.55.85` | online | IPCNet "Network Digital Video" |

> Note: `dvr_scan_*.txt` labels these as "D-Link DCS-932L", but ONVIF reports
> the live device as a generic **IPCNet "Network Digital Video"** — the D-Link
> identity is a false positive (misleading banner / MAC OUI).

## ONVIF connection

- **Device service:** `http://192.168.55.85:8999/onvif/device_service`
- **Port:** `8999` (not the usual 80)
- **Credentials:** `admin` / `admin`
- **⚠️ Auth is NOT enforced** — the camera accepts any password (tested with a
  bogus password; identical results). The ONVIF interface is open to anyone on
  the LAN.

### Device identity (GetDeviceInformation)

| Field | Value |
|---|---|
| Manufacturer | IPCNet |
| Model | Network Digital Video |
| Firmware | 2606241552.043 |
| Serial | SDVR0006HWNBUMH |
| Hardware ID | 2.00 |
| Capabilities | Analytics, Events, Imaging, Media, PTZ |
| Time | NTP, TZ CST-8 |

## Stream settings

Two encoder configs are exposed, addressed by their **encoder token**
(`V_ENC_000` / `V_ENC_001`), not the profile token — querying with a profile
token silently returns `V_ENC_000`'s config.

| Profile | Encoder token | Encoding | Resolution | FPS | GOP | Bitrate |
|---|---|---|---|---|---|---|
| `PROFILE_000` (main) | `V_ENC_000` | H264 (Baseline) | 720×576 | 25 | 1 | 2000 kbps |
| `PROFILE_001` (sub) | `V_ENC_001` | H264 (Baseline) | 640×480 | 25 | 1 | 800 kbps |

The encoders have been pushed to minimum-latency settings and persisted
(`ForcePersistence=True`, so they survive reboot):

- **`onvif_set_bitrate.py`** first halved the factory bitrates
  (main 2000 → 1000, sub 368 → 184 kbps).
- **`onvif_set_fastest.py`** then set **GOP = 1** (every frame is a keyframe),
  raised the sub stream to **25 fps**, and raised the bitrate limits to
  **2000 / 800 kbps** so all-intra frames don't starve.

Audio is fixed at **G711 / 64 kbps / 8 kHz** (only option advertised).

> ⚠️ **Codec discrepancy:** ONVIF reports **H.264 (Baseline)** and no H.265, but
> `watch_live_gstreamer.sh` is currently wired for **H.265** (its pipeline uses
> `rtph265depay ! avdec_h265`). Verify against a live stream — the GStreamer
> viewer may need `rtph264depay ! avdec_h264` instead.

### RTSP stream URLs

| Profile | URL |
|---|---|
| `PROFILE_000` | `rtsp://192.168.55.85:554/av0_0` |
| `PROFILE_001` | `rtsp://192.168.55.85:554/av0_1` |

## Adjustable video settings (via ONVIF)

Supported for H264 (Baseline only) and JPEG:

- **Resolution:** `720×576`, `640×480`, `352×288`
  (⚠️ the camera advertises `352×288` but rejects `SetVideoEncoderConfiguration` for it)
- **Frame rate:** `1–25` fps
- **GOP length (GovLength):** `1–400`
- **Encoding interval:** `1–40`
- **Quality:** `0–5`
- **Bitrate limit:** settable via `RateControl.BitrateLimit` (camera does not
  advertise a range — set and verify).

No H.265 or other codecs — H264 Baseline only.

## Tooling

The Python tools need `onvif-zeep`, which lives in the project venv
(`.onvif-venv/`). Run them with `.onvif-venv/bin/python` (or execute
`onvif_cam_params.py` directly — it re-execs itself under the venv when needed).

Dependencies are pinned in `requirements.txt`. To (re)create the venv:

```bash
python3 -m venv .onvif-venv
.onvif-venv/bin/pip install -r requirements.txt
```

### `onvif_probe.py`

Read-only device query: identity, capabilities, media profiles, stream URIs
and network.

```bash
.onvif-venv/bin/python onvif_probe.py 192.168.55.85 8999 admin admin
```

### `onvif_cam_params.py`

Read-only dump of **every** adjustable parameter and its allowed
range/choices (video/audio encoders, imaging, PTZ, network, NTP). It never
sends a `Set*` request, so it is safe to run against a live camera.

```bash
.onvif-venv/bin/python onvif_cam_params.py 192.168.55.85 8999 admin admin
```

### `onvif_set_bitrate.py`

Halve the video bitrate per encoder config and persist it.

```bash
.onvif-venv/bin/python onvif_set_bitrate.py 192.168.55.85 8999 admin admin
```

### `onvif_set_fastest.py`

Push both encoders to minimum-latency settings (GOP 1, sub → 25 fps, raised
bitrate limits) and persist them.

```bash
.onvif-venv/bin/python onvif_set_fastest.py 192.168.55.85 8999 admin admin
```

### `watch_live.sh` (mpv / ffplay)

Low-latency live view over RTSP, preferring `mpv` (falls back to `ffplay`).
Streams are defined in `watch_live.conf`.

```bash
./watch_live.sh                  # default stream, with audio
./watch_live.sh --sub            # sub stream (lower bandwidth)
./watch_live.sh --stream main    # select a stream by name
./watch_live.sh --mute           # video only
./watch_live.sh --list           # list configured streams
./watch_live.sh --url rtsp://192.168.55.85:554/av0_1
```

### `watch_live_gstreamer.sh` (GStreamer)

Same interface, but uses `gst-launch-1.0` for the lowest possible latency.
Requires the GStreamer tools and codec plugins (see the script header).

### `watch_live.conf`

Stream definitions shared by both viewer scripts: host/port, default stream
and a `name|path|description` table. Defaults to the **sub** stream for
lowest latency.
