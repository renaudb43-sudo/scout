# Migration de Scout V1.2 vers l'architecture cible

## Principe

Ne pas réécrire toute l'application en une fois. Extraire progressivement les règles métier de `app.py` et des modules actuels.

## Étape 1 — Gel fonctionnel

- conserver Scout V1.2 comme version de secours ;
- créer une copie de la base ;
- fixer un jeu d'annonces de test ;
- noter les scores actuels.

## Étape 2 — Extraction du scoring

- déplacer tous les calculs vers `core/scoring.py` ;
- retourner un objet détaillé, pas seulement un entier ;
- ajouter les justifications et la confiance ;
- conserver une compatibilité temporaire avec l'interface actuelle.

## Étape 3 — Repositories

- remplacer les appels directs à SQLAlchemy dans l'interface par des services ;
- créer `ListingRepository`, `VehicleRepository`, `AnalysisRepository` ;
- tester la création et la lecture.

## Étape 4 — Nouvelle structure de données

- ajouter les nouvelles tables sans supprimer les anciennes ;
- migrer les données existantes ;
- vérifier les comptes ;
- basculer l'interface ;
- supprimer les anciennes colonnes uniquement dans une version ultérieure.

## Étape 5 — Découpage des pages

- tableau de bord ;
- annonces ;
- véhicules ;
- analyses ;
- visites ;
- paramètres ;
- sauvegardes.

## Critères de réussite

- anciennes annonces visibles ;
- nombre d'enregistrements identique ;
- sauvegarde créée ;
- import CSV toujours fonctionnel ;
- score explicable ;
- retour arrière possible.
