"""
Envoi des documents vers DN (annotations privées) et synchronisation des statuts.

Plusieurs démarches (apprenants, groupes) et documents, même mécanique : upload des PDF en pièces jointes des
annotations privées, coche « envoyé », ajout d'un label, statut écrit dans
Grist. Un document peut compter plusieurs PDF (kit péda + attestation) :
la coche et le statut ne valent « envoyé » que si TOUS ses PDF sont dans DN.
"""

import base64
import hashlib
import json
import mimetypes
import os

import requests
from pony_express.service.grist import GristService
from pony_express.templates import contrat_pedagogique as kit

from service.grist_lecture import avec_repli, colonnes_jointes, ligne_du_dossier

API_URL = os.environ.get(
    "DN_API_URL", "https://demarche.numerique.gouv.fr/api/v2/graphql"
)
API_TOKEN = os.environ["DN_API_TOKEN"]
INSTRUCTEUR_ID = os.environ["INSTRUCTEUR_ID"]

COLONNE_DOSSIER_ID = "dossier_id"

# Démarches DN gérées : tables Grist correspondantes
DEMARCHES = {
    "apprenants": {
        "numero": 128447,
        "doc_id": kit.GRIST_DOC_ID,
        "table_dossiers": "Demarche_128447_dossiers",
        "table_annotations": kit.GRIST_TABLE,
    },
    "groupes": {
        "numero": 156967,
        "doc_id": os.environ.get("GRIST_DOC_ID_GROUPE") or kit.GRIST_DOC_ID,
        "table_dossiers": "Demarche_156967_dossiers",
        "table_annotations": "Demarche_156967_annotations",
    },
    "personnel": {
        "numero": 156966,
        "doc_id": os.environ.get("GRIST_DOC_ID_PERSONNEL") or kit.GRIST_DOC_ID,
        "table_dossiers": "Demarche_156966_dossiers",
        "table_annotations": "Demarche_156966_annotations",
    },
    "experts": {
        "numero": 162163,
        "doc_id": os.environ.get("GRIST_DOC_ID_EXPERT") or kit.GRIST_DOC_ID,
        "table_dossiers": "Demarche_162163_dossiers",
        "table_annotations": "Demarche_162163_annotations",
    },
}

