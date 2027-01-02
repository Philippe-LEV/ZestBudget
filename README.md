# ZestBudget

![ZestBudget](logo_zestbudget.png)

Gestion de comptes personnels pour Windows et Ubuntu. Les données restent sur votre ordinateur.

![Opérations](docs/captures/operation.png)
![Comptes](docs/captures/compte.png)

## Fonctions
- Plusieurs comptes, opérations, pointage et virements
- Échéancier avec dernière et prochaine date
- Import CSV et OFX, export CSV
- Statistiques par catégorie ou par tiers
- Sauvegardes datées et restauration
- Thème clair, foncé ou comme le système
- Français et anglais ; autres langues par fichier `.json` (`langues/`)

[Mode d’emploi (PDF)](ZestBudget_mode_emploi.pdf)

## Installation
**Windows** : installer Python et Inno Setup 6, lancer `build_windows.bat`, puis compiler `ZestBudget.iss`. L’installateur est créé dans `installateur\`.

**Ubuntu** : `./build_deb.sh`, puis `sudo apt install ./zestbudget_1.4.1_all.deb`.

**Depuis les sources** : `pip install -r requirements.txt`, puis `python main.py`.

## Données
`%APPDATA%\ZestBudget` (Windows), `~/.local/share/zestbudget` (Ubuntu). Le dossier de la base se change dans Paramètres. S’il est absent, vous pouvez travailler hors ligne sur une copie locale, puis la renvoyer. Évitez de l’ouvrir depuis deux ordinateurs à la fois (dossier partagé ou synchronisé).

## Licence
[MIT](LICENSE) – Philippe LEVEQUE (ph.leveque@outlook.fr), avec l’aide de Claude AI.
