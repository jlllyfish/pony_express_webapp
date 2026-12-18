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
    get_responsables_accueil,
    is_true,
    premier_prenom,
    set_date,
    set_duree,
    set_joined,
    set_list,
    set_people,
    value,
)

# Accès au document Grist (même document que les mobilités apprenants)
GRIST_SERVER = os.environ["GRIST_SERVER"]
GRIST_TEAM_SITE = os.environ["GRIST_TEAM_SITE"]
GRIST_DOC_ID = os.environ["GRIST_DOC_ID"]
GRIST_PDF_COLUMN = None

# Template Typst
TEMPLATE_NAME = "contrat_pedagogique_personnel"
TEMPLATE_FILENAME = "contrat_pedagogique_personnel_template"
TEMPLATE_FOLDERNAME = "contrat_pedagogique_personnel"

# Tables OTP de la démarche « mobilité du personnel », toutes reliées par le numéro de dossier
DEMARCHE = "156966"
GRIST_TABLE = os.environ.get("GRIST_TABLE_PERSONNEL", f"Demarche_{DEMARCHE}_champs")  # table principale
TABLE_ANNOTATIONS = f"Demarche_{DEMARCHE}_annotations"
TABLE_ACQUIS = f"Demarche_{DEMARCHE}_repetable_acquis_d_apprentissage"
TABLE_ACTIVITES = f"Demarche_{DEMARCHE}_repetable_activites_et_taches"
TABLE_JOURS = f"Demarche_{DEMARCHE}_repetable_jour_d_activite"
TABLE_ETABLISSEMENTS = "Etablissements"


# =====================================================================
# RUBRIQUES : {paramètre du template Typst : colonne Grist}
# Un paramètre déclaré nulle part s'affiche « [donnée manquante] ».
# =====================================================================

# Table principale (GRIST_TABLE = table champs : une ligne par dossier)
PRINCIPALE = {
    "numero_dossier": "dossier_number",  # relie toutes les autres tables
    "type_activite": "type_de_mobilite_de_personnel",  # traduit par le dictionnaire
    "participant_nom": "nom",
    "participant_prenom": "prenom",
    "participant_qualification": "fonction_du_participant",
    "participant_adresse": "adresse_du_participant",
    "participant_email": "adresse_electronique_du_participant",
    "participant_telephone": "numero_de_telephone_du_participant",
    "date_debut": "date_debut_activite_hors_jours_de_voyage",
    "date_fin": "date_fin_activite_hors_jours_de_voyage",
    # accompagnement d'apprenants (type de mobilité « Accompagnateur »)
    "accomp_debut": "date_de_debut_de_l_accompagnement",
    "accomp_fin": "date_de_fin_de_l_accompagnement",
    "accomp_nb_apprenants": "nombre_d_apprenants_a_accompagner",
    "accomp_apprenants_debut": "date_de_debut_d_activite_des_apprenants",
    "accomp_apprenants_fin": "date_de_fin_d_activite_des_apprenants",
    "pays": "pays_d_accueil",
    "ville": "ville_du_pays_d_accueil",
    "evaluation_format": "format_et_procedures_d_evaluation",
    "evaluation_criteres": "criteres_d_evaluation",
    "reconnaissance": "reconnaisance_des_acquis_d_apprentissage",
    "retour_lieu": "lieu_du_retour",
    "retour_conditions": "condition_du_retour",
    "etablissement": "votre_etablissement",  # valeur = ref_etab_DN
    # organisme d'envoi : contact administratif, contact d'urgence (plus de tuteur côté envoi dans DN)
    "contact_admin_nom": "nom_contact_administratif_organisme_d_envoi",
    "contact_admin_prenom": "prenom_contact_administratif_organisme_d_envoi",
    "contact_admin_fonction": "fonction_contact_administratif_organisme_d_envoi",
    "contact_admin_email": "mail_contact_administratif_organisme_d_envoi",
    "contact_admin_telephone": "numero_de_telephone_contact_administratif_organisme_d_envoi",
    "urgence_identique": "le_contact_d_urgence_est_le_meme_que_le_contact_administratif",
    "urgence_nom": "nom_contact_d_urgence_organisme_d_envoi",
    "urgence_prenom": "prenom_contact_d_urgence_organisme_d_envoi",
    "urgence_fonction": "fonction_contact_d_urgence_organisme_d_envoi",
    "urgence_email": "mail_contact_d_urgence_organisme_d_envoi",
    "urgence_telephone": "numero_de_telephone_contact_d_urgence_organisme_d_envoi",
    # organisme d'accueil
    "organisation_accueil_nom": "nom_de_l_organisme_d_accueil",
    "organisation_accueil_adresse": "adresse_organisme_d_accueil",
    "organisation_accueil_email": "mail_organisme_d_accueil",
    "organisation_accueil_telephone": "numero_de_telephone_organisme_d_accueil",
    # organisme d'accueil : responsable, puis contact administratif / tuteur / contact d'urgence
    "accueil_resp_nom": "nom_responsable_organisme_d_accueil",
    "accueil_resp_prenom": "prenom_responsable_organisme_d_accueil",
    "accueil_resp_fonction": "fonction_responsable_organisme_d_accueil",
    "accueil_resp_email": "mail_responsable_organisme_d_accueil",
    "accueil_resp_telephone": "numero_de_telephone_responsable_organisme_d_accueil",
    "accueil_resp_est_contact": "la_personne_responsable_de_l_organisme_d_accueil_est_egalement_la_personne_contact_administratif",
    "accueil_resp_est_tuteur": "la_personne_responsable_de_l_organisme_d_accueil_est_egalement_le_tuteur",
    "accueil_resp_est_urgence": "la_personne_responsable_de_l_organisme_d_accueil_est_egalement_le_contact_d_urgence",
    "accueil_contact_est_tuteur": "la_personne_contact_administratif_de_l_organisme_d_accueil_est_egalement_le_tuteur",
    "accueil_contact_est_urgence": "la_personne_contact_administratif_de_l_organisme_d_accueil_est_egalement_le_contact_d_urgence",
    "accueil_tuteur_est_urgence": "le_tuteur_de_l_organisme_d_accueil_est_egalement_le_contact_d_urgence",
    "accueil_contact_nom": "nom_contact_administratif",
    "accueil_contact_prenom": "prenom_contact_administratif",
    "accueil_contact_fonction": "fonction_contact_administratif",
    "accueil_contact_email": "mail_contact_administratif",
    "accueil_contact_telephone": "telephone_contact_administratif",
    "accueil_tuteur_nom": "nom_tuteur_organisme_d_accueil",
    "accueil_tuteur_prenom": "prenom_tuteur_organisme_d_accueil",
    "accueil_tuteur_email": "mail_tuteur_organisme_d_accueil",
    "accueil_tuteur_telephone": "telephone_tuteur_organisme_d_accueil",
    "accueil_urgence_nom": "nom_contact_d_urgence_organisme_d_accueil",
    "accueil_urgence_prenom": "prenom_contact_d_urgence_organisme_d_accueil",
    "accueil_urgence_email": "mail_contact_d_urgence_organisme_d_accueil",
    "accueil_urgence_telephone": "numero_de_telephone_contact_d_urgence_organisme_d_accueil",
}