# Ids DN à mettre à jour si le formulaire des annotations privées change
# (chacun est surchargeable par la variable d'environnement indiquée).
DOCUMENTS = {
    "pedagogique": {
        "demarche": "apprenants",
        "nom": "kit pédagogique et attestation de présence",
        "pieces": {
            "pedagogique": {
                "nom": "kit pédagogique",
                "pj": os.environ.get("DN_ANNOTATION_PJ_PEDAGOGIQUE", "Q2hhbXAtNjk5NDM1MA=="),
            },
            "attestation": {
                "nom": "attestation de présence",
                "pj": os.environ.get("DN_ANNOTATION_PJ_ATTESTATION", "Q2hhbXAtNzExNzEzMQ=="),
            },
        },
        "coche": os.environ.get("DN_ANNOTATION_ENVOYE_PEDAGOGIQUE", "Q2hhbXAtNjk2OTQ5NQ=="),
        "label": os.environ.get("DN_LABEL_PEDAGOGIQUE", "TGFiZWwtNTMxOTMx"),  # Kit péda envoyé (ENSFEA)
        "colonne_grist": os.environ.get(
            "GRIST_ENVOYE_PEDAGOGIQUE", "contrat_pedagogique_et_attestation_de_presence_envoyes_par_l_ensfea"),
    },
    "financier": {
        "demarche": "apprenants",
        "nom": "contrat financier",
        "pieces": {
            "financier": {
                "nom": "contrat financier",
                "pj": os.environ.get("DN_ANNOTATION_PJ_FINANCIER", "Q2hhbXAtNjk5NDczMg=="),
            },
        },
        "coche": os.environ.get("DN_ANNOTATION_ENVOYE_FINANCIER", "Q2hhbXAtNjk5NDY1MQ=="),
        "label": os.environ.get("DN_LABEL_FINANCIER", "TGFiZWwtNDE4Nzg1"),  # Kit financier envoyé (ENSFEA)
        "colonne_grist": "contrat_financier_envoye_par_l_ensfea",
    },
    "pedagogique_groupe": {
        "demarche": "groupes",
        "nom": "contrat pédagogique et attestation de présence (groupe)",
        "pieces": {
            "pedagogique_groupe": {
                "nom": "contrat pédagogique",
                "pj": os.environ.get("DN_GROUPE_PJ_PEDAGOGIQUE", "Q2hhbXAtNjk2OTQ5Ng=="),
            },
            "attestation_groupe": {
                "nom": "attestation de présence",
                "pj": os.environ.get("DN_GROUPE_PJ_ATTESTATION", "Q2hhbXAtNzE3OTIyMw=="),
            },
        },
        "coche": os.environ.get("DN_GROUPE_ENVOYE_PEDAGOGIQUE", "Q2hhbXAtNjk2OTQ5NQ=="),
        "label": os.environ.get("DN_GROUPE_LABEL_PEDAGOGIQUE", "TGFiZWwtNTMyNjkw"),
        "colonne_grist": os.environ.get("GRIST_GROUPE_ENVOYE_PEDAGOGIQUE", "contrat_pedagogique_et_attestation_de_presence_envoyes_par_l_ensfea"),
    },
    "financier_groupe": {
        "demarche": "groupes",
        "nom": "contrat financier (groupe)",
        "pieces": {
            "financier_groupe": {
                "nom": "contrat financier",
                "pj": os.environ.get("DN_GROUPE_PJ_FINANCIER", "Q2hhbXAtMjYwODUyMA=="),
            },
        },
        "coche": os.environ.get("DN_GROUPE_ENVOYE_FINANCIER", "Q2hhbXAtMjg2Mzg1Nw=="),
        # Kit financier envoyé (ENSFEA)
        "label": os.environ.get("DN_GROUPE_LABEL_FINANCIER", "TGFiZWwtNTMyNjg5"),
        "colonne_grist": "contrat_financier_envoye_par_l_ensfea",
    },
    # Personnel (démarche 156966)
    "pedagogique_personnel": {
        "demarche": "personnel",
        "nom": "kit pédagogique et attestation de présence (personnel)",
        "pieces": {
            "pedagogique_personnel": {
                "nom": "kit pédagogique",
                "pj": os.environ.get("DN_PERSONNEL_PJ_PEDAGOGIQUE", "Q2hhbXAtNjk2OTQ5Ng=="),
            },
            "attestation_personnel": {
                "nom": "attestation de présence",
                "pj": os.environ.get("DN_PERSONNEL_PJ_ATTESTATION", "Q2hhbXAtNzE2Mjg5OQ=="),
            },
        },
        "coche": os.environ.get("DN_PERSONNEL_ENVOYE_PEDAGOGIQUE", "Q2hhbXAtNjk2OTQ5NQ=="),
        "label": os.environ.get("DN_PERSONNEL_LABEL_PEDAGOGIQUE", "TGFiZWwtNTMyNjc5"),
        "colonne_grist": os.environ.get("GRIST_PERSONNEL_ENVOYE_PEDAGOGIQUE", "contrat_pedagogique_et_attestation_de_presence_envoyes_par_l_ensfea"),
    },
    "financier_personnel": {
        "demarche": "personnel",
        "nom": "contrat financier (personnel)",
        "pieces": {
            "financier_personnel": {
                "nom": "contrat financier",
                "pj": os.environ.get("DN_PERSONNEL_PJ_FINANCIER", "Q2hhbXAtMjYwODUyMA=="),
            },
        },
        "coche": os.environ.get("DN_PERSONNEL_ENVOYE_FINANCIER", "Q2hhbXAtMjg2Mzg1Nw=="),
        "label": os.environ.get("DN_PERSONNEL_LABEL_FINANCIER", "TGFiZWwtNTMyNjc4"),
        "colonne_grist": os.environ.get("GRIST_PERSONNEL_ENVOYE_FINANCIER", "contrat_financier_envoye_par_l_ensfea"),
    },
    # Experts invités (démarche 162163)
    "pedagogique_expert": {
        "demarche": "experts",
        "nom": "contrat et attestation de présence (expert invité)",
        "pieces": {
            "pedagogique_expert": {
                "nom": "contrat expert invité",
                "pj": os.environ.get("DN_EXPERT_PJ_PEDAGOGIQUE", "Q2hhbXAtNjk2OTQ5Ng=="),
            },
            "attestation_expert": {
                "nom": "attestation de présence",
                "pj": os.environ.get("DN_EXPERT_PJ_ATTESTATION", "Q2hhbXAtNzE2Mjg5OQ=="),
            },
        },
        "coche": os.environ.get("DN_EXPERT_ENVOYE_PEDAGOGIQUE", "Q2hhbXAtNjk2OTQ5NQ=="),
        "label": os.environ.get("DN_EXPERT_LABEL_PEDAGOGIQUE", "TGFiZWwtNTUzMDQ5"),
        "colonne_grist": os.environ.get("GRIST_EXPERT_ENVOYE_PEDAGOGIQUE", "contrat_pedagogique_et_attestation_de_presence_envoyes_par_l_ensfea"),
    },
    "financier_expert": {
        "demarche": "experts",
        "nom": "contrat financier (expert invité)",
        "pieces": {
            "financier_expert": {
                "nom": "contrat financier",
                "pj": os.environ.get("DN_EXPERT_PJ_FINANCIER", "Q2hhbXAtMjYwODUyMA=="),
            },
        },
        "coche": os.environ.get("DN_EXPERT_ENVOYE_FINANCIER", "Q2hhbXAtMjg2Mzg1Nw=="),
        "label": os.environ.get("DN_EXPERT_LABEL_FINANCIER", "TGFiZWwtNTUzMDQ4"),
        "colonne_grist": os.environ.get("GRIST_EXPERT_ENVOYE_FINANCIER", "contrat_financier_envoye_par_l_ensfea"),
    },
}


