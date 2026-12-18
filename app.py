import io
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # doit précéder les imports ci-dessous : ils lisent os.environ au chargement

import logging
import secrets

from markupsafe import escape
from flask import Flask, g, jsonify, render_template, request, send_file

from service.dn import (
    DOCUMENTS,
    configuration_manquante,
    demarche_configuree,
    envoyer_document,
    synchroniser_statuts_pj_avec_dn,
)
from service.dossiers import list_dossiers, list_etablissements
from service.dashboard import donnees_dashboard
from service.groupes import list_groupes
from service.personnel import list_personnel
from service.experts import list_experts
from service.sante import etat_de_sante
from service.generation import TEMPLATES, generate_document, generate_pieces

from service import auth, evenements, journal, prerequis, securite
from service import pdf as pdfs

app = Flask(__name__)
# Derrière le routeur Scalingo : HTTPS et nom d'hôte réels (liens de réinitialisation en https://)
from werkzeug.middleware.proxy_fix import ProxyFix  # noqa: E402

app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# Clé de signature des sessions et des liens de réinitialisation : à définir en production
app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    app.secret_key = secrets.token_hex(32)
    logging.getLogger(__name__).warning(
        "SECRET_KEY absente : clé temporaire, les sessions seront perdues au redémarrage."
    )
auth.init_app(app)
securite.init_app(app)

# Pas de base de données : le doc Grist est la source de vérité.
# Ce cache mémoire évite de retaper Grist à chaque requête ; un restart le reconstruit.
_cache = {"dossiers": None, "groupes": None, "personnel": None, "experts": None}


CLE_CACHE = {"apprenants": "dossiers", "groupes": "groupes", "personnel": "personnel", "experts": "experts"}


def _moi() -> tuple[str, str]:
    """(e-mail, prénom) de l'utilisateur connecté, pour signer les évènements partagés."""
    email = g.utilisateur["email"]
    return email, auth.comptes.prenom_depuis_email(email)


def _liste(vue: str, dossiers: list, **extra):
    """Réponse d'une page de dossiers : statuts « généré » partagés + numéro de version des évènements."""
    generes = evenements.statuts_generes(vue)
    if request.args.get("refresh") == "1":
        evenements.recharger(vue, *_moi())
    return jsonify({
        "dossiers": [{**d, "statuts": {**(d.get("statuts") or {}), **generes[str(d["dossier_number"])]}}
                     if str(d["dossier_number"]) in generes else d for d in dossiers],
        "etablissements": list_etablissements(dossiers),
        "evenements": {"version": evenements.version(), "instance": evenements.INSTANCE},
        **extra,
    })


def _marquer_envoye(document: str, dossier_number) -> None:
    """Met à jour le cache serveur : un collègue qui ouvre la page voit l'envoi sans relire Grist."""
    for d in _cache.get(CLE_CACHE[evenements.vue_du_document(document)]) or []:
        if str(d["dossier_number"]) == str(dossier_number):
            d[evenements.champ_envoi(document)] = True


def _verifier_prerequis(document: str, dossier_numbers: list) -> tuple[list, dict]:
    """Relit chaque dossier dans Grist : (dossiers complets, {dossier: [éléments manquants]}).

    Met aussi à jour l'indication « à compléter » du cache, pour que la liste reflète la saisie.
    """
    complets, manquants = [], {}
    for n in dossier_numbers:
        try:
            liste, tout = prerequis.verifier(document, n)
        except Exception as exc:  # noqa: BLE001 - Grist injoignable : on ne génère pas à l'aveugle
            manquants[str(n)] = [f"vérification impossible ({exc})"]
            continue
        if tout is not None:
            for d in _cache.get(CLE_CACHE[prerequis.vue_du_document(document)]) or []:
                if str(d["dossier_number"]) == str(n):
                    d["manquants"] = tout
        if liste:
            manquants[str(n)] = liste
        else:
            complets.append(n)
    return complets, manquants


def _message_manquants(liste: list) -> str:
    return "À compléter dans les annotations privées DN : " + ", ".join(liste)


def get_dossiers(refresh: bool = False):
    if _cache["dossiers"] is None or refresh:
        _cache["dossiers"] = list_dossiers()
    return _cache["dossiers"]


@app.get("/favicon.ico")
def favicon():
    """Icône demandée d'office par les navigateurs à la racine du site."""
    return send_file(os.path.join(app.static_folder, "favicon.ico"), mimetype="image/vnd.microsoft.icon")


@app.get("/health")
def health():
    """Sonde de disponibilité (publique) : ne touche ni Grist ni DN."""
    return jsonify({"status": "ok"})