# Tables jointes : une ligne par dossier
JOINTES = {
    TABLE_ANNOTATIONS: {
        "code_projet": "code_projet",
    },
}

# Blocs répétables : plusieurs lignes par dossier
#   paramètre: (table, "colonne")              -> liste de textes
#   paramètre: (table, {champ: "colonne"})     -> liste de fiches
BLOCS = {
    # texte français + traduction anglaise facultative (affichée en gris italique sous le français)
    "acquis_list": (TABLE_ACQUIS, {"texte": "acquis", "traduction": "traduction_acquis"}),
    "activites": (TABLE_ACTIVITES, {"texte": "activite", "traduction": "traduction_activite"}),
    "tutorings": (TABLE_ACTIVITES, {"texte": "tutorat_et_suivi_de_cette_activite", "traduction": "traduction_tutorat_et_suivi"}),
}

# Planning des activités : une ligne par jour (Jour 1, 2… dans l'ordre des blocs)
PLANNING = (TABLE_JOURS, {"matin": "matin", "apres_midi": "apres_midi"})

# Tables de reference : UNE ligne choisie pour le dossier
REFERENCES = {
    TABLE_ETABLISSEMENTS: {
        "lien": ("etablissement", "ref_etab_DN"),
        "champs": {
            "organisation_envoi_nom": "Nom_etablissement",
            "organisation_envoi_adresse": "Adresse",
            "organisation_envoi_email": "Mail",
            "organisation_envoi_telephone": "Telephone",
            "envoi_direction_nom": "Nom_direction",
            "envoi_direction_prenom": "Prenom_direction",
        },
    },
}

# Valeurs identiques pour tous les dossiers (remplacer par un texte fixe si besoin)
CONSTANTES = {
    "format_mobilite": "Activité de mobilité physique",
}

# Organisme d'accueil : une fiche par personne distincte
#   (titre affiche, case "c'est la meme personne", prefixe des parametres)
RESPONSABLES_ACCUEIL = [
    ("Responsable", (), "accueil_resp"),
    ("Contact administratif", ("accueil_resp_est_contact",), "accueil_contact"),
    ("Tuteur", ("accueil_resp_est_tuteur", "accueil_contact_est_tuteur"), "accueil_tuteur"),
    ("Contact d'urgence", ("accueil_resp_est_urgence", "accueil_contact_est_urgence",
                           "accueil_tuteur_est_urgence"), "accueil_urgence"),
]

# Calculés dans apply_data_transformation : pays_ville, duree, participant_premier_prenom,
#   planning, responsables_envoi, responsables_accueil, signatures


# =====================================================================
# Construction automatique (rien à modifier ici pour le mapping)
# =====================================================================


STUDENT_DATA = build_enum("STUDENT_DATA", PRINCIPALE, JOINTES, module=__name__)
EXTRA_TABLES = build_extra_tables(BLOCS | {"planning": PLANNING})
EXTRA_TABLES.update(build_reference_tables(REFERENCES))


