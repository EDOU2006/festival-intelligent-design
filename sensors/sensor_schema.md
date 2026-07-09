# Capteurs & connectivité — Capteur d'affluence simulé

## 1. Objectif

Chaque salle d'exposition est équipée d'un **capteur de comptage bidirectionnel**
(simulé ici en logiciel) placé à l'entrée de la salle. Il mesure le flux entrant
et sortant afin d'estimer l'occupation en temps réel, transmise ensuite via IoT
au backend du festival.

## 2. Choix technique (simulation d'un capteur réel)

| Élément | Choix | Justification |
|---|---|---|
| Type de capteur | Barrière infrarouge double faisceau (comptage directionnel) | Fiable, faible coût, ne nécessite pas de caméra (RGPD simplifié) |
| Microcontrôleur associé | ESP32 (Wi-Fi + BLE intégrés) | Suffisant pour un comptage + publication MQTT, faible consommation |
| Alimentation | Secteur avec batterie de secours 6h | Continuité en cas de coupure |
| Fréquence d'échantillonnage | Événementiel (à chaque passage) + heartbeat toutes les 30s | Évite le flood réseau tout en gardant une donnée fraîche |

## 3. Schéma logique du capteur

```
   Visiteur entre                         Visiteur sort
        │                                       │
        ▼                                       ▼
 ┌────────────┐                          ┌────────────┐
 │ Faisceau A │  A avant B = ENTREE      │ Faisceau A │
 │ Faisceau B │  B avant A = SORTIE      │ Faisceau B │
 └─────┬──────┘                          └─────┬──────┘
       │                                        │
       ▼                                        ▼
   Compteur local (ESP32) ── occupation = occupation ± 1
       │
       ▼
  Publication MQTT (voir /iot/protocol.md)
       │
       ▼
  Backend festival ── met à jour l'occupation temps réel
       │
       ▼
  Module IA de recommandation (voir /ai/recommender.py)
```

## 4. Modèle de données du capteur (payload brut avant mise en forme IoT)

```json
{
  "sensor_id": "SENS-E1-01",
  "exposition_id": "E1",
  "lieu_id": "L1",
  "timestamp": "2026-07-09T10:14:32Z",
  "event": "ENTREE",
  "occupation_apres_evenement": 21,
  "battery_pct": 92,
  "signal_rssi_dbm": -58
}
```

- `event` ∈ {`ENTREE`, `SORTIE`, `HEARTBEAT`}
- `occupation_apres_evenement` : recalculée localement par le capteur
  (compteur embarqué), permet au backend de rester cohérent même en cas
  de perte ponctuelle d'un message.

## 5. Gestion des scénarios d'erreur capteur

| Scénario | Détection | Comportement |
|---|---|---|
| Capteur hors ligne | Absence de heartbeat > 90s | Backend marque la salle "DONNÉE INDISPONIBLE", le moteur IA applique un score neutre (0.5) au lieu d'exclure la salle |
| Désynchronisation compteur (dérive) | Écart entre comptage cumulé et capacité déclarée à l'ouverture/fermeture | Recalibrage quotidien à l'ouverture (occupation forcée à 0) |
| Double détection (rebond faisceau) | Deux événements < 200ms | Filtre logiciel de anti-rebond (debounce) côté ESP32 |
| Batterie faible | `battery_pct < 15` | Alerte technique envoyée à l'équipe maintenance (topic MQTT dédié) |

Voir `/sensors/sensor_simulator.py` pour l'implémentation exécutable du simulateur.
