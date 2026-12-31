"""Petits composants GTK communs."""
from datetime import date
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

def message(parent, texte, type_=Gtk.MessageType.INFO, boutons=("OK",)):
    """Renvoie le numéro du bouton choisi, ou -1 si la fenêtre est fermée."""
    d = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=type_, text="ZestBudget")
    d.format_secondary_text(texte)
    for i, b in enumerate(boutons):
        d.add_button(b, i)
    r = d.run()
    d.destroy()
    return r if r >= 0 else -1

def avertir(parent, texte):
    message(parent, texte, Gtk.MessageType.WARNING)

def confirmer(parent, texte):
    return message(parent, texte, Gtk.MessageType.QUESTION, ("Non", "Oui")) == 1

def bouton(texte, action):
    b = Gtk.Button(label=texte)
    b.connect("clicked", lambda _: action())
    return b

def etiquette(texte=""):
    return Gtk.Label(label=texte, xalign=0)

def boite(*widgets, vertical=False, espace=6):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=espace)
    for w in widgets:
        b.pack_start(w, False, False, 0)
    return b

def defilant(w):
    s = Gtk.ScrolledWindow()
    s.add(w)
    return s

def choisir(parent, titre, action, dossier=None, nom=None, filtre=None):
    """action : "ouvrir", "enregistrer" ou "dossier". Renvoie un chemin ou None."""
    a = {"ouvrir": Gtk.FileChooserAction.OPEN, "enregistrer": Gtk.FileChooserAction.SAVE,
         "dossier": Gtk.FileChooserAction.SELECT_FOLDER}[action]
    d = Gtk.FileChooserDialog(title=titre, transient_for=parent, modal=True, action=a)
    d.add_buttons("Annuler", Gtk.ResponseType.CANCEL,
                  "Enregistrer" if action == "enregistrer" else "Ouvrir", Gtk.ResponseType.OK)
    if dossier:
        d.set_current_folder(str(dossier))
    if nom:
        d.set_current_name(nom)
        d.set_do_overwrite_confirmation(True)
    if filtre:
        f = Gtk.FileFilter()
        f.set_name(filtre[0])
        for motif in filtre[1]:
            f.add_pattern(motif)
        d.add_filter(f)
    chemin = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
    d.destroy()
    return chemin

class Liste(Gtk.ComboBoxText):
    """Liste déroulante : couples (nom, donnée)."""
    def __init__(self, elements, valeur=None):
        super().__init__()
        self.donnees = [d for _, d in elements]
        for nom, _ in elements:
            self.append_text(str(nom))
        self.choisir(valeur)

    def choisir(self, valeur):
        if self.donnees:
            self.set_active(self.donnees.index(valeur) if valeur in self.donnees else 0)

    def data(self):
        i = self.get_active()
        return self.donnees[i] if i >= 0 else None

    def quand_change(self, f):
        self.connect("changed", lambda _: f())

class Montant(Gtk.Entry):
    """Montant en euros ; accepte le point comme la virgule."""
    def __init__(self, centimes=0, negatif=False):
        super().__init__(xalign=1, activates_default=True)
        self.negatif = negatif
        self.set_text(f"{centimes / 100:.2f}".replace(".", ","))

    def centimes(self):
        t = "".join(self.get_text().replace("€", "").split()).replace(",", ".")
        try:
            c = round(float(t) * 100)
        except (ValueError, OverflowError):
            return 0
        return c if abs(c) <= 10**11 and (c >= 0 or self.negatif) else 0

class ChampDate(Gtk.Box):
    """Saisie jj/mm/aaaa avec calendrier."""
    def __init__(self, iso=None):
        super().__init__(spacing=4)
        self.valeur = date.fromisoformat(iso) if iso else date.today()
        self.entree = Gtk.Entry(activates_default=True)
        self.cal = Gtk.Calendar()
        self.pop = Gtk.Popover()
        self.pop.add(self.cal)
        self.cal.show()
        b = Gtk.MenuButton(popover=self.pop)
        for enfant in b.get_children():  # flèche par défaut
            b.remove(enfant)
        b.add(Gtk.Image.new_from_icon_name("x-office-calendar-symbolic", Gtk.IconSize.BUTTON))
        self.pack_start(self.entree, True, True, 0)
        self.pack_start(b, False, False, 0)
        self.fonctions = []
        self.afficher()
        b.connect("toggled", self.ouvrir)
        self.cal.connect("day-selected-double-click", lambda _: self.prendre())
        self.cal.connect("button-release-event", lambda *_: GLib.idle_add(self.lire_cal) and False)
        self.entree.connect("changed", lambda _: self.saisir())

    def afficher(self):
        self.entree.set_text(self.valeur.strftime("%d/%m/%Y"))

    def ouvrir(self, b):
        if b.get_active():
            self.cal.select_month(self.valeur.month - 1, self.valeur.year)
            self.cal.select_day(self.valeur.day)

    def lire_cal(self):
        a, m, j = self.cal.get_date()
        self.valeur = date(a, m + 1, j)
        self.afficher()
        return False

    def prendre(self):
        self.lire_cal()
        self.pop.popdown()

    def saisir(self):
        try:
            j, m, a = (int(x) for x in self.entree.get_text().split("/"))
            if a < 1900:
                return
            self.valeur = date(a, m, j)
        except ValueError:
            return  # saisie en cours : garder la dernière date valide
        for f in self.fonctions:
            f()

    def iso(self):
        return self.valeur.isoformat()

    def quand_change(self, f):
        self.fonctions.append(f)

class Formulaire(Gtk.Dialog):
    def __init__(self, parent, titre):
        super().__init__(title=titre, transient_for=parent, modal=True)
        self.set_default_size(520, -1)
        self.add_buttons("Annuler", Gtk.ResponseType.CANCEL, "OK", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.grille = Gtk.Grid(row_spacing=8, column_spacing=12, margin=12)
        self.get_content_area().add(self.grille)
        self.n = 0
        self.libelles = {}

    def ligne(self, libelle, w):
        l = etiquette(libelle) if isinstance(libelle, str) else libelle
        w.set_hexpand(True)
        self.grille.attach(l, 0, self.n, 1, 1)
        self.grille.attach(w, 1, self.n, 1, 1)
        self.libelles[w] = l
        self.n += 1

    def montrer(self, w, visible):
        for x in (w, self.libelles[w]):
            x.set_visible(visible)

    def valide(self):
        self.show_all()
        self.adapter()
        return self.run() == Gtk.ResponseType.OK

    def adapter(self):
        pass
