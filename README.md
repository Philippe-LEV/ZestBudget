# ZestBudget

<img src="zestbudget.png" alt="Logo ZestBudget" width="96">

Gestion de comptes personnels pour Windows et Ubuntu. Les données restent sur votre ordinateur.

![Opérations](captures/operation.png)

## Fonctions
- Plusieurs comptes, opérations, pointage et virements
- Échéancier à validation automatique ou manuelle
- Tiers avec catégorie par défaut
- Import CSV et OFX, export CSV
- Statistiques par catégorie ou par tiers
- Sauvegardes datées et restauration
- Thème clair, foncé ou comme le système

## Aperçu
![Comptes](captures/compte.png)
![Échéancier](captures/echeancier.png)
![Tiers](captures/tiers.png)
![Catégories](captures/categories.png)

## Installation
**Windows** : installer Python et Inno Setup 6, lancer `build_windows.bat`, puis compiler `ZestBudget.iss`. L’installateur est créé dans `installateur\`.

**Ubuntu** : `./build_deb.sh`, puis `sudo apt install ./zestbudget_1.0.0_all.deb`.

**Depuis les sources** : `pip install -r requirements.txt`, puis `python main.py`.

## Données
`%APPDATA%\ZestBudget` (Windows), `~/.local/share/zestbudget` (Ubuntu).

## Informations
[Confidentialité](privacy.html) · [Conditions d’utilisation](terms.html)

## Licence
MIT, voir [LICENSE](LICENSE). Philippe LEVEQUE (ph.leveque@outlook.fr), avec l’aide de Claude AI.
