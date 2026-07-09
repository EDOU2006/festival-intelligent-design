# Communication IoT — Protocole et messages JSON

## 1. Choix du protocole

**MQTT** (Message Queuing Telemetry Transport) sur broker central (ex.
Mosquitto ou AWS IoT Core), en QoS 1 pour les événements métier (au moins
une fois délivré) et QoS 0 pour les heartbeats.

Justification : MQTT est le standard de fait pour l'IoT à faible bande
passante et grand nombre de devices (capteurs, contrôleurs d'accès),
publish/subscribe léger, adapté à des microcontrôleurs type ESP32/Arduino.

## 2. Arborescence des topics

```
festival/{lieu_id}/{exposition_id}/affluence        (capteur -> backend)
festival/{lieu_id}/{exposition_id}/alerte            (capteur/backend -> maintenance)
festival/{lieu_id}/controle-acces/{device_id}/event  (borne d'accès -> backend)
festival/{lieu_id}/controle-acces/{device_id}/cmd    (backend -> borne d'accès)
festival/system/heartbeat                            (tous devices -> backend)
```

- `lieu_id` : identifiant du lieu d'exposition (ex. `L1`)
- `exposition_id` : identifiant de l'exposition (ex. `E1`)
- `device_id` : identifiant de la borne de contrôle d'accès (ex. `GATE-E1-01`)

## 3. Formats des messages JSON

### 3.1 Message d'affluence (capteur → backend)

Topic : `festival/L1/E1/affluence`

```json
{
  "message_type": "AFFLUENCE_UPDATE",
  "sensor_id": "SENS-E1-01",
  "exposition_id": "E1",
  "lieu_id": "L1",
  "timestamp": "2026-07-09T10:14:32Z",
  "event": "ENTREE",
  "occupation_apres_evenement": 21,
  "capacite_max": 80,
  "battery_pct": 92,
  "signal_rssi_dbm": -58
}
```

### 3.2 Message d'alerte technique (capteur/backend → maintenance)

Topic : `festival/L1/E1/alerte`

```json
{
  "message_type": "ALERT",
  "source": "SENS-E1-01",
  "severity": "WARNING",
  "code": "LOW_BATTERY",
  "timestamp": "2026-07-09T10:20:00Z",
  "details": "Batterie du capteur à 14%, remplacement recommandé sous 24h."
}
```

Codes d'alerte normalisés : `LOW_BATTERY`, `SENSOR_OFFLINE`,
`CAPACITY_EXCEEDED`, `GATE_JAM`, `TICKET_FRAUD_SUSPECTED`.

### 3.3 Événement de contrôle d'accès (borne → backend)

Topic : `festival/L1/controle-acces/GATE-E1-01/event`

```json
{
  "message_type": "ACCESS_EVENT",
  "device_id": "GATE-E1-01",
  "exposition_id": "E1",
  "timestamp": "2026-07-09T10:16:05Z",
  "ticket_id": "B-9981",
  "visiteur_id": "V123",
  "resultat": "GRANTED",
  "etat_final_machine": "ACCES_AUTORISE",
  "motif": "Billet valide, créneau conforme, capacité disponible"
}
```

`resultat` ∈ {`GRANTED`, `DENIED`, `CAPACITY_FULL`, `ERROR`}

### 3.4 Commande vers la borne (backend → borne)

Topic : `festival/L1/controle-acces/GATE-E1-01/cmd`

```json
{
  "message_type": "GATE_COMMAND",
  "device_id": "GATE-E1-01",
  "timestamp": "2026-07-09T10:16:05Z",
  "command": "OPEN_GATE",
  "duration_ms": 3000
}
```

Commandes possibles : `OPEN_GATE`, `LOCK_GATE`, `RESET`, `PING`.

### 3.5 Heartbeat générique (tout device → backend)

Topic : `festival/system/heartbeat`

```json
{
  "message_type": "HEARTBEAT",
  "device_id": "SENS-E1-01",
  "device_type": "SENSOR",
  "timestamp": "2026-07-09T10:14:30Z",
  "status": "OK"
}
```

## 4. Scénarios d'erreur réseau

| Scénario | Comportement protocole |
|---|---|
| Perte de connexion broker | QoS 1 : messages mis en file locale sur le device (buffer 100 msg) puis republiés à la reconnexion |
| Duplication de message (retry QoS 1) | Idempotence côté backend via `timestamp` + `sensor_id`/`device_id` comme clé de déduplication |
| Message malformé | Backend rejette et journalise (`message_type` ou champs requis manquants) sans faire planter le pipeline |
| Broker indisponible | Devices basculent en mode dégradé (comptage local uniquement), backend affiche "hors ligne" pour les lieux concernés |

Voir `/iot/simulator.py` pour une démonstration exécutable (sans broker réel,
publish/subscribe simulés en mémoire) et `/iot/messages_examples.json` pour
un jeu de messages complet illustrant un parcours visiteur de bout en bout.
