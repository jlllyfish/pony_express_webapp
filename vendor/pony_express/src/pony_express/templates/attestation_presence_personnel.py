"""Attestation de présence Europass pour la mobilité du personnel (démarche DN 156966) : même modèle que les apprenants."""
import os
from copy import deepcopy

from slugify import slugify

from pony_express.service.ponyexpress import generate_pdf_from_grist
from pony_express.service.kit import (
    apply_references,
    build_enum,
    build_reference_tables,
    premier_prenom,
    set_date,
    set_duree,
    set_joined,
    value,
)

# outils communs (sans effet de bord sur les tables de ce module)

# Accès au document Grist
GRIST_SERVER = os.environ["GRIST_SERVER"]
GRIST_TEAM_SITE = os.environ["GRIST_TEAM_SITE"]
GRIST_DOC_ID = os.environ["GRIST_DOC_ID"]
GRIST_PDF_COLUMN = None

# Template Typst
TEMPLATE_NAME = "attestation_presence"
TEMPLATE_FILENAME = "attestation_presence_template"
TEMPLATE_FOLDERNAME = "attestation_presence"

# Tables OTP de la démarche, reliées par le numéro de dossier
DEMARCHE = "156966"  # mobilité du personnel
GRIST_TABLE = os.environ.get("GRIST_TABLE_PERSONNEL", f"Demarche_{DEMARCHE}_champs")  # table principale
TABLE_ANNOTATIONS = f"Demarche_{DEMARCHE}_annotations"
TABLE_ETABLISSEMENTS = "Etablissements"


# =====================================================================
# RUBRIQUES : {paramètre du template Typst : colonne Grist}
# Un paramètre déclaré nulle part s'affiche « [donnée manquante] ».
# =====================================================================

# Table principale (GRIST_TABLE = table champs : une ligne par dossier)
PRINCIPALE = {
    "numero_dossier": "dossier_number",
    "participant_nom": "nom",
    "participant_prenom": "prenom",
    "date_debut": "date_debut_activite_hors_jours_de_voyage",
    "date_fin": "date_fin_activite_hors_jours_de_voyage",
    "pays": "pays_d_accueil",
    "ville": "ville_du_pays_d_accueil",
    "etablissement": "votre_etablissement",  # valeur = ref_etab_DN
    "organisation_accueil_nom": "nom_de_l_organisme_d_accueil",
    "organisation_accueil_adresse": "adresse_organisme_d_accueil",
    "accueil_resp_nom": "nom_responsable_organisme_d_accueil",
    "accueil_resp_prenom": "prenom_responsable_organisme_d_accueil",
}

# Tables jointes : une ligne par dossier
JOINTES = {
    TABLE_ANNOTATIONS: {
        "code_projet": "code_projet",
    },
}

# Tables de référence : UNE ligne choisie pour le dossier
REFERENCES = {
    TABLE_ETABLISSEMENTS: {
        "lien": ("etablissement", "ref_etab_DN"),
        "champs": {
            "organisation_envoi_nom": "Nom_etablissement",
            "organisation_envoi_adresse": "Adresse",
            "envoi_direction_nom": "Nom_direction",
            "envoi_direction_prenom": "Prenom_direction",
        },
    },
}

# Calculés dans apply_data_transformation :
#   pays_ville, duree, participant_premier_prenom,
#   date_signature_accueil (= date de fin de stage, pré-remplie dans le bloc de l'organisme d'accueil),
#   date_debut_en, date_fin_en (format américain pour la traduction anglaise)

STUDENT_DATA = build_enum("STUDENT_DATA", PRINCIPALE, JOINTES, module=__name__)
EXTRA_TABLES = build_reference_tables(REFERENCES)


def should_be_exported(record: dict) -> bool:
    """True si la ligne doit produire un PDF (ajouter ici un filtre, ex : statut)."""
    return True


def name_pdf(record) -> str:
    return slugify(f"{record['participant_nom']}_{record['participant_prenom']}_{record['id']}_attestation_personnel")


def apply_data_transformation(data: dict) -> dict:
    transformed = deepcopy(data)
    set_date(transformed, "date_debut")
    set_date(transformed, "date_fin")
    set_duree(transformed, "duree", "date_debut", "date_fin")
    set_joined(transformed, "pays_ville", [value(data, "pays"), value(data, "ville")])
    transformed["participant_premier_prenom"] = premier_prenom(value(data, "participant_prenom"))
    apply_references(transformed, data, REFERENCES)
    transformed["mobilite"] = "MOBILITÉ DU PERSONNEL"  # en-tête de la page de garde
    # la personne responsable de l'organisme d'accueil signe à la date de fin de stage
    if "date_fin" in transformed:
        transformed["date_signature_accueil"] = transformed["date_fin"]
    # traduction anglaise : dates au format américain (mm/dd/yyyy)
    for key in ("date_debut", "date_fin"):
        if key in transformed:
            jour, mois, annee = transformed[key].split(".")
            transformed[key + "_en"] = f"{mois}/{jour}/{annee}"
    # colonne vide ou absente de Grist : [donnée manquante] plutôt qu'une case blanche
    for param in list(transformed):
        val = transformed[param]
        if param in STUDENT_DATA.__members__ and val in ("", None):
            transformed.pop(param)
        elif isinstance(val, str) and val.endswith(" is not in GRIST"):
            transformed.pop(param)
    return transformed


if __name__ == "__main__":
    print("GENERATE ATTESTATIONS DE PRESENCE PERSONNEL")
    generate_pdf_from_grist(
        GRIST_DOC_ID,
        GRIST_TEAM_SITE,
        GRIST_TABLE,
        STUDENT_DATA,
        TEMPLATE_FOLDERNAME,
        TEMPLATE_FILENAME,
        TEMPLATE_NAME,
        should_be_exported,
        apply_data_transformation,
        name_pdf,
        GRIST_SERVER,
        GRIST_PDF_COLUMN,
    )
