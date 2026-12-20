# 🚗 Serveur GTA V (FiveM) – Freeroam FR

Kit prêt à l'emploi pour héberger ton propre serveur multijoueur GTA V avec **FiveM**
(la plateforme officielle de serveurs modés, appartenant à Rockstar Games).

## Ce qu'il te faut

| | |
|---|---|
| **Joueurs** | GTA V légal (Steam, Epic ou Rockstar) + le client **FiveM** (https://fivem.net) |
| **Machine serveur** | Windows 10/11 ou Linux (Ubuntu/Debian), 4 Go de RAM, 2 cœurs minimum. GTA V n'a **pas** besoin d'être installé sur le serveur. |
| **Clé de licence** | Gratuite, sur https://portal.cfx.re → *Server Registration Keys* (connexion avec un compte Cfx.re) |
| **Réseau** | Port **30120** ouvert en **TCP et UDP** |

## Installation

### 🪟 Windows
1. Télécharge ce dossier `serveur-gta5`.
2. Clic droit sur **`installer.ps1`** → *Exécuter avec PowerShell*.
3. Ouvre `server-data\licence.cfg` et colle ta clé à la place de `COLLE_TA_CLE_ICI`.
4. Double-clique sur **`demarrer.bat`**. Autorise FXServer dans le pare-feu Windows si demandé.

### 🐧 Linux (VPS ou PC)
```bash
sudo apt install -y curl tar xz-utils git
cd serveur-gta5
chmod +x installer.sh demarrer.sh
./installer.sh
nano server-data/licence.cfg       # colle ta clé
sudo ufw allow 30120               # si le pare-feu ufw est actif
screen -S gta ./demarrer.sh        # Ctrl+A puis D pour le laisser tourner en fond
```

Quand la console affiche `Server license key authentication succeeded` et `Started resource essentiels`, c'est bon.

## Se connecter

Lance FiveM → touche **F8** → tape :
- sur le même PC : `connect localhost`
- sur le même réseau : `connect 192.168.x.x` (IP locale du serveur)
- depuis Internet : `connect TON_IP_PUBLIQUE:30120`

Pour que tes amis se connectent depuis chez eux, il faut **rediriger le port 30120 (TCP+UDP)** dans l'interface
de ta box (Freebox, Livebox, SFR, Bbox…) vers l'IP locale de la machine serveur. Sur un VPS, rien à faire.
Le serveur apparaîtra aussi dans la liste publique de FiveM sous le nom défini dans `server.cfg`.

## Devenir admin

1. Connecte-toi au serveur et tape `/monid` dans le chat (touche **T**).
2. Copie la ligne `license:xxxx…`.
3. Dans `server-data/server.cfg`, ajoute :
   ```
   add_principal identifier.license:xxxx… group.admin
   ```
4. Redémarre le serveur.

## Commandes en jeu

| Commande | Effet |
|---|---|
| `/aide` | Liste des commandes |
| `/voiture [modèle]` | Fait apparaître un véhicule (`adder`, `zentorno`, `t20`, `buzzard`, `police`, `bati`…) |
| `/dv` | Supprime ton véhicule |
| `/reparer` | Répare ton véhicule |
| `/soigner` | Santé + armure au max |
| `/armes` | Pistolet, carabine, fusil à pompe, couteau |
| `/tp` | Téléportation au point placé sur la carte |
| `/meteo [type]` | `EXTRASUNNY`, `RAIN`, `THUNDER`, `FOGGY`, `SNOW`, `XMAS`… |
| `/heure [0-23]` | Change l'heure |
| `/monid` | Affiche tes identifiants |
| **Admins** : `/annonce [texte]`, `/kick [id] [raison]`, `/bring [id]`, `/goto [id]` | |

## Personnaliser

- **Nom, description, nombre de joueurs, mot de passe** → `server-data/server.cfg`
- **Message de bienvenue, véhicule par défaut, armes, réserver les commandes aux admins** →
  `server-data/resources/[local]/essentiels/config.lua`
- **Ajouter des mods/scripts** : dépose le dossier de la ressource dans `server-data/resources/`
  puis ajoute `ensure nom_du_dossier` dans `server.cfg`. Ressources sur https://forum.cfx.re/c/releases.
- **Passer en RôlePlay** : installe un framework comme **QBox / QBCore** ou **ESX** (nécessitent MariaDB).
  Le plus simple pour ça : lance `FXServer` **sans** `+exec server.cfg` → l'interface web **txAdmin**
  s'ouvre sur http://localhost:40120 et propose des recettes d'installation en un clic.

## Structure

```
serveur-gta5/
├── installer.sh / installer.ps1   # télécharge FXServer + ressources officielles
├── demarrer.sh  / demarrer.bat    # lance le serveur
├── artifacts/                     # (créé à l'installation) binaires FXServer
└── server-data/
    ├── server.cfg                 # configuration
    ├── licence.cfg                # ta clé (à créer, jamais partagée)
    └── resources/
        ├── [cfx-default]/         # (créé à l'installation) chat, spawn, gamemode…
        └── [local]/essentiels/    # nos commandes freeroam
```

## Problèmes fréquents

- **`No license key was specified`** → `licence.cfg` absent ou clé mal collée.
- **Les amis n'arrivent pas à se connecter** → port 30120 TCP+UDP pas redirigé, ou pare-feu.
- **Mettre à jour le serveur** → relance `installer.sh` / `installer.ps1` (ta config et ta clé sont conservées).
