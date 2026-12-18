"""Outils communs à tous les kits (apprenants, groupes, personnel, experts invités).

Chaque module de kit (src/pony_express/templates/<kit>.py) ne déclare que son mapping
(PRINCIPALE, JOINTES, BLOCS, REFERENCES, CONSTANTES…) et sa transformation propre ;
tout le reste est ici, en un seul exemplaire.
"""
import json
import os
import re
from datetime import datetime
from enum import Enum

from pony_express.service.grist import GristService
from pony_express.service.utils import clean_text, get_date_from_timestamp, group_blocks

BLOCK_KEY = "dossier_number"  # numéro de dossier dans les tables de blocs répétables
BLOCK_ORDER = "block_row_index"  # ordre des blocs


# =====================================================================
# Lecture des tables Grist (annexes, références) : une seule lecture par table
# =====================================================================

_fetcher = None  # remplacé par check_mapping.py (cache partagé, mode hors-ligne)
_tables: dict[str, list[dict]] = {}
_blocks: dict[str, dict] = {}


def _grist_fetch(table: str) -> list[dict]:
    return GristService(os.environ["GRIST_DOC_ID"], os.environ["GRIST_TEAM_SITE"],
                        os.environ["GRIST_SERVER"]).get_table_records(table)


def set_fetcher(fetch) -> None:
    """Remplace la lecture Grist (check_mapping.py : cache partagé, fichiers hors-ligne)."""
    global _fetcher
    _fetcher = fetch
    reset_cache()


def reset_cache() -> None:
    """Oublie les tables déjà lues (à appeler avant chaque génération pour relire Grist)."""
    _tables.clear()
    _blocks.clear()


def fetch_table(table: str) -> list[dict]:
    """Lignes d'une table Grist, lue une seule fois."""
    if table not in _tables:
        _tables[table] = (_fetcher or _grist_fetch)(table)
    return _tables[table]


def get_blocks(table: str, dossier_number) -> list[dict]:
    """Blocs répétables d'un dossier, dans l'ordre."""
    if table not in _blocks:
        _blocks[table] = group_blocks(fetch_table(table), BLOCK_KEY, BLOCK_ORDER)
    try:
        return _blocks[table].get(int(dossier_number), [])
    except (TypeError, ValueError):
        return []


def get_reference(table: str, lien, data: dict) -> dict | None:
    """Ligne de la table de référence correspondant au dossier (None si aucune ou ambiguë)."""
    rows = fetch_table(table)
    if lien is None:
        return rows[0] if len(rows) == 1 else None
    param, column = lien
    wanted = value(data, param).casefold()
    if not wanted:
        return None
    matches = [r for r in rows if clean_text(r.get(column)).casefold() == wanted]
    return matches[0] if len(matches) == 1 else None


def apply_references(transformed: dict, data: dict, references: dict) -> None:
    """Remplit les champs des tables de référence ; sans correspondance : [donnée manquante]."""
    for table, ref in references.items():
        row = get_reference(table, ref["lien"], data) or {}
        for param, column in ref["champs"].items():
            text = value(row, column)
            if text:
                transformed[param] = text
            else:
                transformed.pop(param, None)


# =====================================================================
# Construction du mapping (Enum PonyExpress, tables contrôlées par check_mapping.py)
# =====================================================================


def build_enum(name: str, principale: dict, jointes: dict, module: str) -> Enum:
    """Enum attendue par PonyExpress : nom = paramètre Typst, valeur = colonne ou "Table.colonne".
    `module` : __name__ du module du kit (check_mapping.py y cherche l'Enum)."""
    members = dict(principale)
    for table, columns in jointes.items():
        for param, column in columns.items():
            if param in members:
                raise ValueError(f"Paramètre déclaré deux fois : {param}")
            members[param] = f"{table}.{column}"
    return Enum(name, members, module=module)


def build_extra_tables(blocs: dict) -> dict:
    """Colonnes attendues dans chaque table de blocs (contrôlées par check_mapping.py)."""
    tables = {}
    for table, columns in blocs.values():
        expected = tables.setdefault(table, [BLOCK_KEY, BLOCK_ORDER])
        for column in [columns] if isinstance(columns, str) else columns.values():
            if column not in expected:
                expected.append(column)
    return tables


def build_reference_tables(references: dict) -> dict:
    """Colonnes attendues dans chaque table de reference (controlees par check_mapping.py)."""
    tables = {}
    for table, ref in references.items():
        expected = list(dict.fromkeys(ref["champs"].values()))
        if ref["lien"] and ref["lien"][1] != "id" and ref["lien"][1] not in expected:
            expected.append(ref["lien"][1])
        tables[table] = expected
    return tables

def extra_tables(blocs: dict, references: dict) -> dict:
    """Tables annexes contrôlées par check_mapping.py : blocs répétables + tables de référence."""
    tables = build_extra_tables(blocs)
    tables.update(build_reference_tables(references))
    return tables


# =====================================================================
# Mise en forme des valeurs
# =====================================================================


def value(row: dict, key: str) -> str:
    """Texte nettoyé ; "" si la colonne est vide ou introuvable."""
    text = clean_text(row.get(key))
    return "" if text.endswith(" is not in GRIST") else text


def premier_prenom(prenoms: str) -> str:
    """"Pauline, Marie, Gilda" -> "Pauline" (premier prenom seulement)."""
    return prenoms.split(",")[0].strip()


