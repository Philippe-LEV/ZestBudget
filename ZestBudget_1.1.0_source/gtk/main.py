import csv, sys
from datetime import date
from pathlib import Path
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk
sys.path.append(str(Path(__file__).resolve().parent.parent))  # modules communs, depuis les sources
import db, horsligne, importer, sauvegarde, verrou, virement
from echeancier import a_signaler, description, effective, rattraper, valider
from pages import Parametres, Stats
from saisie import Form, FormEcheance, FormVirement
from ui import Liste, avertir, boite, bouton, choisir, confirmer, defilant, etiquette, message

ICONE = str(next((p for p in (Path(__file__).with_name("zestbudget.png"),
                              Path(__file__).resolve().parent.parent / "zestbudget.png") if p.exists()),
                 "zestbudget.png"))

def euros(c):
    return f"{c / 100:,.2f} €".replace(",", " ").replace(".", ",")

def image_svg(largeur, contenu):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{largeur // 2}" height="16" viewBox="0 0 {largeur} 32">{contenu}</svg>'
    lecteur = GdkPixbuf.PixbufLoader.new_with_type("svg")
    lecteur.write(svg.encode())
    lecteur.close()
    return lecteur.get_pixbuf()

def icone(echeance, transfert):
    """Calendrier (échéance), double flèche (virement), ou les deux."""
    s = ""
    if echeance:
        s += ('<path fill="#6b7280" d="M2 4h28v26H2z"/><path fill="#fff" d="M4 12h24v16H4z"/>'
              '<path fill="#dc2626" d="M2 4h28v8H2z"/><path stroke="#374151" stroke-width="4" '
              'stroke-dasharray="4 4" d="M6 17h20M6 23h20"/>')
    if transfert:
        d = 36 if echeance else 0
        s += (f'<path fill="#3a9d57" transform="translate({d})" d="M2 8H19V3L30 10 19 17V12H2z'
              'M30 24H13V29L2 22 13 15V20H30z"/>')
    return image_svg(68 if echeance and transfert else 32, s)

def pastille(montant):
    s = f'<circle cx="16" cy="16" r="15" fill="{"#dc2626" if montant < 0 else "#16a34a"}"/><path fill="#fff" d="M7 14h18v4H7z"/>'
    if montant > 0:
        s += '<path fill="#fff" d="M14 7h4v18h-4z"/>'
    return image_svg(32, s)

class Onglet(Gtk.Box):
    def __init__(self, app, table, titres, requete, champs, par_compte=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=8)
        self.app, self.con, self.table, self.titres = app, app.con, table, titres
        self.requete, self.champs, self.par_compte = requete, champs, par_compte
        self.lignes = []
        if par_compte:
            self.nom_compte = etiquette()
            self.pack_start(self.nom_compte, False, False, 0)
        self.barre = boite(bouton("Ajouter", self.add), bouton("Modifier", self.edit),
                           bouton("Supprimer", self.delete))
        self.recherche = Gtk.SearchEntry(placeholder_text="Rechercher…")
        self.recherche.connect("changed", lambda _: self.remplir())
        self.barre.pack_end(self.recherche, False, False, 0)
        self.a_verifier = None
        if table == "operations":
            self.a_verifier = Gtk.CheckButton(label="Non pointées seulement")
            self.a_verifier.connect("toggled", lambda _: self.remplir())
            self.barre.pack_end(self.a_verifier, False, False, 0)
        self.pack_start(self.barre, False, False, 0)
        n = len(titres)
        # colonnes : textes, puis id, pointé, icône tiers, icône montant, bulle
        self.store = Gtk.ListStore(*([str] * n), int, bool, GdkPixbuf.Pixbuf, GdkPixbuf.Pixbuf, str)
        self.ID, self.COCHE, self.ICO_TIERS, self.ICO_MONTANT, self.BULLE = range(n, n + 5)
        self.vue = Gtk.TreeView(model=self.store)
        self.vue.set_tooltip_column(self.BULLE)
        for i, titre in enumerate(titres):
            col = Gtk.TreeViewColumn(titre)
            col.set_resizable(True)
            col.set_expand(titre != "Pointage")
            if titre == "Pointage":
                rendu = Gtk.CellRendererToggle(xalign=0.5)
                rendu.connect("toggled", self.pointer)
                col.pack_start(rendu, True)
                col.add_attribute(rendu, "active", self.COCHE)
                self.fond(col, rendu)
                self.col_pointage = col
            else:
                ico = self.ICO_MONTANT if titre == "Montant" else self.ICO_TIERS if titre == "Tiers" else None
                if ico is not None and table in ("operations", "echeances"):
                    image = Gtk.CellRendererPixbuf()
                    col.pack_start(image, False)
                    col.add_attribute(image, "pixbuf", ico)
                    self.fond(col, image)
                rendu = Gtk.CellRendererText(ellipsize=3)
                col.pack_start(rendu, True)
                col.add_attribute(rendu, "text", i)
                self.fond(col, rendu)
            self.vue.append_column(col)
        self.vue.connect("row-activated", self.activer)
        self.pack_start(defilant(self.vue), True, True, 0)

    def fond(self, col, rendu):
        """Une ligne sur deux teintée (opérations et échéancier)."""
        if self.table not in ("operations", "echeances"):
            return
        def peindre(c, r, modele, it, _):
            impaire = modele.get_path(it).get_indices()[0] % 2
            r.set_property("cell-background-rgba", Gdk.RGBA(0.25, 0.6, 0.35, 0.16) if impaire else None)
        col.set_cell_data_func(rendu, peindre)

    def activer(self, vue, chemin, col):
        if not (self.table == "operations" and col == self.col_pointage):
            self.edit()

    def pointer(self, rendu, chemin):
        ligne = self.store[chemin]
        ident, coche = ligne[self.ID], not ligne[self.COCHE]
        with self.con:
            self.con.execute("UPDATE operations SET pointe=?1 WHERE id=?2 OR virement="
                             "(SELECT virement FROM operations WHERE id=?2)", (int(coche), ident))
        ligne[self.COCHE] = coche
        next(l for l in self.lignes if l[self.ID] == ident)[self.COCHE] = coche
        if self.a_verifier.get_active():
            self.remplir()
        self.app.totaux()

    def refresh(self):
        if self.par_compte:
            nom = GLib.markup_escape_text(self.app.nom_compte())
            self.nom_compte.set_markup(f'<span size="x-large" weight="bold">{nom}</span>')
        rows = self.con.execute(self.requete, {"c": self.app.compte} if self.par_compte else {}).fetchall()
        marques = {i: (e, t) for i, e, t in self.con.execute(
            "SELECT id, echeance, transfert=1 OR virement IS NOT NULL FROM operations")}
        entre_comptes = set()  # ni dépense ni recette
        if self.table in ("operations", "echeances"):
            colonne = "virement" if self.table == "operations" else "cible"
            entre_comptes = {i for (i,) in self.con.execute(f"SELECT id FROM {self.table} WHERE {colonne} IS NOT NULL")}
        self.lignes = []
        for row in rows:
            textes, coche, ico_t, ico_m, bulle = [], False, None, None, []
            for titre, v in zip(self.titres, row[1:]):
                if titre == "Pointage":
                    coche = bool(v)
                    textes.append("")
                    continue
                textes.append(euros(v) if titre in ("Montant", "Pointé", "Solde initial") else str(v or ""))
                if titre == "Montant" and v and row[0] not in entre_comptes and self.table in ("operations", "echeances"):
                    ico_m = pastille(v)
                    bulle.append("Dépense" if v < 0 else "Recette")
            if self.table == "operations" and any(marques.get(row[0], ())):
                e, t = marques[row[0]]
                ico_t = icone(e, t)
                bulle += [nom for nom, oui in (("Issue de l'échéancier", e), ("Virement", t)) if oui]
            self.lignes.append([*textes, row[0], coche, ico_t, ico_m,
                                GLib.markup_escape_text(" – ".join(bulle)) if bulle else None])
        self.remplir()

    def remplir(self):
        choisi, cherche = self.selected(), self.recherche.get_text().lower()
        self.store.clear()
        for l in self.lignes:
            texte = " ".join(l[:len(self.titres)]).lower()
            if cherche not in texte or (self.a_verifier and self.a_verifier.get_active() and l[self.COCHE]):
                continue
            it = self.store.append(l)
            if l[self.ID] == choisi:
                self.vue.get_selection().select_iter(it)

    def selected(self):
        modele, it = self.vue.get_selection().get_selected()
        return modele[it][self.ID] if it else None

    def add(self):
        if self.par_compte and self.app.compte is None:
            message(self.app, "Créez d'abord un compte (page Comptes).")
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
        valeurs = dict(zip([d[0] for d in cur.description], cur.fetchone()))
        if self.table == "operations":
            valeurs["sens"] = -1 if valeurs["montant"] < 0 else 1
            valeurs["montant"] = abs(valeurs["montant"])
        self.form(ident, valeurs)

    def form(self, ident, valeurs):
        if self.table == "echeances":
            d = FormEcheance(self.app, self.con, valeurs)
        else:
            d = Form(self.app, self.con, "Modifier" if ident else "Ajouter", self.champs, valeurs)
        try:
            while d.valide():
                erreur = self.enregistrer(d, ident)
                if not erreur:
                    self.app.refresh()
                    return
                avertir(d, erreur)
        finally:
            d.destroy()

    def enregistrer(self, d, ident):
        """Renvoie un message d'erreur, ou None si la ligne est enregistrée."""
        v = d.values()
        if "nom" in v and not v["nom"]:
            return "Le nom est obligatoire."
        if "sens" in v:
            v["montant"] *= v.pop("sens")
        if self.table == "echeances":
            if v["montant"] == 0 or v["compte_id"] == v["cible"] or (
                    d.sens.data() == 0 and not v["transfert"] and v["cible"] is None):
                return "Saisissez un montant, et deux comptes différents pour un virement."
            if v["transfert"] and v["tiers_id"] is None:
                return "Choisissez un tiers pour ce virement."
            if v["fin"] and v["date"] > v["fin"]:
                return "La date de fin précède la prochaine échéance."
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
            return "Ce nom existe déjà, ou un champ est invalide."

    def delete(self):
        ident = self.selected()
        if ident is None or not confirmer(self.app, "Supprimer la ligne sélectionnée ?"):
            return
        try:
            with self.con:
                self.con.execute(f"DELETE FROM {self.table} WHERE id=?" if self.table != "operations" else
                    "DELETE FROM operations WHERE id=?1 OR virement=(SELECT virement FROM operations WHERE id=?1)", (ident,))
        except db.sqlite3.IntegrityError:
            avertir(self.app, "Ce compte a des opérations ou des échéances : supprimez-les d'abord.")
        self.app.refresh()

CSS = b"""
#barre { background: #1f2937; padding: 8px; }
#barre label { color: white; }
#barre #titre { color: #8FD694; font-size: 20px; font-weight: bold; }
#barre #solde { font-weight: bold; }
#barre #venir { font-weight: bold; color: #f87171; }
#barre #mention { color: #9ca3af; font-size: 11px; }
#barre button.menu { background: transparent; border: none; box-shadow: none; text-shadow: none; min-height: 32px; }
#barre button.menu:hover { background: #374151; }
#barre button.menu:checked { background: #2f6f43; }
#barre combobox button { background: #374151; color: white; border-color: #6b7280; text-shadow: none; }
"""
CATS = "SELECT id, nom FROM categories ORDER BY nom"

class App(Gtk.Window):
    def __init__(self, con, ver):
        super().__init__(title="ZestBudget")
        self.con, self.verrou, self.fermee = con, ver, False
        con.create_function("effective", 2, effective)
        con.create_function("frequence", 1, description)
        con.create_function("jour_fr", 1, lambda d: f"{d[8:]}/{d[5:7]}/{d[:4]}" if d else "")
        automatiques = rattraper(con)
        virement.synchroniser(con)
        r = con.execute("SELECT valeur FROM parametres WHERE cle='compte'").fetchone()
        self.compte = int(r[0]) if r and r[0].isdigit() else None
        self.hors_ligne = horsligne.copie().exists() and \
            Path(con.execute("PRAGMA database_list").fetchone()[2]).samefile(horsligne.copie())
        if not self.hors_ligne:
            horsligne.memoriser(con)
        entete = Gtk.HeaderBar(show_close_button=True,
                               title="ZestBudget – HORS LIGNE (copie locale)" if self.hors_ligne else "ZestBudget")
        self.set_titlebar(entete)
        self.set_default_size(1150, 650)
        self.connect("delete-event", lambda *_: self.fermer())
        operations = Onglet(self, "operations", ["Date", "Tiers", "Catégorie", "Libellé", "Montant", "Pointage"],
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
             ("pointe", "Pointé", "check", None)], par_compte=True)
        echeances = Onglet(self, "echeances",
            ["Dernière date", "Prochaine date", "Tiers", "Catégorie", "Montant", "Libellé", "Fréquence", "Validation"],
            """SELECT e.id, jour_fr(e.dernier), jour_fr(effective(e.date, e.weekend)),
                CASE WHEN e.cible IS NULL THEN t.nom WHEN e.cible=:c THEN '← ' || s.nom ELSE '→ ' || d.nom END,
                CASE WHEN e.cible IS NULL THEN k.nom ELSE 'Virement' END,
                CASE WHEN e.cible=:c THEN -e.montant ELSE e.montant END, e.libelle, frequence(e.frequence),
                CASE e.auto WHEN 1 THEN 'Automatique' ELSE 'Manuelle' END
                FROM echeances e JOIN comptes s ON s.id=e.compte_id LEFT JOIN comptes d ON d.id=e.cible
                LEFT JOIN tiers t ON t.id=e.tiers_id LEFT JOIN categories k ON k.id=e.categorie_id
                WHERE e.compte_id=:c OR e.cible=:c ORDER BY effective(e.date, e.weekend), e.id""", [], par_compte=True)
        self.onglets = [
            ("Opérations", operations), ("Échéancier", echeances),
            ("Comptes", Onglet(self, "comptes", ["Compte", "Solde initial", "Pointé"],
                """SELECT c.id, c.nom, c.initial, c.initial + COALESCE(SUM(CASE WHEN o.pointe THEN o.montant END), 0)
                   FROM comptes c LEFT JOIN operations o ON o.compte_id=c.id GROUP BY c.id ORDER BY c.nom""",
                [("nom", "Nom", "text", None), ("initial", "Solde initial", "money", None)])),
            ("Tiers", Onglet(self, "tiers", ["Tiers", "Catégorie par défaut"],
                "SELECT t.id, t.nom, k.nom FROM tiers t LEFT JOIN categories k ON k.id=t.categorie_id ORDER BY t.nom",
                [("nom", "Nom", "text", None), ("categorie_id", "Catégorie par défaut", "combo", CATS)])),
            ("Catégories", Onglet(self, "categories", ["Catégorie"], "SELECT id, nom FROM categories ORDER BY nom",
                [("nom", "Nom", "text", None)])),
            ("Statistiques", Stats(self, euros)),
        ]
        for i, (texte, action) in enumerate((("Importer un relevé…", self.importer), ("Exporter…", self.exporter),
                                             ("Virement…", self.virement))):
            b = bouton(texte, action)
            operations.barre.pack_start(b, False, False, 0)
            operations.barre.reorder_child(b, 3 + i)
        b = bouton("Valider l'échéance", lambda: self.valider_echeance(echeances))
        echeances.barre.pack_start(b, False, False, 0)

        panneau = boite(vertical=True, espace=4)
        panneau.set_name("barre")
        panneau.set_size_request(200, -1)
        def ajouter(w):
            panneau.pack_start(w, False, False, 0)
        ajouter(Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(ICONE, 64, 64)))
        titre = Gtk.Label(label="ZestBudget")
        titre.set_name("titre")
        ajouter(titre)
        self.menu = None
        self.zone_menu = boite(vertical=True)
        ajouter(self.zone_menu)
        self.pages = Gtk.Stack()
        self.onglets.append(("Paramètres", Parametres(self)))
        boutons = []
        premier = None
        for i, (nom, page) in enumerate(self.onglets):
            self.pages.add_named(page, str(i))
            b = Gtk.RadioButton.new_with_label_from_widget(premier, nom)
            premier = premier or b
            b.set_mode(False)
            b.get_style_context().add_class("menu")
            b.connect("toggled", lambda w, n=i: w.get_active() and self.pages.set_visible_child_name(str(n)))
            boutons.append(b)
        self.bouton_echeances = boutons[1]
        for b in boutons[:-1]:
            ajouter(b)
        ajouter(Gtk.Separator())
        self.montants = []
        for nom in ("solde", "venir", "solde"):
            l = etiquette()
            l.set_name(nom)
            ajouter(l)
            self.montants.append(l)
        ajouter(Gtk.Separator())
        ajouter(boutons[-1])
        mention = Gtk.Label(label="Philippe LEVEQUE\n© 2026 – Licence MIT\nAvec l'aide de Claude AI",
                            justify=Gtk.Justification.CENTER)
        mention.set_name("mention")
        panneau.pack_end(mention, False, False, 0)
        corps = Gtk.Box()
        corps.pack_start(panneau, False, False, 0)
        corps.pack_start(self.pages, True, True, 0)
        self.add(corps)
        self.refresh()
        self.show_all()
        self.annoncer(automatiques)

    def nom_compte(self):
        r = self.con.execute("SELECT nom FROM comptes WHERE id=?", (self.compte,)).fetchone()
        return r[0] if r else ""

    def changer_compte(self):
        self.compte = self.menu.data()
        sauvegarde.regler(self.con, "compte", str(self.compte))
        GLib.idle_add(self.refresh)  # la liste est reconstruite après son propre signal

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
        d = Gtk.Dialog(title="ZestBudget", transient_for=self, modal=True)
        d.set_default_size(640, 360)
        d.add_button("OK", Gtk.ResponseType.OK)
        texte = Gtk.TextView(editable=False, left_margin=8, top_margin=8)
        texte.get_buffer().set_text("\n\n".join("\n".join(b) for b in blocs))
        d.get_content_area().pack_start(defilant(texte), True, True, 0)
        d.show_all()
        d.run()
        d.destroy()

    def virement(self, ident=None):
        if not self.con.execute("SELECT COUNT(*) FROM comptes").fetchone()[0]:
            message(self, "Créez d'abord un compte (page Comptes).")
            return
        avant = (virement.lire(self.con, ident) or virement.lire_tiers(self.con, ident)) if ident else None
        d = FormVirement(self, self.con, avant or {"source": self.compte})
        while d.valide():
            v = d.values()
            if v["transfert"] and v["tiers_id"] is None:
                avertir(d, "Choisissez un tiers (page Tiers pour en créer un).")
            elif not v["transfert"] and v["cible"] in (None, v["source"]) or v["montant"] <= 0:
                avertir(d, "Choisissez deux comptes différents et un montant positif.")
            else:
                virement.enregistrer(self.con, v, avant)
                self.refresh()
                break
        d.destroy()

    def valider_echeance(self, onglet):
        ident = onglet.selected()
        if ident is None:
            message(self, "Sélectionnez d'abord une échéance.")
            return
        d = effective(*self.con.execute("SELECT date, weekend FROM echeances WHERE id=?", (ident,)).fetchone())
        texte = "Enregistrer cette échéance dans les opérations ?"
        if d > date.today().isoformat():
            texte = "Cette échéance n'est pas encore arrivée. L'enregistrer quand même ?"
        if confirmer(self, texte):
            valider(self.con, ident)
            self.refresh()

    def changer_base(self, dossier):
        if self.hors_ligne:
            message(self, "Indisponible hors ligne : relancez ZestBudget quand le disque est de retour.")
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
                choix = message(self, f"Une base ZestBudget existe déjà dans :\n{dossier}", Gtk.MessageType.QUESTION,
                                ("Ouvrir cette base", "Y copier mes données actuelles", "Annuler"))
                if choix not in (0, 1):
                    nouveau.unlock()
                    return
                copie = choix == 1
                if not copie and not db.valide(fichier):
                    raise ValueError("ce fichier n'est pas une base ZestBudget valide")
            elif not confirmer(self, f"Copier vos données dans ce dossier et les utiliser désormais ?\n\n{dossier}\n\n"
                                     "L'ancienne base reste à son emplacement."):
                nouveau.unlock()
                return
            if copie:
                db.copier(self.con, dossier)
            con = db.connect(fichier)
            db.choisir_base(dossier)
        except (OSError, ValueError, db.sqlite3.Error) as e:
            nouveau.unlock()
            avertir(self, f"Impossible d'utiliser ce dossier : {e}")
            return
        self.verrou.unlock()
        self.fermee = True
        ancienne = self.con
        self.hide()
        App(con, nouveau)  # nouvelle fenêtre sur la nouvelle base
        def liberer():
            self.destroy()
            ancienne.close()
        GLib.idle_add(liberer)

    def restaurer(self):
        path = choisir(self, "Restaurer une sauvegarde", "ouvrir", sauvegarde.dossier(self.con),
                       filtre=("Sauvegardes ZestBudget (*.db)", ["*.db"]))
        if not path or not confirmer(self, f"Remplacer toutes les données actuelles par celles de « {Path(path).name} » ?\n\n"
                                           "Une copie des données actuelles sera conservée."):
            return
        try:
            copie = sauvegarde.restaurer(self.con, path)
        except (OSError, ValueError, db.sqlite3.Error) as e:
            avertir(self, f"Restauration impossible : {e}")
            return
        r = self.con.execute("SELECT valeur FROM parametres WHERE cle='compte'").fetchone()
        self.compte = int(r[0]) if r and r[0].isdigit() else None
        automatiques = rattraper(self.con)
        virement.synchroniser(self.con)
        self.refresh()
        message(self, f"Sauvegarde restaurée.\n\nAnciennes données : {copie}")
        self.annoncer(automatiques)

    def importer(self):
        path = choisir(self, "Relevé bancaire", "ouvrir",
                       filtre=("Relevés (CSV, OFX)", ["*.csv", "*.ofx", "*.CSV", "*.OFX"]))
        if not path:
            return
        comptes = [(n, i) for i, n in self.con.execute("SELECT id, nom FROM comptes ORDER BY nom")]
        if not comptes:
            avertir(self, "Créez d'abord un compte.")
            return
        d = Form(self, self.con, "Importer dans le compte", [("compte_id", "Compte", "combo", comptes)],
                 {"compte_id": self.compte})
        compte = d.values()["compte_id"] if d.valide() else None
        d.destroy()
        if compte is None:
            return
        try:
            ops = importer.lire(path)
            n = importer.ajouter(self.con, compte, ops)
            virement.synchroniser(self.con)
        except Exception as e:  # fichier illisible : l'expliquer à l'utilisateur
            avertir(self, f"Import impossible : {e}")
            return
        self.refresh()
        message(self, f"{n} opération(s) ajoutée(s), {len(ops) - n} déjà présente(s).")

    def exporter(self):
        path = choisir(self, "Exporter les opérations", "enregistrer", nom="operations.csv",
                       filtre=("CSV", ["*.csv"]))
        if not path:
            return
        onglet = self.onglets[0][1]
        def texte(ligne, c):
            t = ligne[c]
            if c == 5:
                return "Oui" if ligne[onglet.COCHE] else "Non"
            if c == 4:
                return t.replace(" €", "").replace(" ", "")
            return "'" + t if t.startswith(("=", "+", "-", "@")) else t  # pas de formule dans le tableur
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                sortie = csv.writer(f, delimiter=";")
                sortie.writerow(onglet.titres)
                sortie.writerows([texte(l, c) for c in range(len(onglet.titres))] for l in onglet.store)
        except OSError as e:
            avertir(self, f"Export impossible : {e}")

    def refresh(self):
        comptes = [(n, i) for i, n in self.con.execute("SELECT id, nom FROM comptes ORDER BY nom")]
        ids = [i for _, i in comptes]
        if self.compte not in ids:
            self.compte = ids[0] if ids else None
        if self.menu:
            self.menu.destroy()
        self.menu = Liste(comptes, self.compte)
        self.menu.quand_change(self.changer_compte)
        self.zone_menu.pack_start(self.menu, False, False, 0)
        self.menu.show()
        for _, page in self.onglets[:-1]:
            page.refresh()
        dues = sum(self.compte in (c, cible) for _, c, cible, _, _ in a_signaler(self.con))
        self.bouton_echeances.set_label(f"Échéancier ({dues})" if dues else "Échéancier")
        self.totaux()
        return False

    def totaux(self):
        r = self.con.execute(
            "SELECT c.initial + COALESCE(SUM(CASE WHEN o.pointe THEN o.montant END), 0), "
            "COALESCE(SUM(CASE WHEN NOT o.pointe THEN o.montant END), 0) FROM comptes c "
            "LEFT JOIN operations o ON o.compte_id=c.id WHERE c.id=? GROUP BY c.id", (self.compte,)).fetchone()
        solde, venir = r or (0, 0)
        for l, nom, valeur in zip(self.montants, ("Pointé", "À venir", "Solde"), (solde, venir, solde + venir)):
            l.set_text(f"{nom} : {euros(valeur)}")
        self.onglets[2][1].refresh()

    def fermer(self):
        if not self.hors_ligne:
            horsligne.memoriser(self.con)
        if sauvegarde.reglage(self.con, "sauvegarde", "1") == "1":
            try:
                sauvegarde.sauvegarder(self.con)
            except (OSError, db.sqlite3.Error) as e:
                avertir(self, "La sauvegarde a échoué. Vérifiez que le disque ou la clé est branché.\n\n"
                              f"Dossier : {sauvegarde.dossier(self.con)}\n{e}")
        self.fermee = True
        self.verrou.unlock()
        Gtk.main_quit()
        return False

    def close(self):  # utilisé après la désinstallation
        self.fermer()
        self.destroy()

def lancer():
    GLib.set_prgname("zestbudget")
    GLib.set_application_name("ZestBudget")
    Gtk.Window.set_default_icon_from_file(ICONE)
    css = Gtk.CssProvider()
    css.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    choix = horsligne.preparer()  # avant les échéances automatiques
    if not choix:
        sys.exit()
    fichier, ver = choix
    App(db.connect(fichier), ver)
    Gtk.main()

if __name__ == "__main__":
    lancer()
