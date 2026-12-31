import csv, os, sys
from pathlib import Path
try:
    from PySide6.QtCore import QDate, QEvent, QPointF, QRect, QSize, Qt
    from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap, QPolygonF
    from PySide6.QtWidgets import *
except ImportError:  # paquet Ubuntu : PyQt5
    from PyQt5.QtCore import QDate, QEvent, QPointF, QRect, QSize, Qt
    from PyQt5.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap, QPolygonF
    from PyQt5.QtWidgets import *
import db, horsligne, importer, sauvegarde, verrou, virement
from datetime import date
from echeancier import a_signaler, description, effective, rattraper, valider
from saisie import FormEcheance, FormVirement, Montant
from pages import Parametres, Stats

def euros(c):
    return f"{c / 100:,.2f} €".replace(",", " ").replace(".", ",")

def icone(echeance, transfert):
    """Calendrier (échéance), double flèche (virement), ou les deux côte à côte."""
    image = QPixmap(68 if echeance and transfert else 32, 32)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    if echeance:
        p.fillRect(2, 4, 28, 26, QColor("#6b7280"))
        p.fillRect(4, 12, 24, 16, QColor("#ffffff"))
        p.fillRect(2, 4, 28, 8, QColor("#dc2626"))
        for x in (6, 14, 22):
            for y in (15, 21):
                p.fillRect(x, y, 4, 4, QColor("#374151"))
        p.translate(36, 0)
    if transfert:
        p.setBrush(QColor("#3a9d57"))  # lisible en thème clair comme foncé
        droite = [(2, 8), (19, 8), (19, 3), (30, 10), (19, 17), (19, 12), (2, 12)]
        for points in (droite, [(32 - x, 32 - y) for x, y in droite]):
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
    p.end()
    return QIcon(image)

def pastille(montant):
    """Ronde : « − » rouge pour une dépense, « + » vert pour une recette."""
    image = QPixmap(32, 32)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#dc2626" if montant < 0 else "#16a34a"))
    p.drawEllipse(1, 1, 30, 30)
    p.fillRect(7, 14, 18, 4, QColor("#ffffff"))
    if montant > 0:
        p.fillRect(14, 7, 4, 18, QColor("#ffffff"))
    p.end()
    return QIcon(image)

class CaseCentree(QStyledItemDelegate):
    """Case à cocher au milieu de la cellule (Qt la colle à gauche)."""
    def case(self, option):
        r = QRect(0, 0, 18, 18)
        r.moveCenter(option.rect.center())
        return r

    def paint(self, painter, option, index):
        style = option.widget.style()
        style.drawPrimitive(QStyle.PE_PanelItemViewItem, option, painter, option.widget)  # fond et sélection
        coche = self.parent().item(index.row(), index.column()).checkState() == Qt.Checked
        dessin = QStyleOptionViewItem(option)
        dessin.rect = self.case(option)
        dessin.state = QStyle.State_Enabled | (QStyle.State_On if coche else QStyle.State_Off)
        style.drawPrimitive(QStyle.PE_IndicatorItemViewItemCheck, dessin, painter, option.widget)

    def editorEvent(self, event, model, option, index):
        clic = (event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton
                and self.case(option).contains(event.pos()))
        if not (clic or event.type() == QEvent.KeyPress and event.key() == Qt.Key_Space):
            return False
        item = self.parent().item(index.row(), index.column())
        item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked)
        return True

