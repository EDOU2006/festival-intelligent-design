# Architecture globale — Festival Intelligent Design

## Vue d'ensemble

```
 ┌───────────────┐      MQTT (affluence)      ┌────────────────────┐
 │ Capteur        │ ─────────────────────────▶ │                    │
 │ d'affluence    │                            │                    │
 │ (ESP32 + IR)   │      MQTT (heartbeat)      │                    │
 └───────────────┘ ─────────────────────────▶ │                    │
                                                │   BACKEND FESTIVAL │
 ┌───────────────┐      MQTT (access event)    │  (état temps réel, │
 │ Borne contrôle │ ─────────────────────────▶ │   API web, base de │
 │ d'accès (ESP32 │                            │   données)         │
 │ + FSM)         │ ◀───────────────────────── │                    │
 └───────────────┘      MQTT (commande)        │                    │
                                                └──────────┬─────────┘
                                                            │
                                                            ▼
                                                ┌────────────────────┐
                                                │ Module IA           │
                                                │ Recommandation       │
                                                │ explicable            │
                                                └──────────┬─────────┘
                                                            │
                                                            ▼
                                                ┌────────────────────┐
                                                │ Application web      │
                                                │ (visiteurs / orga /   │
                                                │  exposants)           │
                                                └────────────────────┘
```

## Parcours type d'un visiteur

1. Le visiteur réserve un billet et un créneau via l'application web (hors
   périmètre de code de ce rendu — décrit fonctionnellement dans le PDF).
2. À l'approche de sa visite, l'application interroge le **module IA**
   (`/ai`) qui lui propose un ordre d'expositions à visiter, en tenant
   compte de l'affluence remontée en temps réel par les **capteurs**
   (`/sensors`) via le **protocole IoT** (`/iot`).
3. Le visiteur se présente à l'entrée d'une exposition : la **borne de
   contrôle d'accès** (`/access_control`) lit son billet, interroge le
   backend (validité + capacité disponible) et pilote physiquement le
   portillon selon sa machine à états.
4. Chaque événement (affluence, accès, alerte) est publié au format JSON
   normalisé sur le broker MQTT, consommé par le backend pour mettre à
   jour l'état du système en temps réel et conserver une trace exploitable
   en cas d'incident ou de litige (horodatage, device_id, ticket_id,
   résultat, motif).

## Rôles et espaces

| Rôle | Ce qu'il voit / peut faire |
|---|---|
| Visiteur | Réserve un créneau, consulte ses recommandations de parcours, présente son billet aux bornes |
| Exposant | Consulte l'affluence de son exposition, reçoit les alertes techniques liées à sa salle |
| Organisateur | Vue d'ensemble multi-lieux, historique des événements d'accès, gestion des incidents/litiges |

## Traçabilité et gestion des litiges

Tous les messages IoT (affluence, accès, alertes) sont horodatés et
journalisés côté backend avec une clé de déduplication
(`device_id`/`sensor_id` + `timestamp`). En cas de litige (ex. un visiteur
conteste un refus d'accès), l'historique de la machine à états de la borne
concernée (`historique` dans `state_machine.py`) permet de reconstituer
exactement la séquence d'événements et le motif de la décision.

## Limites assumées de la simulation

- Pas de broker MQTT réel déployé : le simulateur `/iot/simulator.py`
  reproduit fidèlement le comportement pub/sub en mémoire, avec les mêmes
  formats de messages qu'un déploiement réel (remplacement direct par
  `paho-mqtt` possible).
- Les capteurs et microcontrôleurs sont simulés en Python plutôt que
  déployés sur du matériel physique (ESP32 réel), conformément au cadre
  du rendu qui porte sur les schémas, protocoles et logiques plutôt que
  sur un déploiement matériel.
- L'authentification et la base de données du backend ne sont pas
  implémentées : le focus est mis sur les 4 blocs évalués et leur
  coopération cohérente.