@app.get("/")
def index():
    return render_template(
        "index.html",
        utilisateur=g.utilisateur["email"],
        admin=bool(g.utilisateur.get("admin")),
        accueil=auth.accueil_a_afficher(),
    )


@app.get("/api/dossiers")
def api_dossiers():
    """Liste des dossiers + valeurs distinctes pour le filtre établissement."""
    dossiers = get_dossiers(refresh=request.args.get("refresh") == "1")
    return _liste("apprenants", dossiers)


@app.get("/api/evenements")
def api_evenements():
    """Ce qui a changé depuis la version donnée (générations, envois, rechargements par d'autres)."""
    try:
        v = int(request.args.get("depuis", "0"))
    except ValueError:
        v = 0
    return jsonify(evenements.depuis(v))


@app.get("/api/sante")
def api_sante():
    """État de santé de Grist et de DN (lecture seule)."""
    return jsonify(etat_de_sante())


@app.get("/api/dashboard")
def api_dashboard():
    """Indicateurs du consortium, lus dans Grist (cache de 5 min, ?refresh=1 pour relire)."""
    try:
        return jsonify(
            donnees_dashboard(
                etablissement=request.args.get("etablissement", ""),
                code_projet=request.args.get("code_projet", ""),
                annee=request.args.get("annee", ""),
                type_mobilite=request.args.get("type", ""),
                pays=request.args.get("pays", ""),
                rafraichir=request.args.get("refresh") == "1",
            )
        )
    except Exception as exc:  # Grist injoignable, table ou colonne absente
        return jsonify({"error": str(exc)}), 502


@app.get("/api/groupes")
def api_groupes():
    """Mobilités de groupe (démarche 156967)."""
    try:
        if _cache["groupes"] is None or request.args.get("refresh") == "1":
            _cache["groupes"] = list_groupes()
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)}), 500
    groupes = _cache["groupes"]
    return _liste("groupes", groupes)


@app.get("/api/personnel")
def api_personnel():
    """Mobilités du personnel (démarche 156966)."""
    try:
        if _cache["personnel"] is None or request.args.get("refresh") == "1":
            _cache["personnel"] = list_personnel()
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)}), 500
    personnes = _cache["personnel"]
    return _liste(
        "personnel", personnes,
        # envoi / synchro DN possibles seulement si les identifiants DN sont configurés
        envoi={d: not configuration_manquante(d) for d in ("pedagogique_personnel", "financier_personnel")},
        synchro=demarche_configuree("personnel"),
    )


@app.get("/api/experts")
def api_experts():
    """Mobilités des experts invités (démarche 162163)."""
    try:
        if _cache["experts"] is None or request.args.get("refresh") == "1":
            _cache["experts"] = list_experts()
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)}), 500
    return _liste(
        "experts", _cache["experts"],
        envoi={d: not configuration_manquante(d) for d in ("pedagogique_expert", "financier_expert")},
        synchro=demarche_configuree("experts"),
    )


@app.post("/api/dossiers/sync-dn")
def api_sync_dn():
    """Vérifie en un seul passage groupé si le statut Grist correspond à la réalité DN, corrige si besoin."""
    payload = request.get_json(silent=True) or {}
    vue = payload.get("demarche") or "apprenants"
    try:
        resultat = synchroniser_statuts_pj_avec_dn(vue)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)}), 500
    if vue in CLE_CACHE:
        _cache[CLE_CACHE[vue]] = None  # statuts recalés dans Grist : prochaine lecture à jour pour tous
        evenements.recharger(vue, *_moi())
    return jsonify(resultat)


def _document(value) -> str:
    """Document visé : "pedagogique" (défaut) ou "financier"."""
    document = value or "pedagogique"
    if document not in DOCUMENTS:
        raise ValueError(f"document inconnu : {document}")
    return document


@app.post("/api/kits/generate")
def api_generate():
    """Génère le document choisi pour les dossiers sélectionnés (liste de dossier_number)."""
    payload = request.get_json(force=True) or {}
    dossier_numbers = payload.get("dossier_numbers", [])
    if not dossier_numbers:
        return jsonify({"error": "aucun dossier sélectionné"}), 400
    try:
        document = _document(payload.get("document"))
        # Code projet, jours, montants : sans eux, pas de génération
        complets, manquants = _verifier_prerequis(document, dossier_numbers)
        results = generate_pieces(document, complets) if complets else {}
    except Exception as exc:  # noqa: BLE001 - on renvoie l'erreur telle quelle pour debug en V1
        return jsonify({"error": str(exc)}), 500
    # Vérification seulement : les PDF sont regénérés (données fraîches) au téléchargement et à l'envoi
    pdfs.supprimer(*(c for chemins in results.values() for c in chemins.values()))
    if results:
        evenements.genere(document, list(results.keys()), *_moi())
    if manquants and not results:
        return jsonify({"error": "Éléments manquants dans les annotations privées", "manquants": manquants,
                        "generated": []}), 422
    return jsonify({"generated": list(results.keys()), "manquants": manquants})


