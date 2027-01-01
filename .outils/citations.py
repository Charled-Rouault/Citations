#!/usr/bin/env python3
"""Base de citations : une note Markdown par citation, une par livre.

  citations.py add < citation.json     ajoute une citation (ou une liste)
  citations.py search [mots...]        cherche (sans casse ni accents) ; tout si aucun mot
  citations.py export                  toutes les citations en JSON, sur la sortie standard

Champs JSON de add : citation, livre (obligatoires), auteur, page, themes (liste), note.
"""
import datetime
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(os.environ.get("CITATIONS_DIR") or Path(__file__).resolve().parents[1])
QUOTES, BOOKS = ROOT / "Citations", ROOT / "Livres"


def norm(s):
    s = unicodedata.normalize("NFKD", str(s).replace("œ", "oe").replace("Œ", "oe"))
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    return " ".join(re.findall(r"\w+", s))


def filename(s, limit=90):
    """Nom de fichier accepté par Obsidian, macOS, Windows et les téléphones."""
    s = unicodedata.normalize("NFC", s).replace("'", "’")
    s = " ".join(re.sub(r'[\\/:*?"<>|#^\[\]«»“”\x00-\x1f]', " ", s).split())
    return s[:limit].strip(" .,;") or "Sans titre"


def tag(s):
    s = unicodedata.normalize("NFC", s.strip().lstrip("#").lower())
    return re.sub(r"[^\w/]+", "-", s).strip("-")


def parse(path):
    """Lit une note, y compris après une modification faite dans Obsidian."""
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    head, body = m.groups() if m else ("", text)
    meta, key = {}, None
    for line in head.splitlines():
        item = re.match(r"\s*-\s+(.*)", line)
        if item and key:
            if not isinstance(meta[key], list):
                meta[key] = []
            meta[key].append(scalar(item[1]))
        elif ":" in line and not line.startswith(" "):
            key, value = line.split(":", 1)
            meta[key] = [] if value.strip() == "[]" else scalar(value)
    return meta, body.strip()


def scalar(v):
    v = v.strip()
    if len(v) > 1 and v[0] == v[-1] == '"':
        try:
            return json.loads(v)
        except ValueError:
            return v[1:-1]
    if len(v) > 1 and v[0] == v[-1] == "'":
        return v[1:-1].replace("''", "'")
    return v


def load():
    out = []
    for p in sorted(QUOTES.glob("*.md")):
        meta, body = parse(p)
        quote, rest = [], []
        for line in body.splitlines():
            in_quote = line.startswith(">") and not any(rest)
            (quote if in_quote else rest).append(re.sub(r"^> ?", "", line) if in_quote else line)
        out.append({
            "citation": "\n".join(quote).strip(),
            "livre": re.sub(r"^\[\[(?:.*\|)?(.*)\]\]$", r"\1", str(meta.get("livre", ""))),
            "auteur": meta.get("auteur", ""), "page": meta.get("page", ""),
            "themes": meta.get("tags", []), "ajout": meta.get("ajout", ""),
            "note": "\n".join(rest).strip(), "fichier": str(p.relative_to(ROOT)),
        })
    return out


def q(s):
    return json.dumps(s, ensure_ascii=False)


def book(title, author):
    """Renvoie la note du livre, créée au besoin : (fichier, titre, auteur)."""
    for p in BOOKS.glob("*.md"):
        meta, _ = parse(p)
        known, known_author = meta.get("titre") or p.stem, meta.get("auteur", "")
        if norm(known) == norm(title) and (
                not author or not known_author or norm(author) == norm(known_author)):
            if author and not known_author:
                text = p.read_text(encoding="utf-8")
                p.write_text(re.sub(r"(?m)^auteur:.*$", lambda _: f"auteur: {q(author)}", text,
                                    count=1), encoding="utf-8")
            return p, known, known_author or author
    p = BOOKS / f"{filename(title)}.md"
    if p.exists():  # même titre, autre auteur
        p = BOOKS / f"{filename(f'{title} ({author})')}.md"
    p.write_text(f"---\ntitre: {q(title)}\nauteur: {q(author)}\n---\n", encoding="utf-8")
    return p, title, author


def add(entry):
    unknown = set(entry) - {"citation", "livre", "auteur", "page", "themes", "note"}
    if unknown:
        sys.exit(f"Champs inconnus : {', '.join(sorted(unknown))}")
    quote = unicodedata.normalize("NFC", entry.get("citation") or "").strip()
    title = " ".join((entry.get("livre") or "").split())
    if not norm(quote) or not title:
        sys.exit("Il faut au moins 'citation' et 'livre'.")
    for old in load():
        if norm(old["citation"]) == norm(quote):
            print(f"Déjà présente : {old['fichier']}")
            return
    book_path, title, author = book(title, " ".join((entry.get("auteur") or "").split()))

    words = quote.split()
    start = " ".join(words[:9]) + ("…" if len(words) > 9 else "")
    stem, n = filename(f"{filename(title, 40)} - {start}", 110), 2
    path = QUOTES / f"{stem}.md"
    while path.exists():
        path, n = QUOTES / f"{stem} ({n}).md", n + 1

    tags = list(dict.fromkeys(t for t in map(tag, entry.get("themes") or []) if t))
    link = book_path.stem if book_path.stem == title else f"{book_path.stem}|{title}"
    lines = ["---", f"livre: {q(f'[[{link}]]')}", f"auteur: {q(author)}",
             f"page: {q(str(entry.get('page') or ''))}"]
    lines += ["tags:"] + [f"  - {q(t)}" for t in tags] if tags else ["tags: []"]
    lines += [f"ajout: {datetime.date.today()}", "---", ""]
    lines += [f"> {l}".rstrip() for l in quote.splitlines()]
    if entry.get("note"):
        lines += ["", entry["note"].strip()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # La page du livre affiche chaque citation en entier.
    with book_path.open("a", encoding="utf-8") as f:
        f.write(f"\n![[{path.stem}]]\n")
    print(f"Ajoutée : {path.relative_to(ROOT)}")


def main():
    for d in (QUOTES, BOOKS):
        d.mkdir(parents=True, exist_ok=True)
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if cmd == "add":
        data = json.load(sys.stdin)
        for entry in data if isinstance(data, list) else [data]:
            add(entry)
    elif cmd == "search":
        words = norm(" ".join(args)).split()
        hits = [c for c in load() if all(
            w in norm(" ".join(map(str, [*c["themes"], *(c[k] for k in (
                "citation", "livre", "auteur", "note"))]))) for w in words)]
        for c in hits:
            page = f", p. {c['page']}" if c["page"] else ""
            print(f"{c['citation']}\n  — {c['auteur'] or '?'}, {c['livre']}{page}"
                  f"  {' '.join('#' + t for t in c['themes'])}\n  {c['fichier']}\n")
        print(f"{len(hits)} citation(s)")
    elif cmd == "export":
        json.dump(load(), sys.stdout, ensure_ascii=False, indent=1)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
