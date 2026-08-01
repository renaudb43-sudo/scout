# Scout — Assistant d'acquisition V1.2

Logiciel local Windows pour analyser des véhicules, camions-laboratoires et équipements.

## Installation
Pré-requis : Python 3.10+ et un environnement virtuel.

Installation manuelle :

1. Créez et activez un environnement virtuel :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Installez les dépendances :

```powershell
pip install -r requirements.txt
```

Ou utilisez `INSTALLER_SCOUT.bat` qui automatise ces étapes sur Windows.

## Nouveautés V1.2
- fiche détaillée par dossier ;
- modification complète des annonces ;
- historique et graphique des prix ;
- journal de visite et recalcul du score ;
- plafond de négociation indicatif ;
- sauvegardes locales de la base ;
- export CSV ;
- migration automatique de l'ancienne base.

## Données
La base se trouve dans `data/scout.db`. Les sauvegardes sont dans `data/backups`.

Vous pouvez surcharger la base via la variable d'environnement `SCOUT_DB_URL` (ex. `sqlite:///C:/path/to/db`).

## Limites
Le score est une aide au tri, pas une expertise mécanique, réglementaire ou financière.

Lancer l'application :

```powershell
streamlit run app.py
```

Lancer les tests :

```powershell
python -m pytest
```

Architecture (brève) :
- `app.py` : interface Streamlit (UI)
- `scout/` : couche d'intégration (DB, ingestion, alerts, UI glue)
- `scout_core/` : noyau métier indépendant (modèles et moteur de scoring)
- `data/` : base SQLite et sauvegardes
- `tests/` : tests unitaires

Voir `docs/` pour le modèle de données et la documentation produit.

Logging
-------

Scout utilise le module standard `logging` avec une configuration centralisée. Vous pouvez contrôler le comportement via ces variables d'environnement :

- `SCOUT_LOG_LEVEL` : niveau global (par ex. `INFO`, `WARNING`, `ERROR`). Valeur par défaut : `INFO`.
- `SCOUT_LOG_JSON` : si `true`, active un handler console supplémentaire qui émet des logs au format JSON (utile pour ingestion par un collecteur). Valeur par défaut : `false`.
- `SCOUT_LOG_FILE` : chemin du fichier de logs (par défaut `data/scout.log`).
- `SCOUT_LOG_MAX_BYTES` : taille maximale avant rotation (en octets). Valeur par défaut : `10485760` (10 MB).
- `SCOUT_LOG_BACKUP_COUNT` : nombre de fichiers de sauvegarde conservés après rotation. Valeur par défaut : `7`.

La configuration est appliquée automatiquement par `app.py` au démarrage. Le système fournit :
- un handler console lisible par un humain ;
- un handler JSON optionnel (activez `SCOUT_LOG_JSON=true`) ;
- un handler de fichier avec rotation (`RotatingFileHandler`).

Exemples :

```powershell
# logs humains uniquement (par défaut)
streamlit run app.py

# activer JSON console et niveau DEBUG
$env:SCOUT_LOG_JSON = 'true'
$env:SCOUT_LOG_LEVEL = 'DEBUG'
streamlit run app.py

# écrire les logs dans un fichier personnalisé
$env:SCOUT_LOG_FILE = 'C:\temp\scout.log'
streamlit run app.py
```