class Form(QDialog):
    """Champs : (clé, libellé, type, source). Types : text, money, date, combo, check."""
    def __init__(self, parent, con, title, fields, values):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(520)
        self.w = {}
        layout = QFormLayout(self)
        for key, label, kind, source in fields:
            v = values.get(key)
            if kind == "text":
                w = QLineEdit(v or "")
            elif kind == "money":
                w = Montant(decimals=2, minimum=-1e9 if key == "initial" else 0, maximum=1e9, suffix=" €")
                w.setValue((v or 0) / 100)
            elif kind == "date":
                w = QDateEdit(calendarPopup=True, displayFormat="dd/MM/yyyy")
                w.setDate(QDate.fromString(v, Qt.ISODate) if v else QDate.currentDate())
            elif kind == "check":
                w = QCheckBox(checked=bool(v))
            else:
                w = QComboBox()
                if isinstance(source, str):
                    if key not in ("compte_id", "source", "cible"):
                        w.addItem("(aucun)", None)
                    for i, n in con.execute(source):
                        w.addItem(n, i)
                else:
                    for n, i in source:
                        w.addItem(n, i)
                if v is not None:
                    w.setCurrentIndex(w.findData(v))
            self.w[key] = (kind, w)
            layout.addRow(label, w)
        if "tiers_id" in self.w:  # catégorie par défaut du tiers
            tiers, cat = self.w["tiers_id"][1], self.w["categorie_id"][1]
            def suggest():
                r = con.execute("SELECT categorie_id FROM tiers WHERE id=?", (tiers.currentData(),)).fetchone()
                if r and r[0] is not None:
                    cat.setCurrentIndex(cat.findData(r[0]))
            tiers.currentIndexChanged.connect(suggest)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def values(self):
        read = {"text": lambda w: w.text().strip(), "money": lambda w: round(w.value() * 100),
                "date": lambda w: w.date().toString(Qt.ISODate), "check": lambda w: int(w.isChecked()),
                "combo": lambda w: w.currentData()}
        return {k: read[kind](w) for k, (kind, w) in self.w.items()}

