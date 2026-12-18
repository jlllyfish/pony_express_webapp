"""Contrat financier Erasmus+ pour les experts invités (démarche DN 162163) : même modèle que les apprenants.
L'établissement (table Etablissements) est ici l'organisme d'ACCUEIL, signataire du contrat."""
import os
import re
from copy import deepcopy

from slugify import slugify

from pony_express.service.ponyexpress import generate_pdf_from_grist
from pony_express.service.kit import (
    adresse_lisible,
    apply_references,
    build_enum,
    build_reference_tables,
    premier_prenom,
    set_date,
    set_duree,
    set_joined,
    set_montant,
    value,
)

# Accès au document Grist
GRIST_SERVER = os.environ["GRIST_SERVER"]
GRIST_TEAM_SITE = os.environ["GRIST_TEAM_SITE"]
GRIST_DOC_ID = os.environ["GRIST_DOC_ID"]
# même modèle de contrat que les apprenants : on réutilise le template contrat_financier
GRIST_PDF_COLUMN = None

# Template Typst
TEMPLATE_NAME = "contrat_financier"
TEMPLATE_FILENAME = "contrat_financier_template"
TEMPLATE_FOLDERNAME = "contrat_financier"

# Tables OTP de la démarche, reliées par le numéro de dossier
DEMARCHE = "162163"  # experts invités
GRIST_TABLE = os.environ.get("GRIST_TABLE_EXPERT", f"Demarche_{DEMARCHE}_champs")  # table principale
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
    "participant_date_naissance": "date_de_naissance",
    "participant_adresse": "adresse",
    "participant_ville": "ville",
    "participant_pays": "pays_nom",
    "participant_telephone": "numero_de_telephone",
    "participant_email": "adresse_electronique",
    "date_debut": "date_debut_activite_hors_jours_de_voyage",
    "date_fin": "date_fin_activite_hors_jours_de_voyage",
    "etablissement": "votre_etablissement",  # valeur = ref_etab_DN (organisme d'accueil)
    "option_prise_en_charge": "choix_de_la_modalite_de_prise_en_charge_de_la_bourse",
    "assurance_responsable": "partie_responsable_de_la_souscription_de_l_assurance",
    "compagnie_assurance": "compagnie_d_assurance",
    "numero_police_assurance": "numero_et_police_d_assurance",
    "banque_nom": "rib_nom_de_la_banque",
    "banque_titulaire": "rib_titulaire",
    "banque_iban": "rib_iban",
    "banque_bic": "rib_bic",
}

# Tables jointes : une ligne par dossier
JOINTES = {
    TABLE_ANNOTATIONS: {
        "code_projet": "code_projet",
        "duree_voyage": "nombre_de_jours_de_voyage",
        "frais_sejour": "montant_frais_de_sejour",
        "frais_voyage": "montant_frais_de_voyage",
        "montant_bourse": "montant_bourse",
    },
}

# Tables de référence : UNE ligne choisie pour le dossier
#   "lien": (paramètre, "colonne") -> ligne dont la colonne = valeur du paramètre du dossier
REFERENCES = {
    TABLE_ETABLISSEMENTS: {
        "lien": ("etablissement", "ref_etab_DN"),
        "champs": {
            "organisme_envoi_nom": "Nom_etablissement",
            "organisme_envoi_statut_juridique": "Statut",
            "organisme_envoi_adresse": "Adresse",
            "organisme_envoi_email": "Mail",
            "organisme_envoi_code": "Code_OID",
            "envoi_direction_nom": "Nom_direction",
            "envoi_direction_prenom": "Prenom_direction",
        },
    },
}

# Paramètres légitimement absents (bloc masqué) : ignorés par check_mapping.py
OPTIONNELS = {"tuteur_1_nom", "tuteur_1_prenom", "tuteur_2_nom", "tuteur_2_prenom"}

# Valeurs identiques pour tous les dossiers
CONSTANTES = {
    "organisme": "accueil",  # le template parle d'« organisme d'accueil » (et non d'envoi)
    "organisme_envoi_representant_fonction": "Directeur·rice",
    "type_activite": "Experts invités",
    "mobilite": "EXPERT INVITÉ",  # en tête de la page de garde
    "limite_prolongation": "89",   # article 3.3 (jours)
    "accompte_pourcentage": "80",  # article 5.1 (%)
}

# Calculés dans apply_data_transformation :
#   participant_nom_complet, participant_premier_prenom, pays_ville, duree,
#   duree_jours_bourse (= jours d'activité + jours de voyage), valeur_bourse / montant_global
#   (= montant_bourse), organisme_envoi_representant_nom_complet, option_prise_en_charge normalisée
# Pas encore dans Grist (-> « [donnée manquante] ») :
#   inclut_dans_contribution


# =====================================================================
# Construction automatique (rien à modifier ici pour le mapping)
# =====================================================================


