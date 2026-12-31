"""Fenêtres de saisie : ligne simple, virement, échéance."""
from datetime import date
from gi.repository import Gtk
from echeancier import JOURS, MOIS, effective, premiere
from ui import ChampDate, Formulaire, Liste, Montant, etiquette

def noms(con, table, aucun=True):
    lignes = [(n, i) for i, n in con.execute(f"SELECT id, nom FROM {table} ORDER BY nom")]
    return [("(aucun)", None)] + lignes if aucun else lignes

SENS = [("Dépense", -1), ("Recette", 1)]

def nombre(mini, maxi, valeur):
    w = Gtk.SpinButton.new_with_range(mini, maxi, 1)
    w.set_value(valeur)
    w.set_activates_default(True)
    return w

def categorie_du_tiers(con, tiers, categorie):
    r = con.execute("SELECT categorie_id FROM tiers WHERE id=?", (tiers.data(),)).fetchone()
    if r and r[0] is not None:
        categorie.choisir(r[0])

class Form(Formulaire):
    """Champs : (clé, libellé, type, source). Types : text, money, date, combo, check."""
    def __init__(self, parent, con, titre, champs, valeurs):
        super().__init__(parent, titre)
        self.w = {}
        for cle, libelle, genre, source in champs:
            v = valeurs.get(cle)
            if genre == "text":
                w = Gtk.Entry(text=v or "", activates_default=True)
            elif genre == "money":
                w = Montant(v or 0, negatif=cle == "initial")
            elif genre == "date":
                w = ChampDate(v)
            elif genre == "check":
                w = Gtk.CheckButton(active=bool(v))
            elif isinstance(source, str):
                elements = [(n, i) for i, n in con.execute(source)]
                if cle != "compte_id":
                    elements.insert(0, ("(aucun)", None))
                w = Liste(elements, v)
            else:
                w = Liste(source, v)
            self.w[cle] = (genre, w)
            self.ligne(libelle, w)
        if "tiers_id" in self.w:
            tiers, cat = self.w["tiers_id"][1], self.w["categorie_id"][1]
            tiers.quand_change(lambda: categorie_du_tiers(con, tiers, cat))

    def values(self):
        lire = {"text": lambda w: w.get_text().strip(), "money": lambda w: w.centimes(),
                "date": lambda w: w.iso(), "check": lambda w: int(w.get_active()), "combo": lambda w: w.data()}
        return {k: lire[genre](w) for k, (genre, w) in self.w.items()}

class Destinataire:
    """Deux lignes exclusives : « Vers le compte » ou « Tiers »."""
    def __init__(self, form, comptes, tiers, v):
        self.compte = Liste(comptes, v.get("cible"))
        self.tiers = Liste(tiers, v.get("tiers_id"))
        self.case_compte = Gtk.RadioButton.new_with_label(None, "Vers le compte")
        self.case_tiers = Gtk.RadioButton.new_with_label_from_widget(self.case_compte, "Tiers")
        if v.get("transfert") or not comptes:
            self.case_tiers.set_active(True)
        form.ligne(self.case_compte, self.compte)
        form.ligne(self.case_tiers, self.tiers)
        self.case_tiers.connect("toggled", lambda _: self.activer())
        self.activer()

    def activer(self):
        self.compte.set_sensitive(not self.vers_tiers())
        self.tiers.set_sensitive(self.vers_tiers())

    def vers_tiers(self):
        return self.case_tiers.get_active()

