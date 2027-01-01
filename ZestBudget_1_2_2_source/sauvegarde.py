"""Sauvegarde datée de la base, en gardant les plus récentes."""
import shutil, sqlite3, tempfile
from datetime import datetime
from pathlib import Path
import db
try:
    from PySide6.QtCore import QStandardPaths
except ImportError:
    from PyQt5.QtCore import QStandardPaths

GARDER = 10
MOTIF = "zestbudget-????-??-??_??-??-??.db"

def defaut():
    docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
    return Path(docs or Path.home() / "Documents") / "ZestBudget-sauvegardes"

def reglage(con, cle, sinon):
    r = con.execute("SELECT valeur FROM parametres WHERE cle=?", (cle,)).fetchone()
    return r[0] if r else sinon

def regler(con, cle, valeur):
    with con:
        con.execute("INSERT OR REPLACE INTO parametres VALUES(?, ?)", (cle, valeur))

def maximum(con):
    return max(1, int(reglage(con, "sauvegardes_max", GARDER)))

def dossier(con):
    return Path(reglage(con, "dossier_sauvegarde", "") or defaut())

def sauvegarder(con):
    cible = dossier(con)
    if cible == defaut():
        cible.mkdir(parents=True, exist_ok=True)
    elif not cible.is_dir():  # clé non branchée : ne pas recréer le dossier ailleurs
        raise OSError("dossier introuvable")
    fichier = cible / f"zestbudget-{datetime.now():%Y-%m-%d_%H-%M-%S}.db"
    partiel = fichier.with_suffix(".tmp")
    try:
        dest = sqlite3.connect(partiel)
        try:
            con.backup(dest)
        finally:
            dest.close()
        partiel.replace(fichier)
    finally:
        if partiel.exists():
            partiel.unlink()
    for ancien in sorted(cible.glob(MOTIF))[:-maximum(con)]:
        ancien.unlink()
    return fichier

def restaurer(con, fichier):
    """Remplace les données par celles du fichier, en gardant les réglages actuels.
    Renvoie la copie des données remplacées."""
    with tempfile.TemporaryDirectory() as tmp:  # la sauvegarde choisie n'est jamais modifiée
        copie = Path(tmp) / "restauration.db"
        shutil.copyfile(fichier, copie)
        essai = sqlite3.connect(copie)
        try:
            tables = {n for (n,) in essai.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"comptes", "operations", "parametres"} <= tables \
                    or essai.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("ce fichier n'est pas une sauvegarde ZestBudget valide")
        finally:
            essai.close()
        source = db.connect(copie)  # met à niveau une base ancienne
        try:
            actuelle = Path(con.execute("PRAGMA database_list").fetchone()[2])
            securite = actuelle.with_name(f"zestbudget-avant-restauration-{datetime.now():%Y-%m-%d_%H-%M-%S}.db")
            dest = sqlite3.connect(securite)
            try:
                con.backup(dest)
            finally:
                dest.close()
            reglages = con.execute("SELECT cle, valeur FROM parametres WHERE cle<>'compte'").fetchall()
            source.commit()
            source.backup(con)
        finally:
            source.close()
    for cle, valeur in reglages:
        regler(con, cle, valeur)
    return securite
