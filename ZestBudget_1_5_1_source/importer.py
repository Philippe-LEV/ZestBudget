"""Lecture des relevés bancaires CSV et OFX, et ajout sans doublons."""
import csv, io, re
import langue
from collections import defaultdict
from datetime import datetime

def montant(t):
    t = re.sub(r"[^\d,.+-]", "", t or "")
    if not t:
        return 0
    if "," in t and "." in t:  # le dernier séparateur est la décimale
        t = t.replace("." if t.rfind(",") > t.rfind(".") else ",", "")
    return round(float(t.replace(",", ".")) * 100)

def date(t):
    for f in (langue.date_courte(), langue.date_courte().replace("%Y", "%y"), "%Y-%m-%d", "%d-%m-%Y", "%Y%m%d"):
        try:
            return datetime.strptime(t.strip(), f).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"Date non reconnue : {t}")

def lire(path):
    """Renvoie une liste de (date, centimes, libellé)."""
    raw = open(path, "rb").read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    if "<STMTTRN>" in text:
        ops = []
        for bloc in re.findall(r"<STMTTRN>(.*?)(?=</STMTTRN>|<STMTTRN>|</BANKTRANLIST>|$)", text, re.S):
            f = {k: v.strip() for k, v in re.findall(r"<(\w+)>([^<\r\n]+)", bloc)}
            libelle = " ".join(x for x in (f.get("NAME"), f.get("MEMO")) if x)
            ops.append((date(f["DTPOSTED"][:8]), montant(f["TRNAMT"]), libelle))
        return ops
    lines = text.splitlines()
    for start, line in enumerate(lines):
        low = line.lower()
        if "date" in low and any(m in low for m in ("montant", "débit", "debit")):
            break
    else:
        raise ValueError("En-têtes introuvables (Date et Montant ou Débit/Crédit).")
    sep = max(";\t,", key=lines[start].count)
    rows = csv.reader(io.StringIO("\n".join(lines[start:])), delimiter=sep)
    head = [h.strip().lower() for h in next(rows)]
    def col(*names):
        return next((i for n in names for i, h in enumerate(head) if n in h), None)
    d, lib, m = col("date"), col("libell", "label", "description"), col("montant")
    deb, cre = col("débit", "debit"), col("crédit", "credit")
    ops = []
    for r in rows:
        get = lambda i: r[i].strip() if i is not None and i < len(r) else ""
        if not get(d) or not (get(m) or get(deb) or get(cre)):
            continue
        value = montant(get(m)) if get(m) else abs(montant(get(cre))) - abs(montant(get(deb)))
        ops.append((date(get(d)), value, get(lib)))
    return ops

def ajouter(con, compte, ops):
    """Ajoute les opérations absentes du compte ; renvoie leur nombre."""
    connus = defaultdict(list)  # opérations existantes, les pointées servies en premier
    for ident, pointe, *cle in con.execute("SELECT id, pointe, date, montant, libelle FROM operations "
                                           "WHERE compte_id=? ORDER BY pointe", (compte,)):
        connus[tuple(cle)].append((ident, pointe))
    tiers = con.execute("SELECT id, nom, categorie_id FROM tiers").fetchall()
    n = 0
    with con:
        for op in ops:
            if connus[op]:
                ident, pointe = connus[op].pop()
                if not pointe:
                    con.execute("UPDATE operations SET pointe=1 WHERE id=?", (ident,))
                continue
            t = next((t for t in tiers if re.search(rf"(?<!\w){re.escape(t[1])}(?!\w)", op[2], re.I)), None)
            con.execute("INSERT INTO operations(compte_id, date, montant, libelle, tiers_id, categorie_id, pointe) "
                        "VALUES(?,?,?,?,?,?,1)", (compte, *op, t and t[0], t and t[2]))
            n += 1
    return n
