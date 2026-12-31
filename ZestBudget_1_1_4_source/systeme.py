"""Thème du système et couleur de la barre de titre."""
import ctypes, subprocess, sys

def systeme_sombre():
    try:
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as cle:
                return winreg.QueryValueEx(cle, "AppsUseLightTheme")[0] == 0
        for nom in ("color-scheme", "gtk-theme"):
            valeur = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", nom],
                                    capture_output=True, text=True, timeout=2).stdout.lower()
            if "dark" in valeur:
                return True
    except (OSError, subprocess.SubprocessError):
        pass
    return False

def barre_titre(fenetre, sombre, plateforme):
    """Sans effet si le système ne le permet pas."""
    try:
        if plateforme == "windows":
            h = ctypes.c_void_p(int(fenetre.winId()))
            v = ctypes.c_int(int(sombre))
            dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
            if dwm(h, 20, ctypes.byref(v), 4):
                dwm(h, 19, ctypes.byref(v), 4)  # anciens Windows 10
        elif plateforme == "xcb":
            x = ctypes.CDLL("libX11.so.6")
            x.XOpenDisplay.restype = ctypes.c_void_p
            x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
            x.XInternAtom.restype = ctypes.c_ulong
            x.XChangeProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
                                          ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
            x.XCloseDisplay.argtypes = [ctypes.c_void_p]
            d = x.XOpenDisplay(None)
            if d:
                v = b"dark" if sombre else b"light"
                x.XChangeProperty(d, int(fenetre.winId()), x.XInternAtom(d, b"_GTK_THEME_VARIANT", 0),
                                  x.XInternAtom(d, b"UTF8_STRING", 0), 8, 0, v, len(v))
                x.XCloseDisplay(d)
    except (OSError, AttributeError):
        pass
