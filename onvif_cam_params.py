#!/usr/bin/env python3
"""
onvif_cam_params.py — list every adjustable camera parameter and its
allowed range / choices, as reported by the camera over ONVIF.

Read-only: it never sends a Set* request, so it is safe to run against a
live camera. It prints, for each tunable:

  * the current value, and
  * the allowed range or choices (when the camera advertises them).

Usage:
  .onvif-venv/bin/python onvif_cam_params.py [host] [port] [user] [passwd]
  ./onvif_cam_params.py                          # re-execs under the venv

Default host comes from the HOST variable in watch_live.conf;
port/user/passwd default to 8999 admin admin.
"""
import os
import sys

# Re-exec under the project venv if onvif-zeep is not importable here
# (the system python3 does not have it).
try:
    import onvif  # noqa: F401
except ImportError:
    here = os.path.dirname(os.path.abspath(__file__))
    venv_py = os.path.join(here, ".onvif-venv", "bin", "python")
    if os.path.exists(venv_py) and os.path.abspath(venv_py) != sys.executable:
        os.execv(venv_py, [venv_py, __file__] + sys.argv[1:])
    sys.exit("ERROR: onvif-zeep not found; create .onvif-venv (see dvr/README.md)")

from onvif import ONVIFCamera

from cam_conf import conf_host

host = sys.argv[1] if len(sys.argv) > 1 else conf_host()
if not host:
    sys.exit("ERROR: no host given; set HOST in watch_live.conf or pass it as an argument")
port = int(sys.argv[2]) if len(sys.argv) > 2 else 8999
user = sys.argv[3] if len(sys.argv) > 3 else "admin"
passwd = sys.argv[4] if len(sys.argv) > 4 else "admin"


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def rng(obj):
    """Format an ONVIF IntRange / FloatRange as 'min - max' (or '-' if absent)."""
    if obj is None:
        return "-"
    mn = getattr(obj, "Min", None)
    mx = getattr(obj, "Max", None)
    if mn is None and mx is None:
        return "-"
    return f"{mn} - {mx}"


def fmt(v):
    """Tidy a float: drop a trailing '.0' so 25.0 prints as 25."""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def codec_block(opts, encoding):
    """Return the per-codec options block (H264/JPEG/MPEG4) for an encoding."""
    if encoding in ("JPEG", "MPEG4", "H264"):
        return getattr(opts, encoding, None)
    return None


print(f"ONVIF camera parameters — {host}:{port}  (user={user})")
print("=" * 78)

cam = ONVIFCamera(host, port, user, passwd)
media = cam.create_media_service()
dev = cam.create_devicemgmt_service()

# --------------------------------------------------------------------------
# Device identity (brief)
# --------------------------------------------------------------------------
try:
    info = dev.GetDeviceInformation()
    print(f"Device: {info.Manufacturer} {info.Model}  "
          f"firmware={info.FirmwareVersion}  serial={info.SerialNumber}")
except Exception as ex:
    print(f"Device info unavailable: {ex}")

# --------------------------------------------------------------------------
# Video encoders (the main adjustable parameters)
# --------------------------------------------------------------------------
print("\n=== Video encoders ===")
try:
    encs = media.GetVideoEncoderConfigurations()
except Exception as ex:
    encs = []
    print(f"  GetVideoEncoderConfigurations failed: {ex}")

for e in encs:
    opts = None
    try:
        opts = media.GetVideoEncoderConfigurationOptions({"ConfigurationToken": e.token})
    except Exception as ex:
        print(f"\n  {e.token}: options unavailable ({ex})")

    # codecs the camera can encode with (non-None options block)
    codecs = [n for n in ("JPEG", "MPEG4", "H264")
              if opts is not None and getattr(opts, n, None) is not None]
    blk = codec_block(opts, e.Encoding) if opts is not None else None

    # resolution choices
    res_choices = set()
    for c in codecs:
        block = getattr(opts, c, None)
        for r in (getattr(block, "ResolutionsAvailable", None) or []):
            res_choices.add(f"{r.Width}x{r.Height}")

    print(f"\n  {e.token}  ({e.Name})")
    print(f"    Encoding           {e.Encoding}  [supported: {', '.join(codecs) or '-'}]")
    print(f"    Resolution         {e.Resolution.Width}x{e.Resolution.Height}"
          f"  [choices: {', '.join(sorted(res_choices)) or '-'}]")
    print(f"    Frame rate         {fmt(e.RateControl.FrameRateLimit)} fps"
          f"  [range: {rng(getattr(blk, 'FrameRateRange', None))}]")
    print(f"    Encoding interval  {fmt(e.RateControl.EncodingInterval)}"
          f"  [range: {rng(getattr(blk, 'EncodingIntervalRange', None))}]")
    print(f"    Quality            {fmt(e.Quality)}"
          f"  [range: {rng(getattr(opts, 'QualityRange', None))}]")
    print(f"    Bitrate limit      {fmt(e.RateControl.BitrateLimit)} kbps"
          f"  [range: not advertised by camera]")

    if blk is not None and getattr(blk, "GovLengthRange", None) is not None:
        gov = getattr(e.H264, "GovLength", None) if e.H264 is not None else None
        print(f"    GOP (GovLength)    {fmt(gov)}"
              f"  [range: {rng(blk.GovLengthRange)}]")
    if blk is not None and getattr(blk, "H264ProfilesSupported", None):
        prof = getattr(e.H264, "H264Profile", None) if e.H264 is not None else None
        print(f"    H264 profile       {prof}"
              f"  [choices: {', '.join(blk.H264ProfilesSupported)}]")

