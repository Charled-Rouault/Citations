#!/usr/bin/env python3
"""Page web des citations, sur 127.0.0.1 seulement.

  serveur.py [port]        (8770 par défaut)

CITATIONS_HOSTS : autres noms d'hôte acceptés, séparés par des virgules (accès par un réseau privé).
Chaque modification est enregistrée dans git puis envoyée sur GitHub.
"""
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import citations as db
import publier

PAGE = Path(__file__).with_name("page.html")
HOSTS = {"localhost", "127.0.0.1", *filter(None, os.environ.get("CITATIONS_HOSTS", "").split(","))}
LOCK = threading.Lock()
last_pull = 0.0


def git(*args):
    try:
        r = subprocess.run(["git", "-C", str(db.ROOT), *args], capture_output=True, text=True, timeout=40)
    except subprocess.TimeoutExpired:
        return False
    if r.returncode:
        print("git", args[0], r.stderr.strip()[-300:], file=sys.stderr, flush=True)
    return r.returncode == 0


def pull():
    global last_pull
    last_pull = time.monotonic()
    if not git("pull", "-q", "--rebase", "--autostash"):
        if (db.ROOT / ".git" / "rebase-merge").exists():
            git("rebase", "--abort")


def refresh():
    """Récupère au plus une fois par minute les changements faits ailleurs."""
    if (not last_pull or time.monotonic() - last_pull > 60) and LOCK.acquire(blocking=False):
        try:
            pull()
        finally:
            LOCK.release()


def save(message):
    """Met à jour le site, enregistre et envoie ; faux si l'envoi a échoué."""
    publier.build()
    git("add", "-A", "Citations", "Livres", "docs")
    if subprocess.run(["git", "-C", str(db.ROOT), "diff", "--cached", "--quiet"]).returncode:
        git("commit", "-q", "-m", message)
    return git("push", "-q")


def change(action, body):
    with LOCK:
        pull()
        if action == "add":
            status, name = db.add(body)
            message = f"Ajoute une citation : {body['livre'].strip()}"
            if status != "Ajoutée":
                return {"message": "Cette citation est déjà dans la base."}
        elif action == "edit":
            db.edit(body["fichier"], body)
            status, message = "Modifiée", "Modifie une citation"
        else:
            db.delete(body["fichier"])
            status, message = "Supprimée", "Supprime une citation"
        sent = save(message)
    return {"message": status + ("." if sent else ", mais pas encore envoyée sur GitHub.")}


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data, kind="application/json"):
        data = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        if (self.headers.get("Host") or "").rsplit(":", 1)[0] in HOSTS:
            return True
        self.reply(403, {"error": "Hôte refusé."})

    def do_GET(self):
        if not self.allowed():
            return
        if self.path == "/":
            self.reply(200, PAGE.read_bytes(), "text/html")
        elif self.path == "/api/citations":
            refresh()
            self.reply(200, db.load())
        else:
            self.reply(404, {"error": "Introuvable."})

    def do_POST(self):
        if not self.allowed():
            return
        action = self.path.removeprefix("/api/")
        size = int(self.headers.get("Content-Length") or 0)
        # Ce type de contenu empêche un autre site d'écrire dans la base depuis le navigateur.
        if self.headers.get("Content-Type") != "application/json" or size > 200_000:
            return self.reply(400, {"error": "Requête refusée."})
        if action not in ("add", "edit", "delete"):
            return self.reply(404, {"error": "Introuvable."})
        try:
            self.reply(200, change(action, json.loads(self.rfile.read(size))))
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            self.reply(400, {"error": str(e)})

    def log_message(self, *args):
        pass


def keep_up():
    """Toutes les dix minutes, reprend les changements faits dans Obsidian et met le site à jour."""
    while True:
        with LOCK:
            pull()
            save("Met à jour le site")
        time.sleep(600)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
    for folder in (db.QUOTES, db.BOOKS):
        folder.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=keep_up, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