class FormVirement(Formulaire):
    def __init__(self, parent, con, v):
        super().__init__(parent, "Virement")
        comptes = noms(con, "comptes", aucun=False)
        self.date = ChampDate(v.get("date"))
        self.source = Liste(comptes, v.get("source"))
        self.ligne("Date", self.date)
        self.ligne("Compte", self.source)
        if not v.get("cible") and len(comptes) > 1:  # proposer un autre compte
            v = {**v, "cible": next(i for _, i in comptes if i != self.source.data())}
        self.dest = Destinataire(self, comptes, noms(con, "tiers"), v)
        self.sens = Liste(SENS, v.get("sens", -1))
        self.categorie = Liste(noms(con, "categories"), v.get("categorie_id"))
        self.montant = Montant(v.get("montant", 0))
        self.libelle = Gtk.Entry(text=v.get("libelle") or "", activates_default=True)
        for texte, w in (("Sens", self.sens), ("Catégorie", self.categorie), ("Montant", self.montant),
                         ("Libellé", self.libelle)):
            self.ligne(texte, w)
        self.dest.tiers.quand_change(lambda: categorie_du_tiers(con, self.dest.tiers, self.categorie))
        self.dest.case_tiers.connect("toggled", lambda _: self.adapter())

    def adapter(self):
        for w in (self.sens, self.categorie):
            self.montrer(w, self.dest.vers_tiers())
        self.resize(520, 1)

    def values(self):
        tiers = self.dest.vers_tiers()
        return {"date": self.date.iso(), "source": self.source.data(), "transfert": int(tiers),
                "cible": None if tiers else self.dest.compte.data(),
                "tiers_id": self.dest.tiers.data() if tiers else None,
                "categorie_id": self.categorie.data() if tiers else None, "sens": self.sens.data(),
                "montant": self.montant.centimes(), "libelle": self.libelle.get_text().strip()}

