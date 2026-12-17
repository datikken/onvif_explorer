#!/usr/bin/env python3
"""
onvif_probe.py — query an ONVIF camera with python-onvif-zeep.

Usage:
  ./onvif_probe.py                                # re-execs under the venv
  .onvif-venv/bin/python onvif_probe.py [host] [port] [user] [passwd]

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

print(f"Connecting to ONVIF device {host}:{port} as {user}/{passwd} ...")
cam = ONVIFCamera(host, port, user, passwd)

# --- Device info -----------------------------------------------------------
print("\n=== Device Information ===")
dev_mgmt = cam.create_devicemgmt_service()
info = dev_mgmt.GetDeviceInformation()
for k in ("Manufacturer", "Model", "FirmwareVersion", "SerialNumber", "HardwareId"):
    print(f"  {k}: {getattr(info, k, None)}")

# --- System date / time ----------------------------------------------------
print("\n=== System Date and Time ===")
dt = dev_mgmt.GetSystemDateAndTime()
print(f"  DateTimeType: {dt.DateTimeType}")
print(f"  TimeZone: {dt.TimeZone.TZ}")
if hasattr(dt, "UTCDateTime"):
    t = dt.UTCDateTime.Time
    d = dt.UTCDateTime.Date
    print(f"  UTC: {d.Year}-{d.Month:02d}-{d.Day:02d} {t.Hour:02d}:{t.Minute:02d}:{t.Second:02d}")

# --- Capabilities ----------------------------------------------------------
print("\n=== Capabilities ===")
caps = dev_mgmt.GetCapabilities()
analytics = bool(caps.Analytics)
events = bool(caps.Events)
imaging = bool(caps.Imaging)
media = bool(caps.Media)
ptz = bool(caps.PTZ)
print(f"  Analytics: {analytics}")
print(f"  Events:    {events}")
print(f"  Imaging:   {imaging}")
print(f"  Media:     {media}")
print(f"  PTZ:       {ptz}")
print(f"  Device XAddr: {getattr(caps.Device, 'XAddr', None)}")
print(f"  Media  XAddr: {getattr(caps.Media, 'XAddr', None)}")
print(f"  PTZ    XAddr: {getattr(caps.PTZ, 'XAddr', None)}")

# --- Media profiles --------------------------------------------------------
print("\n=== Media Profiles ===")
media_svc = cam.create_media_service()
profiles = media_svc.GetProfiles()
for p in profiles:
    print(f"  Profile: token={p.token} name={p.Name}")
    if p.VideoEncoderConfiguration:
        v = p.VideoEncoderConfiguration
        print(f"    Video: {v.Encoding} {v.Resolution.Width}x{v.Resolution.Height} "
              f"@{v.RateControl.FrameRateLimit} fps, bitrate={v.RateControl.BitrateLimit}")
    if p.AudioEncoderConfiguration:
        a = p.AudioEncoderConfiguration
        print(f"    Audio: {a.Encoding} bitrate={a.Bitrate} samplerate={a.SampleRate}")

# --- Stream URIs -----------------------------------------------------------
print("\n=== Stream URIs ===")
for p in profiles:
    try:
        uri = media_svc.GetStreamUri({
            "StreamSetup": {
                "Stream": "RTP-Unicast",
                "Transport": {"Protocol": "RTSP"},
            },
            "ProfileToken": p.token,
        })
        print(f"  {p.Name}: {uri.Uri}")
    except Exception as e:
        print(f"  {p.Name}: ERROR {e}")

# --- Network interfaces ----------------------------------------------------
print("\n=== Network Interfaces ===")
try:
    nics = dev_mgmt.GetNetworkInterfaces()
    for n in nics:
        print(f"  {n.token}: enabled={n.Enabled}")
        if n.IPv4 and n.IPv4.Config and n.IPv4.Config.Manual:
            for a in n.IPv4.Config.Manual:
                print(f"    IPv4: {a.Address}/{a.PrefixLength}")
except Exception as e:
    print(f"  ERROR {e}")

print("\nDone.")