def configuration_manquante(document: str) -> list[str]:
    """Identifiants DN absents pour un document (les PJ sont obligatoires ; case et label facultatifs)."""
    conf = DOCUMENTS[document]
    return [f"PJ {p['nom']}" for p in conf["pieces"].values() if not p["pj"]]


def demarche_configuree(demarche: str) -> bool:
    return all(not configuration_manquante(d) for d, c in DOCUMENTS.items() if c["demarche"] == demarche)

# Annotations voisines au libellé proche : l'app ne doit JAMAIS les modifier
ANNOTATIONS_PROTEGEES = {
    "Q2hhbXAtNjk5NDc1MA==",  # apprenants : case voisine
    "Q2hhbXAtNjk5NDc1Nw==",  # groupes : « Contrat pédagogique envoyé par l'établissement »
    "Q2hhbXAtMjg2MzkzMA==",  # groupes : « Contrat financier envoyé par l'établissement »
}

HEADERS = {"Content-Type": "application/json", "Authorization": f"Bearer {API_TOKEN}"}

# Fragment GraphQL commun aux requêtes sur les annotations
FRAGMENT_ANNOTATIONS = """
              id
              stringValue
              ... on PieceJustificativeChamp { files { filename } }
"""


def _doc(document: str) -> dict:
    if document not in DOCUMENTS:
        raise ValueError(f"Document inconnu : {document}")
    return DOCUMENTS[document]


def _graphql(query: str, variables: dict) -> dict:
    resp = requests.post(
        API_URL, headers=HEADERS, json={"query": query, "variables": variables}
    )
    resp.raise_for_status()
    data = resp.json()
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return data["data"]


def _documents(demarche: str) -> dict:
    return {d: c for d, c in DOCUMENTS.items() if c["demarche"] == demarche}


def _grist(demarche: str = "apprenants") -> GristService:
    return GristService(DEMARCHES[demarche]["doc_id"], kit.GRIST_TEAM_SITE, kit.GRIST_SERVER)


def _get_dossier_and_annotation_ids(dossier_number, demarche: str = "apprenants") -> tuple:
    dem = DEMARCHES[demarche]
    grist = _grist(demarche)

    def lignes(table):
        # seulement la ligne du dossier ; table entière si le filtre échoue
        return avec_repli(
            f"Envoi DN {dossier_number}",
            lambda: ligne_du_dossier(dem["doc_id"], table, dossier_number),
            lambda: grist.get_table_records(table),
        )

    dossiers = lignes(dem["table_dossiers"])
    dossier_row = next(
        (r for r in dossiers if r.get("dossier_number") == str(dossier_number)), None
    )
    if not dossier_row:
        raise ValueError(f"Dossier {dossier_number} introuvable dans {dem['table_dossiers']}")

    annotations = lignes(dem["table_annotations"])
    annotation_row = next(
        (r for r in annotations if r.get("dossier_number") == str(dossier_number)), None
    )
    if not annotation_row:
        raise ValueError(f"Dossier {dossier_number} introuvable dans {dem['table_annotations']}")
    return dossier_row[COLONNE_DOSSIER_ID], annotation_row["id"]