class Tab(QWidget):
    def __init__(self, app, table, headers, query, fields, par_compte=False):
        super().__init__()
        self.app, self.con, self.table, self.query, self.fields = app, app.con, table, query, fields
        self.par_compte = par_compte
        box = QVBoxLayout(self)
        if par_compte:
            self.nom_compte = QLabel()
            self.nom_compte.setTextFormat(Qt.PlainText)
            police = self.nom_compte.font()  # pas de feuille de style : elle figerait la couleur du système
            police.setBold(True)
            police.setPixelSize(18)
            self.nom_compte.setFont(police)
            box.addWidget(self.nom_compte)
        self.bar = bar = QHBoxLayout()
        for text, action in (("Ajouter", self.add), ("Modifier", self.edit), ("Supprimer", self.delete)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, a=action: a())
            bar.addWidget(b)
        self.search = QLineEdit(placeholderText="Rechercher…")
        self.search.setMinimumWidth(160)
        self.search.textChanged.connect(self.filter)
        bar.addWidget(self.search)
        self.a_verifier = None
        if table == "operations":
            self.a_verifier = QCheckBox("Non pointées seulement")
            self.a_verifier.toggled.connect(lambda _: self.filter())
            bar.addWidget(self.a_verifier)
        box.addLayout(bar)
        self.view = QTableWidget(0, len(headers))
        self.view.setHorizontalHeaderLabels(headers)
        self.view.setIconSize(QSize(34, 16))
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        if table == "operations":
            entete = self.view.horizontalHeader()
            entete.setSectionResizeMode(5, QHeaderView.Fixed)
            self.view.setColumnWidth(5, entete.fontMetrics().horizontalAdvance("Pointage") + 24)
            self.view.setItemDelegateForColumn(5, CaseCentree(self.view))
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.view.doubleClicked.connect(
            lambda i: self.table == "operations" and i.column() == 5 or self.edit())
        box.addWidget(self.view)
        self.view.itemChanged.connect(self.pointer)

    def pointer(self, item):
        if self.table != "operations" or item.column() != 5:
            return
        with self.con:
            self.con.execute("UPDATE operations SET pointe=?1 WHERE id=?2 OR virement="
                             "(SELECT virement FROM operations WHERE id=?2)",
                             (int(item.checkState() == Qt.Checked), item.data(Qt.UserRole)))
        self.filter()
        self.app.totaux()

    def refresh(self):
        if self.par_compte:
            self.nom_compte.setText(self.app.menu.currentText())
        self.view.blockSignals(True)
        rows = self.con.execute(self.query, {"c": self.app.compte} if self.par_compte else {}).fetchall()
        self.view.setRowCount(len(rows))
        marques = {i: (e, t) for i, e, t in self.con.execute(
            "SELECT id, echeance, transfert=1 OR virement IS NOT NULL FROM operations")}
        entre_comptes = set()  # ni dépense ni recette
        if self.table in ("operations", "echeances"):
            colonne = "virement" if self.table == "operations" else "cible"
            entre_comptes = {i for (i,) in self.con.execute(f"SELECT id FROM {self.table} WHERE {colonne} IS NOT NULL")}
        for r, row in enumerate(rows):
            for c, value in enumerate(row[1:]):
                title = self.view.horizontalHeaderItem(c).text()
                text = euros(value) if title in ("Montant", "Pointé", "Solde initial") else str(value or "")
                item = QTableWidgetItem(text)
                item.setData(Qt.UserRole, row[0])
                if title == "Montant" and value and row[0] not in entre_comptes:
                    item.setIcon(pastille(value))
                    item.setToolTip("Dépense" if value < 0 else "Recette")
                if title == "Pointage":
                    item.setText("")
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
                    item.setCheckState(Qt.Checked if value else Qt.Unchecked)
                if title == "Tiers" and self.table == "operations" and any(marques.get(row[0], ())):
                    echeance, transfert = marques[row[0]]
                    item.setIcon(icone(echeance, transfert))
                    item.setToolTip(" – ".join(nom for nom, oui in (("Issue de l'échéancier", echeance), ("Virement", transfert)) if oui))
                self.view.setItem(r, c, item)
        self.view.blockSignals(False)
        self.filter()

    def filter(self):
        needle = self.search.text().lower()
        for r in range(self.view.rowCount()):
            line = " ".join(self.view.item(r, c).text() for c in range(self.view.columnCount()))
            pointee = bool(self.a_verifier and self.a_verifier.isChecked()
                           and self.view.item(r, 5).checkState() == Qt.Checked)
            self.view.setRowHidden(r, pointee or needle not in line.lower())

    def selected(self):
        rows = self.view.selectionModel().selectedRows()
        return rows[0].data(Qt.UserRole) if rows else None

    def add(self):
        if self.par_compte and self.app.compte is None:
            QMessageBox.information(self, "ZestBudget", "Créez d'abord un compte (page Comptes).")
            return
        self.form(None, {"compte_id": self.app.compte} if self.par_compte else {})

    def edit(self):
        ident = self.selected()
        if ident is None:
            return
        if self.table == "operations" and (virement.lire(self.con, ident) or virement.lire_tiers(self.con, ident)):
            self.app.virement(ident)
            return
        cur = self.con.execute(f"SELECT * FROM {self.table} WHERE id=?", (ident,))
        values = dict(zip([d[0] for d in cur.description], cur.fetchone()))
        if self.table == "operations":
            values["sens"] = -1 if values["montant"] < 0 else 1
            values["montant"] = abs(values["montant"])
        self.form(ident, values)

    def form(self, ident, values):
        if self.table == "echeances":
            dialog = FormEcheance(self, self.con, values)
        else:
            dialog = Form(self, self.con, "Modifier" if ident else "Ajouter", self.fields, values)
        while dialog.exec():
            v = dialog.values()
            if "nom" in v and not v["nom"]:
                QMessageBox.warning(self, "ZestBudget", "Le nom est obligatoire.")
                continue
            if "sens" in v:
                v["montant"] *= v.pop("sens")
            if self.table == "echeances":
                if v["montant"] == 0 or v["compte_id"] == v["cible"] or (dialog.sens.currentData() == 0 and not v["transfert"] and v["cible"] is None):
                    QMessageBox.warning(self, "ZestBudget", "Saisissez un montant, et deux comptes différents pour un virement.")
                    continue
                if v["transfert"] and v["tiers_id"] is None:
                    QMessageBox.warning(self, "ZestBudget", "Choisissez un tiers pour ce virement.")
                    continue
                if v["fin"] and v["date"] > v["fin"]:
                    QMessageBox.warning(self, "ZestBudget", "La date de fin précède la prochaine échéance.")
                    continue
            if ident:
                sql = f"UPDATE {self.table} SET {','.join(k + '=?' for k in v)} WHERE id=?"
                args = [*v.values(), ident]
            else:
                sql = f"INSERT INTO {self.table}({','.join(v)}) VALUES({','.join('?' * len(v))})"
                args = list(v.values())
            try:
                with self.con:
                    self.con.execute(sql, args)
            except db.sqlite3.IntegrityError:
                QMessageBox.warning(self, "ZestBudget", "Ce nom existe déjà, ou un champ est invalide.")
                continue
            self.app.refresh()
            return

    def delete(self):
        ident = self.selected()
        if ident is None or QMessageBox.question(self, "ZestBudget", "Supprimer la ligne sélectionnée ?") != QMessageBox.Yes:
            return
        try:
            with self.con:
                self.con.execute(f"DELETE FROM {self.table} WHERE id=?" if self.table != "operations" else
                    "DELETE FROM operations WHERE id=?1 OR virement=(SELECT virement FROM operations WHERE id=?1)", (ident,))
        except db.sqlite3.IntegrityError:
            QMessageBox.warning(self, "ZestBudget", "Ce compte a des opérations ou des échéances : supprimez-les d'abord.")
        self.app.refresh()

