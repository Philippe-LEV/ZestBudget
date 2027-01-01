"""Échéances. frequence : 0 une fois, -N toutes les N semaines, N tous les N mois (12 = chaque année).
« date » est la prochaine date théorique ; le décalage du week-end n'est appliqué qu'à l'opération."""
import uuid
from calendar import monthrange
from datetime import date, timedelta

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]

def _jour_du_mois(annee, mois, jour):
    return date(annee, mois, min(jour, monthrange(annee, mois)[1]))

def premiere(debut, frequence, jour, jour_semaine=0, mois=1):
    """Première date théorique à partir de « debut » (jour_semaine : 0 = lundi)."""
    d = date.fromisoformat(debut)
    if frequence == 0:
        return debut
    if frequence < 0:
        return (d + timedelta(days=(jour_semaine - d.weekday()) % 7)).isoformat()
    if frequence == 12:
        r = _jour_du_mois(d.year, mois, jour)
        return (r if r >= d else _jour_du_mois(d.year + 1, mois, jour)).isoformat()
    r = _jour_du_mois(d.year, d.month, jour)
    if r < d:
        a, m = divmod(d.year * 12 + d.month, 12)
        r = _jour_du_mois(a, m + 1, jour)
    return r.isoformat()

def suivante(d, frequence, jour):
    d = date.fromisoformat(d)
    if frequence < 0:
        return (d + timedelta(weeks=-frequence)).isoformat()
    a, m = divmod(d.year * 12 + d.month - 1 + frequence, 12)
    return _jour_du_mois(a, m + 1, jour).isoformat()

def effective(d, weekend):
    """weekend : 0 garder, -1 vendredi précédent, 1 lundi suivant."""
    d = date.fromisoformat(d)
    if weekend and d.weekday() >= 5:
        d += timedelta(days=(7 - d.weekday()) if weekend > 0 else (4 - d.weekday()))
    return d.isoformat()

def _valider(con, ident):
    d, compte, cible, tiers, cat, montant, libelle, freq, jour, fin, reste, weekend, transfert, paiement = con.execute(
        "SELECT date, compte_id, cible, tiers_id, categorie_id, montant, libelle, frequence, jour, "
        "fin, reste, weekend, transfert, paiement FROM echeances WHERE id=?", (ident,)).fetchone()
    jour_reel = effective(d, weekend)
    if cible is None:
        con.execute("INSERT INTO operations(date, compte_id, tiers_id, categorie_id, montant, libelle, transfert, paiement, echeance) "
                    "VALUES(?,?,?,?,?,?,?,?,1)", (jour_reel, compte, tiers, cat, montant, libelle, transfert, paiement))
    else:
        cle = uuid.uuid4().hex
        for c, m in ((compte, -abs(montant)), (cible, abs(montant))):
            con.execute("INSERT INTO operations(date, compte_id, montant, libelle, virement, echeance) VALUES(?,?,?,?,?,1)",
                        (jour_reel, c, m, libelle, cle))
    apres = suivante(d, freq, jour) if freq else None
    if not freq or reste == 1 or (fin and apres > fin):
        con.execute("DELETE FROM echeances WHERE id=?", (ident,))
    else:
        con.execute("UPDATE echeances SET date=?, reste=?, dernier=? WHERE id=?",
                    (apres, reste - 1 if reste else None, jour_reel, ident))
    return jour_reel, compte, cible, tiers, libelle, montant

def valider(con, ident):
    """Crée l'opération (ou le virement), puis avance ou supprime l'échéance."""
    with con:
        _valider(con, ident)

def rattraper(con, aujourdhui=None):
    """Enregistre toutes les échéances automatiques arrivées ; renvoie leur détail :
    (date, compte, cible, tiers, libellé, montant), de la plus ancienne à la plus récente."""
    aujourdhui = aujourdhui or date.today().isoformat()
    ajoutees = []
    with con:
        for (ident,) in con.execute("SELECT id FROM echeances WHERE auto=1").fetchall():
            while True:
                r = con.execute("SELECT date, weekend FROM echeances WHERE id=?", (ident,)).fetchone()
                if not r or effective(*r) > aujourdhui:
                    break
                ajoutees.append(_valider(con, ident))
    return sorted(ajoutees, key=lambda a: a[0])

def a_signaler(con, aujourdhui=None):
    """Échéances manuelles arrivées ou en période de rappel : (id, compte, cible, libellé, date)."""
    auj = date.fromisoformat(aujourdhui) if aujourdhui else date.today()
    res = []
    for ident, compte, cible, libelle, d, weekend, rappel, auto in con.execute(
            "SELECT id, compte_id, cible, libelle, date, weekend, rappel, auto FROM echeances ORDER BY date").fetchall():
        reel = effective(d, weekend)
        limite = (auj + timedelta(days=rappel)).isoformat()
        if reel <= limite and (not auto or reel > auj.isoformat() and rappel):
            res.append((ident, compte, cible, libelle, reel))
    return res

def description(frequence):
    if frequence == 0:
        return "Une seule fois"
    if frequence == -1:
        return "Chaque semaine"
    if frequence < 0:
        return f"Toutes les {-frequence} semaines"
    return {1: "Chaque mois", 12: "Chaque année"}.get(frequence, f"Tous les {frequence} mois")
