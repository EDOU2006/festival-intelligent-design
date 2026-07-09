"""
Festival Intelligent Design — Module d'optimisation IA
========================================================

Moteur de recommandation de parcours EXPLICABLE.

Objectif :
Pour un visiteur donné (préférences, billet, créneau disponible), le moteur
propose un ordre d'expositions à visiter en tenant compte :
  - de l'affinité entre les centres d'intérêt du visiteur et les tags de
    chaque exposition (score de contenu),
  - de l'affluence en temps réel remontée par les capteurs IoT (on évite de
    recommander une salle saturée),
  - de la contrainte de créneaux/horaires d'ouverture,
  - de la distance/proximité entre les lieux (pour limiter les trajets).

Le moteur est volontairement "explicable" (XAI) : chaque recommandation est
accompagnée du détail du score (pourquoi cette exposition, à ce moment,
dans cet ordre) plutôt qu'une boîte noire.

Aucune dépendance externe : Python standard uniquement, pour rester simple
à faire tourner/démontrer dans le cadre du rendu.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
import json
import math


# ---------------------------------------------------------------------------
# 1. Modèles de données
# ---------------------------------------------------------------------------

@dataclass
class Exposition:
    id: str
    titre: str
    tags: List[str]              # ex: ["portrait", "noir_et_blanc", "contemporain"]
    lieu_id: str
    capacite_max: int
    creneaux: List[str]          # ex: ["10:00-11:00", "11:00-12:00"]
    duree_visite_min: int = 45


@dataclass
class Lieu:
    id: str
    nom: str
    x: float                     # coordonnées simplifiées pour calcul de distance
    y: float


@dataclass
class Visiteur:
    id: str
    interets: List[str]          # tags préférés du visiteur
    billet_id: str
    creneau_reserve: Optional[str] = None


@dataclass
class LectureAffluence:
    """Snapshot d'affluence pour une exposition, fourni par le module IoT/capteurs."""
    exposition_id: str
    occupation_actuelle: int
    capacite_max: int

    @property
    def taux_occupation(self) -> float:
        if self.capacite_max == 0:
            return 1.0
        return self.occupation_actuelle / self.capacite_max


@dataclass
class RecommandationItem:
    exposition_id: str
    titre: str
    score_total: float
    explication: Dict[str, float] = field(default_factory=dict)
    raison_texte: str = ""


# ---------------------------------------------------------------------------
# 2. Moteur de recommandation
# ---------------------------------------------------------------------------

