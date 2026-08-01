# Scout — Architecture technique v0.1

## 1. Décision d'architecture

Scout reste une application locale Python avec interface Streamlit pour les prochaines versions. Le moteur métier est séparé de l'interface afin de permettre une migration future vers une autre interface sans réécrire les calculs.

## 2. Couches

### 2.1 Domaine (`core`)

Contient les règles métier pures :

- entités ;
- objets valeur ;
- calcul du coût complet ;
- scoring ;
- recommandations ;
- validation des contraintes ;
- niveaux de confiance.

Cette couche ne dépend ni de Streamlit, ni de SQLite, ni d'Internet.

### 2.2 Application (`acquisition`, futurs modules)

Orchestre les cas d'usage :

- créer une annonce ;
- rattacher une annonce à un véhicule ;
- lancer une analyse ;
- enregistrer une visite ;
- comparer des véhicules ;
- exporter un dossier.

### 2.3 Infrastructure

Implémente les accès externes :

- SQLite et SQLAlchemy ;
- import CSV/RSS ;
- lecture de pages publiques autorisées ;
- sauvegardes ;
- notifications ;
- fichiers de configuration.

### 2.4 Interface

Streamlit affiche les données et collecte les entrées. Aucun calcul métier important ne doit rester dans `app.py`.

## 3. Arborescence cible

```text
scout/
├── pyproject.toml
├── src/scout/
│   ├── core/
│   │   ├── entities.py
│   │   ├── value_objects.py
│   │   ├── scoring.py
│   │   ├── costing.py
│   │   ├── recommendations.py
│   │   └── confidence.py
│   ├── acquisition/
│   │   ├── services.py
│   │   ├── commands.py
│   │   ├── queries.py
│   │   └── dto.py
│   ├── infrastructure/
│   │   ├── database/
│   │   ├── importers/
│   │   ├── exporters/
│   │   ├── backup/
│   │   └── notifications/
│   ├── ui/
│   │   ├── app.py
│   │   ├── pages/
│   │   └── components/
│   └── config.py
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
└── migrations/
```

## 4. Règles de dépendance

1. `core` ne dépend d'aucune autre couche.
2. `acquisition` peut dépendre de `core`.
3. `infrastructure` implémente des interfaces définies par l'application ou le domaine.
4. `ui` appelle l'application ; elle ne lit pas directement la base.
5. Les connecteurs externes n'écrivent jamais directement dans les tables sans validation.

## 5. Modèle d'exécution

- lancement manuel par double-clic ;
- vérification ponctuelle des sources au démarrage ou sur demande ;
- aucun besoin de service permanent ;
- base locale SQLite ;
- sauvegarde automatique avant migration et après import massif.

## 6. Configuration

Un fichier local `config.toml` contiendra :

- budget cible ;
- seuil d'alerte ;
- coûts forfaitaires ;
- rayon ou France entière ;
- préférences véhicule ;
- sources actives ;
- adresse e-mail éventuelle.

Aucune donnée sensible ne doit être codée dans le code.

## 7. Scoring explicable

Le score est composé de sous-scores visibles :

- valeur économique ;
- compatibilité projet ;
- risque technique ;
- qualité des données ;
- logistique ;
- potentiel de revente.

Chaque sous-score conserve :

- la valeur brute ;
- la pondération ;
- la justification ;
- la confiance ;
- les données manquantes.

Le score final n'est jamais affiché seul.

## 8. Confiance

Trois niveaux : élevée, moyenne, faible.

La confiance dépend notamment de :

- présence du VIN ;
- PTAC et charge utile vérifiés ;
- historique d'entretien ;
- photos suffisantes ;
- valeur de marché issue de comparables ;
- coût de réparation documenté.

Une note élevée avec confiance faible doit être signalée comme dossier à vérifier, pas comme achat recommandé.

## 9. Données et migrations

- SQLAlchemy comme couche d'accès ;
- migrations versionnées ;
- sauvegarde de `scout.db` avant chaque migration ;
- migrations idempotentes autant que possible ;
- journal de migration lisible par l'utilisateur.

## 10. Tests

### Unitaires

- coût complet ;
- score par critère ;
- gestion des données manquantes ;
- calcul du plafond de négociation ;
- niveau de confiance.

### Intégration

- création d'un dossier ;
- import CSV ;
- déduplication ;
- sauvegarde/restauration ;
- migration de base.

### Non-régression

Un jeu fixe d'annonces doit produire des résultats attendus version par version.

## 11. Sauvegardes

- sauvegarde manuelle depuis l'interface ;
- sauvegarde automatique horodatée avant mise à jour ;
- conservation des 10 dernières sauvegardes ;
- restauration depuis l'interface avec confirmation.

## 12. Connecteurs

Chaque source est un plugin indépendant avec :

- nom ;
- type d'accès ;
- fréquence raisonnable ;
- règles d'utilisation ;
- parseur ;
- tests sur exemples enregistrés ;
- statut fonctionnel.

Un connecteur défaillant ne doit jamais bloquer les autres.

## 13. Sécurité et confidentialité

- données stockées localement par défaut ;
- pas d'envoi vers un service tiers sans action explicite ;
- liens et pièces jointes considérés comme non fiables ;
- aucune exécution de contenu téléchargé ;
- journal des imports et erreurs.

## 14. Mises à jour

À court terme : paquet ZIP versionné avec script de migration et sauvegarde automatique.

À moyen terme : installateur Windows et système de mise à jour contrôlée.

Chaque version doit fournir :

- numéro de version ;
- notes de version ;
- migrations ;
- procédure de retour arrière ;
- tests validés.

## 15. Décisions différées

- passage à PostgreSQL ;
- interface React/FastAPI ;
- synchronisation cloud ;
- application mobile ;
- IA hébergée ;
- multi-utilisateur.

Ces choix ne sont justifiés que si le logiciel dépasse l'usage local personnel.
