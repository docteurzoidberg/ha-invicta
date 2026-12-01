<p align="right">🇫🇷 Français · <b>🇬🇧 <a href="README.md">Read in English</a></b></p>

<p align="center">
  <img src="logo_invicta.png" alt="Invicta" width="280">
</p>

<h1 align="center">Invicta WiNET Control pour Home Assistant</h1>

<p align="center">
  Pilotez votre poêle à granulés depuis Home Assistant, en local : ni cloud, ni appli, juste votre module Wi-Fi.
</p>

<p align="center">
  <a href="#-installation"><img src="https://img.shields.io/badge/Marketplace-custom_repository-41BDF5.svg?style=for-the-badge" alt="Dépôt personnel de la Marketplace"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.11%2B-18BCF2.svg?style=for-the-badge&logo=homeassistant&logoColor=white" alt="Home Assistant 2026.11+">
  <img src="https://img.shields.io/badge/IoT%20class-local%20polling-4CAF50.svg?style=for-the-badge" alt="Local polling">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/docteurzoidberg/ha-invicta.svg?style=for-the-badge" alt="Licence"></a>
  <a href="https://github.com/docteurzoidberg/ha-invicta/commits/master"><img src="https://img.shields.io/github/last-commit/docteurzoidberg/ha-invicta.svg?style=for-the-badge" alt="Dernier commit"></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=docteurzoidberg&repository=ha-invicta&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Ouvrir dans HACS"></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=invicta_winet"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Ajouter l'intégration"></a>
</p>

<p align="center">
  <img src="docs/images/fr/card.png" alt="La carte Lovelace Invicta, poêle en chauffe" width="460">
</p>

