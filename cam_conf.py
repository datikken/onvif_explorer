"""cam_conf.py — shared helper to read camera settings from watch_live.conf.

The single source of truth for the camera's IP is the HOST variable in
watch_live.conf (next to this file). Scripts use conf_host() as their
default host so the IP only has to be maintained in one place.
"""
import os
import re


def conf_dir():
    """Directory containing this script (and watch_live.conf)."""
    return os.path.dirname(os.path.abspath(__file__))


def conf_host():
    """Return the HOST value from watch_live.conf, or None if not found."""
    conf = os.path.join(conf_dir(), "watch_live.conf")
    try:
        with open(conf) as f:
            for line in f:
                m = re.match(r'^\s*HOST\s*=\s*["\']?([^"\'\s#]+)', line)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return None
