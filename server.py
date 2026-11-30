"""Serveur HTTP et API JSON du gestionnaire de tâches.

Aucune dépendance externe : uniquement la bibliothèque standard de Python.

Lancement :
    python server.py

L'application est alors disponible sur http://127.0.0.1:8000
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import db

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
MAX_BODY_SIZE = 1_000_000

ALLOWED_FIELDS = {"title", "description", "due_date", "priority", "completed"}
PRIORITIES = {"low", "medium", "high"}
STATUSES = {"all", "active", "done"}

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}

TASK_ID_RE = re.compile(r"^/api/tasks/(\d+)$")


class ValidationError(ValueError):
    """Erreur liée aux données envoyées par le client."""


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str) and value.lower() in {"true", "false", "1", "0"}:
        return value.lower() in {"true", "1"}
    raise ValidationError("Le champ 'completed' doit être un booléen.")


def validate_payload(data: dict[str, Any], *, partial: bool = False) -> dict[str, Any]:
    """Valide et normalise les champs d'une tâche."""
    unknown = set(data) - ALLOWED_FIELDS
    if unknown:
        raise ValidationError(f"Champ(s) inconnu(s) : {', '.join(sorted(unknown))}")

    result: dict[str, Any] = {}

    if not partial or "title" in data:
        title = str(data.get("title", "") or "").strip()
        if not title:
            raise ValidationError("Le titre est obligatoire.")
        if len(title) > 120:
            raise ValidationError("Le titre ne doit pas dépasser 120 caractères.")
        result["title"] = title

    if "description" in data or not partial:
        description = str(data.get("description", "") or "").strip()
        if len(description) > 1000:
            raise ValidationError("La description ne doit pas dépasser 1000 caractères.")
        result["description"] = description

    if "due_date" in data or not partial:
        raw_date = data.get("due_date")
        if raw_date in (None, ""):
            result["due_date"] = None
        else:
            raw_date = str(raw_date)
            try:
                parsed = datetime.strptime(raw_date, "%Y-%m-%d")
            except ValueError as exc:
                raise ValidationError("La date d'échéance doit être au format AAAA-MM-JJ.") from exc
            if parsed.strftime("%Y-%m-%d") != raw_date:
                raise ValidationError("La date d'échéance est invalide.")
            result["due_date"] = raw_date

    if "priority" in data or not partial:
        priority = str(data.get("priority", "medium") or "medium").lower()
        if priority not in PRIORITIES:
            raise ValidationError("La priorité doit être 'low', 'medium' ou 'high'.")
        result["priority"] = priority

    if "completed" in data or not partial:
        result["completed"] = _as_bool(data.get("completed", False))

    return result


class TaskHandler(BaseHTTPRequestHandler):
    server_version = "TaskApp/1.0"

    # ---------- Réponses HTTP ----------

    def _send_bytes(self, body: bytes, status: int, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(body, status, "application/json; charset=utf-8")

    def _file(self, path: Path, content_type: str) -> None:
        self._send_bytes(path.read_bytes(), 200, content_type)

    def _no_content(self) -> None:
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _error(self, message: str, status: int = 400) -> None:
        self._json({"error": message}, status)

    # ---------- Lecture du corps ----------

    def _read_json(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValidationError("En-tête Content-Length invalide.") from exc

        if length <= 0 or length > MAX_BODY_SIZE:
            raise ValidationError("Corps de requête vide ou trop volumineux.")

        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("Le corps de la requête doit être du JSON valide.") from exc

        if not isinstance(data, dict):
            raise ValidationError("Le corps de la requête doit être un objet JSON.")
        return data

    # ---------- Routage ----------

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            if path == "/api/tasks":
                self._handle_collection(method, parsed.query)
            elif match := TASK_ID_RE.fullmatch(path):
                self._handle_item(method, int(match.group(1)))
            elif path.startswith("/api/"):
                self._error("Ressource API introuvable.", 404)
            elif method == "GET":
                self._handle_get_file(path)
            else:
                self._error("Méthode non autorisée.", 405)
        except ValidationError as exc:
            self._error(str(exc), 400)
        except Exception as exc:  # pragma: no cover - garde-fou serveur
            print(f"[ERREUR] {exc}")
            self._error("Erreur interne du serveur.", 500)

    def _handle_collection(self, method: str, query: str) -> None:
        if method == "GET":
            params = parse_qs(query)
            status = params.get("status", ["all"])[0]
            search = params.get("q", [""])[0].strip()
            if status not in STATUSES:
                raise ValidationError("Filtre de statut invalide.")
            self._json({"tasks": db.list_tasks(status, search)})
            return

        if method == "POST":
            data = validate_payload(self._read_json())
            task = db.create_task(data)
            self._json({"task": task}, 201)
            return

        self._error("Méthode non autorisée.", 405)

    def _handle_item(self, method: str, task_id: int) -> None:
        if method == "PUT":
            changes = validate_payload(self._read_json(), partial=True)
            task = db.update_task(task_id, changes)
            if task is None:
                self._error("Tâche introuvable.", 404)
            else:
                self._json({"task": task})
            return

        if method == "DELETE":
            if not db.delete_task(task_id):
                self._error("Tâche introuvable.", 404)
            else:
                self._no_content()
            return

        self._error("Méthode non autorisée.", 405)

    def _handle_get_file(self, path: str) -> None:
        if path in ("/", "/index.html"):
            self._file(TEMPLATES_DIR / "index.html", MIME_TYPES[".html"])
            return

        if path.startswith("/static/"):
            relative = unquote(path).removeprefix("/static/")
            target = (STATIC_DIR / relative).resolve()
            if not target.is_relative_to(STATIC_DIR.resolve()) or not target.is_file():
                self._error("Fichier introuvable.", 404)
                return
            content_type = MIME_TYPES.get(target.suffix.lower())
            content_type = content_type or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self._file(target, content_type)
            return

        self._error("Page introuvable.", 404)


def main() -> None:
    db.init_db()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))

    server = ThreadingHTTPServer((host, port), TaskHandler)
    server.daemon_threads = True
    print(f"Gestionnaire de tâches disponible sur http://{host}:{port}")
    print("Appuyez sur Ctrl+C pour arrêter le serveur.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
