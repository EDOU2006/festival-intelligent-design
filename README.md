# Festival Intelligent Design — Web3 HETIC (rattrapage)

Plateforme de festival intelligent : recommandation de parcours, mesure
d'affluence simulée, communication IoT et contrôle d'accès, autour d'un
parcours cohérent **de la réservation d'un visiteur jusqu'à son passage à
l'entrée d'une exposition**.

> **Dépôt** : https://github.com/EDOU2006/festival-intelligent-design
> **PDF de mise en place de la solution** : voir `docs/Festival_Intelligent_Design_Dossier_Solution.pdf`

## Sommaire du dépôt

```
festival-intelligent-design/
├── ai/                      → Bloc "Optimisation IA"
│   ├── recommender.py
│   └── example_output.json
├── sensors/                 → Bloc "Capteurs & connectivité"
│   ├── sensor_schema.md
│   └── sensor_simulator.py
├── iot/                     → Bloc "Communication IoT"
│   ├── protocol.md
│   ├── simulator.py
│   └── messages_examples.json
├── access_control/          → Bloc "Microcontrôleurs"
│   ├── state_diagram.md
│   └── state_machine.py
└── docs/
    ├── architecture.md
    └── parcours_complet_demo.py   → démo bout-en-bout reliant les 4 blocs
```

Chaque bloc est autonome (peut être lu, testé et évalué séparément) mais
partage les mêmes formats de données (JSON) pour raconter un parcours
cohérent — voir `docs/parcours_complet_demo.py`.

---

## Bloc 1 — Optimisation IA (`/ai`)

Moteur de **recommandation de parcours explicable** : pour un visiteur
(centres d'intérêt, billet, créneau réservé), propose les expositions les
plus pertinentes en combinant :
- l'affinité de contenu (tags visiteur ↔ tags exposition),
- la disponibilité de la salle (donnée d'affluence en temps réel, fournie
  par le bloc Capteurs),
- la proximité géographique avec le dernier lieu visité,
- la compatibilité du créneau réservé.

Chaque recommandation est accompagnée d'un **détail du score** et d'une
**explication en langage naturel** (XAI) plutôt que d'un simple classement
opaque.

**Exécuter la démo :**
```bash
cd ai
python3 recommender.py
```

## Bloc 2 — Capteurs & connectivité (`/sensors`)

Schéma d'un **capteur d'affluence simulé** (barrière infrarouge à l'entrée
de chaque salle, porté par un ESP32) : logique de comptage entrée/sortie,
format de payload, et gestion des scénarios d'erreur (capteur hors ligne,
dérive de comptage, batterie faible, rebond de faisceau).

Voir `sensors/sensor_schema.md` pour le schéma complet et
`sensors/sensor_simulator.py` pour l'implémentation exécutable.

```bash
cd sensors
python3 sensor_simulator.py
```

## Bloc 3 — Communication IoT (`/iot`)

**Protocole MQTT** avec arborescence de topics par lieu/exposition/device,
et **formats de messages JSON** normalisés : affluence, alertes techniques,
événements de contrôle d'accès, commandes vers les bornes, heartbeats.

Voir `iot/protocol.md` pour la spécification complète (y compris les
scénarios d'erreur réseau : perte de connexion, duplication, message
malformé, broker indisponible).

Un simulateur pub/sub en mémoire (sans broker réel, pour rester facilement
exécutable dans le cadre du rendu) illustre le flux complet :

```bash
cd iot
python3 simulator.py
```

## Bloc 4 — Microcontrôleurs (`/access_control`)

**Machine à états finis** pilotant une borne de contrôle d'accès (ESP32 +
lecteur QR/NFC + servo-moteur) : `VERROUILLE → LECTURE_BILLET →
VERIFICATION → ACCES_AUTORISE / ACCES_REFUSE / CAPACITE_ATTEINTE`, avec
gestion d'un état `ERREUR` en cas de panne réseau et transitions protégées
(toute transition non prévue est ignorée et journalisée).

Voir `access_control/state_diagram.md` pour le diagramme complet et
`access_control/state_machine.py` pour l'implémentation avec 4 scénarios
de démonstration (accès autorisé, refusé, capacité pleine, panne réseau).

```bash
cd access_control
python3 state_machine.py
```

---

## Démonstration du parcours cohérent (les 4 blocs ensemble)

`docs/parcours_complet_demo.py` exécute, dans l'ordre, un scénario complet :

1. Le capteur d'affluence de l'exposition E1 publie l'occupation actuelle.
2. Le moteur IA utilise cette donnée pour recommander l'exposition au visiteur.
3. Le visiteur se présente à la borne : les messages IoT transitent.
4. La machine à états décide `GRANTED` et pilote le portillon.

```bash
python3 docs/parcours_complet_demo.py
```

## Prérequis

- Python 3.9+
- Aucune dépendance externe (bibliothèque standard uniquement) pour que la
  démonstration reste exécutable sans installation particulière.

## Auteur

Projet réalisé dans le cadre du rattrapage Web3 — HETIC, sujet "Festival
Intelligent Design" (blocs : Optimisation IA, Capteurs & connectivité,
Communication IoT, Microcontrôleurs).