@app.get("/api/kits/<dossier_number>/download")
def api_download(dossier_number):
    try:
        # Téléchargement d'un PDF précis : pedagogique, attestation ou financier
        pdf = request.args.get("document") or "pedagogique"
        if pdf not in TEMPLATES:
            raise ValueError(f"PDF inconnu : {pdf}")
        _, manquants = _verifier_prerequis(pdf, [dossier_number])
        if manquants:
            message = _message_manquants(manquants[str(dossier_number)])
            journal.ecrire(g.utilisateur["email"], "telechargement", pdf, dossier_number, "erreur", message)
            # lien ouvert directement par le navigateur : une page lisible plutôt que du JSON
            return (f"<!doctype html><meta charset='utf-8'><title>Document incomplet</title>"
                    f"<p style='font:16px system-ui;margin:40px'>Dossier {escape(str(dossier_number))} : "
                    f"{escape(message)}.</p>"), 422
        results = generate_document(pdf, [dossier_number])
    except Exception as exc:  # noqa: BLE001
        journal.ecrire(g.utilisateur["email"], "telechargement", request.args.get("document"), dossier_number,
                       "erreur", str(exc))
        return jsonify({"error": str(exc)}), 500
    path = results.get(dossier_number) or results.get(int(dossier_number))
    if not path:
        journal.ecrire(g.utilisateur["email"], "telechargement", pdf, dossier_number, "erreur", "dossier introuvable")
        return jsonify(
            {"error": "dossier introuvable ou filtré par should_be_exported"}
        ), 404
    journal.ecrire(g.utilisateur["email"], "telechargement", pdf, dossier_number, "ok")
    # lu en mémoire puis supprimé du disque avant l'envoi au navigateur
    contenu = io.BytesIO(Path(path).read_bytes())
    nom = Path(path).name
    pdfs.supprimer(path)
    return send_file(contenu, as_attachment=True, download_name=nom, mimetype="application/pdf")


@app.post("/api/kits/send")
def api_send():
    """Régénère le document (données fraîches) puis l'envoie vers DN pour chaque dossier sélectionné."""
    payload = request.get_json(force=True) or {}
    dossier_numbers = payload.get("dossier_numbers", [])
    if not dossier_numbers:
        return jsonify({"error": "aucun dossier sélectionné"}), 400

    try:
        document = _document(payload.get("document"))
        complets, manquants = _verifier_prerequis(document, dossier_numbers)
        pdf_paths = generate_pieces(document, complets) if complets else {}
    except Exception as exc:  # noqa: BLE001
        for dossier_number in dossier_numbers:
            journal.ecrire(g.utilisateur["email"], "envoi", payload.get("document"), dossier_number,
                           "erreur", f"génération échouée : {exc}")
        return jsonify({"error": f"génération échouée : {exc}"}), 500

    for n, liste in manquants.items():
        journal.ecrire(g.utilisateur["email"], "envoi", document, n, "erreur", _message_manquants(liste))
    try:
        sent, failed = _envoyer(document, complets, pdf_paths)
    finally:
        pdfs.supprimer(*(c for chemins in pdf_paths.values() for c in chemins.values()))
    if manquants and not sent and not failed:
        return jsonify({"error": "Éléments manquants dans les annotations privées", "manquants": manquants,
                        "sent": [], "failed": {}}), 422
    status_code = 200 if not failed and not manquants else 207  # 207 Multi-Status : succès partiel
    return jsonify({"sent": sent, "failed": failed, "manquants": manquants}), status_code


def _envoyer(document: str, dossier_numbers: list, pdf_paths: dict) -> tuple[list, dict]:
    sent, failed = [], {}
    for dossier_number in dossier_numbers:
        chemins = pdf_paths.get(str(dossier_number))
        if not chemins:
            failed[dossier_number] = "PDF non généré (filtré par should_be_exported ?)"
            journal.ecrire(g.utilisateur["email"], "envoi", document, dossier_number, "erreur", failed[dossier_number])
            continue
        try:
            envoyer_document(document, dossier_number, chemins)
            sent.append(dossier_number)
            _marquer_envoye(document, dossier_number)
            evenements.envoye(document, dossier_number, *_moi())
            journal.ecrire(g.utilisateur["email"], "envoi", document, dossier_number, "ok")
        except Exception as exc:  # noqa: BLE001
            failed[dossier_number] = str(exc)
            journal.ecrire(g.utilisateur["email"], "envoi", document, dossier_number, "erreur", str(exc))
    return sent, failed


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", "5000")))
