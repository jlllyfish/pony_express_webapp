"""
Mobilités des experts invités (démarche 162163) : liste affichée dans la page Experts invités.

Mobilité entrante : l'expert vient d'un pays partenaire, l'établissement du consortium l'accueille
(« votre_etablissement » = organisme d'accueil ; « pays_nom » = pays de l'expert).

Génération : gabarits contrat_expert_invite, attestation_presence_expert et
contrat_financier_expert de Pony_express (voir generation.py).
Envoi vers DN : voir dn.py.
"""

import os

from pony_express.service.grist import GristService
from pony_express.service.utils import clean_text, get_date_from_timestamp
from pony_express.templates import contrat_pedagogique as kit

from service import prerequis
from service.grist_lecture import avec_repli, colonnes_jointes, etat_affiche

DEMARCHE_EXPERT = 162163
TABLE_CHAMPS = f"Demarche_{DEMARCHE_EXPERT}_champs"
TABLE_ANNOTATIONS = f"Demarche_{DEMARCHE_EXPERT}_annotations"
TABLE_DOSSIERS = f"Demarche_{DEMARCHE_EXPERT}_dossiers"

# Même document Grist que les apprenants, sauf si GRIST_DOC_ID_EXPERT est défini
GRIST_DOC_ID = os.environ.get("GRIST_DOC_ID_EXPERT") or kit.GRIST_DOC_ID

# Colonnes des cases « envoyé » dans les annotations
COL_ENVOYE_PEDAGOGIQUE = os.environ.get(
    "GRIST_EXPERT_ENVOYE_PEDAGOGIQUE", "contrat_pedagogique_et_attestation_de_presence_envoyes_par_l_ensfea")
COL_ENVOYE_FINANCIER = os.environ.get("GRIST_EXPERT_ENVOYE_FINANCIER", "contrat_financier_envoye_par_l_ensfea")

# Colonnes lues (les mêmes que les gabarits Pony_express des experts)
COLONNES_CHAMPS = [
    "dossier_number",
    "nom",
    "prenom",
    "votre_etablissement",
    "pays_nom",
    "ville",
    "sous_quel_format_se_deroule_la_mobilite_expert_invite",
    "date_debut_activite_hors_jours_de_voyage",
    "date_fin_activite_hors_jours_de_voyage",
]
COLONNES_ANNOTATIONS = [COL_ENVOYE_PEDAGOGIQUE, COL_ENVOYE_FINANCIER, *prerequis.colonnes("experts")]
COLONNES_DOSSIERS = ["state"]


def _grist() -> GristService:
    return GristService(GRIST_DOC_ID, kit.GRIST_TEAM_SITE, kit.GRIST_SERVER)


def _date(row: dict, column: str) -> str:
    """Date au format jj-mm-aa ; chaîne vide si absente ou illisible."""
    try:
        return get_date_from_timestamp(row[column])
    except (KeyError, TypeError, ValueError):
        return ""


def _par_dossier(rows: list[dict]) -> dict:
    return {str(r.get("dossier_number")): r for r in rows}


def _lignes_completes() -> list[dict]:
    """Repli : tables entières, fusionnées par numéro de dossier."""
    grist = _grist()
    annotations = _par_dossier(grist.get_table_records(TABLE_ANNOTATIONS))
    dossiers = _par_dossier(grist.get_table_records(TABLE_DOSSIERS))
    lignes = []
    for row in grist.get_table_records(TABLE_CHAMPS):
        numero = str(row.get("dossier_number"))
        annot = {c: annotations.get(numero, {}).get(c) for c in COLONNES_ANNOTATIONS}
        lignes.append(row | annot | {"state": dossiers.get(numero, {}).get("state")})
    return lignes


def list_experts() -> list[dict]:
    # Une requête SQL ciblée (colonnes ci-dessus) ; tables entières si elle échoue
    lignes = avec_repli(
        "Page Experts invités",
        lambda: colonnes_jointes(GRIST_DOC_ID, TABLE_CHAMPS, COLONNES_CHAMPS,
                                 {TABLE_ANNOTATIONS: COLONNES_ANNOTATIONS, TABLE_DOSSIERS: COLONNES_DOSSIERS}),
        _lignes_completes,
    )

    experts = []
    for row in filter(etat_affiche, lignes):  # en instruction ou acceptés seulement
        nom = clean_text(row.get("nom"))
        prenom = kit.premier_prenom(clean_text(row.get("prenom")))
        experts.append(
            {
                "dossier_number": str(row.get("dossier_number")),
                "demarche": DEMARCHE_EXPERT,
                "nom": nom,
                "prenom": prenom,
                "nom_complet": f"{nom} {prenom}".strip(),
                # établissement du consortium qui ACCUEILLE l'expert
                "etablissement": clean_text(row.get("votre_etablissement")) or "Non renseigné",
                # pastille pays : pays d'origine de l'expert
                "pays_accueil": clean_text(row.get("pays_nom")),
                "ville_expert": clean_text(row.get("ville")),
                "format_mobilite": clean_text(row.get("sous_quel_format_se_deroule_la_mobilite_expert_invite")),
                "date_debut_activite": _date(row, "date_debut_activite_hors_jours_de_voyage"),
                "date_fin_activite": _date(row, "date_fin_activite_hors_jours_de_voyage"),
                "state": clean_text(row.get("state")),
                "envoye_pedagogique": bool(row.get(COL_ENVOYE_PEDAGOGIQUE)),
                "envoye_financier": bool(row.get(COL_ENVOYE_FINANCIER)),
                # éléments à saisir dans les annotations privées avant génération / envoi
                "manquants": prerequis.manquants("experts", row),
                # statut de génération, non persisté (mémoire de la session)
                "statuts": {"pedagogique_expert": "non_genere", "financier_expert": "non_genere"},
            }
        )
    experts.sort(key=lambda p: (p["nom"].lower(), p["prenom"].lower(), p["dossier_number"]))
    return experts
