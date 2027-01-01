#!/usr/bin/env python3
"""Site public (GitHub Pages), en lecture seule : page.html et citations.json, sans les commentaires.

Le dossier CITATIONS_SITE (~/citations-site par défaut) est un dépôt git à part. Il ne garde qu'un seul commit,
remplacé à chaque fois : une citation supprimée ne reste pas dans l'historique public.
"""
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import citations as db

SITE = Path(os.environ.get("CITATIONS_SITE") or Path.home() / "citations-site")
PUBLIC_FIELDS = ("citation", "livre", "auteur", "page", "themes", "ajout")
LOCK = threading.Lock()


def git(*args):
    return subprocess.run(["git", "-C", str(SITE), *args], capture_output=True, text=True, timeout=60)


def publish():
    """Renvoie un message ; ne lève pas d'erreur."""
    if not (SITE / ".git").exists():
        return "Pas de site configuré."
    with LOCK:
        try:
            html = Path(__file__).with_name("page.html").read_text(encoding="utf-8")
            html = html.replace("const PUBLIC = false;", "const PUBLIC = true;")
            html = html.replace("<title>", '<meta name="robots" content="noindex">\n<title>', 1)
            data = [{k: c[k] for k in PUBLIC_FIELDS} for c in db.load()]
            (SITE / "index.html").write_text(html, encoding="utf-8")
            (SITE / "citations.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            (SITE / ".nojekyll").touch()
            git("add", "-A")
            first = git("rev-parse", "-q", "--verify", "HEAD").returncode != 0
            if first or git("diff", "--cached", "--quiet").returncode:
                r = git("commit", "-q", "-m", "Site des citations", *([] if first else ["--amend"]))
                if r.returncode:
                    return "Échec du commit : " + r.stderr.strip()[-300:]
            if git("rev-parse", "HEAD").stdout == git("rev-parse", "-q", "--verify", "origin/main").stdout:
                return "Site déjà à jour."
            r = git("push", "-q", "--force", "origin", "main")
            return "Site envoyé." if r.returncode == 0 else "Site pas encore envoyé : " + r.stderr.strip()[-300:]
        except (OSError, subprocess.TimeoutExpired) as e:
            return f"Échec : {e}"


if __name__ == "__main__":
    message = publish()
    print(message)
    sys.exit(not message.startswith("Site envoyé") and not message.startswith("Site déjà"))
