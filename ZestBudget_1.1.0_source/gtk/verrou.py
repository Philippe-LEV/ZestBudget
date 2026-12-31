"""Verrou posé à côté de la base, au même format que QLockFile (version Windows)."""
import os, socket
from pathlib import Path
from gi.repository import Gtk
from ui import message

NOM = "zestbudget.lock"

def question(texte, *choix):
    """Renvoie le numéro du bouton choisi, ou None pour le dernier (abandon)."""
    r = message(None, texte, Gtk.MessageType.WARNING, choix)
    return r if 0 <= r < len(choix) - 1 else None

def infos(fichier):
    """(pid, ordinateur) inscrits dans le verrou."""
    try:
        l = fichier.read_text(encoding="utf-8", errors="replace").split("\n")
        return int(l[0]), l[2]
    except (OSError, ValueError, IndexError):
        return None, ""

def perime(fichier):
    pid, pc = infos(fichier)
    if pc != socket.gethostname() or not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        pass
    return False

class Verrou:
    def __init__(self, fichier):
        self.fichier = fichier

    def essayer(self):
        try:
            with open(self.fichier, "x", encoding="utf-8") as f:
                f.write(f"{os.getpid()}\nzestbudget\n{socket.gethostname()}\n")
            return True
        except OSError:
            return False

    def unlock(self):
        if infos(self.fichier) == (os.getpid(), socket.gethostname()):
            try:
                self.fichier.unlink()
            except OSError:
                pass

def prendre(dossier, abandon="Quitter"):
    """Renvoie le verrou obtenu, ou None si l'utilisateur renonce."""
    fichier = Path(dossier) / NOM
    verrou = Verrou(fichier)
    while not verrou.essayer():
        if not fichier.exists():
            if question(f"Impossible d'écrire dans :\n{dossier}", "Réessayer", abandon) is None:
                return None
            continue
        if perime(fichier):
            try:
                fichier.unlink()
                continue
            except OSError:
                pass
        pc = infos(fichier)[1] or "un autre ordinateur"
        choix = question(f"La base est déjà utilisée par ZestBudget sur : {pc}\n\nFermez-le, puis réessayez.",
                         "Réessayer", "Ouvrir quand même", abandon)
        if choix is None:
            return None
        if choix == 1 and question(
                "N'ouvrez quand même que si ZestBudget est fermé partout (après un plantage ou une coupure).\n\n"
                "Sinon la base peut être abîmée et des échéances enregistrées en double.",
                "Supprimer le verrou", "Annuler") == 0:
            try:
                fichier.unlink()
            except OSError:
                pass
    return verrou
