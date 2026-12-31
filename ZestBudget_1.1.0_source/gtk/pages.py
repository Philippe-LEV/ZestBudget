"""Pages Statistiques et Paramètres."""
import threading, webbrowser
from gi.repository import GLib, Gtk, Pango
import db, maj, sauvegarde
from systeme import systeme_sombre
from ui import Liste, avertir, boite, bouton, choisir, confirmer, defilant, etiquette, message

THEMES = ("clair", "fonce", "systeme")

def theme(choix):
    """choix : 0 clair, 1 foncé, 2 comme le système."""
    r = Gtk.Settings.get_default()
    r.set_property("gtk-theme-name", "Adwaita")
    r.set_property("gtk-application-prefer-dark-theme", systeme_sombre() if choix == 2 else choix == 1)

def chemin(texte):
    l = etiquette(str(texte))
    l.set_line_wrap(True)
    l.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    l.set_selectable(True)
    return l

class Parametres(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.app, self.con = app, app.con
        con = self.con
        g = Gtk.Grid(row_spacing=10, column_spacing=12, margin=16)
        self.pack_start(defilant(g), True, True, 0)
        lignes = []
        def ligne(libelle, w):
            if libelle:
                g.attach(etiquette(libelle), 0, len(lignes), 1, 1)
            g.attach(w, 1, len(lignes), 1, 1)
            lignes.append(w)
        r = con.execute("SELECT valeur FROM parametres WHERE cle='theme'").fetchone()
        i = THEMES.index(r[0]) if r and r[0] in THEMES else 0
        self.choix = Liste([("Clair", 0), ("Foncé", 1), ("Comme le système", 2)], i)
        theme(i)
        self.choix.quand_change(self.changer)
        ligne("Thème", boite(self.choix))
        ligne("Base de données", chemin(db.dossier_base()))
        defaut = bouton("Dossier par défaut", lambda: app.changer_base(db.data_dir()))
        defaut.set_tooltip_text(str(db.data_dir()))
        defaut.set_sensitive(db.dossier_base() != db.data_dir())
        ligne("", boite(bouton("Changer le dossier de la base…", self.choisir_base), defaut))
        ligne("", self.case("Sauvegarder à la fermeture", "sauvegarde", "1"))
        self.chemin = chemin(sauvegarde.dossier(con))
        ligne("Dossier des sauvegardes", self.chemin)
        ligne("", boite(bouton("Choisir le dossier…", self.choisir_dossier),
                        bouton("Sauvegarder maintenant", self.sauvegarder)))
        nombre = Gtk.SpinButton.new_with_range(1, 999, 1)
        nombre.set_value(sauvegarde.maximum(con))
        nombre.connect("value-changed", lambda w: sauvegarde.regler(con, "sauvegardes_max", str(w.get_value_as_int())))
        ligne("Sauvegardes à conserver", boite(nombre))
        ligne("", boite(bouton("Restaurer une sauvegarde…", app.restaurer)))
        ligne("", self.case("Rechercher une mise à jour au lancement", "maj_auto", "0"))
        self.bouton_maj = bouton("Rechercher une mise à jour", self.rechercher)
        ligne("Version " + maj.VERSION, boite(self.bouton_maj))
        ligne("", boite(bouton("Désinstaller ZestBudget…", self.desinstaller)))
        if sauvegarde.reglage(con, "maj_auto", "0") == "1":
            GLib.timeout_add(1000, lambda: self.rechercher(True))

    def case(self, texte, cle, sinon):
        c = Gtk.CheckButton(label=texte, active=sauvegarde.reglage(self.con, cle, sinon) == "1")
        c.connect("toggled", lambda w: sauvegarde.regler(self.con, cle, "1" if w.get_active() else "0"))
        return c

    def rechercher(self, silencieux=False):
        """En arrière-plan, pour ne pas figer la fenêtre."""
        self.bouton_maj.set_sensitive(False)
        def fini(version, texte):
            if self.app.fermee:
                return False
            self.bouton_maj.set_sensitive(True)
            if version:
                if confirmer(self.app, texte + "\nOuvrir la page de téléchargement ?"):
                    webbrowser.open(maj.DEPOT + "/releases/latest")
            elif not silencieux:
                message(self.app, texte)
            return False
        threading.Thread(target=lambda: GLib.idle_add(fini, *maj.chercher()), daemon=True).start()
        return False

    def desinstaller(self):
        if not confirmer(self.app, "Désinstaller ZestBudget ?\n\nVos données et vos sauvegardes sont conservées."):
            return
        fait, erreur = maj.desinstaller()
        if fait:
            self.app.close()
        else:
            avertir(self.app, erreur)

    def sauvegarder(self):
        try:
            fichier = sauvegarde.sauvegarder(self.con)
        except (OSError, sauvegarde.sqlite3.Error) as e:
            avertir(self.app, f"La sauvegarde a échoué : {e}")
            return
        message(self.app, f"Sauvegarde créée :\n{fichier}")

    def choisir_base(self):
        d = choisir(self.app, "Dossier de la base de données", "dossier", db.dossier_base())
        if d:
            self.app.changer_base(d)

    def choisir_dossier(self):
        d = choisir(self.app, "Dossier de sauvegarde", "dossier", sauvegarde.dossier(self.con))
        if d:
            sauvegarde.regler(self.con, "dossier_sauvegarde", d)
            self.chemin.set_text(str(sauvegarde.dossier(self.con)))

    def changer(self):
        sauvegarde.regler(self.con, "theme", THEMES[self.choix.data()])
        theme(self.choix.data())

class Stats(Gtk.Box):
    def __init__(self, app, euros):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=8)
        self.app, self.con, self.euros = app, app.con, euros
        self.barre = Gtk.Box(spacing=6)
        self.groupe = Liste([("Par catégorie", ("categories", "categorie_id")),
                             ("Par tiers", ("tiers", "tiers_id"))])
        self.groupe.quand_change(self.calculer)
        self.mois = None
        self.barre.pack_end(self.groupe, False, False, 0)
        self.total = etiquette()
        self.store = Gtk.ListStore(str, str, int)
        vue = Gtk.TreeView(model=self.store)
        for i, titre in enumerate(("Nom", "Dépenses", "Part")):
            rendu = Gtk.CellRendererProgress() if i == 2 else Gtk.CellRendererText()
            col = Gtk.TreeViewColumn(titre, rendu, **({"value": 2} if i == 2 else {"text": i}))
            col.set_expand(True)
            vue.append_column(col)
        self.pack_start(self.barre, False, False, 0)
        self.pack_start(self.total, False, False, 0)
        self.pack_start(defilant(vue), True, True, 0)

    def refresh(self):
        actuel = self.mois.data() if self.mois else ""
        if self.mois:
            self.mois.destroy()
        mois = [("Toute la période", "")] + [(f"{m[5:]}/{m[:4]}", m) for (m,) in self.con.execute(
            "SELECT DISTINCT substr(date,1,7) FROM operations WHERE compte_id=? ORDER BY 1 DESC", (self.app.compte,))]
        self.mois = Liste(mois, actuel)
        self.mois.quand_change(self.calculer)
        self.barre.pack_start(self.mois, False, False, 0)
        self.mois.show()
        self.calculer()

    def calculer(self):
        if not self.mois:
            return
        m = self.mois.data() + "%"
        table, col = self.groupe.data()
        rec, dep = self.con.execute("SELECT COALESCE(SUM(MAX(montant,0)),0), COALESCE(SUM(MIN(montant,0)),0) "
                                    "FROM operations WHERE virement IS NULL AND compte_id=? AND date LIKE ?",
                                    (self.app.compte, m)).fetchone()
        self.total.set_text(f"Recettes : {self.euros(rec)}    Dépenses : {self.euros(-dep)}    "
                            f"Différence : {self.euros(rec + dep)}")
        self.store.clear()
        for nom, somme in self.con.execute(
                f"SELECT COALESCE(g.nom,'(aucun)'), -SUM(o.montant) FROM operations o "
                f"LEFT JOIN {table} g ON g.id=o.{col} WHERE o.montant<0 AND o.virement IS NULL "
                "AND o.compte_id=? AND o.date LIKE ? GROUP BY g.id ORDER BY 2 DESC", (self.app.compte, m)):
            self.store.append([nom, self.euros(somme), round(100 * somme / -dep)])
