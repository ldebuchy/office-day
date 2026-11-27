# Guide du contenu

Tout le contenu du jeu (étages, personnages, quêtes, textes, trophées, sons) se modifie dans les fichiers JSON de `src/data/` et dans `assets/`, sans toucher au code. Ce guide décrit chaque fichier et la façon de vérifier ses modifications.

| Fichier | Contenu |
|---|---|
| `assets_manifest.json` | Liste des images, polices, sons et musiques, avec leur chemin dans `assets/` |
| `floors.json` | Les étages et ce qui est posé dessus : objets et personnages |
| `tasks.json` | Les tâches : cible, mécanique de quête, dépendances |
| `timeline.json` | Les répliques programmées à une heure donnée |
| `trophies.json` | Les trophées et leur condition d'obtention |
| `strings_fr.json`, `strings_en.json` | **Tous** les textes affichés, en français et en anglais |

Après chaque modification, lancez `python -m pytest` :
- `tests/test_data_integrity.py` signale les identifiants qui ne correspondent à rien, les fichiers manquants et les textes absents d'une des deux langues ;
- `tests/test_layout.py` signale les sprites mal cadrés et les objets qui se chevauchent ou débordent du décor.

## Assets

Chaque asset est déclaré dans `assets_manifest.json`, puis appelé par sa clé dans le code ou les données.

```json
"images": {
  "employee_3": { "path": "sprites/employee_3.png", "frame_w": 73, "frame_h": 109 }
}
```

- `frame_w` / `frame_h` fixent la taille d'affichage. L'image est redimensionnée pour tenir dans ce cadre, en gardant ses proportions.
- **Un sprite d'objet doit être recadré au ras de son dessin**, sans marge transparente. Une marge serait comptée dans la taille, donc le dessin serait rapetissé, et la marge du bas le ferait flotter au-dessus du sol. Les personnages sont l'exception : la marge au-dessus de leur tête donne leur taille relative, et ils ont tous le même canevas (200 × 480).
- Repère d'échelle : un personnage mesure 109 px, soit environ 1,75 m. Une plante en pot fait 72 px, une imprimante 80 px, une fontaine à eau 60 px.
- Un asset déclaré mais introuvable ne fait pas planter le jeu : il est remplacé par un damier gris bordé de rouge. `python tools/asset_check.py` liste ces assets manquants.
- Les sons vont dans `audio.sfx` et les musiques dans `audio.music`. Un champ `volume` facultatif (entre 0 et 1) règle le volume. Pour les effets sonores, préférez l'**OGG** : un WAV pèse 15 à 30 fois plus lourd.

La vue montre trois étages de 200 px de haut. L'ascenseur est centré à x = 90, et le sol de chaque étage est sa dernière ligne de pixels : les sprites y sont posés par le bas.

Objets et personnages se placent dans la **zone de bureau**, de x = 200 (fin du mur de l'ascenseur) à x = 1140 (avant l'extincteur du décor) : `OFFICE_MIN_X` et `OFFICE_MAX_X` dans `src/world/geometry.py`. Les personnages qui se promènent restent aussi dans cette zone.

## Étages et objets (`floors.json`)

```json
"floors": {
  "23": {
    "objects": [
      { "id": "printer_97", "kind": "printer", "x": 520, "props": { "jammed": true } },
      { "id": "angela_martin", "kind": "npc", "x": 240, "props": { "name": "Angela", "sprite_key": "employee_5", "dialogue_key": "angela" } }
    ]
  }
}
```

- `id` est unique dans tout le bâtiment ; c'est lui que les tâches ciblent.
- `x` est le centre de l'objet. Le sprite doit tenir entier dans la zone de bureau et ne pas chevaucher un autre sprite de l'étage, personnages compris (à leur position de départ). Deux centres sont espacés d'au moins 50 px.
- `kind` fixe le sprite de l'objet (table `KIND_SPRITES` de `src/scenes/world_renderer.py`) et les textes associés. Les kinds `window` et `vents` désignent un élément déjà dessiné sur le fond (la baie vitrée, la grille d'aération) : rien n'est affiché, l'objet est seulement un point d'interaction. Un kind absent des deux listes s'affiche en damier et fait échouer les tests.
- Touche E : le joueur parle au personnage ou utilise l'objet **le plus proche**, à moins de 50 px.
- Effets visuels : une plante avec `"thirst"` supérieur à 0.7 est jaunie, une imprimante `"jammed": true` est rougie. Une fois leur tâche faite, elles reprennent leur couleur. Les papiers (`papers`) et les objets à ramasser (`pickup`) disparaissent quand le joueur les prend.
- Le nom de l'étage affiché dans le HUD vient de la clé `floors.<numéro>` des fichiers de textes.

## Personnages

Un personnage est un objet de `kind` `"npc"`. Ses `props` décrivent son comportement quand le joueur lui parle (touche E). Les étapes sont essayées dans cet ordre :

1. **Une tâche disponible le cible** (`npc_id` dans `tasks.json`) et le joueur a l'objet requis : la tâche est terminée, puis le personnage dit le `done_dialogue` de la tâche.
2. **`offers`** : la première fois qu'on lui parle, il propose ces tâches annexes et dit `offer_dialogue`.
3. **`wait_dialogue`** : tant que ses tâches proposées ne sont pas finies, il dit cette réplique.
4. **`progress_dialogues`** : une liste de `{"until": "M3", "key": "..."}`. La première entrée dont la tâche `until` n'est pas terminée donne la réplique.
5. Sinon, il dit `dialogue_key`.

Autres props : `name` (affiché au-dessus de la tête), `sprite_key`, et `"static": true` pour qu'il ne se déplace pas.

Exemple, le garde de l'accueil :

