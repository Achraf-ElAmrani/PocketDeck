# PocketDeck

Tableau de bord sur téléphone ou tablette pour piloter un PC Windows : jeux Steam, applications, Spotify, son et micro.

## Démarrage (Windows)
1. Installer Python 3 depuis https://www.python.org (cocher « Add Python to PATH »).
2. Décompresser le dossier puis double-cliquer sur `demarrer.bat`.
3. Si le pare-feu Windows le demande, autoriser **les réseaux privés seulement**.
4. Sur le téléphone (même Wi-Fi), ouvrir l'adresse affichée et taper le code PIN.

Astuce : dans le navigateur du téléphone, « Ajouter à l'écran d'accueil » donne une icône.

Au premier démarrage, `demarrer.bat` installe `pycaw` (réglage du son et du micro).

## Jeux Steam
Les jeux installés sont détectés tout seuls. Si ce n'est pas le cas, indiquer le dossier dans
`config.json` : `"steam_path": "D:/Steam"`.

## Contacts Discord
Dans Discord : Paramètres > Avancés > activer le **mode développeur**, puis clic droit sur une
conversation privée > *Copier l'identifiant du salon*. Dans `config.json` :

    "contacts": [{"name": "Alex", "channel": "123456789012345678"}]

Relancer le serveur. Un appui ouvre la conversation sur le PC ; on lance l'appel depuis Discord.

## Spotify (facultatif, Spotify Premium requis)
1. Sur https://developer.spotify.com/dashboard : *Create app*, API = **Web API**.
2. Redirect URI, exactement : `http://127.0.0.1:8765/callback`
3. Copier le *Client ID* dans `config.json` (`"spotify_client_id": "..."`).
4. Relancer le serveur, puis ouvrir **sur le PC** `http://127.0.0.1:8765/spotify/login`.

Sans Premium, l'onglet « PC » permet quand même lecture/pause, piste suivante et volume.

## Sécurité
- À utiliser uniquement sur le Wi-Fi de la maison (la connexion n'est pas chiffrée).
- Ne pas ouvrir le port 8765 sur la box Internet.
- Ne partager ni `config.json` ni `spotify_token.json`.

## Fichiers
| Fichier | Rôle |
|---|---|
| server.py | serveur web et vérification du PIN |
| pc.py | liste et lancement des applications, volume, verrouillage |
| steam.py | lecture de la bibliothèque Steam |
| spotify.py | connexion et commandes Spotify |
| web/index.html | interface mobile |

## En cas de problème
- Page inaccessible : vérifier que le téléphone est sur le même Wi-Fi (pas le réseau « invité ») et le pare-feu.
- Changer le PIN ou le port : modifier `config.json` (si le port change, adapter aussi le Redirect URI).
