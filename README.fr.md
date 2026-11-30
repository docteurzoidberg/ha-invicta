🇫🇷 Français · **🇬🇧 [Read this document in English](README.md)**

# Invicta (WiNET Control) pour Home Assistant

[![GitHub Release][releases-shield]][releases]
[![License][license-shield]](LICENSE)
[![hacs][hacsbadge]][hacs]

Intégration personnalisée qui surveille et pilote un poêle à granulés équipé d'un module Wi-Fi **WiNET Control**
(Net Software), en local et sans aucun cloud : Home Assistant dialogue avec le serveur web du module, celui qui sert
sa page web intégrée.

![logo][logoimg]

> **État : en développement.** Testée sur un seul poêle, un Invicta Fontica 8. D'autres poêles équipés d'un module
> WiNET peuvent fonctionner, mais leurs registres peuvent différer. Les retours sur d'autres modèles sont les
> bienvenus (voir [Contribuer](#contribuer)).

## Matériel testé

| Poêle | Modèle du module | Firmware du module |
|---|---|---|
| Invicta Fontica 8 | `L023_1` (modèle 1) | 0.42 |

## Ce que vous obtenez

Un appareil par poêle, avec ces entités :

| Entité | Type | Détails |
|---|---|---|
| Thermostat | `climate` | chauffage / arrêt, consigne de 5 à 40 °C par pas de 0,5 °C, température de la pièce |
| Turn on | `switch` | allume et éteint le poêle |
| Power control | `number` | puissance de 2 à 5 |
| Room ventilation fan | `fan` | de 50 à 100 % par pas de 5 % (la ventilation de ce poêle ne peut pas être coupée) |
| Status | `sensor` | Off, Waiting flame, Power on, Working, Brazzier cleaning, Final cleaning, Standby, Alarm, Alarm memory |
| Alarms | `sensor` | alarmes actives, ou « No alarm » |
| Read temperature, Set temperature, Power | `sensor` | valeurs actuelles |
| Power on, Heating | `binary_sensor` | poêle allumé (tout état sauf Off), combustion à plein régime |
| Un capteur binaire par alarme | `binary_sensor` | défaut de l'extracteur, échec d'allumage, plus de granulés, trappe à granulés ouverte, sécurité thermique, surchauffe des fumées, panne de la sonde des fumées |
| Firmware update | `binary_sensor` | allumé quand le module propose une mise à jour de son firmware (diagnostic) |
| Offline error | `binary_sensor` | allumé quand l'état du poêle ne peut pas être lu (diagnostic) |
| Name, Host, Wifi signal strength, Product model | `sensor` | diagnostic ; les trois derniers sont désactivés par défaut |

Les noms d'entités et les états sont en anglais. La version du firmware du module figure sur la page de l'appareil.

## Fonctionnement

- **Lecture en local.** L'intégration lit le module toutes les 5 secondes (état du poêle, températures, puissance,
  alarmes, puis ventilation), une requête à la fois, comme la page web du module. Après un échec, elle attend de plus
  en plus longtemps (jusqu'à 60 s) ; les entités deviennent indisponibles après 3 échecs de suite et reviennent
  seules. L'état du module (version du firmware et mise à jour disponible) est lu une fois par heure.
- **Marche et arrêt sont une bascule.** Le module n'a qu'une commande « changer d'état », qui allume ou éteint le
  poêle selon son état. Pour ne pas basculer dans le mauvais sens, l'intégration ne l'envoie que si l'état l'exige :
  « allumer » seulement quand le poêle est éteint, « éteindre » seulement quand il ne l'est pas, jamais quand l'état
  est inconnu, jamais pendant le nettoyage final, et jamais deux fois en 30 s tant que l'état n'a pas changé.
- **Alarmes.** Comme sur la page web du module, les états d'alarme (Alarm, Alarm memory) comptent comme « allumé ».
  Éteindre le poêle en alarme efface l'alarme et lance le nettoyage final.

## Installation

L'intégration n'est pas encore dans le Marketplace de Home Assistant.

**À la main :**

1. Copiez `custom_components/invicta` de ce dépôt dans le dossier `custom_components` de votre configuration Home
   Assistant (créez-le au besoin).
2. Redémarrez Home Assistant.

**HACS :** ajoutez `https://github.com/docteurzoidberg/ha-invicta` comme dépôt personnalisé (type : intégration),
installez « Invicta (Winet Based) Wifi Pellet Stove », puis redémarrez Home Assistant.

## Configuration

1. Donnez une adresse IP fixe au module WiNET (réservation DHCP sur votre box ou votre routeur).
2. Dans Home Assistant : **Paramètres** > **Appareils et services** > **Ajouter une intégration**, cherchez
   **Invicta**.
3. Saisissez l'adresse IP du module. L'intégration lit le poêle une fois avant de créer l'entrée.

Pour la retirer : **Paramètres** > **Appareils et services** > **Invicta** > **Supprimer**, puis supprimez le dossier
`custom_components/invicta` et redémarrez.

## Limites connues

- **Un seul poêle par modèle de module.** L'entrée et ses entités sont identifiées par le modèle du module (qui ne
  donne aucun numéro de série) : deux poêles du même modèle ne peuvent pas être ajoutés ensemble.
- **Valeurs figées, en cours d'analyse.** Le 2026-11-30, le module a renvoyé à l'intégration un ancien état du poêle
  pendant plusieurs minutes, puis s'est remis à jour dès l'ouverture de sa propre page web. La cause est recherchée.
- **Home Assistant 2026.12** ajoute une entrée « Invicta » intégrée, virtuelle, qui renvoie vers l'intégration
  Palazzetti (Palazzetti Connection Box, un autre module). Les installations existantes de cette intégration
  personnalisée devraient continuer à fonctionner ; l'ajout d'un nouveau poêle depuis l'interface reste à vérifier
  avec cette version.
- Pas de découverte automatique : l'adresse IP se saisit à la main.

## Carte Lovelace

Une carte assortie, qui dessine le poêle avec une flamme animée et ses commandes :
[docteurzoidberg/ha-lovelace-invicta](https://github.com/docteurzoidberg/ha-lovelace-invicta).

## Développement

```bash
pip install -r requirements_test.txt
pytest
```

Les tests tournent contre `tests/fake_winet.py`, un faux module WiNET calqué sur un vrai (registres par catégorie,
acquittement des commandes, pannes simulées, détection des requêtes simultanées). Il peut aussi tourner seul, par
exemple pour y brancher un Home Assistant de test :

```bash
python -m tests.fake_winet --port 18080
```

N'essayez jamais de commandes sur un vrai poêle que vous ne surveillez pas.

## Contribuer

Les tickets et les pull requests sont les bienvenus, surtout les retours d'autres poêles WiNET : marque et modèle du
poêle, modèle et version du firmware du module (affichés sur la page web du module), et ce qui marche ou non. Voir
[CONTRIBUTING.md](CONTRIBUTING.md).

Ce projet n'est affilié ni à Invicta ni à Net Software.

***

[hacs]: https://hacs.xyz
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[logoimg]: logo_invicta.png
[license-shield]: https://img.shields.io/github/license/docteurzoidberg/ha-invicta.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/docteurzoidberg/ha-invicta.svg?style=for-the-badge
[releases]: https://github.com/docteurzoidberg/ha-invicta/releases
