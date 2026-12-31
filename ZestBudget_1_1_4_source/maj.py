"""Recherche d'une nouvelle version sur GitHub et désinstallation."""
import json, os, subprocess, sys, urllib.error, urllib.request
from pathlib import Path

VERSION = "1.1.4"
DEPOT = "https://github.com/Philippe-LEV/ZestBudget"
API = "https://api.github.com/repos/Philippe-LEV/ZestBudget/releases/latest"

def numero(texte):
    parties = [int(x) for x in texte.strip().lstrip("vV").split(".")]
    return tuple(parties + [0] * (3 - len(parties)))

def chercher():
    """Renvoie (nouvelle version ou None, message)."""
    try:
        demande = urllib.request.Request(API, headers={"User-Agent": "ZestBudget"})
        with urllib.request.urlopen(demande, timeout=8) as reponse:
            v = json.load(reponse)["tag_name"]
        if numero(v) > numero(VERSION):
            return v, f"La version {v} est disponible."
        return None, f"ZestBudget {VERSION} est à jour."
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None, "Aucune version n'est encore publiée."
        return None, f"Recherche impossible (erreur {e.code})."
    except (OSError, ValueError, KeyError):
        return None, "Recherche impossible : vérifiez la connexion."

# Lancé à part : survit à la fermeture de ZestBudget (et à la suppression de ses fichiers).
RETRAIT = r"""
import subprocess
try:
    from PyQt5.QtWidgets import QApplication, QMessageBox
    qt = QApplication([])
    r = subprocess.run(["pkexec", "apt-get", "-o", "DPkg::Lock::Timeout=60", "remove", "-y", "zestbudget"],
                       capture_output=True, text=True, errors="replace")
    if r.returncode == 0:
        QMessageBox.information(None, "ZestBudget", "ZestBudget est désinstallé. Vos données sont conservées.")
    else:
        detail = "\\n".join(r.stderr.strip().splitlines()[-6:])
        QMessageBox.warning(None, "ZestBudget", f"Désinstallation annulée ou impossible (code {r.returncode}).\\n\\n{detail}")
except ImportError:
    subprocess.run(["pkexec", "apt-get", "remove", "-y", "zestbudget"])
"""

def desinstaller():
    """Renvoie (lancé ou terminé, message d'erreur)."""
    dossier = Path(sys.executable).parent
    if sys.platform == "win32":
        outils = sorted(dossier.glob("unins*.exe"))
        if outils:
            os.startfile(outils[-1])
            return True, ""
    elif Path(__file__).resolve().parent == Path("/opt/zestbudget"):
        try:
            subprocess.Popen(["/usr/bin/python3", "-c", RETRAIT], start_new_session=True, cwd="/",
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            return False, f"Désinstallation impossible : {e}"
        return True, ""
    return False, "Cette copie de ZestBudget n'a pas été installée par un installateur."
