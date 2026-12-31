"""Un virement = deux opérations liées par le même identifiant."""
import uuid

def lire(con, ident):
    """Champs du virement auquel appartient l'opération, ou None."""
    r = con.execute("SELECT s.virement, s.date, s.compte_id, c.compte_id, -s.montant, s.libelle "
                    "FROM operations o JOIN operations s ON s.virement=o.virement AND s.montant<0 "
                    "JOIN operations c ON c.virement=o.virement AND c.montant>0 WHERE o.id=?", (ident,)).fetchone()
    return r and dict(zip(("virement", "date", "source", "cible", "montant", "libelle"), r))

def synchroniser(con):
    """Un virement pointé d'un côté l'est des deux."""
    with con:
        con.execute("UPDATE operations SET pointe=1 WHERE virement IN "
                    "(SELECT virement FROM operations WHERE pointe=1 AND virement IS NOT NULL)")

def lire_tiers(con, ident):
    """Champs d'un virement vers (ou depuis) un tiers, ou None."""
    r = con.execute("SELECT id, date, compte_id, tiers_id, categorie_id, montant, libelle "
                    "FROM operations WHERE id=? AND transfert=1", (ident,)).fetchone()
    return r and {"id": r[0], "date": r[1], "source": r[2], "tiers_id": r[3], "categorie_id": r[4],
                  "sens": -1 if r[5] < 0 else 1, "montant": abs(r[5]), "libelle": r[6], "transfert": 1}

def enregistrer(con, v, avant=None):
    """« avant » : ce que lire ou lire_tiers a renvoyé pour le virement modifié."""
    avant = avant or {}
    cle, ident, tiers = avant.get("virement"), avant.get("id"), v.get("transfert")
    with con:
        pointe = echeance = 0
        if (cle and tiers) or (ident and not tiers):  # changement de destinataire : on remplace
            where, arg = ("virement=?", cle) if cle else ("id=?", ident)
            pointe, echeance = con.execute(f"SELECT MAX(pointe), MAX(echeance) FROM operations WHERE {where}",
                                           (arg,)).fetchone()
            con.execute(f"DELETE FROM operations WHERE {where}", (arg,))
            cle = ident = None
        if tiers:
            args = (v["date"], v["source"], v["tiers_id"], v["categorie_id"], v["sens"] * v["montant"], v["libelle"])
            if ident:
                con.execute("UPDATE operations SET date=?, compte_id=?, tiers_id=?, categorie_id=?, montant=?, "
                            "libelle=? WHERE id=?", (*args, ident))
            else:
                con.execute("INSERT INTO operations(date, compte_id, tiers_id, categorie_id, montant, libelle, "
                            "transfert, pointe, echeance) VALUES(?,?,?,?,?,?,1,?,?)", (*args, pointe, echeance))
            return
        nouveau = uuid.uuid4().hex
        for compte, montant, signe in ((v["source"], -v["montant"], "<"), (v["cible"], v["montant"], ">")):
            args = (v["date"], compte, montant, v["libelle"])
            if cle:
                con.execute(f"UPDATE operations SET date=?, compte_id=?, montant=?, libelle=? "
                            f"WHERE virement=? AND montant{signe}0", (*args, cle))
            else:
                con.execute("INSERT INTO operations(date, compte_id, montant, libelle, virement, pointe, echeance) "
                            "VALUES(?,?,?,?,?,?,?)", (*args, nouveau, pointe, echeance))
