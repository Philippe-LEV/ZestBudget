"""Pages Statistiques et Paramètres."""
import threading, webbrowser
import db, langue, maj, sauvegarde
from systeme import barre_titre, systeme_sombre
try:
    from PySide6.QtCore import QDate, QEvent, QObject, Qt, QTimer
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import *
except ImportError:
    from PyQt5.QtCore import QDate, QEvent, QObject, Qt, QTimer
    from PyQt5.QtGui import QColor, QPalette
    from PyQt5.QtWidgets import *

class BarreTitre(QObject):
    """Accorde la barre de titre de chaque fenêtre au thème de l'application."""
    def eventFilter(self, w, e):
        if e.type() == QEvent.Show and w.isWidgetType() and w.isWindow():
            barre_titre(w, QApplication.instance().property("sombre"), QApplication.platformName())
        return False

def theme(choix):
    """choix : 0 clair, 1 foncé, 2 comme le système."""
    sombre = systeme_sombre() if choix == 2 else choix == 1
    app = QApplication.instance()
    app.setProperty("sombre", sombre)
    if not hasattr(app, "filtre_titre"):
        app.filtre_titre = BarreTitre()
        app.installEventFilter(app.filtre_titre)
    app.setStyle("Fusion")
    roles = ("Window", "WindowText", "Base", "AlternateBase", "Text", "Button", "ButtonText",
             "ToolTipBase", "ToolTipText", "PlaceholderText")
    clair = ("#f0f0f0", "#1f2937", "#ffffff", "#D3E4D6", "#1f2937", "#e9ecea", "#1f2937",
             "#ffffff", "#1f2937", "#8a8f98")
    fonce = ("#2b2b2b", "#eeeeee", "#1f1f1f", "#273a2d", "#eeeeee", "#3a3a3a", "#eeeeee",
             "#3a3a3a", "#eeeeee", "#999999")
    p = QPalette()  # palettes explicites : indépendantes du thème du système
    for role, color in zip(roles, fonce if sombre else clair):
        p.setColor(getattr(QPalette, role), QColor(color))
    p.setColor(QPalette.Highlight, QColor("#2f6f43"))
    p.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    for role in ("Text", "ButtonText", "WindowText"):
        p.setColor(QPalette.Disabled, getattr(QPalette, role), QColor("#9ca3af"))
    app.setPalette(p)
    for w in app.topLevelWidgets():
        if w.isVisible():
            barre_titre(w, sombre, app.platformName())

THEMES = ("clair", "fonce", "systeme")

def ligne(*widgets):
    """Garde les widgets à leur taille naturelle."""
    box = QHBoxLayout()
    for w in widgets:
        box.addWidget(w)
    box.addStretch()
    return box

