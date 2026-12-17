# MusicWidget

Lecteur de bureau Windows 10/11 : la musique vient d'un canal Telegram privé, les paroles
s'affichent en synchronisé dans deux widgets (Glass et Zen).

## Obtenir l'installateur avec GitHub

1. Créez un dépôt **privé** sur GitHub.
2. Envoyez-y le **contenu** de ce dossier (`.github` doit être à la racine) :

   ```
   git init -b main
   git add .
   git commit -m "MusicWidget 1.0.0"
   git remote add origin https://github.com/VOTRE_COMPTE/MusicWidget.git
   git push -u origin main
   ```

3. Onglet **Actions** → « Compilation Windows » → à la fin, téléchargez l'artefact
   **MusicWidget-Windows** (installateur et version portable).
4. Pour publier une version dans **Releases** : `git tag v1.0.0 && git push origin v1.0.0`.

Le workflow lance les tests, compile avec PyInstaller, fait un autotest de l'exécutable,
construit l'installateur Inno Setup, puis l'installe et le désinstalle à blanc.

Les minutes GitHub Actions d'un dépôt privé sont décomptées de votre quota.

## Premier lancement

1. L'exécutable n'est pas signé : Windows SmartScreen peut avertir
   (« Informations complémentaires » → « Exécuter quand même »).
2. Sur <https://my.telegram.org> → *API development tools*, créez une application pour obtenir
   `api_id` et `api_hash`. Ne les mettez jamais dans le dépôt : l'application les demande.
3. Saisissez numéro, code, mot de passe 2FA éventuel, puis choisissez le canal.

## Nouveautés de la 1.2.1 : bot de recherche

- **Réglages → Bot de recherche** : indiquez un bot *inline* que vous contrôlez (par exemple
  relié à votre propre serveur de stockage). Le bouton **Ajouter** de la bibliothèque ouvre une
  recherche ; le titre choisi est envoyé dans le canal de la bibliothèque, puis indexé.
- Il faut avoir déjà démarré le bot dans Telegram, et pouvoir écrire dans le canal.
- Non vérifié avec un vrai bot : seul le dialogue avec TDLib est testé (requêtes validées
  contre le schéma officiel).

## Nouveautés de la 1.2 : refonte graphique

- **Couleur d'accent qui suit la pochette** du morceau en cours (widgets, boutons, sélection).
- **Fenêtre principale** : barre latérale, liste avec grandes pochettes, **grilles d'albums,
  d'artistes et de playlists**, barre de lecture toujours visible, réglages en cartes avec
  interrupteurs.
- **Widgets Glass et Zen** redessinés (boutons vectoriels, halo, fond flou de la pochette en
  Zen, commandes qui se révèlent au survol).
- Limite connue : le flou *réel* des fenêtres situées derrière un widget (effet acrylique de
  Windows) n'est pas inclus ; le style de verre est simulé par un dégradé et la pochette floutée.

## Nouveautés de la 1.1

- **Bibliothèque** : navigation par albums, artistes, favoris, récemment lus et **playlists**
  (clic droit : créer, renommer, supprimer, ajouter, réordonner) ; pochettes affichées ; la
  recherche ignore les accents et la casse.
- **Préchargement** : pendant qu'un morceau joue, le suivant se télécharge discrètement.
- **File d'attente** persistante (elle revient au prochain lancement), réordonnable par
  glisser-déposer, enregistrable en playlist.
- **Minuteur de sommeil** (15 min à 1 h, ou fin du morceau) et **vitesse** de lecture.
- **Économie de ressources** : widgets masqués = aucun calcul, moins d'écritures disque.
- Mise à jour depuis la 1.0 : la base est migrée automatiquement, rien n'est perdu.

## Utilisation

| Action | Commande |
|---|---|
| Opacité d'un widget | Molette (Ctrl + molette sur les paroles si le défilement auto est coupé) |
| Déplacer / redimensionner | Glisser le fond / coin inférieur droit |
| Aller à une ligne | Double-clic sur la ligne |
| Afficher / masquer les widgets | Ctrl+Alt+M |
| Ignorer la souris (oui / non) | Ctrl+Alt+T |
| Lecture / pause | Ctrl+Alt+P ou touches multimédia |
| Éditeur : lecture / marquer la ligne | F5 / F8 |
| Dans un widget | Espace lecture/pause, ← → ±5 s, ↑ ↓ volume, N / P suivant / précédent |
| Minuteur, vitesse, playlist | Menu « ⋮ » du widget Glass, clic droit sur Zen, ou icône de la zone de notification |

La croix d'un widget demande : réduire ou quitter. La fermeture de la bibliothèque ou de
l'éditeur ferme seulement cette fenêtre.

Données : `%LOCALAPPDATA%\MusicWidget` (conservées lors des mises à jour).

## Limites connues

- **Albums** : Telegram ne fournit pas l'album. Il est connu une fois le morceau lu (tags du
  fichier) ou ses paroles trouvées ; les autres sont rangés dans « Sans album ».
- **Pochettes** : chargées pour les lignes affichées ; certains fichiers n'en ont pas.
- **Playlists** : un morceau n'y figure qu'une fois.
- **Pas** de lecture sans silence entre morceaux (gapless), d'égaliseur ni de bandeau média Windows.

- **Lecture progressive** : MP3, OGG, FLAC et AAC démarrent pendant le téléchargement ; les
  M4A/MP4 et WAV démarrent une fois complets. Avancer au-delà de la partie reçue fait patienter.
- **Genius** : son API ne fournit pas le texte des paroles. Avec un jeton, l'application ouvre
  seulement la page du morceau.
- **Suppressions dans le canal** faites pendant que l'application est fermée : le morceau reste
  listé et affiche « Publication introuvable » à la lecture s'il n'est pas en cache.
- **Effet de verre** : transparence et dégradé, sans flou de l'arrière-plan.
- Les fichiers audio en cache et les paroles sont stockés en clair ; `api_hash` et la clé de la
  base Telegram sont protégés par le chiffrement Windows (DPAPI).

## Recette à faire sur votre PC (critères du cahier des charges, §15)

Les tests automatiques ne peuvent pas couvrir un vrai compte ni le son :

- [ ] Connexion, choix du canal, indexation complète (1–3)
- [ ] Lecture MP3 et M4A, relecture hors connexion (4–6)
- [ ] Paroles trouvées et synchronisées (7–8)
- [ ] Widgets au premier plan, molette, déplacement, taille (12–14)
- [ ] Fermeture, arrière-plan, zone de notification, démarrage avec Windows (15–17)

## Développement

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest
python main.py
```

Structure : `core/` (assemblage, Windows), `telegram/`, `music/`, `lyrics/`, `database/`,
`interface/`, `installer/`, `tests/`.
