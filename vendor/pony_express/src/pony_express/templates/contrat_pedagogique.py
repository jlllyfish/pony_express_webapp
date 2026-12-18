import os
from copy import deepcopy

from slugify import slugify

from pony_express.service.ponyexpress import generate_pdf_from_grist
from pony_express.service.kit import (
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

# Accès au document Grist
GRIST_SERVER = os.environ["GRIST_SERVER"]
GRIST_TEAM_SITE = os.environ["GRIST_TEAM_SITE"]
GRIST_DOC_ID = os.environ["GRIST_DOC_ID"]
GRIST_TABLE = os.environ[
    "GRIST_TABLE"
]  # table principale (ex : Demarche_128447_annotations)
GRIST_PDF_COLUMN = None

# Template Typst
TEMPLATE_NAME = "contrat_pedagogique"
TEMPLATE_FILENAME = "contrat_pedagogique_template"
TEMPLATE_FOLDERNAME = "contrat_pedagogique"

# Tables OTP de la démarche, toutes reliées par le numéro de dossier
DEMARCHE = "128447"
TABLE_CHAMPS = f"Demarche_{DEMARCHE}_champs"
TABLE_ACQUIS = f"Demarche_{DEMARCHE}_repetable_acquis_d_apprentissage"
TABLE_ACTIVITES = f"Demarche_{DEMARCHE}_repetable_activites_et_taches"
TABLE_ACCOMPAGNATEURS = (
    f"Demarche_{DEMARCHE}_repetable_informations_personnelles_accompagnateur"
)
TABLE_ETABLISSEMENTS = "Etablissements"


# =====================================================================
# RUBRIQUES : {paramètre du template Typst : colonne Grist}
# Un paramètre déclaré nulle part s'affiche « [donnée manquante] ».
# =====================================================================

# Table principale (GRIST_TABLE)
PRINCIPALE = {
    "numero_dossier": "dossier_number",  # relie toutes les autres tables
    "code_projet": "code_projet",
    "participant_qualification": "qualification_apprenant",
    "participant_nom": "nom_participant",
    "participant_prenom": "prenom_s_participant",
    "participant_adresse": "adresse_participant",
    "participant_email": "mail_participant",
    "participant_telephone": "telephone_participant",
    "tuteur_1_nom": "nom_parent_tuteur_legal_1",
    "tuteur_1_prenom": "prenom_parent_tuteur_legal_1",
    "tuteur_1_email": "mail_parent_tuteur_legal_1",
    "tuteur_1_telephone": "telephone_parent_tuteur_legal_1",
    "tuteur_2_nom": "nom_parent_tuteur_legal_2",
    "tuteur_2_prenom": "prenom_parent_tuteur_legal_2",
    "tuteur_2_email": "mail_parent_tuteur_legal_2",
    "tuteur_2_telephone": "telephone_parent_tuteur_legal_2",
}

# Tables jointes : une ligne par dossier
JOINTES = {
    TABLE_CHAMPS: {
        "type_activite": "mobilite_apprenant",
        "date_debut": "date_debut_activite_hors_jours_de_voyage",
        "date_fin": "date_fin_activite_hors_jours_de_voyage",
        "pays": "pays_d_accueil",
        "ville": "ville_pays_d_accueil",
        "evaluation_format": "format_et_procedures_d_evaluation",
        "evaluation_criteres": "criteres_d_evaluation",
        "reconnaissance": "reconnaisance_des_acquis_d_apprentissage",
        "retour_lieu": "lieu_du_retour",
        "retour_conditions": "condition_du_retour",
        "etablissement": "votre_etablissement",  # valeur = ref_etab_DN
        "organisation_accueil_nom": "nom_de_l_organisme_d_accueil",
        "organisation_accueil_adresse": "adresse_organisme_d_accueil",
        "organisation_accueil_email": "mail_organisme_d_accueil",
        "organisation_accueil_telephone": "telephone_organisme_d_accueil",
        "tuteur_nom": "nom_tuteur_organisme_d_envoi",
        "tuteur_prenom": "prenom_tuteur_organisme_d_envoi",
        "tuteur_fonction": "fonction_tuteur_organisme_d_envoi",
        "tuteur_email": "mail_tuteur_organisme_d_envoi",
        "tuteur_telephone": "numero_de_telephone_tuteur_organisme_d_envoi",
        "contact_admin_identique": "le_contact_administratif_est_le_meme_que_tuteur",
        "contact_admin_nom": "nom_contact_administratif",
        "contact_admin_prenom": "prenom_contact_administratif",
        "contact_admin_fonction": "fonction_contact_administratif",
        "contact_admin_email": "mail_contact_administratif",
        "contact_admin_telephone": "telephone_contact_administratif",
        # organisme d'accueil : responsable, puis contact / tuteur / contact d'urgence
        "accueil_resp_nom": "nom_responsable_organisme_d_accueil",
        "accueil_resp_prenom": "prenom_responsable_organisme_d_accueil",
        "accueil_resp_fonction": "fonction_responsable_organisme_d_accueil",
        "accueil_resp_email": "mail_responsable_organisme_d_accueil",
        "accueil_resp_telephone": "telephone_responsable_organisme_d_accueil",
        "accueil_resp_est_contact": "la_personne_responsable_de_l_organisme_d_accueil_est_egalement_la_personne_de_contact",
        "accueil_resp_est_tuteur": "la_personne_responsable_de_l_organisme_d_accueil_est_egalement_le_tuteur",
        "accueil_resp_est_urgence": "la_personne_responsable_de_l_organisme_d_accueil_est_egalement_le_contact_d_urgence",
        "accueil_contact_est_tuteur": "la_personne_de_contact_de_l_organisme_d_accueil_est_egalement_le_tuteur",
        "accueil_contact_est_urgence": "la_personne_de_contact_de_l_organisme_d_accueil_est_egalement_le_contact_d_urgence",
        "accueil_tuteur_est_urgence": "le_tuteur_de_l_organisme_d_accueil_est_egalement_le_contact_d_urgence",
        # personne de contact : DN réutilise l'intitulé « responsable organisme d'accueil » (suffixe _1)
        "accueil_contact_nom": "nom_responsable_organisme_d_accueil_1",
        "accueil_contact_prenom": "prenom_responsable_organisme_d_accueil_1",
        "accueil_contact_fonction": "fonction_responsable_organisme_d_accueil_1",
        "accueil_contact_email": "mail_responsable_organisme_d_accueil_1",
        "accueil_contact_telephone": "telephone_responsable_organisme_d_accueil_1",
        "accueil_tuteur_nom": "nom_tuteur_organisme_d_accueil",
        "accueil_tuteur_prenom": "prenom_tuteur_organisme_d_accueil",
        "accueil_tuteur_fonction": "fonction_tuteur_organisme_d_accueil",
        "accueil_tuteur_email": "mail_tuteur_organisme_d_accueil",
        "accueil_tuteur_telephone": "numero_de_telephone_tuteur_organisme_d_accueil",
        "accueil_urgence_nom": "nom_contact_d_urgence_organisme_d_accueil",
        "accueil_urgence_prenom": "prenom_contact_d_urgence_organisme_d_accueil",
        "accueil_urgence_fonction": "fonction_contact_d_urgence_organisme_d_accueil",
        "accueil_urgence_email": "mail_contact_d_urgence_organisme_d_accueil",
        "accueil_urgence_telephone": "numero_de_telephone_contact_d_urgence_organisme_d_accueil",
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
    "accompagnants": (
        TABLE_ACCOMPAGNATEURS,
        {
            "nom": "nom",
            "prenom": "prenom",
            "email": "adresse_electronique",
            "telephone": "numero_de_telephone",
            "fonction": "intitule_du_poste",
            "du": "du",  # période d'accompagnement de la personne
            "au": "au",
        },
    ),
}

# Tables de reference : UNE ligne choisie pour le dossier
#   "lien": None                      -> la table ne doit contenir qu'une seule ligne
#   "lien": (parametre, "colonne")    -> ligne dont la colonne = valeur du parametre du dossier
#                                       (parametre declare dans PRINCIPALE ou JOINTES ; "id" pour une colonne Reference)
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

# Paramètres légitimement absents (section masquée) : ignorés par check_mapping.py
OPTIONNELS = {"accompagnants"}

# Valeurs identiques pour tous les dossiers (remplacer par un texte fixe si besoin)
CONSTANTES = {
    "format_mobilite": "Activité de mobilité physique",
}

# Section 8.1 : une fiche par personne distincte de l'organisme d'accueil
#   (titre affiche, case "c'est la meme personne", prefixe des parametres)
RESPONSABLES_ACCUEIL = [
    ("Responsable", (), "accueil_resp"),
    ("Contact", ("accueil_resp_est_contact",), "accueil_contact"),
    ("Tuteur", ("accueil_resp_est_tuteur", "accueil_contact_est_tuteur"), "accueil_tuteur"),
    ("Contact d'urgence", ("accueil_resp_est_urgence", "accueil_contact_est_urgence",
                           "accueil_tuteur_est_urgence"), "accueil_urgence"),
]

# Tuteurs légaux : une fiche par tuteur dont le nom est renseigné
TUTEURS = [
    {
        "nom": "tuteur_1_nom",
        "prenom": "tuteur_1_prenom",
        "email": "tuteur_1_email",
        "telephone": "tuteur_1_telephone",
    },
    {
        "nom": "tuteur_2_nom",
        "prenom": "tuteur_2_prenom",
        "email": "tuteur_2_email",
        "telephone": "tuteur_2_telephone",
    },
]

# Calculés dans apply_data_transformation : pays_ville, tuteurs_legaux,
#   participant_premier_prenom, responsables_envoi, responsables_accueil


# =====================================================================
# Construction automatique (rien à modifier ici pour le mapping)
# =====================================================================


STUDENT_DATA = build_enum("STUDENT_DATA", PRINCIPALE, JOINTES, module=__name__)
EXTRA_TABLES = build_extra_tables(BLOCS)
EXTRA_TABLES.update(build_reference_tables(REFERENCES))


def should_be_exported(record: dict) -> bool:
    """True si la ligne doit produire un PDF (ajouter ici un filtre, ex : statut)."""
    return True


def name_pdf(record) -> str:
    return slugify(
        f"{record['participant_nom']}_{record['participant_prenom']}_{record['id']}_pedagogique"
    )


def apply_data_transformation(data: dict) -> dict:
    transformed = deepcopy(data)
    set_date(transformed, "date_debut")
    set_date(transformed, "date_fin")
    set_duree(transformed, "duree", "date_debut", "date_fin")
    set_joined(transformed, "pays_ville", [value(data, "pays"), value(data, "ville")])
    # une puce par ligne saisie dans DN
    for key in ("evaluation_format", "evaluation_criteres"):
        set_list(transformed, key, value(data, key).split("\n"))
    set_people(
        transformed, "tuteurs_legaux", [data] * len(TUTEURS), TUTEURS, required="nom"
    )
    transformed.setdefault(
        "tuteurs_legaux", []
    )  # aucun tuteur (majeur) : pas de rubrique

    apply_references(transformed, data, REFERENCES)
    dossier = data.get("numero_dossier")
    for param, (table, columns) in BLOCS.items():
        blocks = get_blocks(table, dossier)
        if isinstance(columns, str):
            set_list(transformed, param, [block.get(columns) for block in blocks])
        else:
            # fiche {texte, traduction} : ignorée sans texte français
            set_people(transformed, param, blocks, columns, required="texte" if "texte" in columns else None)
    transformed.setdefault("accompagnants", [])  # aucun accompagnateur : pas de section
    for personne in transformed["accompagnants"]:
        # « du 19.10.2026 au 30.10.2026 » ; une date manquante -> [donnée manquante]
        set_date(personne, "du")
        set_date(personne, "au")
        if "du" in personne and "au" in personne:
            personne["periode"] = f"du {personne['du']} au {personne['au']}"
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


def get_responsables_envoi(data: dict) -> list[dict]:
    """Tuteur, plus le contact administratif quand ce n'est pas la meme personne."""
    people = [{
        "nom": value(data, "tuteur_nom"),
        "prenom": value(data, "tuteur_prenom"),
        "email": value(data, "tuteur_email"),
        "telephone": value(data, "tuteur_telephone"),
        "fonction": value(data, "tuteur_fonction"),
        "responsabilites": "Tuteur",
    }]
    if not is_true(data, "contact_admin_identique"):
        people.append({
            "nom": value(data, "contact_admin_nom"),
            "prenom": value(data, "contact_admin_prenom"),
            "email": value(data, "contact_admin_email"),
            "telephone": value(data, "contact_admin_telephone"),
            "fonction": value(data, "contact_admin_fonction"),
            "responsabilites": "Contact administratif",
        })
    people = [person for person in people if person["nom"]]
    for person in people:  # fonction vide -> « [donnée manquante] »
        if not person["fonction"]:
            person.pop("fonction")
    return people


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