class Parametres(QWidget):
    def __init__(self, con, restaurer, changer_base):
        super().__init__()
        self.con = con
        form = QFormLayout(self)
        self.choix = QComboBox()
        self.choix.addItems(["Clair", "Foncé", "Comme le système"])
        r = con.execute("SELECT valeur FROM parametres WHERE cle='theme'").fetchone()
        self.choix.setCurrentIndex(THEMES.index(r[0]) if r and r[0] in THEMES else 0)
        theme(self.choix.currentIndex())
        self.choix.currentIndexChanged.connect(self.changer)
        form.addRow("Thème", ligne(self.choix))
        langues = QComboBox()
        for code, d in langue.disponibles().items():
            langues.addItem(d["nom"], code)
        langues.setCurrentIndex(langues.findData(langue.CODE))
        langues.currentIndexChanged.connect(lambda i: self.choisir_langue(langues.itemData(i)))
        form.addRow("Langue", ligne(langues))
        self.changer_base = changer_base
        self.base = QLabel(str(db.dossier_base()))
        self.base.setTextFormat(Qt.PlainText)
        self.base.setWordWrap(True)
        form.addRow("Base de données", self.base)
        choisir = QPushButton("Changer le dossier de la base…")
        choisir.clicked.connect(lambda _=False: self.choisir_base())
        defaut = QPushButton("Dossier par défaut")
        defaut.setToolTip(str(db.data_dir()))
        defaut.setEnabled(db.dossier_base() != db.data_dir())
        defaut.clicked.connect(lambda _=False: self.changer_base(db.data_dir()))
        form.addRow(ligne(choisir, defaut))
        case = QCheckBox("Sauvegarder à la fermeture")
        case.setChecked(sauvegarde.reglage(con, "sauvegarde", "1") == "1")
        case.toggled.connect(lambda oui: sauvegarde.regler(con, "sauvegarde", "1" if oui else "0"))
        form.addRow(case)
        self.chemin = QLabel(str(sauvegarde.dossier(con)))
        self.chemin.setTextFormat(Qt.PlainText)
        self.chemin.setWordWrap(True)
        form.addRow("Dossier des sauvegardes", self.chemin)
        bouton = QPushButton("Choisir le dossier…")
        bouton.clicked.connect(lambda _=False: self.choisir_dossier())
        maintenant = QPushButton("Sauvegarder maintenant")
        maintenant.clicked.connect(lambda _=False: self.sauvegarder())
        form.addRow(ligne(bouton, maintenant))
        nombre = QSpinBox(minimum=1, maximum=999)
        nombre.setValue(sauvegarde.maximum(con))
        nombre.valueChanged.connect(lambda n: sauvegarde.regler(con, "sauvegardes_max", str(n)))
        nombre.setFixedWidth(80)
        form.addRow("Sauvegardes à conserver", ligne(nombre))
        retour = QPushButton("Restaurer une sauvegarde…")
        retour.clicked.connect(lambda _=False: restaurer())
        form.addRow(ligne(retour))
        auto = QCheckBox("Rechercher une mise à jour au lancement")
        auto.setChecked(sauvegarde.reglage(con, "maj_auto", "0") == "1")
        auto.toggled.connect(lambda oui: sauvegarde.regler(con, "maj_auto", "1" if oui else "0"))
        form.addRow(auto)
        self.bouton_maj = QPushButton("Rechercher une mise à jour")
        self.bouton_maj.clicked.connect(lambda _=False: self.rechercher())
        form.addRow("Version " + maj.VERSION, ligne(self.bouton_maj))
        retirer = QPushButton("Désinstaller ZestBudget…")
        retirer.clicked.connect(lambda _=False: self.desinstaller())
        form.addRow(ligne(retirer))
        if auto.isChecked():
            QTimer.singleShot(1000, lambda: self.rechercher(silencieux=True))

    def rechercher(self, silencieux=False):
        """En arrière-plan, pour ne pas figer la fenêtre."""
        self.bouton_maj.setEnabled(False)
        resultat = []
        threading.Thread(target=lambda: resultat.append(maj.chercher()), daemon=True).start()
        minuteur = QTimer(self)
        def verifier():
            if not resultat:
                return
            minuteur.stop()
            minuteur.deleteLater()
            self.bouton_maj.setEnabled(True)
            version, message = resultat[0]
            if version:
                if QMessageBox.question(self.window(), "ZestBudget",
                                        message + "\nOuvrir la page de téléchargement ?") == QMessageBox.Yes:
                    webbrowser.open(maj.DEPOT + "/releases/latest")
            elif not silencieux:
                QMessageBox.information(self.window(), "ZestBudget", message)
        minuteur.timeout.connect(verifier)
        minuteur.start(200)

    def desinstaller(self):
        if QMessageBox.question(self, "ZestBudget", "Désinstaller ZestBudget ?\n\nL'application va se fermer. Vos données et "
                                "vos sauvegardes sont conservées.") != QMessageBox.Yes:
            return
        fait, erreur = maj.desinstaller()
        if not fait:
            QMessageBox.warning(self, "ZestBudget", erreur)
            return
        self.window().close()
        QApplication.instance().quit()

    def sauvegarder(self):
        try:
            fichier = sauvegarde.sauvegarder(self.con)
        except (OSError, sauvegarde.sqlite3.Error) as e:
            QMessageBox.warning(self, "ZestBudget", f"La sauvegarde a échoué : {e}")
            return
        QMessageBox.information(self, "ZestBudget", f"Sauvegarde créée :\n{fichier}")

    def choisir_langue(self, code):
        sauvegarde.regler(self.con, "langue", code)
        QMessageBox.information(self, "ZestBudget", "Redémarrez ZestBudget pour appliquer la langue.\n"
                                "Restart ZestBudget to apply the language.")

    def choisir_base(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de la base de données", self.base.text())
        if d:
            self.changer_base(d)

    def choisir_dossier(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de sauvegarde", self.chemin.text())
        if d:
            sauvegarde.regler(self.con, "dossier_sauvegarde", d)
            self.chemin.setText(str(sauvegarde.dossier(self.con)))

    def changer(self, i):
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO parametres VALUES('theme', ?)", (THEMES[i],))
        theme(i)

class Stats(QWidget):
    def __init__(self, app, euros):
        super().__init__()
        self.app, self.con, self.euros = app, app.con, euros
        box, bar = QVBoxLayout(self), QHBoxLayout()
        self.mois, self.groupe = QComboBox(), QComboBox()
        self.groupe.addItem("Par catégorie", ("categories", "categorie_id"))
        self.groupe.addItem("Par tiers", ("tiers", "tiers_id"))
        for w in (self.mois, self.groupe):
            bar.addWidget(w)
            w.currentIndexChanged.connect(lambda _: self.calculer())
        self.periode = QWidget()  # dates « Du … au … », visibles en période précise
        dates = QHBoxLayout(self.periode)
        dates.setContentsMargins(0, 0, 0, 0)
        self.du, self.au = (QDateEdit(calendarPopup=True, displayFormat="dd/MM/yyyy") for _ in range(2))
        for texte, champ in (("Du", self.du), ("au", self.au)):
            champ.setKeyboardTracking(False)  # saisie au clavier : calcul une fois la date terminée
            dates.addWidget(QLabel(texte))
            dates.addWidget(champ)
        self.du.dateChanged.connect(lambda d: self.changer_dates(self.au, d > self.au.date(), d))
        self.au.dateChanged.connect(lambda d: self.changer_dates(self.du, d < self.du.date(), d))
        self.dates_choisies = False
        self.periode.hide()
        bar.addWidget(self.periode)
        bar.addStretch()
        box.addLayout(bar)
        self.total = QLabel()
        box.addWidget(self.total)
        self.view = QTableWidget(0, 3)
        self.view.setHorizontalHeaderLabels(["Nom", "Dépenses", "Part"])
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        box.addWidget(self.view)

    def refresh(self):
        actuel = self.mois.currentData()
        self.mois.blockSignals(True)
        self.mois.clear()
        self.mois.addItem("Toute la période", "")
        self.mois.addItem("Période précise…", "precise")
        for (m,) in self.con.execute("SELECT DISTINCT substr(date,1,7) FROM operations WHERE compte_id=? "
                                     "ORDER BY 1 DESC", (self.app.compte,)):
            self.mois.addItem(f"{m[5:]}/{m[:4]}", m)
        self.mois.setCurrentIndex(max(0, self.mois.findData(actuel)))
        self.mois.blockSignals(False)
        if not self.dates_choisies:  # par défaut : de la première à la dernière opération du compte
            bornes = self.con.execute("SELECT MIN(date), MAX(date) FROM operations WHERE compte_id=?",
                                      (self.app.compte,)).fetchone()
            for champ, d in zip((self.du, self.au), bornes):
                champ.blockSignals(True)
                champ.setDate(QDate.fromString(d, Qt.ISODate) if d else QDate.currentDate())
                champ.blockSignals(False)
        self.calculer()

    def changer_dates(self, autre, inversees, d):
        """La date de début ne dépasse jamais la date de fin : l'autre date suit."""
        self.dates_choisies = True
        if inversees:
            autre.blockSignals(True)
            autre.setDate(d)
            autre.blockSignals(False)
        self.calculer()

    def bornes(self):
        """Première et dernière date (incluses) de la période affichée."""
        m = self.mois.currentData() or ""
        if m == "precise":
            return self.du.date().toString(Qt.ISODate), self.au.date().toString(Qt.ISODate)
        return (m + "-00", m + "-99") if m else ("0000", "9999-99-99")

    def calculer(self):
        self.periode.setVisible(self.mois.currentData() == "precise")
        debut, fin = self.bornes()
        table, col = self.groupe.currentData()
        rec, dep = self.con.execute("SELECT COALESCE(SUM(MAX(montant,0)),0), COALESCE(SUM(MIN(montant,0)),0) "
                                    "FROM operations WHERE virement IS NULL AND compte_id=? AND date BETWEEN ? AND ?",
                                    (self.app.compte, debut, fin)).fetchone()
        self.total.setText(f"{langue.T('Recettes')} : {self.euros(rec)}    {langue.T('Dépenses')} : {self.euros(-dep)}    "
                           f"{langue.T('Différence')} : {self.euros(rec + dep)}")
        rows = self.con.execute(f"SELECT COALESCE(g.nom,'(aucun)'), -SUM(o.montant) FROM operations o "
                                f"LEFT JOIN {table} g ON g.id=o.{col} WHERE o.montant<0 AND o.virement IS NULL "
                                "AND o.compte_id=? AND o.date BETWEEN ? AND ? "
                                "GROUP BY g.id ORDER BY 2 DESC", (self.app.compte, debut, fin)).fetchall()
        self.view.setRowCount(len(rows))
        for r, (nom, somme) in enumerate(rows):
            self.view.setItem(r, 0, QTableWidgetItem(langue.T(nom) if nom == '(aucun)' else nom))
            self.view.setItem(r, 1, QTableWidgetItem(self.euros(somme)))
            barre = QProgressBar()
            barre.setValue(round(100 * somme / -dep))
            self.view.setCellWidget(r, 2, barre)
