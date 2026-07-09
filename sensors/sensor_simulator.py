"""
Festival Intelligent Design — Capteurs & connectivité
=======================================================

Simulateur logiciel d'un capteur d'affluence (barrière infrarouge) placé à
l'entrée d'une exposition. Génère des événements ENTREE / SORTIE / HEARTBEAT
au format défini dans sensor_schema.md, et les publie via le module IoT
(voir /iot/simulator.py) sous forme de messages JSON.

Ce script peut tourner seul (mode démonstration en console) ou être importé
par le simulateur IoT pour alimenter le flux de messages MQTT simulés.
"""

import json
import random
import time
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class EtatCapteur:
    sensor_id: str
    exposition_id: str
    lieu_id: str
    capacite_max: int
    occupation: int = 0
    battery_pct: float = 100.0

    def _timestamp(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def evenement_entree(self) -> dict:
        if self.occupation < self.capacite_max:
            self.occupation += 1
        self.battery_pct = max(0.0, self.battery_pct - 0.01)
        return self._payload("ENTREE")

    def evenement_sortie(self) -> dict:
        if self.occupation > 0:
            self.occupation -= 1
        self.battery_pct = max(0.0, self.battery_pct - 0.01)
        return self._payload("SORTIE")

    def heartbeat(self) -> dict:
        return self._payload("HEARTBEAT")

    def _payload(self, event: str) -> dict:
        return {
            "sensor_id": self.sensor_id,
            "exposition_id": self.exposition_id,
            "lieu_id": self.lieu_id,
            "timestamp": self._timestamp(),
            "event": event,
            "occupation_apres_evenement": self.occupation,
            "battery_pct": round(self.battery_pct, 1),
            "signal_rssi_dbm": random.randint(-75, -45),
        }


def simuler_flux(capteur: EtatCapteur, n_evenements: int = 15, seed: int = 42):
    """Génère une séquence réaliste d'événements pour la démo."""
    random.seed(seed)
    messages = []
    for _ in range(n_evenements):
        proba_entree = 0.6 if capteur.occupation < capteur.capacite_max * 0.8 else 0.3
        if random.random() < proba_entree:
            messages.append(capteur.evenement_entree())
        else:
            messages.append(capteur.evenement_sortie())
        if random.random() < 0.15:
            messages.append(capteur.heartbeat())
        time.sleep(0)  # pas de vraie attente en démo, remplacer par sleep(30) réel
    return messages


if __name__ == "__main__":
    capteur = EtatCapteur(
        sensor_id="SENS-E1-01",
        exposition_id="E1",
        lieu_id="L1",
        capacite_max=80,
    )
    flux = simuler_flux(capteur, n_evenements=10)
    print(json.dumps(flux, indent=2, ensure_ascii=False))
