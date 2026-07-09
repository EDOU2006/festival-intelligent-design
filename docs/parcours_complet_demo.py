"""
Festival Intelligent Design — Démonstration du parcours cohérent
====================================================================

Relie les 4 blocs évalués dans un seul scénario, du point de vue d'un
visiteur : de la réservation jusqu'au passage à l'entrée d'une exposition.

Étapes :
  1. [Capteurs & connectivité] Le capteur d'affluence de l'exposition E1
     publie l'occupation actuelle.
  2. [Optimisation IA] Le moteur de recommandation utilise cette donnée
     d'affluence (+ les préférences du visiteur) pour proposer un parcours.
  3. [Communication IoT] Le visiteur se présente à la borne d'entrée : les
     messages JSON transitent selon le protocole défini.
  4. [Microcontrôleurs] La machine à états de la borne décide GRANTED /
     DENIED / CAPACITY_FULL et pilote le portillon.

Exécuter depuis la racine du projet : python docs/parcours_complet_demo.py
"""

import json
import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "ai"))
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "sensors"))
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "iot"))
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "access_control"))

from recommender import (  # noqa: E402
    Exposition,
    Lieu,
    Visiteur,
    LectureAffluence,
    MoteurRecommandation,
)
from sensor_simulator import EtatCapteur  # noqa: E402
from state_machine import ContexteAcces, MachineControleAcces, Evenement  # noqa: E402


def main():
    print("### ÉTAPE 1 — Capteur d'affluence publie l'occupation (Capteurs & connectivité) ###")
    capteur = EtatCapteur(sensor_id="SENS-E1-01", exposition_id="E1", lieu_id="L1", capacite_max=80)
    for _ in range(5):
        capteur.evenement_entree()
    lecture_e1 = LectureAffluence(
        exposition_id="E1",
        occupation_actuelle=capteur.occupation,
        capacite_max=capteur.capacite_max,
    )
    print(f"Occupation E1 : {lecture_e1.occupation_actuelle}/{lecture_e1.capacite_max}\n")

    print("### ÉTAPE 2 — Le moteur IA recommande un parcours (Optimisation IA) ###")
    lieux = {"L1": Lieu("L1", "Grand Palais - Aile Nord", x=0, y=0)}
    expositions = [
        Exposition(
            id="E1",
            titre="Portraits d'un siècle",
            tags=["portrait", "noir_et_blanc", "histoire"],
            lieu_id="L1",
            capacite_max=80,
            creneaux=["10:00-11:00"],
        )
    ]
    visiteur = Visiteur(
        id="V123",
        interets=["portrait", "histoire"],
        billet_id="B-9981",
        creneau_reserve="10:00-11:00",
    )
    moteur = MoteurRecommandation(expositions, lieux)
    reco = moteur.recommander(visiteur, {"E1": lecture_e1}, top_k=1)
    print(json.dumps([r.__dict__ for r in reco], indent=2, ensure_ascii=False))
    print()

    print("### ÉTAPE 3 & 4 — Visiteur se présente, IoT + FSM de contrôle d'accès ###")
    messages_iot = []

    def logger_iot(msg):
        messages_iot.append(msg)

    ctx = ContexteAcces(
        device_id="GATE-E1-01",
        exposition_id="E1",
        ticket_id=visiteur.billet_id,
        visiteur_id=visiteur.id,
    )
    fsm = MachineControleAcces(ctx, publier_iot=logger_iot)

    fsm.declencher(Evenement.BADGE_PRESENTE)
    # Le backend vérifie: billet valide ET capacité disponible (80 max, 5 occupés)
    capacite_disponible = lecture_e1.occupation_actuelle < lecture_e1.capacite_max
    fsm.declencher(Evenement.RESULTAT_BILLET_VALIDE)  # lecture billet OK
    if capacite_disponible:
        fsm.declencher(Evenement.RESULTAT_BILLET_VALIDE)  # vérif backend OK -> accès autorisé
    else:
        fsm.declencher(Evenement.RESULTAT_CAPACITE_PLEINE)
    fsm.declencher(Evenement.PORTILLON_REFERME)

    print("Historique FSM :")
    print(json.dumps(ctx.historique, indent=2, ensure_ascii=False))
    print("\nMessages IoT publiés :")
    print(json.dumps(messages_iot, indent=2, ensure_ascii=False))

    print(f"\n### RÉSULTAT FINAL : visiteur {visiteur.id} -> {ctx.historique[-1]['etat_avant']} ###")


if __name__ == "__main__":
    main()
