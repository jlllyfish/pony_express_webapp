"""
Calculs du tableau de bord du consortium Erasmus+.

Ce fichier regroupe TOUTES les règles de calcul, sans aucun accès à Grist :
pour changer une règle, une colonne ou un forfait, c'est ici.
(La lecture des tables Grist et la mémoire de 5 min sont dans dashboard.py.)

Sommaire
  1. Sources : tables et colonnes Grist utilisées
  2. Conversions : lecture des valeurs Grist (nombres, dates, cases vides)
  3. Mobilités : un dossier DN -> une mobilité (ou exclu)
  4. Filtres : établissement, code projet, année, type
  5. Indicateurs : compteurs, montants engagés, PAMO, soutien organisationnel
  6. Assemblage : la réponse envoyée à l'interface

Tester une règle en ligne de commande :
    python -m service.dashboard_calculs
"""

import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from functools import cache
from pathlib import Path

# =====================================================================
# 1. SOURCES : tables et colonnes Grist
# =====================================================================

# Code projet sélectionné par défaut à l'ouverture du tableau de bord
CODE_PROJET_DEFAUT = "2026-1-FR01-KA121-VET-000435983"

# Une démarche DN par type de mobilité. Pour chacune, trois tables Grist :
# Demarche_<numero>_champs, _annotations et _dossiers (reliées par dossier_number).
DEMARCHES = {
    "apprenants": {"numero": 128447, "libelle": "Apprenants"},
    "personnel": {"numero": 156966, "libelle": "Personnel"},
    "groupes": {"numero": 156967, "libelle": "Groupes"},
    "experts": {"numero": 162163, "libelle": "Experts invités"},
}
TYPES = tuple(DEMARCHES)

# Table des montants du projet : une ligne par code projet.
TABLE_FINANCIER = os.environ.get("GRIST_TABLE_FINANCIER", "Financier_Erasmus")

# Colonnes de Financier Erasmus. Comparaison sans casse, espaces, « _ » ni accents :
# « OS _Ensfea_indiv » et « OS_Ensfea_indiv » sont la même colonne.
COLONNES_FINANCIER = {
    "projet": "Projet",                                    # code projet
    "subvention": "Subvention",                            # subvention accordée (€)
    "pamo": "PAMO",                                        # forfait PAMO par participant (€)
    "os_indiv": "OS_indiv",                                # forfait OS individuel (€) = étab + ENSFEA
    "os_etab_indiv": "OS_Etablissement_indiv",             # part établissement du forfait OS individuel
    "os_ensfea_indiv": "OS_Ensfea_indiv",                  # part ENSFEA du forfait OS individuel
    "os_groupe": "OS_groupe",                              # forfait OS groupe (€) = étab + ENSFEA
    "os_etab_groupe": "OS_Etablissement_groupe",           # part établissement du forfait OS groupe
    "os_ensfea_groupe": "OS_Ensfea_groupe",                # part ENSFEA du forfait OS groupe
}

# Colonnes des démarches (table entre parenthèses)
COL_ETAT = "state"                                         # (_dossiers) état DN du dossier
COL_ETABLISSEMENT = "votre_etablissement"                  # (_champs) établissement d'envoi
COL_DATE_DEBUT = "date_debut_activite_hors_jours_de_voyage"  # (_champs) donne l'année
COL_MONTANT = "montant_bourse"                             # (_annotations) bourse engagée (€)
COL_EFFECTIF_GROUPE = "nombre_d_apprenants_total"          # (_champs, groupes) participants du groupe
COL_PAMO_APPRENANT = "critere_participant_s_ayant_moins_d_opportunites"  # (_annotations, apprenants)
COL_PAMO_GROUPE = "nombre_de_pamo"                         # (_champs, groupes)
COL_TYPE_PERSONNEL = "type_de_mobilite_de_personnel"       # (_champs, personnel)
COL_PAYS = "pays_d_accueil_code"                           # (_champs) code ISO à 2 lettres du pays d'accueil
# Valeur de COL_TYPE_PERSONNEL qui ne donne pas droit au soutien organisationnel
# (comparaison sans casse ni accents, sur le début du mot : « Accompagnateur·rice » convient)
TYPE_PERSONNEL_SANS_OS = "accompagnateur"
# Experts invités (mobilité entrante) : pays d'ORIGINE de l'expert, en toutes lettres (« Finlande »),
# converti en code ISO avec les noms de la carte (static/data/carte-europe.json)
COL_PAYS_EXPERT = "pays_nom"                               # (_champs, experts)
# Soutien organisationnel des experts invités : forfait fixe par expert (€), hors parts établissement / ENSFEA
FORFAIT_OS_EXPERT = float(os.environ.get("FORFAIT_OS_EXPERT", "100"))

