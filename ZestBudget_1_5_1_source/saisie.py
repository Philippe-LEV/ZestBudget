"""Champ montant et fenêtre de saisie d'une échéance."""
try:
    from PySide6.QtCore import QDate, Qt, QTimer
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import *
except ImportError:
    from PyQt5.QtCore import QDate, Qt, QTimer
    from PyQt5.QtGui import QKeyEvent
    from PyQt5.QtWidgets import *
from datetime import date
import langue
from echeancier import JOURS, MOIS, effective, premiere

PAIEMENTS = ("Espèces", "Carte bancaire", "Chèque", "Virement")  # à titre indicatif

class Montant(QDoubleSpinBox):
    """Sans symbole € ; accepte le point (pavé numérique) comme la virgule."""
    def focusInEvent(self, e):
        super().focusInEvent(e)
        # pas au retour d'un menu ou d'une autre fenêtre : la saisie en cours est gardée
        if e.reason() not in (Qt.PopupFocusReason, Qt.ActiveWindowFocusReason):
            QTimer.singleShot(0, self.selectAll)  # après le clic, qui replace le curseur

    def keyPressEvent(self, e):
        if e.text() in (".", ","):
            e = QKeyEvent(e.type(), Qt.Key_Comma, e.modifiers(), self.locale().decimalPoint())
        super().keyPressEvent(e)

def liste(elements, valeur=None):
    w = QComboBox()
    for nom, donnee in elements:
        w.addItem(nom, donnee)
    if valeur is not None:
        w.setCurrentIndex(max(0, w.findData(valeur)))
    return w

def champ_date(valeur):
    w = QDateEdit(calendarPopup=True, displayFormat="dd/MM/yyyy")
    w.setDate(QDate.fromString(valeur, Qt.ISODate) if valeur else QDate.currentDate())
    return w

def nombre(mini, maxi, valeur, suffixe):
    w = QSpinBox(minimum=mini, maximum=maxi, suffix=suffixe)
    w.setValue(valeur)
    return w

class Destinataire:
    """Deux lignes exclusives : « Vers le compte » ou « Tiers »."""
    def __init__(self, form, comptes, tiers, v):
        self.compte = liste(comptes, v.get("cible"))
        self.tiers = liste(tiers, v.get("tiers_id"))
        self.case_compte, self.case_tiers = QCheckBox("Vers le compte"), QCheckBox("Tiers")
        groupe = QButtonGroup(form.parentWidget())  # exclusif : une seule case à la fois
        groupe.addButton(self.case_compte)
        groupe.addButton(self.case_tiers)
        (self.case_tiers if v.get("transfert") or not comptes else self.case_compte).setChecked(True)
        form.addRow(self.case_compte, self.compte)
        form.addRow(self.case_tiers, self.tiers)
        self.case_tiers.toggled.connect(lambda _: self.activer())
        self.activer()

    def activer(self):
        self.compte.setEnabled(not self.vers_tiers())
        self.tiers.setEnabled(self.vers_tiers())

    def vers_tiers(self):
        return self.case_tiers.isChecked()

def noms(con, table, aucun=True):
    lignes = [(n, i) for i, n in con.execute(f"SELECT id, nom FROM {table} ORDER BY nom")]
    return [("(aucun)", None)] + lignes if aucun else lignes

def sens_tiers(valeur):
    return liste([("Dépense", -1), ("Recette", 1)], valeur)

def categorie_du_tiers(con, tiers, categorie):
    r = con.execute("SELECT categorie_id FROM tiers WHERE id=?", (tiers.currentData(),)).fetchone()
    if r and r[0] is not None:
        categorie.setCurrentIndex(categorie.findData(r[0]))

