# Microcontrôleurs — Machine à états du contrôle d'accès

## 1. Contexte matériel

Chaque borne de contrôle d'accès est pilotée par un **ESP32** relié à :
- un lecteur QR/NFC pour la lecture du billet numérique,
- un servo-moteur / électro-aimant pour le portillon,
- le module Wi-Fi intégré pour la communication IoT (MQTT, voir `/iot/protocol.md`).

## 2. Diagramme d'état

```
                    ┌───────────────┐
        ┌──────────▶│  VERROUILLE   │◀─────────────────────────┐
        │           └───────┬───────┘                          │
        │                   │ BADGE_PRESENTE                   │
        │                   ▼                                  │
        │           ┌───────────────┐                          │
        │           │ LECTURE_BILLET│                          │
        │           └───────┬───────┘                          │
        │      ┌────────────┼─────────────┐                    │
        │      │ valide     │ invalide    │ timeout            │
        │      ▼            ▼             ▼                    │
        │ ┌───────────┐ ┌─────────────┐ ┌────────┐              │
        │ │VERIFICATION│ │ACCES_REFUSE │ │ ERREUR │              │
        │ └─────┬──────┘ └──────┬──────┘ └───┬────┘              │
        │       │ valide        │PORTILLON_REFERME│RESET_MAINTENANCE
        │       ▼               └───────────────────────────────┘
        │ ┌───────────────┐
        │ │ ACCES_AUTORISE │
        │ └───────┬────────┘
        │         │ PORTILLON_REFERME
        └─────────┘

  (capacité pleine détectée en VERIFICATION -> CAPACITE_ATTEINTE -> PORTILLON_REFERME -> VERROUILLE)
```

## 3. Table des transitions

| État courant | Événement | État suivant | Action déclenchée |
|---|---|---|---|
| VERROUILLE | BADGE_PRESENTE | LECTURE_BILLET | Activation lecteur QR/NFC |
| LECTURE_BILLET | RESULTAT_BILLET_VALIDE | VERIFICATION | Requête backend (capacité + créneau) |
| LECTURE_BILLET | RESULTAT_BILLET_INVALIDE | ACCES_REFUSE | Publication IoT `DENIED` |
| LECTURE_BILLET | TIMEOUT_RESEAU | ERREUR | Publication IoT `ERROR`, LED rouge clignotante |
| VERIFICATION | RESULTAT_BILLET_VALIDE | ACCES_AUTORISE | Ouverture portillon, publication IoT `GRANTED` |
| VERIFICATION | RESULTAT_CAPACITE_PLEINE | CAPACITE_ATTEINTE | Publication IoT `CAPACITY_FULL`, message écran "Salle pleine" |
| VERIFICATION | RESULTAT_BILLET_INVALIDE | ACCES_REFUSE | Publication IoT `DENIED` |
| VERIFICATION | TIMEOUT_RESEAU | ERREUR | Publication IoT `ERROR` |
| ACCES_AUTORISE | PORTILLON_REFERME | VERROUILLE | Fermeture portillon après temporisation (3s) |
| ACCES_REFUSE | PORTILLON_REFERME | VERROUILLE | Retour repos |
| CAPACITE_ATTEINTE | PORTILLON_REFERME | VERROUILLE | Retour repos |
| ERREUR | RESET_MAINTENANCE | VERROUILLE | Réinitialisation manuelle par l'équipe technique |

Toute paire (état, événement) non listée ci-dessus est **ignorée et journalisée**
(comportement défensif) plutôt que de provoquer un comportement indéfini — un
principe important sur un système embarqué qui contrôle un accès physique.

## 4. Scénarios d'erreur couverts

1. **Billet invalide / déjà utilisé** → `ACCES_REFUSE`, portillon reste fermé.
2. **Salle à capacité maximale** → `CAPACITE_ATTEINTE`, portillon reste fermé,
   message affiché au visiteur, alerte optionnelle vers l'équipe si la file
   d'attente s'allonge (couplé au capteur d'affluence).
3. **Panne réseau / backend injoignable** (timeout > 3s) → `ERREUR`, la borne
   se met en sécurité (portillon verrouillé), nécessite un `RESET_MAINTENANCE`
   manuel ou automatique après rétablissement réseau.
4. **Transition imprévue** (ex. badge présenté deux fois très rapidement en
   VERIFICATION) → ignorée et journalisée, aucun changement d'état non prévu.

Voir `/access_control/state_machine.py` pour l'implémentation exécutable et
les 4 scénarios de démonstration.