# Dossiers DN comptés : en instruction ou acceptés, comme dans les pages de dossiers
# (même variable ETATS_AFFICHES ; en construction, refusés et sans suite ne comptent pas)
ETATS_COMPTES = {
    e.strip() for e in os.environ.get("ETATS_AFFICHES", "en_instruction,accepte").split(",") if e.strip()
}


def colonnes_lues(type_mob: str) -> dict:
    """Colonnes à lire dans Grist pour une démarche, par table (les autres ne sont pas lues).
    À compléter si une nouvelle règle utilise une autre colonne."""
    champs = [COL_ETABLISSEMENT, COL_DATE_DEBUT, COL_PAYS]
    annotations = [COL_MONTANT]
    if type_mob == "groupes":
        champs += [COL_EFFECTIF_GROUPE, COL_PAMO_GROUPE]
    if type_mob == "apprenants":
        annotations += [COL_PAMO_APPRENANT]
    if type_mob == "personnel":
        champs += [COL_TYPE_PERSONNEL]
    if type_mob == "experts":
        champs = [COL_ETABLISSEMENT, COL_DATE_DEBUT, COL_PAYS_EXPERT]
    return {"champs": champs, "annotations": annotations, "dossiers": [COL_ETAT]}


# =====================================================================
# 2. CONVERSIONS : valeurs Grist -> valeurs Python
# =====================================================================