class FormVirement(QDialog):
    def __init__(self, parent, con, v):
        super().__init__(parent)
        self.setWindowTitle("Virement")
        self.setMinimumWidth(520)
        self.form = form = QFormLayout(self)
        comptes = noms(con, "comptes", aucun=False)
        self.date = champ_date(v.get("date"))
        self.source = liste(comptes, v.get("source"))
        form.addRow("Date", self.date)
        form.addRow("Compte", self.source)
        if not v.get("cible") and len(comptes) > 1:  # proposer un autre compte que le premier
            v = {**v, "cible": next(i for _, i in comptes if i != self.source.currentData())}
        self.dest = Destinataire(form, comptes, noms(con, "tiers"), v)
        self.sens = sens_tiers(v.get("sens", -1))
        self.categorie = liste(noms(con, "categories"), v.get("categorie_id"))
        self.montant = Montant(decimals=2, maximum=1e9)
        self.montant.setValue(v.get("montant", 0) / 100)
        self.libelle = QLineEdit(v.get("libelle", ""))
        for texte, w in (("Sens", self.sens), ("Catégorie", self.categorie), ("Montant", self.montant),
                         ("Libellé", self.libelle)):
            form.addRow(texte, w)
        self.dest.tiers.currentIndexChanged.connect(
            lambda _: categorie_du_tiers(con, self.dest.tiers, self.categorie))
        self.dest.case_tiers.toggled.connect(lambda _: self.adapter())
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.adapter()

    def adapter(self):
        for w in (self.sens, self.categorie):
            w.setVisible(self.dest.vers_tiers())
            self.form.labelForField(w).setVisible(self.dest.vers_tiers())
        self.adjustSize()

    def values(self):
        tiers = self.dest.vers_tiers()
        return {"date": self.date.date().toString(Qt.ISODate), "source": self.source.currentData(),
                "transfert": int(tiers), "cible": None if tiers else self.dest.compte.currentData(),
                "tiers_id": self.dest.tiers.currentData() if tiers else None,
                "categorie_id": self.categorie.currentData() if tiers else None,
                "sens": self.sens.currentData(), "montant": round(self.montant.value() * 100),
                "libelle": self.libelle.text().strip()}