def set_date(data: dict, key: str) -> None:
    """Date au format jj.mm.aaaa ; si absente ou illisible : [donnée manquante]."""
    try:
        jour = datetime.strptime(get_date_from_timestamp(data[key]), "%d-%m-%y")
        data[key] = jour.strftime("%d.%m.%Y")
    except (KeyError, TypeError, ValueError):
        data.pop(key, None)


def set_duree(data: dict, key: str, debut: str, fin: str) -> None:
    """Durée en jours, bornes incluses (dates déjà passées par set_date) ; sinon [donnée manquante]."""
    try:
        jours = (datetime.strptime(data[fin], "%d.%m.%Y")
                 - datetime.strptime(data[debut], "%d.%m.%Y")).days + 1
    except (KeyError, TypeError, ValueError):
        data.pop(key, None)
        return
    if jours > 0:
        data[key] = f"{jours} jour{'s' if jours > 1 else ''}"
    else:
        data.pop(key, None)


def set_joined(data: dict, key: str, values: list, separator: str = ", ") -> None:
    """Assemble les valeurs renseignées ("Espagne, Madrid") ; si aucune : [donnée manquante]."""
    parts = [part for part in values if part]
    if parts:
        data[key] = separator.join(parts)
    else:
        data.pop(key, None)


def set_list(data: dict, key: str, values: list) -> None:
    """Liste de textes non vides ; si elle est vide : [donnée manquante]."""
    values = [clean_text(v) for v in values if clean_text(v)]
    if values:
        data[key] = values
    else:
        data.pop(key, None)


def set_people(
    data: dict, key: str, rows: list[dict], columns, required: str | None = None
) -> None:
    """
    Une fiche par ligne : {champ du template : colonne}.
    `columns` : un dictionnaire commun à toutes les lignes, ou une liste (un par ligne).
    Fiche ignorée si elle est vide (ou si le champ `required` est vide). Aucune fiche : [donnée manquante].
    """
    mappings = columns if isinstance(columns, list) else [columns] * len(rows)
    people = [
        {field: value(row, column) for field, column in mapping.items()}
        for row, mapping in zip(rows, mappings)
    ]
    people = [p for p in people if (p[required] if required else any(p.values()))]
    if people:
        data[key] = people
    else:
        data.pop(key, None)


def set_or_drop(data: dict, key: str, valeurs: list, vide=None) -> None:
    """Liste non vide -> paramètre ; sinon `vide` (ou [donnée manquante] si vide=None)."""
    if valeurs:
        data[key] = valeurs
    elif vide is not None:
        data[key] = vide
    else:
        data.pop(key, None)


def set_montant(data: dict, key: str, source: dict) -> None:
    """1140 -> "1 140" ; 1140.5 -> "1 140,50" ; vide : [donnée manquante]."""
    raw = value(source, key).replace(" ", "").replace(",", ".")
    try:
        montant = float(raw)
    except ValueError:
        data.pop(key, None)
        return
    texte = f"{montant:,.2f}".replace(",", " ").replace(".", ",")
    data[key] = texte[:-3] if texte.endswith(",00") else texte


def is_true(row: dict, key: str) -> bool:
    """Case a cocher Grist : True, "true", "oui", 1..."""
    raw = row.get(key)
    if isinstance(raw, bool):
        return raw
    return value(row, key).lower() in ("true", "vrai", "oui", "yes", "1")


def lignes(texte: str) -> list[str]:
    """Texte multiligne -> lignes non vides, nettoyées."""
    return [l.strip() for l in texte.split("\n") if l.strip()]


def adresse_lisible(texte: str) -> str:
    """Champ adresse de DN (JSON) -> « 44 Allées Charles de Fitte 31300 Toulouse » ; texte simple inchangé."""
    if not texte.startswith("{"):
        return texte
    try:
        adresse = json.loads(texte)
    except ValueError:
        return texte
    label = (adresse.get("address") or {}).get("label")
    if label:
        return label
    commune = adresse.get("commune") or {}
    return " ".join(x for x in (commune.get("postalCode"), commune.get("name")) if x)


def ville_depuis_adresse(adresse: str) -> str:
    """« Chemin des Canaux, 30230 Rodilhan » -> « Rodilhan »."""
    trouve = re.search(r"\b\d{5}\s+(.+)$", adresse.strip())
    return trouve.group(1).strip() if trouve else ""


def personnes(data: dict, prefixe: str) -> list[dict]:
    """Une fiche si le nom est renseigné : nom, prénom, fonction, mail, téléphone."""
    fiche = {champ: value(data, f"{prefixe}_{champ}") for champ in ("nom", "prenom", "fonction", "email", "telephone")}
    fiche = {k: v for k, v in fiche.items() if v}
    return [fiche] if fiche.get("nom") else []


# =====================================================================
# Fiches de personnes
# =====================================================================


def get_responsables_accueil(data: dict, responsables: list) -> list[dict]:
    """Une fiche par personne : le responsable, puis celles qui sont d'autres personnes.
    `responsables` : [(rôle, [drapeaux « même personne que »], préfixe des paramètres), ...]"""
    people = []
    for role, memes, prefixe in responsables:
        if any(is_true(data, drapeau) for drapeau in memes):
            continue
        person = {
            "nom": value(data, prefixe + "_nom").upper(),
            "prenom": value(data, prefixe + "_prenom"),
            "email": value(data, prefixe + "_email"),
            "telephone": value(data, prefixe + "_telephone"),
            "responsabilites": role,
        }
        fonction = value(data, prefixe + "_fonction")
        if fonction:  # sinon « [donnée manquante] »
            person["fonction"] = fonction
        if person["nom"]:
            people.append(person)
    return people