def cle(texte) -> str:
    """Nom de colonne simplifié pour comparaison : « OS _Ensfea_indiv » -> « osensfeaindiv »."""
    texte = unicodedata.normalize("NFD", str(texte)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", texte.lower())


def texte(valeur) -> str:
    return " ".join(str(valeur).split()) if valeur is not None else ""


def nombre(valeur) -> float:
    """Nombre Grist, ou texte « 1 234,50 € » ; 0 si vide ou illisible."""
    if isinstance(valeur, bool):
        return float(valeur)
    if isinstance(valeur, (int, float)):
        return float(valeur)
    brut = re.sub(r"[^\d,.\-]", "", str(valeur or "")).replace(",", ".")
    try:
        return float(brut) if brut else 0.0
    except ValueError:
        return 0.0


def est_renseigne(valeur) -> bool:
    """Faux si la cellule est vide : None, "", espaces, liste de choix vide (["L"] dans l'API Grist)."""
    if valeur is None:
        return False
    if isinstance(valeur, str) and valeur.strip().startswith("["):
        try:  # liste de choix renvoyée en texte par une requête SQL : '["L","Handicap"]'
            valeur = json.loads(valeur)
        except ValueError:
            pass
    if isinstance(valeur, list):
        return any(v != "L" and texte(v) for v in valeur)
    return bool(texte(valeur))


@cache
def _codes_pays() -> dict:
    """Nom de pays simplifié -> code ISO, d'après les noms de la carte (« finlande » -> « FI »)."""
    chemin = Path(__file__).resolve().parent.parent / "static" / "data" / "carte-europe.json"
    try:
        noms = json.loads(chemin.read_text(encoding="utf-8"))["noms"]
    except (OSError, ValueError, KeyError):
        return {}
    return {cle(nom): code for code, nom in noms.items()}


def code_pays(type_mob: str, champ: dict) -> str:
    """Code ISO du pays de la mobilité : pays d'accueil, ou pays d'origine pour un expert invité."""
    if type_mob == "experts":
        return _codes_pays().get(cle(champ.get(COL_PAYS_EXPERT) or ""), "")
    return texte(champ.get(COL_PAYS)).upper()


def annee(valeur) -> str:
    """Année d'une date Grist (horodatage en secondes) ou d'un texte « 2026-03-14 »."""
    if isinstance(valeur, (int, float)) and not isinstance(valeur, bool) and valeur:
        return str(datetime.fromtimestamp(valeur, tz=timezone.utc).year)
    m = re.search(r"(19|20)\d{2}", str(valeur or ""))
    return m.group(0) if m else ""


# =====================================================================
# 3. MOBILITÉS : un dossier DN -> une mobilité
# =====================================================================

def est_compte(dossier: dict) -> bool:
    """Un dossier est compté s'il est en instruction ou accepté (« Accepté » ou « accepte »)."""
    return "_".join(cle_etat(dossier.get(COL_ETAT)).split()) in ETATS_COMPTES


def cle_etat(valeur) -> str:
    """« En instruction » -> « en instruction » (sans accents ni majuscules)."""
    return unicodedata.normalize("NFKD", texte(valeur)).encode("ascii", "ignore").decode().lower()


def participants(type_mob: str, champ: dict) -> int:
    """Participants d'une mobilité : 1 pour un apprenant ou un personnel,
    l'effectif déclaré (nombre_d_apprenants_total) pour un groupe."""
    if type_mob == "groupes":
        return int(nombre(champ.get(COL_EFFECTIF_GROUPE)))
    return 1


def participants_pamo(type_mob: str, champ: dict, annot: dict) -> int:
    """Participants ouvrant droit au forfait PAMO (moins d'opportunités) :
    - apprenant : 1 si le critère PAMO est renseigné dans les annotations, 0 s'il est vide
    - groupe    : nombre_de_pamo saisi dans le formulaire
    - personnel : 0 (pas de PAMO)"""
    if type_mob == "apprenants":
        return 1 if est_renseigne(annot.get(COL_PAMO_APPRENANT)) else 0
    if type_mob == "groupes":
        return int(nombre(champ.get(COL_PAMO_GROUPE)))
    return 0


def participants_os(type_mob: str, champ: dict) -> int:
    """Participants ouvrant droit au soutien organisationnel (OS) :
    - personnel accompagnateur (type_de_mobilite_de_personnel) : 0, pas d'OS
    - expert invité : 0 ici (forfait fixe à part, voir soutien_organisationnel())
    - sinon : tous les participants de la mobilité (voir participants())"""
    if type_mob == "personnel" and cle(champ.get(COL_TYPE_PERSONNEL) or "").startswith(cle(TYPE_PERSONNEL_SANS_OS)):
        return 0
    if type_mob == "experts":
        return 0
    return participants(type_mob, champ)


def mobilite(type_mob: str, champ: dict, annot: dict, dossier: dict) -> dict | None:
    """Une mobilité à partir des 3 lignes Grist d'un dossier ; None si le dossier n'est pas compté."""
    if not est_compte(dossier):
        return None
    return {
        "type": type_mob,
        "etablissement": texte(champ.get(COL_ETABLISSEMENT)) or "Non renseigné",
        "annee": annee(champ.get(COL_DATE_DEBUT)),
        "participants": participants(type_mob, champ),
        "participants_pamo": participants_pamo(type_mob, champ, annot),
        "participants_os": participants_os(type_mob, champ),
        "montant": nombre(annot.get(COL_MONTANT)),
        "pays": code_pays(type_mob, champ),
    }


def mobilites_jointes(type_mob: str, rows: list) -> list[dict]:
    """Mobilités d'une démarche à partir de lignes déjà jointes (champs + annotations + dossiers)."""
    return [m for row in rows if (m := mobilite(type_mob, row, row, row))]


def mobilites_demarche(type_mob: str, champs: list, annotations: list, dossiers: list) -> list[dict]:
    """Toutes les mobilités d'une démarche (tables reliées par dossier_number)."""
    def par_dossier(rows):
        return {str(r.get("dossier_number")): r for r in rows}

    annot, doss = par_dossier(annotations), par_dossier(dossiers)
    resultat = []
    for numero, champ in par_dossier(champs).items():
        m = mobilite(type_mob, champ, annot.get(numero, {}), doss.get(numero, {}))
        if m:
            resultat.append(m)
    return resultat


def projets(rows: list) -> list[dict]:
    """Lignes de Financier Erasmus -> [{projet, subvention, pamo, os_...}] (montants en nombres)."""
    cles = {nom: cle(col) for nom, col in COLONNES_FINANCIER.items()}
    resultat = []
    for row in rows:
        par_cle = {cle(k): v for k, v in row.items()}
        ligne = {nom: par_cle.get(c) for nom, c in cles.items()}
        ligne["projet"] = texte(ligne["projet"])
        if ligne["projet"]:
            resultat.append({k: (v if k == "projet" else nombre(v)) for k, v in ligne.items()})
    return resultat


# =====================================================================
# 4. FILTRES
# =====================================================================

def filtrer(mobilites: list, projets_retenus: list, etablissement="", annee_choisie="", types=TYPES,
            pays: set | None = None) -> list:
    """Mobilités retenues par les filtres.
    Un seul projet aujourd'hui : toutes les mobilités lui sont rattachées. Si le code projet
    choisi n'existe pas dans Financier Erasmus, aucune mobilité n'est retenue."""
    if not projets_retenus:
        return []
    return [
        m for m in mobilites
        if (not etablissement or m["etablissement"] == etablissement)
        and (not annee_choisie or m["annee"] == annee_choisie)
        and m["type"] in types
        and (not pays or m["pays"] in pays)
    ]


# =====================================================================
# 5. INDICATEURS
# =====================================================================

def forfait(projets_retenus: list, nom: str) -> float:
    """Forfait (€ par participant) du projet retenu ; moyenne si plusieurs projets."""
    return sum(p[nom] for p in projets_retenus) / len(projets_retenus) if projets_retenus else 0.0


def subvention_accordee(projets_retenus: list) -> float:
    """Somme des subventions des projets retenus."""
    return sum(p["subvention"] for p in projets_retenus)


def montant_engage(mobilites: list) -> float:
    """Somme des bourses (montant_bourse) des mobilités retenues."""
    return sum(m["montant"] for m in mobilites)


def nb_participants(mobilites: list, types: tuple, cle_participants: str = "participants") -> int:
    return sum(m[cle_participants] for m in mobilites if m["type"] in types)


def montant_pamo(mobilites: list, projets_retenus: list) -> dict:
    """PAMO = forfait PAMO × participants PAMO (apprenants avec critère + nombre_de_pamo des groupes)."""
    nb = sum(m["participants_pamo"] for m in mobilites)
    f = forfait(projets_retenus, "pamo")
    return {"montant": f * nb, "forfait": f, "participants": nb}


def soutien_organisationnel(mobilites: list, projets_retenus: list) -> dict:
    """Soutien organisationnel (OS), part établissement et part ENSFEA :
        OS établissement = OS_Etablissement_indiv × participants individuels
                         + OS_Etablissement_groupe × participants des groupes
        OS ENSFEA        = OS_Ensfea_indiv × participants individuels
                         + OS_Ensfea_groupe × participants des groupes
        OS total         = OS établissement + OS ENSFEA
        OS experts       = FORFAIT_OS_EXPERT (100 €) × experts invités, en plus
    Participants individuels = apprenants + personnel (1 par dossier), SAUF le personnel
    accompagnateur, qui ne donne pas d'OS (voir participants_os())."""
    indiv = nb_participants(mobilites, ("apprenants", "personnel"), "participants_os")
    groupes = nb_participants(mobilites, ("groupes",), "participants_os")
    etab = forfait(projets_retenus, "os_etab_indiv") * indiv + forfait(projets_retenus, "os_etab_groupe") * groupes
    ensfea = forfait(projets_retenus, "os_ensfea_indiv") * indiv + forfait(projets_retenus, "os_ensfea_groupe") * groupes
    nb_experts = sum(1 for m in mobilites if m["type"] == "experts")
    experts = FORFAIT_OS_EXPERT * nb_experts
    return {"etablissement": etab, "ensfea": ensfea, "experts": experts, "total": etab + ensfea + experts,
            "participants_indiv": indiv, "participants_groupes": groupes, "experts_nb": nb_experts}


def par_pays(mobilites: list) -> list[dict]:
    """Par pays (code ISO) : nombre de mobilités par type, du plus grand au plus petit.
    Pays d'accueil pour les mobilités sortantes, pays d'origine pour les experts invités.
    Une mobilité de groupe compte pour 1 (comme dans les tuiles), quel que soit l'effectif.
    Pays non renseigné : code vide (affiché « Non renseigné » dans l'interface)."""
    lignes: dict = {}
    for m in mobilites:
        p = lignes.setdefault(m["pays"], {t: 0 for t in TYPES})
        p[m["type"]] += 1
    return sorted(({"code": code, **n, "total": sum(n.values())} for code, n in lignes.items()),
                  key=lambda p: (-p["total"], p["code"]))


def par_etablissement(mobilites: list) -> list[dict]:
    """Par établissement : nombre de mobilités par type et montant engagé, du plus grand au plus petit."""
    lignes: dict = {}
    for m in mobilites:
        e = lignes.setdefault(m["etablissement"], {t: 0 for t in TYPES} | {"montant": 0.0})
        e[m["type"]] += 1
        e["montant"] += m["montant"]
    return sorted(
        ({"nom": nom, "mobilites": sum(e[t] for t in TYPES), **{t: e[t] for t in TYPES},
          "montant_engage": round(e["montant"])} for nom, e in lignes.items()),
        key=lambda e: (-e["mobilites"], e["nom"]),
    )


# =====================================================================
# 6. ASSEMBLAGE : réponse de /api/dashboard
# =====================================================================

PAYS_NON_RENSEIGNE = "-"  # valeur du filtre pour les mobilités sans pays


def indicateurs(tous_projets: list, toutes_mobilites: list,
                etablissement="", code_projet="", annee_choisie="", type_mobilite="", pays="") -> dict:
    # Filtres multichoix : « apprenants,groupes », « ES,IE » ; vide (ou tous les types cochés) = pas de filtre
    types = tuple(t for t in TYPES if t in str(type_mobilite or "").split(",")) or TYPES
    pays_choisis = {"" if c == PAYS_NON_RENSEIGNE else c.strip().upper()
                    for c in str(pays or "").split(",") if c.strip()}
    retenus = [p for p in tous_projets if not code_projet or p["projet"] == code_projet]
    mob = filtrer(toutes_mobilites, retenus, etablissement, annee_choisie, types, pays_choisis)
    # Tuiles par type et carte : chacune hors de son propre filtre, pour voir ce qu'on peut ajouter
    mob_tous_types = mob if types == TYPES else filtrer(toutes_mobilites, retenus, etablissement, annee_choisie,
                                                         TYPES, pays_choisis)
    mob_tous_pays = mob if not pays_choisis else filtrer(toutes_mobilites, retenus, etablissement, annee_choisie,
                                                         types)
    pamo = montant_pamo(mob, retenus)
    os_ = soutien_organisationnel(mob, retenus)

    def compte(type_mob):
        return sum(1 for m in mob if m["type"] == type_mob)

    return {
        "exemple": False,
        "filtres": {
            "etablissements": sorted({m["etablissement"] for m in toutes_mobilites}),
            "codes_projet": [p["projet"] for p in tous_projets],
            "code_projet_defaut": CODE_PROJET_DEFAUT,
            "annees": sorted({m["annee"] for m in toutes_mobilites if m["annee"]}, reverse=True),
            "types": [{"valeur": t, "libelle": DEMARCHES[t]["libelle"]}
                      for t in ("apprenants", "personnel", "groupes", "experts")],
            "pays": sorted({m["pays"] or PAYS_NON_RENSEIGNE for m in toutes_mobilites}),
        },
        "totaux": {
            "mobilites": len(mob),
            "apprenants": compte("apprenants"),
            "personnel": compte("personnel"),
            "groupes": compte("groupes"),
            "experts": compte("experts"),
            "participants_groupes": os_["participants_groupes"],
        },
        "par_type": {t: sum(1 for m in mob_tous_types if m["type"] == t) for t in TYPES},
        "participants_groupes_tous": soutien_organisationnel(mob_tous_types, retenus)["participants_groupes"],
        "types_actifs": [] if types == TYPES else list(types),
        "pays_actifs": sorted(c or PAYS_NON_RENSEIGNE for c in pays_choisis),
        "par_etablissement": par_etablissement(mob),
        "par_pays": par_pays(mob_tous_pays),  # carte : tous les pays, la sélection est mise en évidence
        "statut": None,  # public / privé : pas encore de source
        "subvention": {
            "accordee": round(subvention_accordee(retenus)),
            "engagee": round(montant_engage(mob)),
            "versee": None,  # pas encore de source
            "pamo": round(pamo["montant"]),
            "pamo_forfait": pamo["forfait"],
            "pamo_participants": pamo["participants"],
            "os_etablissement": round(os_["etablissement"]),
            "os_ensfea": round(os_["ensfea"]),
            "os_experts": round(os_["experts"]),
            "os_expert_forfait": FORFAIT_OS_EXPERT,
            "experts_os": os_["experts_nb"],
            "participants_indiv": os_["participants_indiv"],
            "participants_groupes": os_["participants_groupes"],
        },
    }


if __name__ == "__main__":
    # Exemple chiffré : vérifie les règles sans Grist
    financier = projets([{"Projet": CODE_PROJET_DEFAUT, "Subvention": 1_000_000, "PAMO": 125,
                          "OS_indiv": 350, "OS_Etablissement_indiv": 133, "OS _Ensfea_indiv": 217,
                          "OS_groupe": 100, "OS_Etablissement_groupe": 66, "OS_Ensfea_groupe": 34}])
    mob = (
        mobilites_demarche("apprenants",
                           [{"dossier_number": 1, COL_ETABLISSEMENT: "Lycée A"},
                            {"dossier_number": 2, COL_ETABLISSEMENT: "Lycée A"},
                            {"dossier_number": 3, COL_ETABLISSEMENT: "Lycée B"},
                            {"dossier_number": 4, COL_ETABLISSEMENT: "Lycée B"}],
                           [{"dossier_number": 1, COL_MONTANT: 2000, COL_PAMO_APPRENANT: "Difficultés économiques"},
                            {"dossier_number": 2, COL_MONTANT: "1 500,50", COL_PAMO_APPRENANT: None},
                            {"dossier_number": 3, COL_MONTANT: 900}, {"dossier_number": 4, COL_MONTANT: 700}],
                           [{"dossier_number": 1, COL_ETAT: "en_instruction"}, {"dossier_number": 2, COL_ETAT: "Accepté"},
                            {"dossier_number": 3, COL_ETAT: "refuse"}, {"dossier_number": 4, COL_ETAT: "en_construction"}])
        + mobilites_demarche("groupes",
                             [{"dossier_number": 9, COL_ETABLISSEMENT: "Lycée B",
                               COL_EFFECTIF_GROUPE: 12, COL_PAMO_GROUPE: 3}],
                             [{"dossier_number": 9, COL_MONTANT: 10_000}], [{"dossier_number": 9, COL_ETAT: "accepte"}])
        + mobilites_demarche("personnel",
                             [{"dossier_number": 20, COL_ETABLISSEMENT: "Lycée A",
                               COL_TYPE_PERSONNEL: "Accompagnateur"},
                              {"dossier_number": 21, COL_ETABLISSEMENT: "Lycée B",
                               COL_TYPE_PERSONNEL: "Formation"}], [],
                             [{"dossier_number": 20, COL_ETAT: "accepte"}, {"dossier_number": 21, COL_ETAT: "en_instruction"}])
        + mobilites_demarche("experts",
                             [{"dossier_number": 30, COL_ETABLISSEMENT: "Lycée A", COL_PAYS_EXPERT: "Finlande"}],
                             [{"dossier_number": 30, COL_MONTANT: 800}], [{"dossier_number": 30, COL_ETAT: "en_instruction"}])
    )
    s = indicateurs(financier, mob)["subvention"]
    assert s["engagee"] == round(2000 + 1500.5 + 10_000 + 800)        # 3 refusé, 4 en construction ; expert inclus
    assert s["pamo"] == 125 * (1 + 3)                                  # 1 apprenant + 3 en groupe
    # OS individuel : 2 apprenants + 1 personnel (l'accompagnateur ne compte pas)
    assert s["os_etablissement"] == 133 * 3 + 66 * 12
    assert s["os_ensfea"] == 217 * 3 + 34 * 12
    assert s["os_experts"] == 100 and s["experts_os"] == 1             # forfait fixe par expert
    assert {p["code"] for p in indicateurs(financier, mob)["par_pays"]} >= {"FI"}  # pays d'origine de l'expert
    print("Règles vérifiées :", s)
