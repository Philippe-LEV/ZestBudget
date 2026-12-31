import os, sqlite3, sys
from pathlib import Path

def data_dir():
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
        d = base / "ZestBudget"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
        d = base / "zestbudget"
    d.mkdir(parents=True, exist_ok=True)
    return d

SCHEMA = """
CREATE TABLE IF NOT EXISTS parametres(cle TEXT PRIMARY KEY, valeur TEXT);
CREATE TABLE IF NOT EXISTS echeances(id INTEGER PRIMARY KEY, date TEXT NOT NULL,
  compte_id INTEGER NOT NULL REFERENCES comptes ON DELETE RESTRICT,
  tiers_id INTEGER REFERENCES tiers ON DELETE SET NULL,
  categorie_id INTEGER REFERENCES categories ON DELETE SET NULL,
  montant INTEGER NOT NULL, libelle TEXT NOT NULL DEFAULT '', frequence INTEGER NOT NULL DEFAULT 1,
  jour INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS comptes(id INTEGER PRIMARY KEY, nom TEXT NOT NULL UNIQUE, initial INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY, nom TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS tiers(id INTEGER PRIMARY KEY, nom TEXT NOT NULL UNIQUE,
  categorie_id INTEGER REFERENCES categories ON DELETE SET NULL);
CREATE TABLE IF NOT EXISTS operations(id INTEGER PRIMARY KEY, date TEXT NOT NULL,
  compte_id INTEGER NOT NULL REFERENCES comptes ON DELETE RESTRICT,
  tiers_id INTEGER REFERENCES tiers ON DELETE SET NULL,
  categorie_id INTEGER REFERENCES categories ON DELETE SET NULL,
  montant INTEGER NOT NULL, libelle TEXT NOT NULL DEFAULT '', pointe INTEGER NOT NULL DEFAULT 0);
"""

# colonnes de l'échéancier ajoutées en 0.8.0
NOUVELLES = (("cible", "INTEGER REFERENCES comptes ON DELETE RESTRICT"), ("fin", "TEXT"), ("reste", "INTEGER"),
             ("weekend", "INTEGER NOT NULL DEFAULT 0"), ("auto", "INTEGER NOT NULL DEFAULT 0"),
             ("rappel", "INTEGER NOT NULL DEFAULT 0"),
             ("dernier", "TEXT"),  # date de la dernière opération enregistrée
             ("transfert", "INTEGER NOT NULL DEFAULT 0"))  # virement vers un tiers

def connect(path=None):
    path = Path(path or data_dir() / "zestbudget.db")
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys=ON")
    new = not con.execute("SELECT 1 FROM sqlite_master WHERE name='comptes'").fetchone()
    connues = [c[1] for c in con.execute("PRAGMA table_info(echeances)")]
    copie = path.with_name("zestbudget-avant-0.8.0.db")
    if not new and "cible" not in connues and not copie.exists():  # copie de sécurité
        dest = sqlite3.connect(copie)
        con.backup(dest)
        dest.close()
    con.executescript(SCHEMA)
    connues = [c[1] for c in con.execute("PRAGMA table_info(echeances)")]
    for nom, definition in NOUVELLES:
        if nom not in connues:
            con.execute(f"ALTER TABLE echeances ADD COLUMN {nom} {definition}")
    if "virement" not in [c[1] for c in con.execute("PRAGMA table_info(operations)")]:
        con.execute("ALTER TABLE operations ADD COLUMN virement TEXT")  # bases d'avant la 0.6.0
    if "echeance" not in [c[1] for c in con.execute("PRAGMA table_info(operations)")]:
        con.execute("ALTER TABLE operations ADD COLUMN echeance INTEGER NOT NULL DEFAULT 0")
    if "transfert" not in [c[1] for c in con.execute("PRAGMA table_info(operations)")]:
        con.execute("ALTER TABLE operations ADD COLUMN transfert INTEGER NOT NULL DEFAULT 0")
    if new:  # données de départ, au premier lancement seulement
        with con:
            con.execute("INSERT INTO comptes(nom) VALUES('Compte courant')")
            for c in ("Alimentation", "Carburant", "Restaurant", "Voyage", "Logement", "Salaire", "Loisirs", "Santé"):
                con.execute("INSERT INTO categories(nom) VALUES(?)", (c,))
            for t, c in (("Auchan", "Alimentation"), ("Total", "Carburant")):
                con.execute("INSERT INTO tiers(nom, categorie_id) SELECT ?, id FROM categories WHERE nom=?", (t, c))
    return con