class FormEcheance(Formulaire):
    """Les champs affichés dépendent du type et de la fréquence."""
    def __init__(self, parent, con, v):
        super().__init__(parent, "Modifier l'échéance" if "id" in v else "Ajouter une échéance")
        d = date.fromisoformat(v["date"]) if v.get("date") else date.today()
        f, montant = v.get("frequence", 1), v.get("montant", 0)
        jour = v.get("jour") if "id" in v else d.day
        comptes = noms(con, "comptes", aucun=False)
        sens = 0 if v.get("cible") or v.get("transfert") else (1 if montant > 0 else -1)
        self.sens = Liste(SENS + [("Virement", 0)], sens)
        self.compte = Liste(comptes, v.get("compte_id"))
        self.sens_tiers = Liste(SENS, 1 if montant > 0 else -1)
        self.tiers = Liste(noms(con, "tiers"), v.get("tiers_id"))
        self.categorie = Liste(noms(con, "categories"), v.get("categorie_id"))
        self.montant = Montant(abs(montant))
        self.libelle = Gtk.Entry(text=v.get("libelle") or "", activates_default=True)
        unite = 0 if f == 0 else -1 if f < 0 else 12 if f == 12 else 1
        self.unite = Liste([("Une seule fois", 0), ("Chaque semaine", -1), ("Chaque mois", 1),
                            ("Chaque année", 12)], unite)
        self.semaines = nombre(1, 52, -f if f < 0 else 1)
        self.nb_mois = nombre(1, 11, f if 0 < f < 12 else 1)
        self.jour_semaine = Liste([(n.capitalize(), i) for i, n in enumerate(JOURS)], d.weekday())
        self.jour = Liste([(str(i), i) for i in range(1, 31)] + [("31 ou dernier jour", 31)], jour)
        self.mois = Liste([(n.capitalize(), i + 1) for i, n in enumerate(MOIS)], d.month)
        self.debut = ChampDate(v.get("date"))
        mode = 2 if v.get("reste") else 1 if v.get("fin") else 0
        self.mode_fin = Liste([("Sans fin", 0), ("Jusqu'à une date", 1), ("Après un nombre de fois", 2)], mode)
        self.fin = ChampDate(v.get("fin"))
        self.reste = nombre(1, 999, v.get("reste") or 12)
        self.weekend = Liste([("Garder la date", 0), ("Vendredi précédent", -1), ("Lundi suivant", 1)],
                             v.get("weekend", 0))
        self.auto = Liste([("Manuelle", 0), ("Automatique à l'ouverture", 1)], v.get("auto", 1))
        self.rappel = nombre(0, 60, v.get("rappel", 0))
        self.apercu = etiquette()
        self.ligne("Type", self.sens)
        self.ligne("Compte", self.compte)
        self.dest = Destinataire(self, comptes, noms(con, "tiers"), v)
        self.texte_debut = etiquette()
        for texte, w in (("Sens", self.sens_tiers), ("Tiers", self.tiers), ("Catégorie", self.categorie),
                         ("Montant", self.montant), ("Libellé", self.libelle), ("Fréquence", self.unite),
                         ("Toutes les (semaines)", self.semaines), ("Tous les (mois)", self.nb_mois),
                         ("Jour", self.jour_semaine), ("Jour du mois", self.jour), ("Mois", self.mois),
                         (self.texte_debut, self.debut), ("Fin", self.mode_fin), ("Dernière date", self.fin),
                         ("Nombre restant", self.reste), ("Si week-end", self.weekend),
                         ("Validation", self.auto), ("Rappel (jours avant, 0 = aucun)", self.rappel),
                         ("Prochaine", self.apercu)):
            self.ligne(texte, w)
        for tiers in (self.tiers, self.dest.tiers):
            tiers.quand_change(lambda t=tiers: categorie_du_tiers(con, t, self.categorie))
        self.dest.case_tiers.connect("toggled", lambda _: self.adapter())
        for w in (self.sens, self.unite, self.mode_fin, self.jour_semaine, self.jour, self.mois,
                  self.weekend, self.debut):
            w.quand_change(self.adapter)

    def adapter(self):
        u, virement, mode = self.unite.data(), self.sens.data() == 0, self.mode_fin.data()
        vers_tiers = virement and self.dest.vers_tiers()
        for w, visible in ((self.dest.compte, virement), (self.dest.tiers, virement), (self.sens_tiers, vers_tiers),
                           (self.tiers, not virement), (self.categorie, not virement or vers_tiers),
                           (self.semaines, u == -1), (self.nb_mois, u == 1), (self.jour_semaine, u == -1),
                           (self.jour, u in (1, 12)), (self.mois, u == 12), (self.mode_fin, u != 0),
                           (self.fin, u != 0 and mode == 1), (self.reste, u != 0 and mode == 2)):
            self.montrer(w, visible)
        self.texte_debut.set_text("Date" if u == 0 else "À partir du")
        reel = date.fromisoformat(effective(self.prochaine(), self.weekend.data()))
        self.apercu.set_text(reel.strftime("%d/%m/%Y"))
        self.resize(520, 1)

    def prochaine(self):
        return premiere(self.debut.iso(), self.unite.data(), self.jour.data(), self.jour_semaine.data(),
                        self.mois.data())

    def values(self):
        u, sens, mode = self.unite.data(), self.sens.data(), self.mode_fin.data()
        virement, d = sens == 0, self.prochaine()
        transfert = virement and self.dest.vers_tiers()
        if transfert:
            sens = self.sens_tiers.data()
        entre_comptes = virement and not transfert
        return {"date": d, "compte_id": self.compte.data(),
                "cible": self.dest.compte.data() if entre_comptes else None,
                "transfert": int(transfert),
                "tiers_id": None if entre_comptes else (self.dest.tiers if transfert else self.tiers).data(),
                "categorie_id": None if entre_comptes else self.categorie.data(),
                "montant": self.montant.centimes() * (sens or -1), "libelle": self.libelle.get_text().strip(),
                "frequence": -self.semaines.get_value_as_int() if u == -1
                             else self.nb_mois.get_value_as_int() if u == 1 else u,
                "jour": self.jour.data() if u in (1, 12) else int(d[8:]),
                "fin": self.fin.iso() if u and mode == 1 else None,
                "reste": self.reste.get_value_as_int() if u and mode == 2 else None,
                "weekend": self.weekend.data(), "auto": self.auto.data(),
                "rappel": self.rappel.get_value_as_int()}