ICONE = str(Path(__file__).with_name("zestbudget.png"))
BARRE = """
#barre { background: #1f2937; }
#barre QLabel { color: white; }
#barre QLabel#titre { color: #8FD694; font-size: 20px; font-weight: bold; }
#barre QLabel#solde { font-size: 14px; font-weight: bold; }
#barre QLabel#venir { font-size: 14px; font-weight: bold; color: #f87171; }
#barre QComboBox QAbstractItemView::item { min-height: 32px; }
#barre QComboBox { background: #374151; color: white; border: 1px solid #6b7280; border-radius: 4px; padding: 0 8px; }
#barre QLabel#mention { color: #9ca3af; font-size: 11px; }
#barre QPushButton { background: transparent; color: white; border: none; border-radius: 4px;
  text-align: left; padding: 0 12px; }
#barre QPushButton:hover { background: #374151; }
#barre QPushButton:checked { background: #2f6f43; }
#barre QFrame[frameShape="4"] { color: #6b7280; }
"""

def style_barre():
    """La liste des comptes reprend les couleurs du tableau des opérations (thème en cours)."""
    p = QApplication.palette()
    return BARRE + ("#barre QComboBox QAbstractItemView {{ background: {}; alternate-background-color: {}; color: {};"
                    " selection-background-color: {}; selection-color: {}; }}").format(
        *(p.color(r).name() for r in (QPalette.Base, QPalette.AlternateBase, QPalette.Text, QPalette.Highlight, QPalette.HighlightedText)))

CATS = "SELECT id, nom FROM categories ORDER BY nom"

