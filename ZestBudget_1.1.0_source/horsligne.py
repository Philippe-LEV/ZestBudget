"""Mode hors ligne : copie locale de la base, utilisée quand son dossier est absent."""
import hashlib, json
from datetime import datetime
import db, verrou

def dossier():
    d = db.data_dir() / "hors-ligne"
    d.mkdir(exist_ok=True)
    return d

def copie():
    return dossier() / db.NOM

def lire_etat():
    try:
        return json.loads((dossier() / "etat.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def ecrire_etat(etat):
    (dossier() / "etat.json").write_text(json.dumps(etat), encoding="utf-8")

def empreinte(con):
    """Résume les données saisies (pas les réglages) pour savoir si une base a changé."""
    h = hashlib.sha256()
    for table in ("comptes", "categories", "tiers", "operations", "echeances"):
        h.update(repr(con.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()).encode())
    return h.hexdigest()

def archiver():
    """Met de côté la copie locale, sans rien effacer."""
    if copie().exists():
        copie().replace(dossier() / f"zestbudget-hors-ligne-{datetime.now():%Y-%m-%d_%H-%M-%S}.db")

def memoriser(con):
    """Rafraîchit la copie locale d'une base placée hors du dossier par défaut."""
    base = db.dossier_base()
    if base == db.data_dir():
        return
    try:
        if lire_etat().get("hors_ligne"):  # saisies jamais renvoyées : les garder
            archiver()
        db.copier(con, dossier(), garder=False)
        ecrire_etat({"dossier": str(base), "empreinte": empreinte(con), "hors_ligne": False})
    except (OSError, db.sqlite3.Error):
        pass  # la copie précédente reste en place

def disponible(base):
    try:
        return (base / db.NOM).is_file() and db.valide(base / db.NOM)
    except OSError:
        return False

def synchroniser(base):
    """Au retour du dossier, propose d'y renvoyer les saisies hors ligne. False : quitter."""
    etat = lire_etat()
    if not etat.get("hors_ligne") or etat.get("dossier") != str(base) or not copie().is_file():
        return True
    try:
        local = db.connect(copie())
        try:
            distant = db.connect(base / db.NOM)
            try:
                ici, la_bas = empreinte(local), empreinte(distant)
            finally:
                distant.close()
            choix = None
            if ici not in (etat["empreinte"], la_bas):
                texte = "Vous avez des saisies faites hors ligne.\n\n"
                if la_bas != etat["empreinte"]:
                    texte += ("ATTENTION : la base du disque a aussi été modifiée. Les deux ne peuvent pas "
                              "être fusionnées : choisissez celle à garder.")
                else:
                    texte += "La base du disque n'a pas changé : vous pouvez les envoyer."
                texte += f"\n\nL'autre est conservée (disque : {base}, hors ligne : {dossier()})."
                choix = verrou.question(texte, "Envoyer mes saisies hors ligne", "Garder la base du disque", "Quitter")
                if choix is None:
                    return False
                if choix == 0:
                    db.copier(local, base)
        finally:
            local.close()
        if choix == 1:
            archiver()
        ecrire_etat(dict(etat, hors_ligne=False))
        return True
    except (OSError, db.sqlite3.Error) as e:
        verrou.question(f"Synchronisation impossible : {e}\n\nVos saisies hors ligne sont conservées.", "Fermer")
        return False

def preparer():
    """Choisit la base à ouvrir : (fichier, verrou), ou None pour quitter."""
    while True:
        base = db.dossier_base()
        if base == db.data_dir() or disponible(base):
            pris = verrou.prendre(base)
            if not pris:
                return None
            if base != db.data_dir() and not synchroniser(base):
                pris.unlock()
                return None
            return base / db.NOM, pris
        etat = lire_etat()
        choix = ["Réessayer", "Utiliser le dossier par défaut", "Quitter"]
        texte = f"Base de données introuvable ou illisible dans :\n{base}\n\nBranchez le disque, puis réessayez."
        if copie().is_file() and etat.get("dossier") == str(base):
            choix.insert(1, "Travailler hors ligne")
            texte += " Vous pouvez aussi travailler sur la copie locale."
        i = verrou.question(texte + "\nLe dossier par défaut peut contenir des données plus anciennes.", *choix)
        if i is None:
            return None
        if choix[i] == "Travailler hors ligne":
            pris = verrou.prendre(dossier())
            if not pris:
                return None
            ecrire_etat(dict(etat, hors_ligne=True))
            return copie(), pris
        if choix[i] == "Utiliser le dossier par défaut":
            db.choisir_base(db.data_dir())