# --------------------------------------------------------------------------
# Audio encoder
# --------------------------------------------------------------------------
print("\n=== Audio encoder ===")
try:
    aencs = media.GetAudioEncoderConfigurations()
except Exception as ex:
    aencs = []
    print(f"  GetAudioEncoderConfigurations failed: {ex}")

for a in aencs:
    bitrates, samplerates = "-", "-"
    try:
        aopts = media.GetAudioEncoderConfigurationOptions({"ConfigurationToken": a.token})
        for o in (aopts.Options or []):
            items = getattr(getattr(o, "BitrateList", None), "Items", None) or []
            if items:
                bitrates = ", ".join(str(i) for i in items) + " kbps"
            items = getattr(getattr(o, "SampleRateList", None), "Items", None) or []
            if items:
                samplerates = ", ".join(str(i) for i in items) + " kHz"
    except Exception as ex:
        print(f"  ({a.token} options unavailable: {ex})")

    print(f"\n  {a.token}  ({a.Name})")
    print(f"    Encoding     {a.Encoding}")
    print(f"    Bitrate      {fmt(a.Bitrate)} kbps  [choices: {bitrates}]")
    print(f"    Sample rate  {fmt(a.SampleRate)} Hz  [choices: {samplerates}]")

# --------------------------------------------------------------------------
# Imaging settings (brightness / contrast / etc.)
# --------------------------------------------------------------------------
print("\n=== Imaging settings ===")
try:
    img = cam.create_imaging_service()
    vsrcs = media.GetVideoSources()
    vtok = vsrcs[0].token if vsrcs else None
    settings = img.GetImagingSettings({"VideoSourceToken": vtok})
    iopts = img.GetOptions({"VideoSourceToken": vtok})
    move = img.GetMoveOptions({"VideoSourceToken": vtok})

    scalar = [
        ("Brightness",       "Brightness",       "Brightness"),
        ("Contrast",         "Contrast",         "Contrast"),
        ("Color saturation", "ColorSaturation",  "ColorSaturation"),
        ("Sharpness",        "Sharpness",        "Sharpness"),
    ]
    for label, sattr, oattr in scalar:
        cur = getattr(settings, sattr, None)
        opt = getattr(iopts, oattr, None)
        cur_s = fmt(cur) if cur is not None else "off"
        rng_s = rng(opt)
        flag = "" if cur is not None else "  (not advertised)"
        print(f"    {label:<16} {cur_s:<8} [range: {rng_s}]{flag}")

    # mode-based controls (camera may not implement any)
    modes = [
        ("Backlight compensation", "BacklightCompensation"),
        ("Wide dynamic range",     "WideDynamicRange"),
        ("IR cut filter",          "IrCutFilter"),
        ("White balance",          "WhiteBalance"),
        ("Exposure",               "Exposure"),
        ("Focus",                  "Focus"),
    ]
    for label, sattr in modes:
        cur = getattr(settings, sattr, None)
        if cur is None:
            print(f"    {label:<16} not advertised")
        else:
            mode = getattr(cur, "Mode", None)
            print(f"    {label:<16} mode={mode}")

    # focus move options (motorised focus, if present)
    if move is not None:
        for name in ("Absolute", "Relative", "Continuous"):
            m = getattr(move, name, None)
            if m is None:
                continue
            parts = []
            for field in ("Position", "Distance", "Speed"):
                r = getattr(m, field, None)
                if r is not None:
                    parts.append(f"{field.lower()}[{rng(r)}]")
            print(f"    Focus {name:<9} {'  '.join(parts) or '(no range advertised)'}")
except Exception as ex:
    print(f"  Imaging service unavailable: {ex}")

