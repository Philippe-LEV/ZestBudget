"""Thème du système."""
import subprocess

def systeme_sombre():
    try:
        for nom in ("color-scheme", "gtk-theme"):
            valeur = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", nom],
                                    capture_output=True, text=True, timeout=2).stdout.lower()
            if "dark" in valeur:
                return True
    except (OSError, subprocess.SubprocessError):
        pass
    return False