def _annotations_dossier(dossier_number) -> dict:
    """Annotations d'un dossier lues en direct dans DN, indexées par id."""
    query = (
        "query($number: Int!) { dossier(number: $number) { annotations {"
        + FRAGMENT_ANNOTATIONS
        + "} } }"
    )
    data = _graphql(query, {"number": int(dossier_number)})
    return {a["id"]: a for a in data["dossier"]["annotations"]}


def _create_direct_upload(file_path: str, dossier_id: str) -> str:
    filename = os.path.basename(file_path)
    content_type = mimetypes.guess_type(filename)[0] or "application/pdf"
    with open(file_path, "rb") as f:
        content = f.read()
    checksum = base64.b64encode(hashlib.md5(content).digest()).decode()

    query = """
    mutation createDirectUpload($input: CreateDirectUploadInput!) {
      createDirectUpload(input: $input) {
        directUpload { url headers blobId signedBlobId }
      }
    }
    """
    variables = {
        "input": {
            "filename": filename,
            "byteSize": len(content),
            "checksum": checksum,
            "contentType": content_type,
            "dossierId": dossier_id,
        }
    }
    direct_upload = _graphql(query, variables)["createDirectUpload"]["directUpload"]

    put_headers = json.loads(direct_upload["headers"])
    put_resp = requests.put(direct_upload["url"], data=content, headers=put_headers)
    put_resp.raise_for_status()

    return direct_upload["signedBlobId"]


def _modifier_annotations(dossier_id: str, annotations: list) -> list:
    for a in annotations:
        if a["id"] in ANNOTATIONS_PROTEGEES:
            raise RuntimeError(f"Annotation {a['id']} protégée : modification refusée")
    query = """
    mutation dossierModifierAnnotations($input: DossierModifierAnnotationsInput!) {
      dossierModifierAnnotations(input: $input) {
        annotations { id stringValue }
        errors { message }
      }
    }
    """
    variables = {
        "input": {
            "dossierId": dossier_id,
            "instructeurId": INSTRUCTEUR_ID,
            "annotations": annotations,
        }
    }
    payload = _graphql(query, variables)["dossierModifierAnnotations"]
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["annotations"]


def _ajouter_label(dossier_id: str, label_id: str) -> None:
    query = """
    mutation dossierAjouterLabel($input: DossierAjouterLabelInput!) {
      dossierAjouterLabel(input: $input) {
        errors { message }
      }
    }
    """
    variables = {"input": {"dossierId": dossier_id, "labelId": label_id}}
    payload = _graphql(query, variables)["dossierAjouterLabel"]
    errors = payload.get("errors") or []
    if errors and not all("déjà associé" in e["message"] for e in errors):
        raise RuntimeError(errors)


def _supprimer_label(dossier_id: str, label_id: str) -> None:
    query = """
    mutation dossierSupprimerLabel($input: DossierSupprimerLabelInput!) {
      dossierSupprimerLabel(input: $input) {
        errors { message }
      }
    }
    """
    variables = {"input": {"dossierId": dossier_id, "labelId": label_id}}
    payload = _graphql(query, variables)["dossierSupprimerLabel"]
    errors = payload.get("errors") or []
    if errors:
        raise RuntimeError(errors)


def _marquer_envoye_dans_grist(grist_row_id, colonne: str, envoye: bool, demarche: str) -> None:
    """Écrit directement le statut d'envoi dans Grist, sans attendre le prochain cycle de sync OTP.
    En cas de refus, le message reprend la raison donnée par Grist (ex : colonne inconnue)."""
    table = DEMARCHES[demarche]["table_annotations"]
    try:
        _grist(demarche).update_grist_data(table, [{"id": grist_row_id, colonne: envoye}])
    except Exception as exc:  # noqa: BLE001
        reponse = getattr(exc, "response", None)
        raison = (reponse.text or "").strip()[:300] if reponse is not None else str(exc)
        raise RuntimeError(
            f"Grist refuse d'écrire « {colonne} » dans {table} (ligne {grist_row_id}) : {raison}"
        ) from exc