class FormEcheance(QDialog):
    """Les champs affichés dépendent du type et de la fréquence."""
    def __init__(self, parent, con, v):
        super().__init__(parent)
        self.setWindowTitle("Modifier l'échéance" if "id" in v else "Ajouter une échéance")
        self.setMinimumWidth(520)
        self.form = form = QFormLayout(self)
        d = date.fromisoformat(v["date"]) if v.get("date") else date.today()
        f, montant = v.get("frequence", 1), v.get("montant", 0)
        jour = v.get("jour") if "id" in v else d.day
        comptes = [(n, i) for i, n in con.execute("SELECT id, nom FROM comptes ORDER BY nom")]
        def table(t):
            return [("(aucun)", None)] + [(n, i) for i, n in con.execute(f"SELECT id, nom FROM {t} ORDER BY nom")]
        sens = 0 if v.get("cible") or v.get("transfert") else (1 if montant > 0 else -1)
        self.sens = liste([("Dépense", -1), ("Recette", 1), ("Virement de compte à compte", 0)], sens)
        self.compte = liste(comptes, v.get("compte_id"))
        self.sens_tiers = sens_tiers(1 if montant > 0 else -1)
        self.tiers = liste(table("tiers"), v.get("tiers_id"))
        self.categorie = liste(table("categories"), v.get("categorie_id"))
        self.montant = Montant(decimals=2, maximum=1e9)
        self.montant.setValue(abs(montant) / 100)
        self.libelle = QLineEdit(v.get("libelle", ""))
        unite = 0 if f == 0 else -1 if f < 0 else 12 if f == 12 else 1
        self.unite = liste([("Une seule fois", 0), ("Chaque semaine", -1), ("Chaque mois", 1),
                            ("Chaque année", 12)], unite)
        self.semaines = nombre(1, 52, -f if f < 0 else 1, " semaine(s)")
        self.nb_mois = nombre(1, 11, f if 0 < f < 12 else 1, " mois")
        self.jour_semaine = liste([(n.capitalize(), i) for i, n in enumerate(JOURS)], d.weekday())
        self.jour = liste([(str(i), i) for i in range(1, 31)] + [("31 ou dernier jour", 31)], jour)
        self.mois = liste([(n.capitalize(), i + 1) for i, n in enumerate(MOIS)], d.month)
        self.debut = champ_date(v.get("date"))
        mode = 2 if v.get("reste") else 1 if v.get("fin") else 0
        self.mode_fin = liste([("Sans fin", 0), ("Jusqu'à une date", 1), ("Après un nombre de fois", 2)], mode)
        self.fin = champ_date(v.get("fin"))
        self.reste = nombre(1, 999, v.get("reste") or 12, " fois")
        self.weekend = liste([("Garder la date", 0), ("Vendredi précédent", -1), ("Lundi suivant", 1)],
                             v.get("weekend", 0))
        self.auto = liste([("Manuelle", 0), ("Automatique à l'ouverture", 1)], v.get("auto", 1))
        self.rappel = nombre(0, 60, v.get("rappel", 0), " jour(s) avant")
        self.rappel.setSpecialValueText("Aucun")
        self.paiement = liste([("(aucun)", None)] + [(p, p) for p in PAIEMENTS], v.get("paiement", "Virement"))
        self.apercu = QLabel()
        for texte, w in (("Type", self.sens), ("Compte", self.compte)):
            form.addRow(texte, w)
        self.dest = Destinataire(form, comptes, table("tiers"), v)
        for texte, w in (("Sens", self.sens_tiers), ("Tiers", self.tiers), ("Catégorie", self.categorie),
                         ("Montant", self.montant),
                         ("Paiement", self.paiement),
                         ("Libellé", self.libelle), ("Fréquence", self.unite), ("Toutes les", self.semaines),
                         ("Tous les", self.nb_mois), ("Jour", self.jour_semaine), ("Jour du mois", self.jour),
                         ("Mois", self.mois), ("Date", self.debut), ("Fin", self.mode_fin),
                         ("Dernière date", self.fin), ("Nombre restant", self.reste),
                         ("Si week-end", self.weekend), ("Validation", self.auto), ("Rappel", self.rappel),
                         ("Prochaine", self.apercu)):
            form.addRow(texte, w)
        for tiers in (self.tiers, self.dest.tiers):
            tiers.currentIndexChanged.connect(lambda _, t=tiers: categorie_du_tiers(con, t, self.categorie))
        self.dest.case_tiers.toggled.connect(lambda _: self.adapter())
        for w in (self.sens, self.unite, self.mode_fin, self.jour_semaine, self.jour, self.mois, self.weekend):
            w.currentIndexChanged.connect(lambda _: self.adapter())
        self.debut.dateChanged.connect(lambda _: self.adapter())
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.adapter()

    def montrer(self, w, visible):
        w.setVisible(visible)
        self.form.labelForField(w).setVisible(visible)

    def adapter(self):
        u, virement, mode = self.unite.currentData(), self.sens.currentData() == 0, self.mode_fin.currentData()
        vers_tiers = virement and self.dest.vers_tiers()
        for w, visible in ((self.dest.compte, virement), (self.dest.tiers, virement), (self.sens_tiers, vers_tiers),
                           (self.tiers, not virement), (self.categorie, not virement or vers_tiers),
                           (self.semaines, u == -1), (self.nb_mois, u == 1), (self.jour_semaine, u == -1),
                           (self.jour, u in (1, 12)), (self.mois, u == 12), (self.mode_fin, u != 0),
                           (self.fin, u != 0 and mode == 1), (self.reste, u != 0 and mode == 2)):
            self.montrer(w, visible)
        self.paiement.setEnabled(not virement)
        if virement:
            self.paiement.setCurrentIndex(self.paiement.findData("Virement"))
        self.form.labelForField(self.debut).setText("Date" if u == 0 else "À partir du")
        reel = effective(self.prochaine(), self.weekend.currentData())
        self.apercu.setText(QDate.fromString(reel, Qt.ISODate).toString(langue.format_qt()))
        self.adjustSize()

    def prochaine(self):
        return premiere(self.debut.date().toString(Qt.ISODate), self.unite.currentData(),
                        self.jour.currentData(), self.jour_semaine.currentData(), self.mois.currentData())

    def values(self):
        u, sens, mode = self.unite.currentData(), self.sens.currentData(), self.mode_fin.currentData()
        virement, d = sens == 0, self.prochaine()
        transfert = virement and self.dest.vers_tiers()
        if transfert:
            sens = self.sens_tiers.currentData()
        entre_comptes = virement and not transfert
        cents = round(self.montant.value() * 100)
        return {"date": d, "compte_id": self.compte.currentData(),
                "cible": self.dest.compte.currentData() if entre_comptes else None,
                "transfert": int(transfert),
                "tiers_id": None if entre_comptes else (self.dest.tiers if transfert else self.tiers).currentData(),
                "categorie_id": None if entre_comptes else self.categorie.currentData(),
                "montant": cents * (sens or -1), "libelle": self.libelle.text().strip(),
                "paiement": self.paiement.currentData(),
                "frequence": -self.semaines.value() if u == -1 else self.nb_mois.value() if u == 1 else u,
                "jour": self.jour.currentData() if u in (1, 12) else int(d[8:]),
                "fin": self.fin.date().toString(Qt.ISODate) if u and mode == 1 else None,
                "reste": self.reste.value() if u and mode == 2 else None,
                "weekend": self.weekend.currentData(), "auto": self.auto.currentData(),
                "rappel": self.rappel.value()}
