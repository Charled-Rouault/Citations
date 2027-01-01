#!/usr/bin/env python3
"""Génère dans docs/ le site public (GitHub Pages), en lecture seule et sans les commentaires."""
import json
from pathlib import Path

import citations as db

PUBLIC_FIELDS = ("citation", "livre", "auteur", "page", "themes", "ajout")


def build():
    site = db.ROOT / "docs"
    site.mkdir(exist_ok=True)
    html = Path(__file__).with_name("page.html").read_text(encoding="utf-8")
    html = html.replace("const PUBLIC = false;", "const PUBLIC = true;")
    html = html.replace("<title>", '<meta name="robots" content="noindex">\n<title>', 1)
    data = [{k: c[k] for k in PUBLIC_FIELDS} for c in db.load()]
    (site / "index.html").write_text(html, encoding="utf-8")
    (site / "citations.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (site / ".nojekyll").touch()


if __name__ == "__main__":
    build()