> [!NOTE]
> **En développement.** Testée sur un poêle, un Invicta Fontica 8. Cette intégration est faite pour les **poêles à
> granulés Invicta** équipés d'un module WiNET Control ; pour les autres marques, voir
> [autres poêles WiNET](#autres-poêles-winet).

## ✨ Fonctionnalités

- 🌡️ **Thermostat** : chauffage / arrêt, consigne de 5 à 40 °C par pas de 0,5 °C, température de la pièce.
- 🔥 **Marche / arrêt** protégés : l'état est relu juste avant, pour ne jamais basculer le poêle dans le mauvais sens.
- ⚡ **Puissance** de 2 à 5, et **ventilation** de 50 à 100 %.
- 📊 **État** du poêle (allumage, chauffe, nettoyage, veille, alarme…) et **alarmes**, chacune son capteur.
- 🔔 **Mise à jour du firmware** signalée quand le module en propose une.
- 🏠 **100 % local** : Home Assistant dialogue avec le serveur web du module, comme sa page web intégrée.
- 🛟 **Lecture robuste** : une requête à la fois, délai croissant après une erreur, reprise automatique.

## 📸 Captures

| Page de l'appareil | Carte Lovelace, trois couleurs |
|:---:|:---:|
| <img src="docs/images/fr/device.png" alt="Page de l'appareil dans Home Assistant" width="480"> | <img src="docs/images/fr/card-colors.png" alt="Carte en rouge, noir et gris" width="320"> |

La carte est un projet à part : [ha-lovelace-invicta](https://github.com/docteurzoidberg/ha-lovelace-invicta). La version
2.1 de l'intégration demande la version 2.1 de la carte ou plus récente (les capteurs d'état et d'alarmes donnent des
clés au lieu de textes anglais).

## 🔥 Poêles pris en charge

| Poêle | Modèle du module | Firmware du module | État |
|---|---|---|:---:|
| Invicta Fontica 8 | `L023_1` (modèle 1) | 0.42 | ✅ testé |
| Autres poêles avec un module WiNET Control | ? | ? | ❔ non testé, retours bienvenus |

Le modèle et la version du firmware sont affichés sur la page web du module (`http://<IP du module>/`).

### Autres poêles WiNET

Le module WiNET Control équipe des poêles de plusieurs marques, dont les registres diffèrent. Pour une autre marque
qu'Invicta, voyez une intégration faite pour elle, par exemple
[thermorossi-ha](https://github.com/notarobot63/thermorossi-ha) (Thermorossi) ou
[ha-ravelli-smart-wifi](https://github.com/Greite/ha-ravelli-smart-wifi) (Ravelli), toutes deux dans le catalogue
de la Marketplace.

## 📦 Installation

L'intégration n'est pas encore dans le catalogue de la Marketplace : ajoutez-la comme dépôt personnel. La
Marketplace fait partie de Home Assistant depuis 2026.11 (elle remplace HACS) et s'ouvre depuis **Paramètres**.

### Marketplace (recommandé)

1. Cliquez sur le bouton **Ouvrir votre instance Home Assistant** ci-dessus : il ouvre la Marketplace et propose
   d'ajouter le dépôt. Ou, dans la Marketplace, ajoutez `https://github.com/docteurzoidberg/ha-invicta` avec le
   bouton **Ajouter grâce à un lien** en haut (type : intégration).
2. Installez **Invicta WiNET pellet stove**.
3. Redémarrez Home Assistant.

<details>
<summary>Installation à la main</summary>

1. Copiez `custom_components/invicta_winet` de ce dépôt dans le dossier `custom_components` de votre configuration Home
   Assistant (créez-le au besoin).
2. Redémarrez Home Assistant.

</details>

## ⚙️ Configuration

1. Donnez une **adresse IP fixe** au module WiNET (réservation DHCP sur votre box ou votre routeur).
2. Cliquez sur le bouton **Ajouter l'intégration** ci-dessus, ou allez dans **Paramètres** > **Appareils et
   services** > **Ajouter une intégration** et cherchez **Invicta WiNET**.
3. Choisissez le module du poêle parmi ceux trouvés sur le réseau, ou saisissez son adresse IP. L'intégration demande
   au module son identifiant (`WINET-` et 8 chiffres hexadécimaux, port UDP 1025) et lit le poêle une fois avant de
   créer l'entrée.

Home Assistant trouve aussi les modules WiNET de lui-même quand ils demandent une adresse sur le réseau (nom d'hôte
DHCP `WINET-…`) : le poêle apparaît alors sous **Découvertes** dans **Paramètres** > **Appareils et services**.

Plusieurs poêles, même du même modèle, peuvent être ajoutés : chaque module a son propre identifiant. Quand un poêle
change d'adresse IP, l'intégration le suit dès que le module redemande une adresse ; ajouter de nouveau le poêle met
aussi à jour l'adresse de son entrée.

<details>
<summary>Mise à jour depuis le domaine <code>invicta</code> (versions antérieures à 2.0)</summary>

L'intégration est passée du domaine `invicta`, pris par une entrée intégrée à Home Assistant à partir de 2026.12, à
`invicta_winet`. Les entités ne sont pas reprises, leur historique n'est donc pas conservé :

1. **Paramètres** > **Appareils et services** > **Invicta** > **Supprimer**.
2. Supprimez le dossier `custom_components/invicta` (ou désinstallez l'ancienne version depuis la Marketplace), installez
   celle-ci et redémarrez Home Assistant.
3. Ajoutez de nouveau le poêle, puis mettez à jour tableaux de bord et automatisations : les identifiants d'entité
   viennent désormais du nom de l'appareil, par exemple `sensor.poele_salon_etat`.

</details>

<details>
<summary>Désinstallation</summary>

**Paramètres** > **Appareils et services** > **Invicta WiNET** > **Supprimer**, puis supprimez le dossier
`custom_components/invicta_winet` (ou désinstallez depuis la Marketplace) et redémarrez Home Assistant.

</details>

## 🧩 Entités

<details>
<summary>Un appareil par poêle, 25 entités (cliquez pour déplier)</summary>

| Entité | Type | Détails |
|---|---|---|
| Thermostat | `climate` | chauffage / arrêt, consigne de 5 à 40 °C par pas de 0,5 °C, température de la pièce |
| Marche/arrêt | `switch` | allume et éteint le poêle ; affiché éteint en alarme |
| Effacer l'alarme | `button` | efface une alarme (le poêle fait alors son nettoyage final et s'éteint) ; disponible seulement en alarme |
| Réglage de puissance | `number` | puissance de 2 à 5 |
| Ventilation | `fan` | de 50 à 100 % par pas de 5 % (la ventilation de ce poêle ne peut pas être coupée) |
| État | `sensor` (énumération) | `off`, `wait_for_flame`, `power_on`, `work`, `brazier_cleaning`, `final_cleaning`, `standby`, `alarm`, `alarm_memory`, affichés dans la langue de Home Assistant (Éteint, Attente de flamme, Allumage, Chauffe…) |
| Alarmes | `sensor` (énumération) | `none`, ou la première alarme active, comme l'appli web du module (`no_pellets`, `failed_ignition`…), traduites ; l'attribut `active_alarms` liste toutes les alarmes actives |
| Température ambiante, Consigne, Puissance | `sensor` | valeurs actuelles |
| Allumé, Chauffe | `binary_sensor` | poêle allumé (tout état sauf Off, Alarm et Alarm memory), combustion à plein régime |
| Un capteur binaire par alarme | `binary_sensor` | défaut de l'extracteur, échec d'allumage, plus de granulés, trappe à granulés ouverte, sécurité thermique, surchauffe des fumées, panne de la sonde des fumées |
| Mise à jour du firmware | `binary_sensor` | allumé quand le module propose une mise à jour de son firmware (diagnostic) |
| État inconnu | `binary_sensor` | allumé quand le module renvoie un état du poêle inconnu de l'intégration ; quand le module ne répond plus, les entités deviennent indisponibles (diagnostic) |
| Nom du module, Adresse, Signal Wi-Fi, Modèle du module | `sensor` | diagnostic ; les trois derniers sont désactivés par défaut |

Les noms d'entités sont traduits (anglais et français) et suivent le nom de l'appareil, qui est le nom donné au
module WiNET dans sa page web (16 caractères au plus, sans accent : le module les refuse). Les états restent en
anglais. Les installations existantes gardent leurs entity_id. La version du firmware du module
figure sur la page de l'appareil.

</details>

## 🛠️ Fonctionnement

<details>
<summary>Lecture, protections de la marche / arrêt et alarmes</summary>

- **Lecture en local.** L'intégration lit le module toutes les 5 secondes (état du poêle, températures, puissance,
  alarmes, puis ventilation), une requête à la fois, comme la page web du module. Après un échec, elle attend de plus
  en plus longtemps (jusqu'à 60 s) ; les entités deviennent indisponibles après 3 échecs de suite et reviennent
  seules. L'état du module (version du firmware et mise à jour disponible) est lu une fois par heure.
- **Marche et arrêt sont une bascule.** Le module n'a qu'une commande « changer d'état », qui allume ou éteint le
  poêle selon son état. Pour ne pas basculer dans le mauvais sens, l'intégration relit d'abord l'état du poêle (deux
  fois, comme la page web du module), puis n'envoie la commande que si cet état frais l'exige : « allumer » seulement
  quand le poêle est éteint, « éteindre » seulement pendant l'allumage ou la chauffe, jamais quand l'état est
  inconnu, en veille ou pendant le nettoyage final, et pas une seconde fois tant que le poêle n'a pas confirmé la
  première (l'interrupteur affiche entre-temps l'état demandé). Une commande qui ne peut pas partir est signalée
  dans Home Assistant, avec sa raison. Le protocole est pris en charge par la bibliothèque
  [aiowinet](https://github.com/docteurzoidberg/aiowinet/tree/multi-dialect).
- **Alarmes.** En alarme (Alarm, Alarm memory), le poêle a cessé de brûler et attend l'utilisateur : il est affiché
  éteint, « allumer » est refusé, et le bouton **Clear alarm** efface l'alarme, ce qui lance le nettoyage final ; le
  poêle s'éteint ensuite et peut être rallumé.

</details>

## ⚠️ Limites connues

- **Valeurs figées, en cours d'analyse.** Le 2026-11-30, le module a renvoyé à l'intégration un ancien état du poêle
  pendant plusieurs minutes, puis s'est remis à jour dès l'ouverture de sa propre page web. La cause est recherchée.
- **Home Assistant 2026.12** ajoute une entrée « Invicta » intégrée, virtuelle, qui renvoie vers l'intégration
  Palazzetti (Palazzetti Connection Box, un autre module). Cherchez **Invicta WiNET** pour ajouter le poêle.
- La découverte passe par une diffusion UDP et par le DHCP : un module sur un autre réseau (VLAN) n'est pas trouvé,
  saisissez alors son adresse.

## 🧪 Développement

Le protocole WiNET est pris en charge par la bibliothèque
[aiowinet](https://github.com/docteurzoidberg/aiowinet/tree/multi-dialect) (un fork d'aiopelletstove, paquet
`aiopelletstove`) : une requête à la fois, reconnaissance du format de réponse du module, garde contre une seconde
bascule marche/arrêt. Tant qu'elle n'est pas publiée sur PyPI, `manifest.json` l'installe depuis une archive GitHub
à un commit précis, épinglée sur une version propre (`<URL de l'archive>#aiopelletstove==2.0.0.dev2`) : Home
Assistant l'installe une fois, puis vérifie la version installée à chaque démarrage. Chaque nouveau commit de la
bibliothèque utilisé ici demande une nouvelle version.

<details>
<summary>Tests et faux module</summary>

```bash
pip install -r requirements_test.txt
pytest tests
```

`tests_ha/` fait tourner l'intégration dans Home Assistant (démarrage, nouvel essai, déchargement, parcours de
configuration) avec pytest-homeassistant-custom-component, dans un environnement à part, car cet outil épingle sa
propre version de Home Assistant :

```bash
pip install -r requirements_test_ha.txt
pytest -p no:cacheprovider tests_ha
```

La CI lance les deux, `ruff check` et `ruff format --check`, hassfest et la validation HACS.

Les tests tournent contre `tests/fake_winet.py`, un faux module WiNET calqué sur un vrai (registres par catégorie,
acquittement des commandes, pannes simulées, détection des requêtes simultanées). Il peut aussi tourner seul, par
exemple pour y brancher un Home Assistant de test :

```bash
python -m tests.fake_winet --port 18080
```

N'essayez jamais de commandes sur un vrai poêle que vous ne surveillez pas.

</details>

## 🤝 Contribuer

Les tickets et les pull requests sont les bienvenus, surtout les retours d'autres poêles WiNET : marque et modèle du
poêle, modèle et version du firmware du module, et ce qui marche ou non. Voir [CONTRIBUTING.md](CONTRIBUTING.md).

## 📄 Licence

[MIT](LICENSE). Ce projet n'est affilié ni à Invicta ni à Net Software.
