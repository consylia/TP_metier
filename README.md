# TP_metier — Gestionnaire de tâches

Application web de gestion de tâches réalisée avec **HTML, CSS et JavaScript** pour le frontend et **Python** pour le backend.

## Fonctionnalités

- Créer une tâche (titre, description, échéance, priorité)
- Modifier une tâche via une fenêtre modale
- Cocher / décocher une tâche comme terminée
- Supprimer une tâche avec confirmation
- Filtrer par statut : toutes / en cours / terminées
- Rechercher par titre ou description
- Compteurs et détection des tâches en retard
- Interface responsive et notifications

## Prérequis

Python 3.9 ou supérieur. **Aucune dépendance externe** : seule la bibliothèque standard est utilisée (`http.server`, `sqlite3`, `json`, etc.).

## Lancement

```bash
python server.py
```

Ouvrez ensuite <http://127.0.0.1:8000> dans votre navigateur.

Pour changer l'adresse ou le port :

```bash
$env:HOST = "0.0.0.0"   # PowerShell
$env:PORT = "8080"
python server.py
```

Le serveur arrête proprement avec `Ctrl+C`. Les données sont conservées dans `tasks.db`, créé automatiquement au premier lancement.

## Structure du projet

```
TP_metier/
├── server.py              # Serveur HTTP + API JSON
├── db.py                  # Accès SQLite (CRUD)
├── templates/
│   └── index.html         # Interface principale
├── static/
│   ├── css/style.css      # Styles et mise en page responsive
│   └── js/app.js          # Interactions et appels API
├── tasks.db               # Base SQLite (générée automatiquement)
└── README.md
```

## API REST

| Méthode | Endpoint              | Description                         |
|---------|-----------------------|-------------------------------------|
| `GET`   | `/api/tasks`          | Liste des tâches (`?status=` `?q=`) |
| `POST`  | `/api/tasks`          | Créer une tâche                     |
| `PUT`   | `/api/tasks/{id}`     | Modifier une tâche                  |
| `DELETE`| `/api/tasks/{id}`     | Supprimer une tâche                 |

Exemple de tâche :

```json
{
  "title": "Préparer la présentation",
  "description": "Slides et démo",
  "due_date": "2026-12-05",
  "priority": "high",
  "completed": false
}
```

Les valeurs de `priority` sont `low`, `medium` ou `high`. Les filtres `status` sont `all`, `active` et `done`. Le backend valide toutes les données et renvoie des erreurs JSON explicites (code 400) en cas de champ invalide.
