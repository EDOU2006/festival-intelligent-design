"""
Festival Intelligent Design — Microcontrôleurs / Contrôle d'accès
=====================================================================

Machine à états finis (FSM) pilotant une borne de contrôle d'accès à
l'entrée d'une exposition. Représente le comportement embarqué sur un
microcontrôleur (ESP32) relié à :
  - un lecteur QR / NFC (lecture du billet),
  - un servo-moteur ou électro-aimant (ouverture/fermeture du portillon),
  - le module IoT (voir /iot/) pour interroger le backend (validité billet,
    capacité disponible) et publier le résultat.

Cette implémentation Python simule fidèlement la logique qui serait écrite
en C++ (Arduino/ESP-IDF) sur le microcontrôleur réel.

États :
    VERROUILLE          -> état de repos, portillon fermé
    LECTURE_BILLET       -> un badge/QR vient d'être présenté
    VERIFICATION         -> requête backend (validité billet + capacité)
    ACCES_AUTORISE        -> portillon déverrouillé temporairement
    ACCES_REFUSE           -> billet invalide / créneau incorrect
    CAPACITE_ATTEINTE      -> salle pleine, accès refusé pour cette raison
    ERREUR                -> panne capteur/réseau, nécessite intervention

Transitions déclenchées par des événements matériels ou réseau.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Callable, Dict, Optional


class Etat(Enum):
    VERROUILLE = auto()
    LECTURE_BILLET = auto()
    VERIFICATION = auto()
    ACCES_AUTORISE = auto()
    ACCES_REFUSE = auto()
    CAPACITE_ATTEINTE = auto()
    ERREUR = auto()


class Evenement(Enum):
    BADGE_PRESENTE = auto()
    RESULTAT_BILLET_VALIDE = auto()
    RESULTAT_BILLET_INVALIDE = auto()
    RESULTAT_CAPACITE_PLEINE = auto()
    TIMEOUT_RESEAU = auto()
    PORTILLON_REFERME = auto()  # fin de la temporisation d'ouverture
    RESET_MAINTENANCE = auto()


@dataclass
class ContexteAcces:
    device_id: str
    exposition_id: str
    ticket_id: Optional[str] = None
    visiteur_id: Optional[str] = None
    motif: str = ""
    historique: list = field(default_factory=list)


class MachineControleAcces:
    """
    FSM explicite : dictionnaire (état courant, événement) -> état suivant.
    Chaque transition peut déclencher une action (callback) — ex. publier
    un message IoT, actionner le servo-moteur, etc.
    """

    TRANSITIONS = {
        (Etat.VERROUILLE, Evenement.BADGE_PRESENTE): Etat.LECTURE_BILLET,
        (Etat.LECTURE_BILLET, Evenement.RESULTAT_BILLET_VALIDE): Etat.VERIFICATION,
        (Etat.LECTURE_BILLET, Evenement.RESULTAT_BILLET_INVALIDE): Etat.ACCES_REFUSE,
        (Etat.LECTURE_BILLET, Evenement.TIMEOUT_RESEAU): Etat.ERREUR,
        (Etat.VERIFICATION, Evenement.RESULTAT_BILLET_VALIDE): Etat.ACCES_AUTORISE,
        (Etat.VERIFICATION, Evenement.RESULTAT_CAPACITE_PLEINE): Etat.CAPACITE_ATTEINTE,
        (Etat.VERIFICATION, Evenement.RESULTAT_BILLET_INVALIDE): Etat.ACCES_REFUSE,
        (Etat.VERIFICATION, Evenement.TIMEOUT_RESEAU): Etat.ERREUR,
        (Etat.ACCES_AUTORISE, Evenement.PORTILLON_REFERME): Etat.VERROUILLE,
        (Etat.ACCES_REFUSE, Evenement.PORTILLON_REFERME): Etat.VERROUILLE,
        (Etat.CAPACITE_ATTEINTE, Evenement.PORTILLON_REFERME): Etat.VERROUILLE,
        (Etat.ERREUR, Evenement.RESET_MAINTENANCE): Etat.VERROUILLE,
    }

    def __init__(self, contexte: ContexteAcces, publier_iot: Optional[Callable[[dict], None]] = None):
        self.etat: Etat = Etat.VERROUILLE
        self.contexte = contexte
        self.publier_iot = publier_iot or (lambda msg: None)

    def _now(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def declencher(self, evenement: Evenement, **kwargs) -> Etat:
        cle = (self.etat, evenement)
        if cle not in self.TRANSITIONS:
            # Transition non prévue : on protège le système, on ne change pas
            # d'état, on journalise l'anomalie (comportement défensif attendu
            # sur un microcontrôleur en environnement réel).
            self.contexte.historique.append(
                {
                    "timestamp": self._now(),
                    "etat_avant": self.etat.name,
                    "evenement": evenement.name,
                    "resultat": "TRANSITION_IGNOREE",
                }
            )
            return self.etat

        etat_avant = self.etat
        etat_suivant = self.TRANSITIONS[cle]
        self.etat = etat_suivant

        self.contexte.historique.append(
            {
                "timestamp": self._now(),
                "etat_avant": etat_avant.name,
                "evenement": evenement.name,
                "etat_apres": etat_suivant.name,
            }
        )

        self._executer_action_entree(etat_suivant, **kwargs)
        return self.etat

    def _executer_action_entree(self, etat: Etat, **kwargs):
        """Actions matérielles/réseau déclenchées à l'entrée d'un état."""
        if etat == Etat.ACCES_AUTORISE:
            self._publier_evenement_acces("GRANTED", "Billet valide, capacité disponible")
            # action matérielle : ouverture servo-moteur (simulée)
        elif etat == Etat.ACCES_REFUSE:
            motif = kwargs.get("motif", "Billet invalide ou créneau incorrect")
            self._publier_evenement_acces("DENIED", motif)
        elif etat == Etat.CAPACITE_ATTEINTE:
            self._publier_evenement_acces("CAPACITY_FULL", "Salle à capacité maximale")
        elif etat == Etat.ERREUR:
            self._publier_evenement_acces("ERROR", "Timeout réseau / panne capteur")

    def _publier_evenement_acces(self, resultat: str, motif: str):
        message = {
            "message_type": "ACCESS_EVENT",
            "device_id": self.contexte.device_id,
            "exposition_id": self.contexte.exposition_id,
            "timestamp": self._now(),
            "ticket_id": self.contexte.ticket_id,
            "visiteur_id": self.contexte.visiteur_id,
            "resultat": resultat,
            "etat_final_machine": self.etat.name,
            "motif": motif,
        }
        topic = f"festival/{self.contexte.exposition_id}/controle-acces/{self.contexte.device_id}/event"
        self.publier_iot({"topic": topic, "message": message})


# ---------------------------------------------------------------------------
# Démonstration : 3 scénarios (accès autorisé, refusé, capacité pleine)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import json

    messages_publies = []

    def logger_iot(msg):
        messages_publies.append(msg)

    print("=== Scénario 1 : billet valide, accès autorisé ===")
    ctx1 = ContexteAcces(device_id="GATE-E1-01", exposition_id="E1", ticket_id="B-9981", visiteur_id="V123")
    fsm1 = MachineControleAcces(ctx1, publier_iot=logger_iot)
    fsm1.declencher(Evenement.BADGE_PRESENTE)
    fsm1.declencher(Evenement.RESULTAT_BILLET_VALIDE)  # lecture OK -> vérification
    fsm1.declencher(Evenement.RESULTAT_BILLET_VALIDE)  # vérification backend OK -> accès autorisé
    fsm1.declencher(Evenement.PORTILLON_REFERME)
    print(json.dumps(ctx1.historique, indent=2, ensure_ascii=False))

    print("\n=== Scénario 2 : billet invalide ===")
    ctx2 = ContexteAcces(device_id="GATE-E1-01", exposition_id="E1", ticket_id="B-0000", visiteur_id="V999")
    fsm2 = MachineControleAcces(ctx2, publier_iot=logger_iot)
    fsm2.declencher(Evenement.BADGE_PRESENTE)
    fsm2.declencher(Evenement.RESULTAT_BILLET_INVALIDE, motif="Billet déjà utilisé")
    fsm2.declencher(Evenement.PORTILLON_REFERME)
    print(json.dumps(ctx2.historique, indent=2, ensure_ascii=False))

    print("\n=== Scénario 3 : capacité atteinte ===")
    ctx3 = ContexteAcces(device_id="GATE-E2-01", exposition_id="E2", ticket_id="B-1234", visiteur_id="V456")
    fsm3 = MachineControleAcces(ctx3, publier_iot=logger_iot)
    fsm3.declencher(Evenement.BADGE_PRESENTE)
    fsm3.declencher(Evenement.RESULTAT_BILLET_VALIDE)
    fsm3.declencher(Evenement.RESULTAT_CAPACITE_PLEINE)
    fsm3.declencher(Evenement.PORTILLON_REFERME)
    print(json.dumps(ctx3.historique, indent=2, ensure_ascii=False))

    print("\n=== Scénario 4 : panne réseau puis reset maintenance ===")
    ctx4 = ContexteAcces(device_id="GATE-E3-01", exposition_id="E3")
    fsm4 = MachineControleAcces(ctx4, publier_iot=logger_iot)
    fsm4.declencher(Evenement.BADGE_PRESENTE)
    fsm4.declencher(Evenement.TIMEOUT_RESEAU)
    fsm4.declencher(Evenement.RESET_MAINTENANCE)
    print(json.dumps(ctx4.historique, indent=2, ensure_ascii=False))

    print(f"\n=== {len(messages_publies)} messages IoT publiés au total par la FSM ===")
    print(json.dumps(messages_publies, indent=2, ensure_ascii=False))
