import os
from copy import deepcopy

from slugify import slugify

from pony_express.service.ponyexpress import generate_pdf_from_grist
from pony_express.service.kit import (
    adresse_lisible,
    apply_references,
    build_enum,
    build_extra_tables,
    build_reference_tables,
    get_blocks,
    premier_prenom,
    set_date,
    set_duree,
    set_joined,
    set_list,
    value,
)

# Contrat Erasmus+ avec les experts invités (démarche 162163)
# Particularité : la table Etablissements donne ici l'organisme d'ACCUEIL (l'établissement qui invite).

# Accès au document Grist (même document que les autres mobilités)
GRIST_SERVER = os.environ["GRIST_SERVER"]
GRIST_TEAM_SITE = os.environ["GRIST_TEAM_SITE"]
GRIST_DOC_ID = os.environ["GRIST_DOC_ID"]
GRIST_PDF_COLUMN = None

# Template Typst
TEMPLATE_NAME = "contrat_expert_invite"
TEMPLATE_FILENAME = "contrat_expert_invite_template"
TEMPLATE_FOLDERNAME = "contrat_expert_invite"

# Tables OTP de la démarche « experts invités », reliées par le numéro de dossier
DEMARCHE = "162163"
GRIST_TABLE = os.environ.get("GRIST_TABLE_EXPERT", f"Demarche_{DEMARCHE}_champs")  # table principale
TABLE_ANNOTATIONS = f"Demarche_{DEMARCHE}_annotations"
TABLE_JOURS = f"Demarche_{DEMARCHE}_repetable_jour_d_activite"
TABLE_ETABLISSEMENTS = "Etablissements"


# =====================================================================
# RUBRIQUES : {paramètre du template Typst : colonne Grist}
# Un paramètre déclaré nulle part s'affiche « [donnée manquante] ».
# =====================================================================

# Table principale (table champs : une ligne par dossier)
PRINCIPALE = {
    "numero_dossier": "dossier_number",  # relie toutes les autres tables
    "etablissement": "votre_etablissement",  # valeur = ref_etab_DN -> organisme d'accueil
    "format_mobilite": "sous_quel_format_se_deroule_la_mobilite_expert_invite",
    "date_debut": "date_debut_activite_hors_jours_de_voyage",
    "date_fin": "date_fin_activite_hors_jours_de_voyage",
    # expert invité
    "expert_nom": "nom",
    "expert_prenom": "prenom",
    "expert_adresse": "adresse",
    "expert_ville": "ville",
    "expert_pays": "pays_nom",
    "expert_email": "adresse_electronique",
    "expert_telephone": "numero_de_telephone",
    "expert_qualifications": "qualifications",
    "methodologie": "methodologie",
    "objectifs": "objectifs",
}

# Tables jointes : une ligne par dossier
JOINTES = {
    TABLE_ANNOTATIONS: {
        "code_projet": "code_projet",
    },
}

# Pas d'autre bloc répétable que le calendrier
BLOCS = {}

# Calendrier : une ligne par jour (Jour 1, 2… dans l'ordre des blocs)
PLANNING = (TABLE_JOURS, {"matin": "matin", "apres_midi": "apres_midi"})

# Tables de référence : UNE ligne choisie pour le dossier
REFERENCES = {
    TABLE_ETABLISSEMENTS: {
        "lien": ("etablissement", "ref_etab_DN"),
        "champs": {
            "organisation_accueil_nom": "Nom_etablissement",
            "organisation_accueil_adresse": "Adresse",
            "signature_accueil_nom": "Nom_direction",
            "signature_accueil_prenom": "Prenom_direction",
        },
    },
}

# Valeurs identiques pour tous les dossiers
CONSTANTES = {
    "secteur": "Enseignement et formation professionnels",
    "signature_accueil_fonction": "Directeur·rice",
}

# Facultatifs : pas d'alerte « donnée manquante » dans check_mapping
OPTIONNELS = {"signature_accueil_prenom"}

# Calculés dans apply_data_transformation : duree, expert_premier_prenom, expert_adresse (complète), calendrier


# =====================================================================
# Construction automatique (rien à modifier ici pour le mapping)
# =====================================================================


STUDENT_DATA = build_enum("STUDENT_DATA", PRINCIPALE, JOINTES, module=__name__)
EXTRA_TABLES = build_extra_tables(BLOCS | {"calendrier": PLANNING})
EXTRA_TABLES.update(build_reference_tables(REFERENCES))


def should_be_exported(record: dict) -> bool:
    """True si la ligne doit produire un PDF (ajouter ici un filtre, ex : statut)."""
    return True


def name_pdf(record) -> str:
    return slugify(f"{record['expert_nom']}_{record['expert_prenom']}_{record['id']}_expert_invite")


def apply_data_transformation(data: dict) -> dict:
    transformed = deepcopy(data)
    set_date(transformed, "date_debut")
    set_date(transformed, "date_fin")
    set_duree(transformed, "duree", "date_debut", "date_fin")
    # adresse complète : adresse (texte ou JSON DN), ville, pays
    set_joined(transformed, "expert_adresse", [adresse_lisible(value(data, "expert_adresse")),
                                               value(data, "expert_ville"), value(data, "expert_pays")])
    # une puce par ligne saisie dans DN
    for key in ("methodologie", "objectifs"):
        set_list(transformed, key, value(data, key).split("\n"))
        if len(transformed.get(key, [])) == 1:
            transformed[key] = transformed[key][0]
    apply_references(transformed, data, REFERENCES)
    # calendrier : (Jour n, matin, après-midi)
    table, colonnes = PLANNING
    jours = get_blocks(table, data.get("numero_dossier"))
    calendrier = [(f"Jour {i}", value(j, colonnes["matin"]), value(j, colonnes["apres_midi"]))
                  for i, j in enumerate(jours, start=1)]
    if calendrier:
        transformed["calendrier"] = calendrier
    else:
        transformed.pop("calendrier", None)
    transformed.update(CONSTANTES)
    transformed["expert_premier_prenom"] = premier_prenom(value(data, "expert_prenom"))
    # colonne vide dans Grist : [donnée manquante] plutôt qu'une case blanche
    for param in list(transformed):
        if param in STUDENT_DATA.__members__ and transformed[param] in ("", None):
            transformed.pop(param)
    return transformed


if __name__ == "__main__":
    print("GENERATE CONTRATS EXPERTS INVITES")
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