def fetch_statuts_pj_dn(demarche: str = "apprenants") -> dict:
    """Un seul passage paginé sur la démarche. Pour chaque dossier et chaque document :
    {dossier_number: {"dossier_id": str, "pedagogique": {...}, "financier": {...}}}
    avec pour chaque document {"pj_trouvee", "a_un_fichier", "coche_dn"}.
    """
    query = (
        """
    query($demarcheNumber: Int!, $after: String) {
      demarche(number: $demarcheNumber) {
        dossiers(first: 100, after: $after) {
          pageInfo { hasNextPage endCursor }
          nodes {
            id
            number
            annotations {"""
        + FRAGMENT_ANNOTATIONS
        + """}
          }
        }
      }
    }
    """
    )
    resultats = {}
    after = None
    while True:
        data = _graphql(query, {"demarcheNumber": DEMARCHES[demarche]["numero"], "after": after})
        page = data["demarche"]["dossiers"]
        for node in page["nodes"]:
            par_id = {a["id"]: a for a in node["annotations"]}
            info = {"dossier_id": node["id"]}
            for document, conf in _documents(demarche).items():
                pjs = [par_id.get(p["pj"]) for p in conf["pieces"].values()]
                coche = par_id.get(conf["coche"]) if conf["coche"] else None
                info[document] = {
                    # toutes les PJ du document existent dans le formulaire DN
                    "pj_trouvee": all(pj is not None for pj in pjs),
                    # « envoyé » seulement si TOUTES les PJ ont un fichier
                    "a_un_fichier": all(pj and pj.get("files") for pj in pjs),
                    "coche_dn": bool(coche and str(coche.get("stringValue")).lower() == "true"),
                }
            resultats[str(node["number"])] = info
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]
    return resultats


def synchroniser_statuts_pj_avec_dn(demarche: str = "apprenants") -> dict:
    """Pour chaque document, corrige deux écarts selon la réalité DN (fichier attaché ou non) :
    1. Grist vs DN : le statut affiché dans l'appli doit refléter DN.
    2. Coche/label DN sans fichier : décochés et retirés.
    Un document dont la PJ est introuvable dans DN n'est jamais modifié.
    """
    if demarche not in DEMARCHES:
        raise ValueError(f"Démarche inconnue : {demarche}")
    if not demarche_configuree(demarche):
        raise RuntimeError("Synchronisation impossible : identifiants DN de cette démarche pas encore configurés.")
    documents = _documents(demarche)
    table = DEMARCHES[demarche]["table_annotations"]
    statuts_dn = fetch_statuts_pj_dn(demarche)
    grist = _grist(demarche)
    # seulement l'id, le numéro de dossier et les colonnes de statut ; table entière si échec
    colonnes = ["id", "dossier_number"] + sorted({c["colonne_grist"] for c in documents.values()})
    lignes = avec_repli(
        f"Synchro DN {demarche}",
        lambda: colonnes_jointes(DEMARCHES[demarche]["doc_id"], table, colonnes),
        lambda: grist.get_table_records(table),
    )

    corriges = {document: [] for document in documents}
    updates = {}
    erreurs = {}
    for row in lignes:
        dossier_number = row.get("dossier_number")
        info = statuts_dn.get(dossier_number)
        if not info:
            continue
        for document, conf in documents.items():
            etat = info[document]
            if not etat["pj_trouvee"]:
                continue

            if etat["a_un_fichier"] != bool(row.get(conf["colonne_grist"])):
                updates.setdefault(row["id"], {"id": row["id"]})[conf["colonne_grist"]] = etat[
                    "a_un_fichier"
                ]
                corriges[document].append(dossier_number)

            if not etat["a_un_fichier"] and etat["coche_dn"]:
                try:
                    _modifier_annotations(
                        info["dossier_id"],
                        [{"id": conf["coche"], "value": {"checkbox": False}}],
                    )
                    if conf["label"]:
                        _supprimer_label(info["dossier_id"], conf["label"])
                except Exception as exc:  # noqa: BLE001
                    erreurs[f"{dossier_number} ({conf['nom']})"] = str(exc)

    if updates:
        grist.update_grist_data(table, list(updates.values()))

    # Une PJ introuvable sur tous les dossiers : son id a sans doute changé dans DN
    for document, conf in documents.items():
        if statuts_dn and not any(i[document]["pj_trouvee"] for i in statuts_dn.values()):
            ids = ", ".join(p["pj"] for p in conf["pieces"].values())
            erreurs[conf["nom"]] = f"Annotations PJ introuvables dans DN : {ids}"

    return {
        "verifies": len(statuts_dn),
        # contrat pédagogique (kit apprenants ou contrat de groupe) / contrat financier
        "corriges": corriges.get("pedagogique", corriges.get("pedagogique_groupe", [])),
        "corriges_financier": corriges.get("financier", corriges.get("financier_groupe", [])),
        "erreurs": erreurs,
    }