# --------------------------------------------------------------------------
# PTZ
# --------------------------------------------------------------------------
print("\n=== PTZ ===")
try:
    ptz = cam.create_ptz_service()
    cfgs = ptz.GetConfigurations()
    if not cfgs:
        print("  no PTZ configurations")
    for c in cfgs:
        print(f"\n  {c.token}  ({c.Name})  node={c.NodeToken}")

        if getattr(c, "PanTiltLimits", None) is not None:
            r = c.PanTiltLimits.Range
            print(f"    Pan/Tilt limits   X {rng(r.XRange)}  Y {rng(r.YRange)}"
                  f"   [{r.URI.split('/')[-1]}]")
        if getattr(c, "ZoomLimits", None) is not None:
            r = c.ZoomLimits.Range
            print(f"    Zoom limits       X {rng(r.XRange)}"
                  f"   [{r.URI.split('/')[-1]}]")

        if getattr(c, "DefaultPTZSpeed", None) is not None:
            d = c.DefaultPTZSpeed
            pt, z = d.PanTilt, d.Zoom
            print(f"    Default speed     PanTilt x={fmt(pt.x)} y={fmt(pt.y)}"
                  f"   Zoom x={fmt(z.x)}")
        if getattr(c, "DefaultPTZTimeout", None) is not None:
            print(f"    Default timeout   {c.DefaultPTZTimeout}")

        o = ptz.GetConfigurationOptions({"ConfigurationToken": c.token})
        if getattr(o, "Spaces", None) is not None:
            for name in ("AbsolutePanTiltPositionSpace", "AbsoluteZoomPositionSpace",
                         "RelativePanTiltTranslationSpace", "RelativeZoomTranslationSpace",
                         "ContinuousPanTiltVelocitySpace", "ContinuousZoomVelocitySpace"):
                for s in (getattr(o.Spaces, name, None) or []):
                    print(f"    {name:<32} X {rng(getattr(s, 'XRange', None)):<12}"
                          f" Y {rng(getattr(s, 'YRange', None))}"
                          f"   [{s.URI.split('/')[-1]}]")
        if getattr(o, "PTZTimeout", None) is not None:
            print(f"    PTZ timeout range {rng(o.PTZTimeout)}")
except Exception as ex:
    print(f"  PTZ service unavailable: {ex}")

# --------------------------------------------------------------------------
# Network (adjustable IP / gateway / DNS / NTP)
# --------------------------------------------------------------------------
print("\n=== Network ===")
try:
    nics = dev.GetNetworkInterfaces()
    for n in nics:
        print(f"\n  {n.token}  enabled={n.Enabled}")
        if getattr(n, "Info", None) is not None:
            print(f"    Name {n.Info.Name}   MAC {n.Info.HwAddress}   MTU {n.Info.MTU}")
        if getattr(n, "IPv4", None) is not None:
            v4 = n.IPv4
            dhcp = getattr(v4.Config, "DHCP", None)
            print(f"    IPv4 enabled={v4.Enabled}  DHCP={dhcp}")
            for a in (getattr(v4.Config, "Manual", None) or []):
                print(f"      manual {a.Address}/{a.PrefixLength}")
except Exception as ex:
    print(f"  GetNetworkInterfaces failed: {ex}")

def _addr_str(item):
    """Best string for an IPAddress-like object (IPv4/IPv6/DNS name)."""
    for a in ("IPv4Address", "IPv6Address", "DNSname"):
        v = getattr(item, a, None)
        if v:
            return str(v)
    return str(item)


def _as_list(obj):
    """Normalise a value that may be a list or a single object."""
    if obj is None:
        return []
    return obj if isinstance(obj, (list, tuple)) else [obj]


print("\n  Default gateway:")
try:
    printed = False
    for g in _as_list(dev.GetNetworkDefaultGateway()):
        for attr in ("IPv4Address", "IPv6Address"):
            addrs = getattr(g, attr, None)
            if isinstance(addrs, str):
                addrs = [addrs]
            for a in (addrs or []):
                print(f"    {a}")
                printed = True
    if not printed:
        print("    (none)")
except Exception as ex:
    print(f"    unavailable: {ex}")

print("  DNS:")
try:
    d = dev.GetDNS()
    print(f"    FromDHCP={getattr(d, 'FromDHCP', None)}")
    printed = False
    for label, lst in (("DHCP", getattr(d, 'DNSFromDHCP', None)),
                       ("manual", getattr(d, 'DNSManual', None))):
        for item in (lst or []):
            print(f"    {label}: {_addr_str(item)}")
            printed = True
    if not printed:
        print("    (none)")
except Exception as ex:
    print(f"    unavailable: {ex}")

print("  NTP:")
try:
    ntp = dev.GetNTP()
    print(f"    FromDHCP={getattr(ntp, 'FromDHCP', None)}")
    printed = False
    for label, lst in (("DHCP", getattr(ntp, 'NTPFromDHCP', None)),
                       ("manual", getattr(ntp, 'NTPManual', None))):
        for item in (lst or []):
            print(f"    {label}: {_addr_str(item)}")
            printed = True
    if not printed:
        print("    (none)")
except Exception as ex:
    print(f"    unavailable: {ex}")

print("\nDone.")
