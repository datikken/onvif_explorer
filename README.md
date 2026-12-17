# IP Camera / DVR — ONVIF Notes

Tools and notes for probing and controlling the IP camera on the local
network with [`python-onvif-zeep`](https://github.com/FalkTannhaeuser/python-onvif-zeep).

## Cameras on the network

| Host | Status | Device |
|---|---|---|
| `192.168.55.79` | often offline | (drone DVR — not currently responding) |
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

## Current stream settings

| Profile | Encoder token | Encoding | Resolution | FPS | Bitrate | GOP |
|---|---|---|---|---|---|---|
| `PROFILE_000` (main) | `V_ENC_000` | H264 (Baseline) | 720×576 | 25 | **1000 kbps** | 60 |
| `PROFILE_001` (sub) | `V_ENC_001` | H264 (Baseline) | 640×480 | 15 | **184 kbps** | 60 |

> Bitrate was halved from the factory values (2000 → 1000, 368 → 184) via ONVIF
> `SetVideoEncoderConfiguration` with `ForcePersistence=True`, so the change is
> saved to flash and survives reboot.

Audio is fixed at **G711 / 64 kbps / 8 kHz** (only option advertised).

### RTSP stream URLs

| Profile | URL |
|---|---|
| `PROFILE_000` | `rtsp://192.168.55.85:554/av0_0` |
| `PROFILE_001` | `rtsp://192.168.55.85:554/av0_1` |

## Adjustable video settings (via ONVIF)

Supported for H264 (Baseline only) and JPEG:

- **Resolution:** `720×576`, `640×480`, `352×288`
- **Frame rate:** `1–25` fps
- **GOP length (GovLength):** `1–400`
- **Encoding interval:** `1–40`
- **Quality:** `0–5`
- **Bitrate limit:** settable via `RateControl.BitrateLimit` (camera does not
  advertise a range — set and verify).

> ⚠️ Encoder configs are addressed by their **encoder token** (`V_ENC_000` /
> `V_ENC_001`), not the profile token. Querying `GetVideoEncoderConfiguration`
> with a profile token silently returns `V_ENC_000`'s config.

No H.265 or other codecs — H264 Baseline only.

## Tooling

### `onvif_probe.py`

Query device info, capabilities, media profiles, stream URIs and network.

```bash
.onvif-venv/bin/python onvif_probe.py 192.168.55.85 8999 admin admin
```

The local venv (`.onvif-venv/`) contains `onvif-zeep`. To recreate it:

```bash
python3 -m venv .onvif-venv
.onvif-venv/bin/pip install onvif-zeep
```

### `onvif_set_bitrate.py`

Set video bitrate per encoder config and persist it.

```bash
.onvif-venv/bin/python onvif_set_bitrate.py 192.168.55.85 8999 admin admin
```

### `simple_dvr.sh` / `view_dvr.sh`

Existing network scanner and ffplay viewer for the RTSP stream.
