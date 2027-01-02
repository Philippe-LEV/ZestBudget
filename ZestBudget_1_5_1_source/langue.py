"""Langues : un fichier .json par langue (formats, devise, textes). Texte absent : le français s'affiche."""
import json
from pathlib import Path
try:
    from PySide6.QtCore import QEvent, QLocale, QObject, Qt
    from PySide6.QtWidgets import *
except ImportError:
    from PyQt5.QtCore import QEvent, QLocale, QObject, Qt
    from PyQt5.QtWidgets import *

import db

CODE = "fr"
L = dict(nom="Français", locale="fr_FR", date="%d/%m/%Y", heure="%H:%M", ampm="", devise="€",
         devise_avant=False, decimale=",", milliers=" ", textes={})

def disponibles():
    """{code: contenu} : langues fournies, puis celles ajoutées dans le dossier de données."""
    langues = {}
    for dossier in (Path(__file__).parent / "langues", Path(db.data_dir()) / "langues"):
        for f in sorted(dossier.glob("*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8-sig"))
                if isinstance(d.get("textes"), dict) and d.get("nom"):
                    langues[f.stem] = d
            except (OSError, ValueError, AttributeError):
                pass  # fichier illisible : ignoré
    return langues

def date_courte():
    return L["date"]

def format_qt():
    return L["date"].replace("%d", "dd").replace("%m", "MM").replace("%Y", "yyyy")

def montant(c):
    n = f"{abs(c) / 100:,.2f}".replace(",", "\0").replace(".", L["decimale"]).replace("\0", L["milliers"])
    signe = "-" if c < 0 else ""
    return signe + L["devise"] + n if L["devise_avant"] else f"{signe}{n} {L['devise']}"

def T(s):
    return L["textes"].get(s, s)

def traduire(racine):
    for w in [racine] + racine.findChildren(QWidget):
        if isinstance(w, (QLabel, QAbstractButton)) and T(w.text()) != w.text():
            w.setText(T(w.text()))
        if w.isWindow() and T(w.windowTitle()) != w.windowTitle():
            w.setWindowTitle(T(w.windowTitle()))
        if isinstance(w, QDateEdit) and w.displayFormat() == "dd/MM/yyyy":
            w.setDisplayFormat(format_qt())
        if isinstance(w, QLineEdit) and T(w.placeholderText()) != w.placeholderText():
            w.setPlaceholderText(T(w.placeholderText()))
        if isinstance(w, QSpinBox):
            if T(w.suffix()) != w.suffix():
                w.setSuffix(T(w.suffix()))
            if T(w.specialValueText()) != w.specialValueText():
                w.setSpecialValueText(T(w.specialValueText()))
        if isinstance(w, QTabWidget):
            for i in range(w.count()):
                if T(w.tabText(i)) != w.tabText(i):
                    w.setTabText(i, T(w.tabText(i)))
        if isinstance(w, QComboBox):  # affichage seul : la valeur enregistrée (data) ne change pas
            for i in range(w.count()):
                if (w.itemData(i) is not None or w.itemText(i) in ("(aucun)", "Clair", "Foncé", "Comme le système")) and T(w.itemText(i)) != w.itemText(i):
                    w.setItemText(i, T(w.itemText(i)))
        if isinstance(w, QTableWidget):
            for i in range(w.columnCount()):
                h = w.horizontalHeaderItem(i)
                if h and T(h.text()) != h.text():
                    h.setText(T(h.text()))

class Filtre(QObject):
    def eventFilter(self, o, e):
        if e.type() in (QEvent.Show, QEvent.UpdateRequest) and isinstance(o, QWidget) and o.isWindow():
            traduire(o)
        return False

def activer(app, con):
    global CODE
    r = con.execute("SELECT valeur FROM parametres WHERE cle='langue'").fetchone()
    langues = disponibles()
    if r and r[0] in langues:
        CODE = r[0]
        L.update(langues[CODE])
    if CODE != "fr":
        QLocale.setDefault(QLocale(L["locale"]))
        app.filtre = Filtre()
        app.installEventFilter(app.filtre)