def envoyer_document(document: str, dossier_number, pdf_paths: dict) -> None:
    """Envoie les PDF d'un document vers DN pour un dossier : PJ + coche + label + statut Grist.
    pdf_paths = {pdf: chemin}, ex : {"pedagogique": ..., "attestation": ...}.

    Une PJ qui a déjà un fichier dans DN n'est pas renvoyée (l'API DN n'a
    aucune mutation de suppression : renvoyer ajouterait un doublon). On
    complète seulement celles qui manquent ; si toutes sont déjà remplies,
    l'envoi est refusé. Nettoyage éventuel : à la main, côté instructeur DN.
    """
    conf = _doc(document)
    manquants = configuration_manquante(document)
    if manquants:
        raise RuntimeError(
            f"Envoi du {conf['nom']} pas encore configuré : identifiants DN manquants ({', '.join(manquants)})"
        )
    demarche = conf["demarche"]
    dossier_id, grist_row_id = _get_dossier_and_annotation_ids(dossier_number, demarche)

    annotations = _annotations_dossier(dossier_number)
    if conf["coche"] and conf["coche"] not in annotations:
        raise RuntimeError(f"Case {conf['coche']} ({conf['nom']}) introuvable dans DN")

    a_envoyer, deja_la = [], []
    for pdf, piece in conf["pieces"].items():
        pj = annotations.get(piece["pj"])
        if pj is None:
            raise RuntimeError(f"Annotation PJ {piece['pj']} ({piece['nom']}) introuvable dans DN")
        fichiers = pj.get("files") or []
        if fichiers:
            deja_la.append(f"{piece['nom']} : {fichiers[0]['filename']}")
        else:
            a_envoyer.append((pdf, piece))

    if not a_envoyer:
        raise RuntimeError(
            "Déjà présent dans DN :<br>" + "<br>".join(deja_la) + "<br> "
            "Supprime le fichier manuellement côté instructeur DN avant de renvoyer.<br> "
            "l'API ne permet pas de remplacer une pièce jointe existante."
        )

    # Confirmé incomplet côté DN : Grist peut être remis à jour même avant l'envoi
    # (utile si l'envoi échoue plus loin : le statut reste honnête).
    try:
        _marquer_envoye_dans_grist(grist_row_id, conf["colonne_grist"], False, demarche)
    except RuntimeError as exc:
        raise RuntimeError(f"Rien n'a été envoyé dans DN. {exc}") from exc

    modifications = []
    for pdf, piece in a_envoyer:
        signed_blob_id = _create_direct_upload(pdf_paths[pdf], dossier_id)
        modifications.append(
            {"id": piece["pj"], "value": {"pieceJustificative": [signed_blob_id]}}
        )
    # Toutes les PJ sont maintenant remplies (déjà là + envoyées) : on coche
    if conf["coche"]:  # case « envoyé » facultative (personnel : labels seulement)
        modifications.append({"id": conf["coche"], "value": {"checkbox": True}})
    _modifier_annotations(dossier_id, modifications)

    if conf["label"]:  # label facultatif (personnel : à configurer)
        _ajouter_label(dossier_id, conf["label"])

    try:
        _marquer_envoye_dans_grist(grist_row_id, conf["colonne_grist"], True, demarche)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            f"Envoyé dans DN, mais statut Grist non mis à jour : la colonne « {conf['colonne_grist']} » "
            f"existe-t-elle dans {DEMARCHES[demarche]['table_annotations']} ? ({exc})"
        ) from exc


def envoyer_kit_pedagogique(dossier_number, pdf_path: str) -> None:
    """Compatibilité : ancien nom utilisé par les scripts."""
    envoyer_document("pedagogique", dossier_number, {"pedagogique": pdf_path})
