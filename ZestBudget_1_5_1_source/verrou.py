"""Verrou posé à côté de la base : un seul ZestBudget à la fois, même depuis un autre PC."""
from pathlib import Path
try:
    from PySide6.QtCore import QLockFile
    from PySide6.QtWidgets import QMessageBox
except ImportError:
    from PyQt5.QtCore import QLockFile
    from PyQt5.QtWidgets import QMessageBox

NOM = "zestbudget.lock"

def question(texte, *choix):
    """Renvoie le numéro du bouton choisi, ou None pour le dernier (abandon)."""
    boite = QMessageBox(QMessageBox.Warning, "ZestBudget", texte)
    boutons = [boite.addButton(c, QMessageBox.RejectRole if i == len(choix) - 1 else QMessageBox.ActionRole)
               for i, c in enumerate(choix)]
    boite.exec()
    for i, b in enumerate(boutons[:-1]):
        if boite.clickedButton() == b:
            return i
    return None

def prendre(dossier, abandon="Quitter"):
    """Renvoie le verrou obtenu, ou None si l'utilisateur renonce."""
    fichier = Path(dossier) / NOM
    verrou = QLockFile(str(fichier))
    verrou.setStaleLockTime(0)  # ZestBudget peut rester ouvert longtemps : pas d'expiration
    while not verrou.tryLock(100):
        if not fichier.exists():
            if question(f"Impossible d'écrire dans :\n{dossier}", "Réessayer", abandon) is None:
                return None
            continue
        infos = verrou.getLockInfo()
        pc = infos[-2] if infos and len(infos) >= 3 and infos[-2] else "un autre ordinateur"
        choix = question(f"La base est déjà utilisée par ZestBudget sur : {pc}\n\n"
                          "Fermez-le, puis réessayez.", "Réessayer", "Ouvrir quand même", abandon)
        if choix is None:
            return None
        if choix == 1 and question(
                "N'ouvrez quand même que si ZestBudget est fermé partout (après un plantage ou une coupure).\n\n"
                "Sinon la base peut être abîmée et des échéances enregistrées en double.",
                "Supprimer le verrou", "Annuler") == 0:
            verrou.removeStaleLockFile()
    return verrou
