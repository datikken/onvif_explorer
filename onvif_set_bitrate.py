#!/usr/bin/env python3
"""
onvif_set_bitrate.py — adjust the camera's video bitrate using the controls it
actually honors, and persist them (ForcePersistence=True).

This camera IGNORES RateControl.BitrateLimit (it advertises no bitrate range,
and SetVideoEncoderConfiguration accepts but does not apply it). The effective
bitrate controls are:

  * Quality     0-5    — quality-based rate control (vendor-specific mapping)
  * GovLength   1-400  — GOP length. Larger GOP = inter-frame compression =
                         lower bitrate but higher latency. GOP=1 is all-intra
                         (lowest latency, highest bitrate).

Usage:
  ./onvif_set_bitrate.py [host] [port] [user] [passwd] [options]

Options:
  --quality N     set Quality to N (0-5)
  --gop N         set H264 GovLength / GOP to N (1-400)
  --bitrate N     set RateControl.BitrateLimit (NOTE: ignored by this camera)
  --encoder TOK   restrict to encoder token TOK (repeatable; default: all)
  --show          read-only: print current settings and exit

Examples:
  ./onvif_set_bitrate.py --show
  ./onvif_set_bitrate.py --gop 25            # lower bitrate, more latency
  ./onvif_set_bitrate.py --gop 25 --quality 1
  ./onvif_set_bitrate.py --encoder V_ENC_001 --gop 25

Default host comes from the HOST variable in watch_live.conf.
"""
import argparse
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


def fmt_gop(e):
    """Return the encoder's GovLength (GOP), or '-' if it has no H264 block."""
    return e.H264.GovLength if e.H264 is not None else "-"


def show(host, port, user, passwd, encoders):
    cam = ONVIFCamera(host, port, user, passwd)
    media = cam.create_media_service()
    print(f"Current encoder settings ({host}:{port}):")
    for e in media.GetVideoEncoderConfigurations():
        if encoders and e.token not in encoders:
            continue
        print(f"  {e.token}: {e.Encoding} {e.Resolution.Width}x{e.Resolution.Height} "
              f"@{e.RateControl.FrameRateLimit}fps "
              f"Quality={e.Quality} GovLength={fmt_gop(e)} "
              f"BitrateLimit={e.RateControl.BitrateLimit} kbps")


def apply(host, port, user, passwd, encoders, changes):
    cam = ONVIFCamera(host, port, user, passwd)
    media = cam.create_media_service()

    all_encs = media.GetVideoEncoderConfigurations()
    targets = [e for e in all_encs if not encoders or e.token in encoders]
    if not targets:
        sys.exit(f"ERROR: no encoder matched {encoders}; "
                 f"available: {[e.token for e in all_encs]}")

    def set_field(e, field, new):
        if field == "Quality":
            old = e.Quality
            e.Quality = new
        elif field == "GovLength":
            if e.H264 is None:
                return None
            old = e.H264.GovLength
            e.H264.GovLength = new
        elif field == "BitrateLimit":
            old = e.RateControl.BitrateLimit
            e.RateControl.BitrateLimit = new
        return old

    for e in targets:
        print(f"{e.token}: {e.Encoding} {e.Resolution.Width}x{e.Resolution.Height} "
              f"@{e.RateControl.FrameRateLimit}fps")
        for field, new in changes.items():
            old = set_field(e, field, new)
            if old is None:
                print(f"    {field:<12} skipped (no H264 block)")
                continue
            print(f"    {field:<12} {old} -> {new}")
        media.SetVideoEncoderConfiguration({
            "Configuration": e,
            "ForcePersistence": True,
        })
        print("    SetVideoEncoderConfiguration sent (ForcePersistence=True)")

    # -----------------------------------------------------------------------
    # verify: fresh read of every targeted encoder
    # -----------------------------------------------------------------------
    print("\n=== Verification (fresh read) ===")
    ok = True
    for e in media.GetVideoEncoderConfigurations():
        if encoders and e.token not in encoders:
            continue
        not_applied = []
        for field, new in changes.items():
            if field == "Quality":
                got = e.Quality
            elif field == "GovLength":
                got = e.H264.GovLength if e.H264 is not None else None
            elif field == "BitrateLimit":
                got = e.RateControl.BitrateLimit
            if got != new:
                ok = False
                not_applied.append(f"{field}={got} (requested {new})")
        line = (f"  {e.token}: Quality={e.Quality} GovLength={fmt_gop(e)} "
                f"BitrateLimit={e.RateControl.BitrateLimit} kbps")
        if not_applied:
            line += "   <- NOT APPLIED: " + ", ".join(not_applied)
        print(line)

    if not ok:
        print("\nWARNING: some settings were accepted but not applied.")
        print("This camera ignores RateControl.BitrateLimit (read-only/derived).")
        print("Use Quality or GovLength to change the actual bitrate.")
        sys.exit(1)


def main():
    p = argparse.ArgumentParser(
        prog="onvif_set_bitrate.py",
        description="Adjust the camera's video bitrate via Quality/GOP "
                    "(this camera ignores BitrateLimit).",
        epilog=(
            "examples:\n"
            "  ./onvif_set_bitrate.py --show\n"
            "  ./onvif_set_bitrate.py --gop 25\n"
            "  ./onvif_set_bitrate.py --gop 25 --quality 1\n"
            "  ./onvif_set_bitrate.py --encoder V_ENC_001 --gop 25\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("host", nargs="?", help="camera host (default: HOST in watch_live.conf)")
    p.add_argument("port", nargs="?", type=int, help="ONVIF port (default: 8999)")
    p.add_argument("user", nargs="?", help="ONVIF user (default: admin)")
    p.add_argument("passwd", nargs="?", help="ONVIF password (default: admin)")
    p.add_argument("-q", "--quality", type=int, choices=range(6), metavar="N",
                   help="set Quality (0-5)")
    p.add_argument("-g", "--gop", type=int, metavar="N",
                   help="set H264 GovLength / GOP (1-400)")
    p.add_argument("-b", "--bitrate", type=int, metavar="N",
                   help="set BitrateLimit (NOTE: ignored by this camera)")
    p.add_argument("-e", "--encoder", action="append", metavar="TOK",
                   help="encoder token to change (repeatable; default: all)")
    p.add_argument("--show", action="store_true",
                   help="read-only: print current settings and exit")
    args = p.parse_args()

    host = args.host or conf_host()
    if not host:
        sys.exit("ERROR: no host given; set HOST in watch_live.conf or pass it as an argument")
    port = args.port if args.port is not None else 8999
    user = args.user or "admin"
    passwd = args.passwd or "admin"

    if args.gop is not None and not 1 <= args.gop <= 400:
        p.error("--gop must be between 1 and 400")

    changes = {}
    if args.quality is not None:
        changes["Quality"] = args.quality
    if args.gop is not None:
        changes["GovLength"] = args.gop
    if args.bitrate is not None:
        changes["BitrateLimit"] = args.bitrate

    if args.show:
        show(host, port, user, passwd, args.encoder)
        return
    if not changes:
        p.error("nothing to do; pass --quality, --gop, --bitrate, or --show")

    apply(host, port, user, passwd, args.encoder, changes)


if __name__ == "__main__":
    main()