def should_be_exported(record: dict) -> bool:
    """True si la ligne doit produire un PDF (ajouter ici un filtre, ex : statut)."""
    return True


def name_pdf(record) -> str:
    return slugify(
        f"{record['participant_nom']}_{record['participant_prenom']}_{record['id']}_pedagogique_personnel"
    )


def apply_data_transformation(data: dict) -> dict:
    transformed = deepcopy(data)
    set_date(transformed, "date_debut")
    set_date(transformed, "date_fin")
    set_duree(transformed, "duree", "date_debut", "date_fin")
    # rubrique « Accompagnement d'apprenants » seulement pour un accompagnateur
    if value(data, "type_activite").casefold().startswith("accompagnat"):
        for key in ("accomp_debut", "accomp_fin", "accomp_apprenants_debut", "accomp_apprenants_fin"):
            set_date(transformed, key)
        transformed["accompagnement"] = {
            "nb": value(data, "accomp_nb_apprenants") or "[donnée manquante]",
            "periode": periode(transformed, "accomp_debut", "accomp_fin"),
            "periode_apprenants": periode(transformed, "accomp_apprenants_debut", "accomp_apprenants_fin"),
        }
    # champ « adresse » de DN : objet JSON -> libellé lisible
    adresse = adresse_lisible(value(data, "participant_adresse"))
    if adresse:
        transformed["participant_adresse"] = adresse
    set_joined(transformed, "pays_ville", [value(data, "pays"), value(data, "ville")])
    # une puce par ligne saisie dans DN
    for key in ("evaluation_format", "evaluation_criteres"):
        set_list(transformed, key, value(data, key).split("\n"))

    apply_references(transformed, data, REFERENCES)
    dossier = data.get("numero_dossier")
    for param, (table, columns) in BLOCS.items():
        blocks = get_blocks(table, dossier)
        if isinstance(columns, str):
            set_list(transformed, param, [block.get(columns) for block in blocks])
        else:
            # fiche {texte, traduction} : ignorée sans texte français
            set_people(transformed, param, blocks, columns, required="texte" if "texte" in columns else None)
    # planning : (Jour n, matin, après-midi)
    table, colonnes = PLANNING
    jours = get_blocks(table, dossier)
    planning = [(f"Jour {i}", value(j, colonnes["matin"]), value(j, colonnes["apres_midi"]))
                for i, j in enumerate(jours, start=1)]
    if planning:
        transformed["planning"] = planning
    else:
        transformed.pop("planning", None)
    transformed.update(CONSTANTES)
    responsables = get_responsables_envoi(data)
    if responsables:
        transformed["responsables_envoi"] = responsables
    else:
        transformed.pop("responsables_envoi", None)
    accueil = get_responsables_accueil(data, RESPONSABLES_ACCUEIL)
    if accueil:
        transformed["responsables_accueil"] = accueil
    else:
        transformed.pop("responsables_accueil", None)
    # signatures : direction de l'etablissement et responsable de l'organisme d'accueil
    transformed["signature_envoi_nom"] = transformed.get("envoi_direction_nom", "")
    transformed["signature_envoi_prenom"] = transformed.get("envoi_direction_prenom", "")
    transformed["signature_accueil_nom"] = value(data, "accueil_resp_nom")
    transformed["signature_accueil_prenom"] = value(data, "accueil_resp_prenom")
    transformed["participant_premier_prenom"] = premier_prenom(value(data, "participant_prenom"))
    transformed["signature_participant_prenom"] = transformed["participant_premier_prenom"]
    # colonne vide dans Grist : [donnee manquante] plutot qu'une case blanche
    for param in list(transformed):
        if param in STUDENT_DATA.__members__ and transformed[param] in ("", None):
            transformed.pop(param)
    return transformed


# =====================================================================
# Outils
# =====================================================================


def periode(data: dict, debut: str, fin: str) -> str:
    """« du 19.10.2026 au 23.10.2026 » (dates déjà passées par set_date) ; manquante si une date l'est."""
    if debut in data and fin in data:
        return f"du {data[debut]} au {data[fin]}"
    return "[donnée manquante]"


def get_responsables_envoi(data: dict) -> list[dict]:
    """Contact administratif, puis contact d'urgence s'il est une autre personne."""
    people = [{
        "nom": value(data, "contact_admin_nom").upper(),
        "prenom": value(data, "contact_admin_prenom"),
        "fonction": value(data, "contact_admin_fonction"),
        "email": value(data, "contact_admin_email"),
        "telephone": value(data, "contact_admin_telephone"),
        "responsabilites": "Contact administratif",
    }]
    if not is_true(data, "urgence_identique"):
        people.append({
            "nom": value(data, "urgence_nom").upper(),
            "prenom": value(data, "urgence_prenom"),
            "fonction": value(data, "urgence_fonction"),
            "email": value(data, "urgence_email"),
            "telephone": value(data, "urgence_telephone"),
            "responsabilites": "Contact d'urgence",
        })
    return [{k: v for k, v in p.items() if v} for p in people if p["nom"]]


if __name__ == "__main__":
    print("GENERATE CONTRATS PEDAGOGIQUES")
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
