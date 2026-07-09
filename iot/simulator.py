"""
Festival Intelligent Design — Communication IoT
=================================================

Simulateur pub/sub léger (sans broker MQTT réel, pour rester exécutable
facilement dans le cadre du rendu) qui reproduit le comportement décrit
dans protocol.md : les devices publient sur des "topics" en mémoire, le
backend s'y abonne et réagit.

Pour un déploiement réel, remplacer la classe BrokerSimule par un client
paho-mqtt connecté à un vrai broker Mosquitto / AWS IoT Core, en gardant
strictement les mêmes formats de messages JSON.
"""

import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Callable, Dict, List

import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "sensors"))
from sensor_simulator import EtatCapteur  # noqa: E402


class BrokerSimule:
    """Pub/sub minimal en mémoire, imite le comportement d'un broker MQTT."""

    def __init__(self):
        self._abonnes: Dict[str, List[Callable[[dict], None]]] = defaultdict(list)
        self.journal: List[dict] = []

    def subscribe(self, topic: str, callback: Callable[[dict], None]):
        self._abonnes[topic].append(callback)

    def publish(self, topic: str, message: dict):
        self.journal.append({"topic": topic, "message": message})
        for callback in self._abonnes.get(topic, []):
            callback(message)


class BackendFestival:
    """Représente le backend qui consomme les messages IoT."""

    def __init__(self):
        self.occupation_par_expo: Dict[str, int] = {}
        self.alertes: List[dict] = []
        self.evenements_acces: List[dict] = []

    def on_affluence(self, message: dict):
        self.occupation_par_expo[message["exposition_id"]] = message[
            "occupation_apres_evenement"
        ]

    def on_alerte(self, message: dict):
        self.alertes.append(message)

    def on_access_event(self, message: dict):
        self.evenements_acces.append(message)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def demo_parcours_complet():
    """
    Démonstration bout-en-bout :
    1. Le capteur publie des mises à jour d'affluence.
    2. Le backend les consomme et met à jour l'occupation.
    3. Une borne de contrôle d'accès publie un événement GRANTED.
    4. Le backend enregistre l'événement.
    """
    broker = BrokerSimule()
    backend = BackendFestival()

    broker.subscribe("festival/L1/E1/affluence", backend.on_affluence)
    broker.subscribe("festival/L1/E1/alerte", backend.on_alerte)
    broker.subscribe("festival/L1/controle-acces/GATE-E1-01/event", backend.on_access_event)

    capteur = EtatCapteur(
        sensor_id="SENS-E1-01", exposition_id="E1", lieu_id="L1", capacite_max=80
    )

    # 1. Quelques entrées de visiteurs
    for _ in range(3):
        payload = capteur.evenement_entree()
        payload["message_type"] = "AFFLUENCE_UPDATE"
        payload["capacite_max"] = capteur.capacite_max
        broker.publish("festival/L1/E1/affluence", payload)

    # 2. Alerte batterie simulée
    broker.publish(
        "festival/L1/E1/alerte",
        {
            "message_type": "ALERT",
            "source": "SENS-E1-01",
            "severity": "WARNING",
            "code": "LOW_BATTERY",
            "timestamp": _now(),
            "details": "Batterie du capteur à 14%, remplacement recommandé sous 24h.",
        },
    )

    # 3. Événement de contrôle d'accès (visiteur scanne son billet)
    broker.publish(
        "festival/L1/controle-acces/GATE-E1-01/event",
        {
            "message_type": "ACCESS_EVENT",
            "device_id": "GATE-E1-01",
            "exposition_id": "E1",
            "timestamp": _now(),
            "ticket_id": "B-9981",
            "visiteur_id": "V123",
            "resultat": "GRANTED",
            "etat_final_machine": "ACCES_AUTORISE",
            "motif": "Billet valide, créneau conforme, capacité disponible",
        },
    )

    print("=== Occupation connue du backend ===")
    print(json.dumps(backend.occupation_par_expo, indent=2, ensure_ascii=False))

    print("\n=== Alertes reçues ===")
    print(json.dumps(backend.alertes, indent=2, ensure_ascii=False))

    print("\n=== Événements de contrôle d'accès ===")
    print(json.dumps(backend.evenements_acces, indent=2, ensure_ascii=False))

    print(f"\n=== Journal complet du broker ({len(broker.journal)} messages) ===")
    print(json.dumps(broker.journal, indent=2, ensure_ascii=False))

    return broker.journal


if __name__ == "__main__":
    demo_parcours_complet()