class App(QMainWindow):
    def __init__(self, con):
        super().__init__()
        self.con = con
        con.create_function("effective", 2, effective)
        con.create_function("frequence", 1, description)
        con.create_function("jour_fr", 1, lambda d: f"{d[8:]}/{d[5:7]}/{d[:4]}" if d else "")
        automatiques = rattraper(con)
        virement.synchroniser(con)
        r = con.execute("SELECT valeur FROM parametres WHERE cle='compte'").fetchone()
        self.compte = int(r[0]) if r else None
        self.hors_ligne = Path(con.execute("PRAGMA database_list").fetchone()[2]).samefile(horsligne.copie()) \
            if horsligne.copie().exists() else False
        if not self.hors_ligne:
            horsligne.memoriser(con)
        self.setWindowTitle("ZestBudget – HORS LIGNE (copie locale)" if self.hors_ligne else "ZestBudget")
        self.resize(1150, 650)
        self.tabs = [
            ("Opérations", Tab(self, "operations", ["Date", "Tiers", "Catégorie", "Libellé", "Montant", "Pointage"],
                """SELECT o.id, strftime('%d/%m/%Y', o.date),
                   CASE WHEN o.virement IS NULL THEN t.nom ELSE (SELECT a.nom
                     FROM operations x JOIN comptes a ON a.id=x.compte_id WHERE x.virement=o.virement AND x.id<>o.id) END,
                   CASE WHEN o.virement IS NULL THEN k.nom ELSE 'Virement' END, o.libelle, o.montant,
                   o.pointe FROM operations o
                   LEFT JOIN tiers t ON t.id=o.tiers_id LEFT JOIN categories k ON k.id=o.categorie_id
                   WHERE o.compte_id=:c ORDER BY o.date DESC, o.id DESC""",
                [("date", "Date", "date", None), ("compte_id", "Compte", "combo", "SELECT id, nom FROM comptes ORDER BY nom"),
                 ("tiers_id", "Tiers", "combo", "SELECT id, nom FROM tiers ORDER BY nom"),
                 ("categorie_id", "Catégorie", "combo", CATS),
                 ("sens", "Type", "combo", [("Dépense", -1), ("Recette", 1)]),
                 ("montant", "Montant", "money", None), ("libelle", "Libellé", "text", None),
                 ("pointe", "Pointé", "check", None)], par_compte=True)),
            ("Comptes", Tab(self, "comptes", ["Compte", "Solde initial", "Pointé"],
                """SELECT c.id, c.nom, c.initial, c.initial + COALESCE(SUM(CASE WHEN o.pointe THEN o.montant END), 0) FROM comptes c
                   LEFT JOIN operations o ON o.compte_id=c.id GROUP BY c.id ORDER BY c.nom""",
                [("nom", "Nom", "text", None), ("initial", "Solde initial", "money", None)])),
            ("Tiers", Tab(self, "tiers", ["Tiers", "Catégorie par défaut"],
                "SELECT t.id, t.nom, k.nom FROM tiers t LEFT JOIN categories k ON k.id=t.categorie_id ORDER BY t.nom",
                [("nom", "Nom", "text", None), ("categorie_id", "Catégorie par défaut", "combo", CATS)])),
            ("Catégories", Tab(self, "categories", ["Catégorie"], "SELECT id, nom FROM categories ORDER BY nom",
                [("nom", "Nom", "text", None)])),
        ]
        operations = self.tabs[0][1]
        transfert = QPushButton("Virement…")
        transfert.clicked.connect(lambda _=False: self.virement())
        operations.bar.insertWidget(3, transfert)
        echeances = Tab(self, "echeances",
            ["Dernière date", "Prochaine date", "Tiers", "Catégorie", "Montant", "Libellé", "Fréquence", "Validation"],
            """SELECT e.id, jour_fr(e.dernier), jour_fr(effective(e.date, e.weekend)),
                CASE WHEN e.cible IS NULL THEN t.nom WHEN e.cible=:c THEN '← ' || s.nom ELSE '→ ' || d.nom END,
                CASE WHEN e.cible IS NULL THEN k.nom ELSE 'Virement' END,
                CASE WHEN e.cible=:c THEN -e.montant ELSE e.montant END, e.libelle, frequence(e.frequence),
                CASE e.auto WHEN 1 THEN 'Automatique' ELSE 'Manuelle' END
                FROM echeances e JOIN comptes s ON s.id=e.compte_id LEFT JOIN comptes d ON d.id=e.cible
                LEFT JOIN tiers t ON t.id=e.tiers_id LEFT JOIN categories k ON k.id=e.categorie_id
                WHERE e.compte_id=:c OR e.cible=:c ORDER BY effective(e.date, e.weekend), e.id""", [], par_compte=True)
        valide = QPushButton("Valider l'échéance")
        valide.clicked.connect(lambda _=False: self.valider_echeance(echeances))
        echeances.bar.insertWidget(3, valide)
        self.tabs.insert(1, ("Échéancier", echeances))
        for tab in (operations, echeances):
            tab.view.setAlternatingRowColors(True)
        bouton = QPushButton("Importer un relevé…")
        bouton.clicked.connect(lambda _=False: self.importer())
        operations.bar.insertWidget(3, bouton)
        exporter = QPushButton("Exporter…")
        exporter.clicked.connect(lambda _=False: self.exporter())
        operations.bar.insertWidget(4, exporter)
        self.tabs.append(("Statistiques", Stats(self, euros)))
        side, pages, group = QVBoxLayout(), QStackedWidget(), QButtonGroup(self)
        image = QLabel(alignment=Qt.AlignCenter)
        image.setPixmap(QPixmap(ICONE).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        side.addWidget(image)
        titre = QLabel("ZestBudget", alignment=Qt.AlignCenter)
        titre.setObjectName("titre")
        side.addWidget(titre)
        side.addSpacing(12)
        self.menu = QComboBox()
        self.menu.setMinimumHeight(36)
        liste = QListView()
        liste.setAlternatingRowColors(True)
        self.menu.setView(liste)
        self.menu.setItemDelegate(QStyledItemDelegate(self.menu))
        self.menu.currentIndexChanged.connect(lambda _: self.choisir())
        side.addWidget(self.menu)
        for i, (name, tab) in enumerate(self.tabs):
            pages.addWidget(tab)
            button = QPushButton(name, checkable=True, checked=i == 0)
            button.setMinimumHeight(40)
            group.addButton(button)
            button.clicked.connect(lambda _=False, n=i: pages.setCurrentIndex(n))
            side.addWidget(button)
        def separateur():
            line = QFrame()
            line.setFrameShape(QFrame.HLine)
            side.addWidget(line)
        separateur()
        self.montants = []
        for style in ("solde", "venir", "solde"):
            valeur = QLabel()
            valeur.setObjectName(style)
            side.addWidget(valeur)
            self.montants.append(valeur)
        separateur()
        reglage = Parametres(con, self.restaurer, self.changer_base)
        pages.addWidget(reglage)
        reglages = QPushButton("Paramètres", checkable=True)
        reglages.setMinimumHeight(40)
        group.addButton(reglages)
        reglages.clicked.connect(lambda _=False: pages.setCurrentIndex(pages.count() - 1))
        side.addWidget(reglages)
        side.addStretch()
        mention = QLabel("Philippe LEVEQUE\n© 2026 – Licence MIT\nAvec l'aide de Claude AI", alignment=Qt.AlignCenter)
        mention.setObjectName("mention")
        side.addWidget(mention)
        panel = QWidget()
        panel.setLayout(side)
        panel.setObjectName("barre")
        panel.setAttribute(Qt.WA_StyledBackground, True)
        panel.setStyleSheet(style_barre())
        reglage.choix.currentIndexChanged.connect(lambda _: panel.setStyleSheet(style_barre()))
        panel.setFixedWidth(200)
        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(panel)
        layout.addWidget(pages)
        self.setCentralWidget(central)
        self.refresh()
        self.annoncer(automatiques)

    def choisir(self):
        self.compte = self.menu.currentData()
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO parametres VALUES('compte', ?)", (str(self.compte),))
        self.refresh()

    def annoncer(self, automatiques):
        noms = dict(self.con.execute("SELECT id, nom FROM comptes"))
        tiers = dict(self.con.execute("SELECT id, nom FROM tiers"))
        def ligne(d, compte, cible, ident_tiers, libelle, montant):
            comptes = noms[compte] if cible is None else f"{noms[compte]} → {noms[cible]}"
            objet = " – ".join(t for t in (tiers.get(ident_tiers), libelle) if t) or "sans libellé"
            valeur = montant if cible is None else abs(montant)
            return f"• {d[8:]}/{d[5:7]}/{d[:4]} – {comptes} – {objet} – {euros(valeur)}"
        blocs = []
        if automatiques:
            blocs.append([f"Échéances ajoutées ({len(automatiques)})"] + [ligne(*a) for a in automatiques])
        dues = []
        for ident, compte, cible, libelle, d in a_signaler(self.con):
            ident_tiers, montant, auto = self.con.execute(
                "SELECT tiers_id, montant, auto FROM echeances WHERE id=?", (ident,)).fetchone()
            dues.append(ligne(d, compte, cible, ident_tiers, libelle, montant) + (" (automatique, à venir)" if auto else ""))
        if dues:
            blocs.append([f"Échéances à signaler ({len(dues)})"] + dues)
        if not blocs:
            return
        boite = QDialog(self)  # liste complète, avec défilement
        boite.setWindowTitle("ZestBudget")
        boite.resize(640, 360)
        texte = QPlainTextEdit()
        texte.setReadOnly(True)
        texte.setPlainText("\n\n".join("\n".join(b) for b in blocs))
        bouton = QDialogButtonBox(QDialogButtonBox.Ok)
        bouton.accepted.connect(boite.accept)
        box = QVBoxLayout(boite)
        box.addWidget(texte)
        box.addWidget(bouton)
        boite.exec()

    def virement(self, ident=None):
        if not self.con.execute("SELECT COUNT(*) FROM comptes").fetchone()[0]:
            QMessageBox.information(self, "ZestBudget", "Créez d'abord un compte (page Comptes).")
            return
        avant = (virement.lire(self.con, ident) or virement.lire_tiers(self.con, ident)) if ident else None
        dialog = FormVirement(self, self.con, avant or {"source": self.compte})
        while dialog.exec():
            v = dialog.values()
            if v["transfert"] and v["tiers_id"] is None:
                QMessageBox.warning(self, "ZestBudget", "Choisissez un tiers (page Tiers pour en créer un).")
                continue
            if not v["transfert"] and v["cible"] in (None, v["source"]) or v["montant"] <= 0:
                QMessageBox.warning(self, "ZestBudget", "Choisissez deux comptes différents et un montant positif.")
                continue
            virement.enregistrer(self.con, v, avant)
            self.refresh()
            return

    def valider_echeance(self, tab):
        ident = tab.selected()
        if ident is None:
            QMessageBox.information(self, "ZestBudget", "Sélectionnez d'abord une échéance.")
            return
        d = effective(*self.con.execute("SELECT date, weekend FROM echeances WHERE id=?", (ident,)).fetchone())
        texte = "Enregistrer cette échéance dans les opérations ?"
        if d > date.today().isoformat():
            texte = "Cette échéance n'est pas encore arrivée. L'enregistrer quand même ?"
        if QMessageBox.question(self, "ZestBudget", texte) == QMessageBox.Yes:
            valider(self.con, ident)
            self.refresh()

    def changer_base(self, dossier):
        if self.hors_ligne:
            QMessageBox.information(self, "ZestBudget", "Indisponible hors ligne : relancez ZestBudget "
                                    "quand le disque est de retour.")
            return
        dossier = Path(dossier)
        fichier = dossier / db.NOM
        actuel = Path(self.con.execute("PRAGMA database_list").fetchone()[2])
        if fichier.exists() and fichier.samefile(actuel):
            return
        nouveau = verrou.prendre(dossier, "Annuler")  # avant toute écriture dans ce dossier
        if not nouveau:
            return
        try:
            copie = True
            if fichier.exists():
                boite = QMessageBox(QMessageBox.Question, "ZestBudget",
                                    f"Une base ZestBudget existe déjà dans :\n{dossier}", parent=self)
                ouvrir = boite.addButton("Ouvrir cette base", QMessageBox.AcceptRole)
                remplacer = boite.addButton("Y copier mes données actuelles", QMessageBox.ActionRole)
                boite.addButton("Annuler", QMessageBox.RejectRole)
                boite.exec()
                if boite.clickedButton() not in (ouvrir, remplacer):
                    nouveau.unlock()
                    return
                copie = boite.clickedButton() == remplacer
                if not copie and not db.valide(fichier):
                    raise ValueError("ce fichier n'est pas une base ZestBudget valide")
            elif QMessageBox.question(self, "ZestBudget",
                                      f"Copier vos données dans ce dossier et les utiliser désormais ?\n\n{dossier}\n\n"
                                      "L'ancienne base reste à son emplacement.") != QMessageBox.Yes:
                nouveau.unlock()
                return
            if copie:
                db.copier(self.con, dossier)
            con = db.connect(fichier)
            db.choisir_base(dossier)
        except (OSError, ValueError, db.sqlite3.Error) as e:
            nouveau.unlock()
            QMessageBox.warning(self, "ZestBudget", f"Impossible d'utiliser ce dossier : {e}")
            return
        # nouvelle fenêtre sur la nouvelle base
        qt = QApplication.instance()
        qt.verrou.unlock()
        qt.verrou = nouveau
        qt.fenetre = App(con)
        qt.fenetre.setGeometry(self.geometry())
        qt.fenetre.show()
        self.hide()
        self.con.close()

    def restaurer(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restaurer une sauvegarde", str(sauvegarde.dossier(self.con)),
                                              "Sauvegardes ZestBudget (*.db)")
        if not path or QMessageBox.question(
                self, "ZestBudget", f"Remplacer toutes les données actuelles par celles de « {Path(path).name} » ?\n\n"
                "Une copie des données actuelles sera conservée.") != QMessageBox.Yes:
            return
        try:
            copie = sauvegarde.restaurer(self.con, path)
        except (OSError, ValueError, db.sqlite3.Error) as e:
            QMessageBox.warning(self, "ZestBudget", f"Restauration impossible : {e}")
            return
        r = self.con.execute("SELECT valeur FROM parametres WHERE cle='compte'").fetchone()
        self.compte = int(r[0]) if r and r[0].isdigit() else None
        automatiques = rattraper(self.con)
        virement.synchroniser(self.con)
        self.refresh()
        QMessageBox.information(self, "ZestBudget", f"Sauvegarde restaurée.\n\nAnciennes données : {copie}")
        self.annoncer(automatiques)

    def importer(self):
        path, _ = QFileDialog.getOpenFileName(self, "Relevé bancaire", "", "Relevés (*.csv *.ofx *.CSV *.OFX)")
        if not path:
            return
        comptes = self.con.execute("SELECT id, nom FROM comptes ORDER BY nom").fetchall()
        if not comptes:
            QMessageBox.warning(self, "ZestBudget", "Créez d'abord un compte.")
            return
        nom, ok = QInputDialog.getItem(self, "ZestBudget", "Importer dans le compte :", [c[1] for c in comptes],
                                      next((i for i, c in enumerate(comptes) if c[0] == self.compte), 0), False)
        if not ok:
            return
        try:
            ops = importer.lire(path)
            n = importer.ajouter(self.con, next(c[0] for c in comptes if c[1] == nom), ops)
            virement.synchroniser(self.con)
        except Exception as e:  # fichier illisible : l'expliquer à l'utilisateur
            QMessageBox.warning(self, "ZestBudget", f"Import impossible : {e}")
            return
        self.refresh()
        QMessageBox.information(self, "ZestBudget", f"{n} opération(s) ajoutée(s), {len(ops) - n} déjà présente(s).")

    def exporter(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exporter les opérations", "operations.csv", "CSV (*.csv)")
        if not path:
            return
        vue = self.tabs[0][1].view
        colonnes = range(vue.columnCount())
        def texte(r, c):
            t = vue.item(r, c).text()
            if c == 5:
                return "Oui" if vue.item(r, c).checkState() == Qt.Checked else "Non"
            if c == 4:
                return t.replace(" €", "").replace(" ", "")
            return "'" + t if t.startswith(("=", "+", "-", "@")) else t  # pas de formule dans le tableur
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                sortie = csv.writer(f, delimiter=";")
                sortie.writerow([vue.horizontalHeaderItem(c).text() for c in colonnes])
                sortie.writerows([texte(r, c) for c in colonnes] for r in range(vue.rowCount())
                                 if not vue.isRowHidden(r))
        except OSError as e:
            QMessageBox.warning(self, "ZestBudget", f"Export impossible : {e}")

    def refresh(self):
        comptes = self.con.execute("SELECT id, nom FROM comptes ORDER BY nom").fetchall()
        ids = [i for i, _ in comptes]
        if self.compte not in ids:
            self.compte = ids[0] if ids else None
        self.menu.blockSignals(True)
        self.menu.clear()
        for ident, nom in comptes:
            self.menu.addItem(nom, ident)
        self.menu.setCurrentIndex(ids.index(self.compte) if ids else -1)
        self.menu.blockSignals(False)
        for _, tab in self.tabs:
            tab.refresh()
        dues = sum(self.compte in (c, cible) for _, c, cible, _, _ in a_signaler(self.con))
        for bouton in self.findChildren(QPushButton):
            if bouton.text().startswith("Échéancier"):
                bouton.setText(f"Échéancier ({dues})" if dues else "Échéancier")
        self.totaux()

    def totaux(self):
        r = self.con.execute(
            "SELECT c.initial + COALESCE(SUM(CASE WHEN o.pointe THEN o.montant END), 0), "
            "COALESCE(SUM(CASE WHEN NOT o.pointe THEN o.montant END), 0) FROM comptes c "
            "LEFT JOIN operations o ON o.compte_id=c.id WHERE c.id=? GROUP BY c.id", (self.compte,)).fetchone()
        solde, venir = r or (0, 0)
        for label, nom, valeur in zip(self.montants, ("Pointé", "À venir", "Solde"), (solde, venir, solde + venir)):
            label.setText(f"{nom} : {euros(valeur)}")
        dict(self.tabs)["Comptes"].refresh()

    def closeEvent(self, event):
        if not self.hors_ligne:
            horsligne.memoriser(self.con)
        if sauvegarde.reglage(self.con, "sauvegarde", "1") == "1":
            try:
                sauvegarde.sauvegarder(self.con)
            except (OSError, db.sqlite3.Error) as e:
                QMessageBox.warning(self, "ZestBudget", "La sauvegarde a échoué. Vérifiez que le disque ou la clé "
                                    f"est branché.\n\nDossier : {sauvegarde.dossier(self.con)}\n{e}")
        event.accept()

if __name__ == "__main__":
    if sys.platform == "win32":  # même icône dans la barre des tâches
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PhilippeLeveque.ZestBudget")
    elif os.environ.get("XDG_SESSION_TYPE") == "wayland" and os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "wayland;xcb")  # natif : suit l'échelle de l'écran
    qt = QApplication(sys.argv)
    qt.setWindowIcon(QIcon(ICONE))
    qt.setDesktopFileName("zestbudget")
    choix = horsligne.preparer()  # avant les échéances automatiques
    if not choix:
        sys.exit()
    fichier, qt.verrou = choix
    window = App(db.connect(fichier))
    window.show()
    code = qt.exec()
    qt.verrou.unlock()
    sys.exit(code)
