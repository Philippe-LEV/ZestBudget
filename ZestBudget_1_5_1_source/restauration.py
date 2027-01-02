"""Fenêtre de choix de la sauvegarde à restaurer."""
try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import *
except ImportError:
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import *
from collections import Counter
from datetime import datetime
import langue, sauvegarde

def lister(dossier):
    """[(libellé, fichier)], la plus récente en premier ; secondes si deux libellés sont identiques."""
    dates = []
    for f in sorted(dossier.glob(sauvegarde.MOTIF), reverse=True):
        try:
            dates.append((datetime.strptime(f.stem, "zestbudget-%Y-%m-%d_%H-%M-%S"), f))
        except ValueError:
            pass
    court, sec = f"{langue.date_courte()} {langue.T('à')} {langue.L['heure']}", langue.L["ampm"]
    nombre = Counter(d.strftime(court + sec) for d, _ in dates)
    return [(d.strftime(court + (":%S" if nombre[d.strftime(court + sec)] > 1 else "") + sec), f) for d, f in dates]

class ChoixSauvegarde(QDialog):
    """Après acceptation : self.fichier et self.libelle."""
    def __init__(self, parent, dossier):
        super().__init__(parent)
        self.setWindowTitle("Restaurer une sauvegarde")
        self.setMinimumSize(420, 360)
        self.dossier, self.fichier, self.libelle = dossier, None, ""
        v = QVBoxLayout(self)
        self.liste = QListWidget()
        for libelle, f in lister(dossier):
            item = QListWidgetItem(libelle, self.liste)
            item.setData(Qt.UserRole, str(f))
        if not self.liste.count():
            vide = QLabel(f"Aucune sauvegarde trouvée dans :\n{dossier}")
            vide.setWordWrap(True)
            v.addWidget(vide)
        v.addWidget(self.liste)
        bas = QHBoxLayout()
        v.addLayout(bas)
        autre, annuler, self.ok = (QPushButton(t) for t in
                                   ("Autre fichier…", "Annuler", "Restaurer cette sauvegarde"))
        bas.addWidget(autre)
        bas.addStretch()
        bas.addWidget(annuler)
        bas.addWidget(self.ok)
        autre.setAutoDefault(False)
        annuler.setAutoDefault(False)
        self.ok.setDefault(True)
        self.ok.setEnabled(False)
        self.liste.itemSelectionChanged.connect(lambda: self.ok.setEnabled(bool(self.liste.selectedItems())))
        self.liste.itemDoubleClicked.connect(lambda item: self.choisir(item))
        self.ok.clicked.connect(lambda _=False: self.choisir(self.liste.selectedItems()[0]))
        annuler.clicked.connect(lambda _=False: self.reject())
        autre.clicked.connect(lambda _=False: self.parcourir())

    def choisir(self, item):
        self.fichier, self.libelle = item.data(Qt.UserRole), f"la sauvegarde du {item.text()}"
        self.accept()

    def parcourir(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restaurer une sauvegarde", str(self.dossier),
                                              "Sauvegardes ZestBudget (*.db)")
        if path:
            self.fichier, self.libelle = path, f"le fichier « {path} »"
            self.accept()