PERSON_DATA = build_enum("PERSON_DATA", PRINCIPALE, JOINTES, module=__name__)
EXTRA_TABLES = build_reference_tables(REFERENCES)


def should_be_exported(record: dict) -> bool:
    """True si la ligne doit produire un PDF (ajouter ici un filtre, ex : statut)."""
    return True


def name_pdf(record) -> str:
    return slugify(f"{record['participant_nom']}_{record['participant_prenom']}_{record['id']}_financier_expert")


def apply_data_transformation(data: dict) -> dict:
    transformed = deepcopy(data)
    set_date(transformed, "date_debut")
    set_date(transformed, "date_fin")
    set_date(transformed, "participant_date_naissance")
    # adresse complète de l'expert : adresse, ville, pays
    set_joined(transformed, "participant_adresse", [adresse_lisible(value(data, "participant_adresse")),
                                                    value(data, "participant_ville"), value(data, "participant_pays")])
    set_duree(transformed, "duree", "date_debut", "date_fin")

    prenoms, nom = value(data, "participant_prenom"), value(data, "participant_nom")
    set_joined(transformed, "participant_nom_complet", [prenoms, nom], " ")
    transformed["participant_premier_prenom"] = premier_prenom(prenoms)

    apply_references(transformed, data, REFERENCES)
    # destination : la France, ville de l'établissement d'accueil (« 30230 Rodilhan » -> Rodilhan)
    # dernier code postal de l'adresse : « BP 22687 2 route de Narbonne, 31326 Castanet Tolosan » -> Castanet Tolosan
    villes = re.findall(r"\b\d{5}\s+([^,\d]+)", transformed.get("organisme_envoi_adresse", ""))
    set_joined(transformed, "pays_ville", ["France", villes[-1].strip() if villes else ""])
    set_joined(transformed, "organisme_envoi_representant_nom_complet",
               [transformed.get("envoi_direction_prenom", ""), transformed.get("envoi_direction_nom", "").upper()], " ")

    # jours de bourse = jours d'activité (bornes incluses) + jours de voyage
    try:
        jours = int(transformed["duree"].split()[0]) + int(float(value(data, "duree_voyage") or 0))
        transformed["duree_jours_bourse"] = str(jours)
    except (KeyError, ValueError):
        transformed.pop("duree_jours_bourse", None)

    for key in ("montant_bourse", "frais_sejour", "frais_voyage"):
        set_montant(transformed, key, data)
    if "montant_bourse" in transformed:
        transformed["valeur_bourse"] = transformed["montant_bourse"]
        transformed["montant_global"] = transformed["montant_bourse"]

    # menu à choix simple de DN : libellé affiché en gras + code testé par le template
    #   "Option 1", "Option 2", "Option 2 bis" (RIB affiché), "Option 3 transport" (transport pris en charge par l'EPL),
    #   "Option 3 sejour" (frais de séjour pris en charge par l'EPL)
    libelle = value(data, "option_prise_en_charge")
    transformed.pop("option_prise_en_charge", None)
    option = re.search(r"option\s*(\d)(\s*bis)?", libelle, re.IGNORECASE)
    if option:
        transformed["option_libelle"] = libelle
        code = f"Option {option.group(1)}" + (" bis" if option.group(2) else "")  # « Option 2 bis »
        if code == "Option 3":
            sans_accents = libelle.lower().replace("é", "e")
            code += " transport" if "transport" in sans_accents else " sejour" if "sejour" in sans_accents else ""
        transformed["option_prise_en_charge"] = code

    transformed.update(CONSTANTES)
    transformed["inclut_dans_contribution"] = []  # pas encore dans Grist
    # colonne vide ou absente de Grist : [donnée manquante] plutôt qu'une case blanche
    for param in list(transformed):
        val = transformed[param]
        if param in PERSON_DATA.__members__ and val in ("", None):
            transformed.pop(param)
        elif isinstance(val, str) and val.endswith(" is not in GRIST"):
            transformed.pop(param)
    # Option 2 (contribution en nature) : pas de versement, donc pas de RIB (bloc masqué par le template)
    if transformed.get("option_prise_en_charge") == "Option 2":
        for param in ("banque_nom", "banque_titulaire", "banque_iban", "banque_bic"):
            transformed[param] = ""
    return transformed


if __name__ == "__main__":
    print("GENERATE CONTRATS FINANCIERS EXPERTS INVITES")
    generate_pdf_from_grist(
        GRIST_DOC_ID,
        GRIST_TEAM_SITE,
        GRIST_TABLE,
        PERSON_DATA,
        TEMPLATE_FOLDERNAME,
        TEMPLATE_FILENAME,
        TEMPLATE_NAME,
        should_be_exported,
        apply_data_transformation,
        name_pdf,
        GRIST_SERVER,
        GRIST_PDF_COLUMN,
    )