class MoteurRecommandation:
    """
    Recommandation hybride pondérée :

        score = w_affinite * affinite_contenu
              + w_affluence * disponibilite (1 - taux_occupation)
              + w_proximite * proximite_geo
              + w_creneau   * compatibilite_creneau

    Les poids sont ajustables et exposés, ce qui fait partie de
    l'explicabilité : on peut justifier pourquoi un critère pèse plus
    qu'un autre.
    """

    def __init__(
        self,
        expositions: List[Exposition],
        lieux: Dict[str, Lieu],
        poids: Optional[Dict[str, float]] = None,
        seuil_affluence_critique: float = 0.9,
    ):
        self.expositions = {e.id: e for e in expositions}
        self.lieux = lieux
        self.poids = poids or {
            "affinite": 0.45,
            "affluence": 0.25,
            "proximite": 0.15,
            "creneau": 0.15,
        }
        self.seuil_affluence_critique = seuil_affluence_critique

    # -- sous-scores ---------------------------------------------------

    def _score_affinite(self, visiteur: Visiteur, expo: Exposition) -> float:
        if not visiteur.interets or not expo.tags:
            return 0.0
        communs = set(t.lower() for t in visiteur.interets) & set(
            t.lower() for t in expo.tags
        )
        return len(communs) / len(set(expo.tags))

    def _score_affluence(self, lecture: Optional[LectureAffluence]) -> float:
        if lecture is None:
            return 0.5  # pas de donnée capteur -> score neutre, explicable
        return max(0.0, 1.0 - lecture.taux_occupation)

    def _score_proximite(self, lieu_precedent: Optional[Lieu], expo: Exposition) -> float:
        if lieu_precedent is None:
            return 1.0  # premier arrêt du parcours : pas de pénalité
        lieu_cible = self.lieux[expo.lieu_id]
        distance = math.dist(
            (lieu_precedent.x, lieu_precedent.y), (lieu_cible.x, lieu_cible.y)
        )
        # normalisation simple (distance max supposée ~100 unités de plan)
        return max(0.0, 1.0 - min(distance, 100) / 100)

    def _score_creneau(self, visiteur: Visiteur, expo: Exposition) -> float:
        if not visiteur.creneau_reserve:
            return 1.0
        return 1.0 if visiteur.creneau_reserve in expo.creneaux else 0.0

    # -- API principale --------------------------------------------------

    def recommander(
        self,
        visiteur: Visiteur,
        affluences: Dict[str, LectureAffluence],
        lieu_depart: Optional[Lieu] = None,
        top_k: int = 5,
    ) -> List[RecommandationItem]:
        resultats: List[RecommandationItem] = []

        for expo in self.expositions.values():
            lecture = affluences.get(expo.id)

            s_affinite = self._score_affinite(visiteur, expo)
            s_affluence = self._score_affluence(lecture)
            s_proximite = self._score_proximite(lieu_depart, expo)
            s_creneau = self._score_creneau(visiteur, expo)

            # Exclusion dure : salle en sur-affluence critique -> on ne
            # recommande pas, même si le contenu correspond bien.
            if lecture and lecture.taux_occupation >= self.seuil_affluence_critique:
                continue
            # Exclusion dure : créneau du visiteur incompatible avec l'expo
            if visiteur.creneau_reserve and s_creneau == 0.0:
                continue

            score_total = (
                self.poids["affinite"] * s_affinite
                + self.poids["affluence"] * s_affluence
                + self.poids["proximite"] * s_proximite
                + self.poids["creneau"] * s_creneau
            )

            explication = {
                "affinite_contenu": round(s_affinite, 3),
                "disponibilite_salle": round(s_affluence, 3),
                "proximite_geo": round(s_proximite, 3),
                "compatibilite_creneau": round(s_creneau, 3),
            }

            raison = self._generer_texte_explication(
                expo, s_affinite, s_affluence, s_proximite, lecture
            )

            resultats.append(
                RecommandationItem(
                    exposition_id=expo.id,
                    titre=expo.titre,
                    score_total=round(score_total, 3),
                    explication=explication,
                    raison_texte=raison,
                )
            )

        resultats.sort(key=lambda r: r.score_total, reverse=True)
        return resultats[:top_k]

    def _generer_texte_explication(
        self, expo, s_affinite, s_affluence, s_proximite, lecture
    ) -> str:
        parts = []
        if s_affinite >= 0.5:
            parts.append("correspond fortement à vos centres d'intérêt")
        elif s_affinite > 0:
            parts.append("correspond partiellement à vos goûts")
        else:
            parts.append("élargit votre découverte au-delà de vos goûts habituels")

        if lecture is not None:
            pct = round(lecture.taux_occupation * 100)
            if s_affluence >= 0.7:
                parts.append(f"salle peu fréquentée actuellement ({pct}% de la capacité)")
            elif s_affluence >= 0.4:
                parts.append(f"affluence modérée ({pct}% de la capacité)")
            else:
                parts.append(f"salle très fréquentée ({pct}% de la capacité)")
        else:
            parts.append("aucune donnée d'affluence disponible pour le moment")

        if s_proximite >= 0.7:
            parts.append("proche de votre dernier arrêt")

        return "Recommandé car " + ", ".join(parts) + "."


# ---------------------------------------------------------------------------
# 3. Démonstration (jeu de données factice) — exécuter: python recommender.py
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    lieux = {
        "L1": Lieu("L1", "Grand Palais - Aile Nord", x=0, y=0),
        "L2": Lieu("L2", "Grand Palais - Aile Sud", x=10, y=2),
        "L3": Lieu("L3", "Bourse de Commerce", x=60, y=40),
    }

    expositions = [
        Exposition(
            id="E1",
            titre="Portraits d'un siècle",
            tags=["portrait", "noir_et_blanc", "histoire"],
            lieu_id="L1",
            capacite_max=80,
            creneaux=["10:00-11:00", "11:00-12:00"],
        ),
        Exposition(
            id="E2",
            titre="Couleurs urbaines",
            tags=["urbain", "couleur", "contemporain"],
            lieu_id="L2",
            capacite_max=60,
            creneaux=["10:00-11:00", "14:00-15:00"],
        ),
        Exposition(
            id="E3",
            titre="Nature sauvage",
            tags=["nature", "animalier", "couleur"],
            lieu_id="L3",
            capacite_max=100,
            creneaux=["11:00-12:00", "14:00-15:00"],
        ),
    ]

    affluences = {
        "E1": LectureAffluence("E1", occupation_actuelle=20, capacite_max=80),
        "E2": LectureAffluence("E2", occupation_actuelle=58, capacite_max=60),  # quasi saturée
        "E3": LectureAffluence("E3", occupation_actuelle=30, capacite_max=100),
    }

    visiteur = Visiteur(
        id="V123",
        interets=["portrait", "couleur", "contemporain"],
        billet_id="B-9981",
        creneau_reserve="10:00-11:00",
    )

    moteur = MoteurRecommandation(expositions, lieux)
    reco = moteur.recommander(visiteur, affluences, lieu_depart=None, top_k=5)

    sortie = [
        {
            "exposition_id": r.exposition_id,
            "titre": r.titre,
            "score_total": r.score_total,
            "explication": r.explication,
            "raison": r.raison_texte,
        }
        for r in reco
    ]

    print(json.dumps(sortie, indent=2, ensure_ascii=False))
