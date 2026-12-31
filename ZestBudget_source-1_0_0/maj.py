"""Recherche d'une nouvelle version sur GitHub et désinstallation."""
import json, os, subprocess, sys, urllib.error, urllib.request
from pathlib import Path

VERSION = "1.0.0"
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
            code = subprocess.run(["pkexec", "apt-get", "remove", "-y", "zestbudget"]).returncode
        except OSError:
            code = -1
        return code == 0, "" if code == 0 else "Désinstallation annulée ou impossible."
    return False, "Cette copie de ZestBudget n'a pas été installée par un installateur."