```json
"props": { "name": "Ryan", "sprite_key": "employee_1", "dialogue_key": "guard_morning",
           "offers": ["S6", "S6b"], "offer_dialogue": "guard_offer_badge" }
```

Une réplique est une clé de `dialogues` dans les fichiers de textes. Sa valeur est une liste de phrases. Le personnage en dit **une au hasard**, sauf si la clé contient `_after_`, `_offer_`, `_coffee`, `_badge` ou `ambient_` : il les dit alors **toutes, dans l'ordre**.

## Tâches (`tasks.json`)

```json
{ "id": "S1", "type": "interaction", "floor": 23, "interactable_id": "plant_97",
  "action": "interact", "dependencies": ["water_plants"], "needs_flag": "has_water",
  "reward_points": 5, "priority": 10, "tags": ["auto"] }
```

**Disponibilité.** Une tâche apparaît dans le HUD quand toutes ses `dependencies` sont terminées **et** qu'elle remplit l'une de ces conditions :
- elle est principale (dans `main_tasks`) ;
- elle porte le tag `"auto"` ;
- un personnage l'a proposée (`offers`).

**Cible.** La tâche vise un personnage (`npc_id`) ou un objet (`interactable_id`). `"papers_97_*"` désigne tous les objets dont l'id commence par `papers_97_`.

**Mécanique** (`action`) :

| Action | Effet |
|---|---|
| `interact`, `talk`, `collect`, `deliver` | La tâche se termine dès l'interaction |
| `collect_multi` | Il faut interagir avec `collect_goal` objets **différents** du groupe |
| `linger` | Affiche un moment de pause de `linger_seconds` secondes |

**Objets portés.** Ce sont des drapeaux :
- `gives_flag` : drapeau donné quand la tâche se termine ;
- `needs_flag` : drapeau requis pour la terminer (sinon le joueur pense « Il me manque quelque chose... ») ;
- `clears_flag` : drapeau retiré quand la tâche se termine.

Par exemple, « prendre de l'eau » donne `has_water`, qu'il faut ensuite avoir pour arroser.

Les autres champs :
- `type` (`interaction`, `dialogue` ou `collection`) sert aux trophées par catégorie ;
- `priority` départage deux tâches disponibles sur la même cible ;
- `done_dialogue` est la réplique du personnage ciblé une fois la tâche finie.

Le titre, la description et le message de fin d'une tâche sont dans les fichiers de textes, sous `task_text.<id>`.

## Textes et traductions

Tout texte affiché vient de `strings_fr.json` ou `strings_en.json`. Les deux fichiers ont exactement les mêmes clés.

| Section | Usage |
|---|---|
| `ui` | Menus, pause, HUD, résumé |
| `hint` | Indices en bas de l'écran (`hint.object.<kind>` pour les objets) |
| `notify` | Notifications |
| `interact` | Pensées du joueur : `feedback.<kind>` quand une tâche est faite, `hint.<kind>` quand il n'y a rien à faire |
| `chatter` | Discussions au hasard entre collègues |
| `dialogues` | Répliques des personnages |
| `task_text`, `trophies`, `floors` | Titres et descriptions |
| `credits` | Lignes de l'écran des crédits, au format `[texte, style]` (`title`, `h2`, `body` ou `space`) |

Dans le code, un texte s'obtient avec `t("ui.pause.resume")`, ou `t("notify.task_done", title=...)` pour un texte à paramètres. Si une clé manque dans la langue choisie, c'est le texte français qui s'affiche. Si elle manque aussi en français, c'est la clé elle-même, et un avertissement apparaît dans les logs.

La police Pixellari ne contient pas tous les caractères Unicode : `•`, `✓` ou les emojis s'affichent en carré vide. Un test vérifie que chaque caractère des fichiers de textes existe dans la police.

## Timeline (`timeline.json`)

```json
{ "at": "09:06", "npc": "dwight_schrute_it", "bubble": "ambient_1" }
```

À l'heure de jeu `at`, le personnage `npc` dit la réplique `bubble`. Une entrée de la forme `{"at": "HH:MM", "emit": "NOM"}` émet à la place un événement `NOM` sur l'event bus, pour un futur système qui s'y abonnerait.

## Trophées (`trophies.json`)

```json
{ "id": "explorateur", "condition": { "type": "floors_visited", "min_floors": 5 } }
```

Les types de condition sont implémentés dans `src/world/trophies.py` :

| Type | Paramètres | Obtenu quand… |
|---|---|---|
| `task_completed` | `task_id` | la tâche est terminée |
| `tasks_count` | `task_type`, `min_count` | assez de tâches de ce type sont terminées |
| `all_main_tasks`, `all_tasks` | aucun | toutes les tâches principales (ou toutes les tâches) sont terminées |
| `time_limit` | `max_minutes`, `tasks` | les tâches principales (ou toutes, si `"tasks": "all_tasks"`) sont faites en moins de ce temps réel |
| `floors_visited` | `min_floors` | le joueur a visité assez d'étages |
| `all_npcs_talked` | aucun | le joueur a parlé à tous les personnages |
| `elevator_uses` | `min_uses` | le joueur a fait assez de trajets en ascenseur |
| `tasks_same_floor` | `min_tasks` | assez de tâches sont terminées sur un même étage |
| `task_in_final_minutes` | `final_minutes` | une tâche est terminée dans les dernières minutes |
| `help_per_floor` | aucun | une tâche est terminée à chaque étage |
| `tasks_in_floor_order` | `min_tasks` (4 par défaut) | le joueur n'est jamais revenu sur un étage qu'il avait quitté |

Le nom et la description de chaque trophée sont dans les fichiers de textes, sous `trophies.<id>`.
