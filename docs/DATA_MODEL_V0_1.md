# Scout — Modèle de données v0.1

## 1. Entités prioritaires

### Project

- id
- name
- status
- target_budget_min
- target_budget_max
- exceptional_budget_max
- description
- created_at
- updated_at

### Listing

Représente une publication commerciale, pas le bien réel.

- id
- source
- source_reference
- url
- title
- description
- asking_price
- currency
- location
- published_at
- first_seen_at
- last_seen_at
- status
- raw_payload
- fingerprint

### Vehicle

- id
- make
- model
- variant
- year
- engine
- fuel
- gearbox
- mileage_km
- vin
- registration
- critair
- ptac_kg
- empty_weight_kg
- payload_kg
- volume_m3
- internal_length_mm
- internal_width_mm
- internal_height_mm

### ListingVehicle

Table de liaison permettant plusieurs annonces successives pour un même véhicule.

### Analysis

- id
- vehicle_id
- listing_id
- engine_version
- score_total
- confidence_level
- market_value_estimate
- complete_cost_estimate
- negotiation_ceiling
- recommendation
- rationale_json
- missing_data_json
- created_at

### PriceObservation

- id
- listing_id
- observed_price
- observed_at

### Visit

- id
- vehicle_id
- visit_date
- location
- test_drive
- mechanical_rating
- body_rating
- interior_rating
- corrosion_notes
- repair_estimate
- notes
- decision

### Negotiation

- id
- vehicle_id
- date
- seller_price
- offered_price
- seller_response
- outcome
- notes

### Decision

- id
- project_id
- vehicle_id
- decision_type
- reason_codes
- free_text
- created_at

### Equipment

- id
- name
- category
- brand
- model
- purchase_price
- weight_kg
- power_w
- voltage_v
- phase_count
- water_need
- drainage_need
- dimensions

### Layout

- id
- project_id
- vehicle_id
- version
- total_equipment_weight
- remaining_payload
- total_power
- data_json

### BudgetLine

- id
- project_id
- category
- label
- planned_amount
- estimated_amount
- actual_amount
- confidence_level

### AuditEvent

- id
- event_type
- entity_type
- entity_id
- payload_json
- created_at

## 2. Contraintes majeures

- `Listing.url` peut changer ; le fingerprint et la référence source servent à dédupliquer.
- un véhicule peut avoir plusieurs annonces ;
- une analyse est immuable après création ; une nouvelle analyse crée une nouvelle ligne ;
- les observations de prix sont append-only ;
- le VIN, lorsqu'il est connu, devient l'identifiant de rapprochement principal ;
- les décisions ne sont pas supprimées lors d'un changement de statut.

## 3. Données obligatoires minimales

Pour créer une annonce : titre, source ou URL, prix facultatif.

Pour produire une recommandation de confiance moyenne : prix, kilométrage, année, PTAC ou charge utile, localisation.

Pour une confiance élevée : VIN ou identification forte, documents, données de poids, historique d'entretien et estimation du marché.
