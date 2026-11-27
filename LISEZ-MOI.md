# GodTower – fichiers du jeu

Ce dépôt contient tout ce que le launcher GodTower installe chez les joueurs.

- `client/mods/` : nos propres mods (ex. `bestiaire-x.y.z.jar`). Pour mettre à jour un mod : remplacer le fichier, puis pousser sur `main`.
- `launcher-settings.json` : version de Minecraft et de NeoForge, adresse du serveur (`server`), et les mods externes (`external`) que le launcher télécharge depuis leur source officielle (Modrinth). Ces mods ne sont jamais copiés dans ce dépôt (licences).
- `client/manifest.json` : généré automatiquement (GitHub Actions « Mettre à jour le manifest ») à chaque modification de `client/` ou de `launcher-settings.json`. Ne pas le modifier à la main.

Les dossiers `mods`, `shaderpacks` et `resourcepacks` sont gérés par le launcher : un fichier retiré d'ici est aussi retiré chez les joueurs (sauf les mods qu'ils ajoutent eux-mêmes via « Mes mods »).
