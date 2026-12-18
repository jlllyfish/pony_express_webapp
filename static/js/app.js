(function () {
  // Session expirée : toute réponse 401 d'une API renvoie vers la page de connexion
  const fetchOrigine = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const res = await fetchOrigine(...args);
    if (res.status === 401) {
      location.href = `/connexion?suivant=${encodeURIComponent(location.pathname + location.hash)}`;
    }
    return res;
  };
  "use strict";

  let allDossiers = [];
  const selected = new Set();
  // Filtre d'envoi du document de l'onglet actif : tous / envoye / a_envoyer
  let filterStatut = "tous";
  // Filtre global (synthèse) : "" / "complets" / "incomplets"
  let filterComplet = "";
  // Affichage : "cartes" ou "liste" (mémorisé par page dans le navigateur)
  let modeAffichage = "cartes";
  // Document traité par les boutons Générer / Envoyer
  let documentActif = "pedagogique";
  // Page affichée : "apprenants" (démarche 128447) ou "groupes" (démarche 156967)
  let vue = "apprenants";
  const VUES = {
    apprenants: {
      api: "/api/dossiers",
      // document par défaut (le sélecteur permet de choisir le financier)
      // choix du sélecteur « Document à traiter » -> document réel
      documents: { pedagogique: "pedagogique", financier: "financier" },
      libellePedagogique: "Kit pédagogique",
      titre: "Mobilités des apprenants",
      recherche: "Rechercher",
    },
    groupes: {
      api: "/api/groupes",
      documents: { pedagogique: "pedagogique_groupe", financier: "financier_groupe" },
      libellePedagogique: "Contrat pédagogique",
      titre: "Mobilités de groupe",
      recherche: "Rechercher",
    },
    personnel: {
      api: "/api/personnel",
      documents: { pedagogique: "pedagogique_personnel", financier: "financier_personnel" },
      libellePedagogique: "Kit pédagogique",
      titre: "Mobilités du personnel",
      recherche: "Rechercher",
    },
    experts: {
      api: "/api/experts",
      documents: { pedagogique: "pedagogique_expert", financier: "financier_expert" },
      libellePedagogique: "Contrat expert",
      titre: "Experts invités",
      recherche: "Rechercher",
    },
    dashboard: {
      api: null,
      documents: { pedagogique: "pedagogique", financier: "financier" },
      libellePedagogique: "Kit péda + attestation",
      titre: "Tableau de bord",
      recherche: "",
    }
  };
  const DOCUMENTS = {
    pedagogique: {
      court: "le kit péda + attestation",
      nom: "kit pédagogique et de l'attestation",
      champ: "envoye_pedagogique", // statut d'envoi lu dans la tuile
      // PDF téléchargeables séparément
      pdfs: [
        ["pedagogique", "kit pédagogique"],
        ["attestation", "attestation de présence"],
      ],
    },
    financier: {
      court: "le contrat financier",
      nom: "contrat financier",
      champ: "envoye_financier",
      pdfs: [["financier", "contrat financier"]],
    },
    pedagogique_groupe: {
      court: "le contrat péda + attestation",
      nom: "contrat pédagogique et de l'attestation",
      champ: "envoye_pedagogique",
      pdfs: [
        ["pedagogique_groupe", "contrat pédagogique"],
        ["attestation_groupe", "attestation de présence"],
      ],
    },
    financier_groupe: {
      court: "le contrat financier",
      nom: "contrat financier",
      champ: "envoye_financier",
      pdfs: [["financier_groupe", "contrat financier"]],
    },
    pedagogique_personnel: {
      court: "le kit péda + attestation",
      nom: "kit pédagogique et de l'attestation",
      champ: "envoye_pedagogique",
      pdfs: [
        ["pedagogique_personnel", "kit pédagogique"],
        ["attestation_personnel", "attestation de présence"],
      ],
    },
    financier_personnel: {
      court: "le contrat financier",
      nom: "contrat financier",
      champ: "envoye_financier",
      pdfs: [["financier_personnel", "contrat financier"]],
    },
    pedagogique_expert: {
      court: "le contrat expert + attestation",
      nom: "contrat expert invité et de l'attestation",
      champ: "envoye_pedagogique",
      pdfs: [
        ["pedagogique_expert", "contrat expert invité"],
        ["attestation_expert", "attestation de présence"],
      ],
    },
    financier_expert: {
      court: "le contrat financier",
      nom: "contrat financier",
      champ: "envoye_financier",
      pdfs: [["financier_expert", "contrat financier"]],
    },
  };

  // Envoi / synchro DN non configurés pour une démarche (ex : personnel, identifiants DN à venir)
  let envoiConfigure = {};
  const statutsSession = {}; // {vue: {dossier_number: {document: "genere"}}}
  let synchroConfiguree = true;
  const MESSAGE_NON_CONFIGURE = "Envoi vers DN pas encore configuré pour cette démarche (identifiants des annotations à renseigner)";

  // Éléments à saisir par les instructeurs dans les annotations privées DN (code projet, montants…)
  const typeDoc = (doc) => (doc.startsWith("financier") ? "financier" : "pedagogique");
  const manquantsDe = (d, doc = documentActif) => ((d.manquants || {})[typeDoc(doc)] || []);
  const nomDossier = (d) => (d && (d.nom_complet || d.titre)) || "";

  function alerteManquants(d) {
    const liste = manquantsDe(d);
    if (!liste.length) return "";
    return `<p class="carte-manquants" title="À saisir dans les annotations privées DN : ${liste.join(", ")}">${svg(ICO.alerte, 14)}<span><b>À compléter dans DN</b> · ${liste.join(", ")}</span></p>`;
  }

  // Après une vérification côté serveur (données fraîches de Grist)
  function noterManquants(id, doc, liste) {
    const d = allDossiers.find((x) => String(x.dossier_number) === String(id));
    if (d) d.manquants = { ...(d.manquants || {}), [typeDoc(doc)]: liste };
  }

  function lignesManquants(incomplets) {
    return Object.entries(incomplets).map(([n, liste]) => {
      const d = allDossiers.find((x) => String(x.dossier_number) === n);
      return `<strong>#${n}${d ? ` ${nomDossier(d)}` : ""}</strong> — à compléter dans DN : ${liste.join(", ")}`;
    });
  }

  function setDocument(value) {
    documentActif = value;
    document
      .querySelectorAll(".doc-label")
      .forEach((span) => (span.textContent = DOCUMENTS[value].court));
  }

  const el = {
    cards: document.getElementById("cards"),
    filterEtab: document.getElementById("filter-etablissement"),
    search: document.getElementById("search-nom"),
    countVisible: document.getElementById("count-visible"),
    countTotal: document.getElementById("count-total"),
    countATraiter: document.getElementById("count-a-traiter"),
    selNombre: document.getElementById("sel-nombre"),
    selCountBis: document.querySelector(".sel-count-bis"),
    barreActions: document.getElementById("barre-actions"),
    btnTout: document.getElementById("btn-tout"),
    btnAucun: document.getElementById("btn-aucun"),
    vueCartes: document.getElementById("vue-cartes"),
    vueListe: document.getElementById("vue-liste"),
    statutLibelle: document.getElementById("filtre-statut-libelle"),
    btnGenerate: document.getElementById("btn-generate"),
    selCount: document.getElementById("sel-count"),
    btnRefresh: document.getElementById("btn-refresh"),
    btnSyncDn: document.getElementById("btn-sync-dn"),
    btnSend: document.getElementById("btn-send"),
    toggleSelectAll: document.getElementById("toggle-select-all"),
    toast: document.getElementById("toast"),
    toastLoader: document.getElementById("toast-loader"),
    toastLoaderFrozen: document.getElementById("toast-loader-frozen"),
    toastTitle: document.getElementById("toast-title"),
    toastProgress: document.getElementById("toast-progress"),
    toastClose: document.getElementById("toast-close"),
    modal: document.getElementById("modal"),
    modalTitle: document.getElementById("modal-title"),
    modalList: document.getElementById("modal-list"),
    modalClose: document.getElementById("modal-close"),
  };

  let toastTimeout = null;

  // --- État de santé de Grist et DN ---
  // true tant que le test n'a pas échoué (on ne bloque pas pendant le test)
  const sante = { grist: true, dn: true };
  const SANTE_NOMS = { grist: "Grist", dn: "Démarches Numériques" };

  async function verifierSante(silencieux) {
    ["grist", "dn"].forEach((k) => {
      const b = document.getElementById(`sante-${k}`);
      b.dataset.etat = "test";
      b.title = "Test de connexion en cours…";
    });
    let data;
    try {
      const res = await fetch("/api/sante");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      data = await res.json();
    } catch (err) {
      data = {
        heure: "",
        grist: { ok: false, message: `Serveur de l'application injoignable (${err.message})` },
        dn: { ok: false, message: "Non testé : serveur de l'application injoignable" },
      };
    }
    const echecs = [];
    ["grist", "dn"].forEach((k) => {
      const r = data[k];
      sante[k] = r.ok;
      const b = document.getElementById(`sante-${k}`);
      b.dataset.etat = r.ok ? "ok" : "ko";
      b.title = `${SANTE_NOMS[k]} ${r.ok ? "OK" : "en échec"}${r.ms != null ? ` · ${r.ms} ms` : ""}${data.heure ? ` · ${data.heure}` : ""}\n${r.message}\n(cliquer pour retester)`;
      if (!r.ok) echecs.push(`<strong>${SANTE_NOMS[k]}</strong> — ${r.message}`);
    });
    updateSelectionUI();
    if (echecs.length && !silencieux) {
      showInfoModal("Connexion en échec", echecs.concat([
        "Les actions qui dépendent de ce service sont désactivées. Clique sur la pastille pour retester.",
      ]), "error");
    }
  }

  function showToastProgress(label, current, total) {
    clearTimeout(toastTimeout);
    el.toast.hidden = false;
    el.toast.classList.remove("toast--error");
    el.toastLoaderFrozen.hidden = true;
    el.toastLoader.hidden = false;
    el.toastTitle.textContent = label;
    el.toastProgress.textContent = `${current} / ${total}`;
  }

  function updateToastProgress(current, total) {
    el.toastProgress.textContent = `${current} / ${total}`;
  }

  function showToastResult(label, successCount, total, failedCount) {
    const ctx = el.toastLoaderFrozen.getContext("2d");
    ctx.clearRect(
      0,
      0,
      el.toastLoaderFrozen.width,
      el.toastLoaderFrozen.height,
    );
    ctx.drawImage(
      el.toastLoader,
      0,
      0,
      el.toastLoaderFrozen.width,
      el.toastLoaderFrozen.height,
    );
    el.toastLoader.hidden = true;
    el.toastLoaderFrozen.hidden = false;

    el.toastTitle.textContent = label;
    el.toastProgress.textContent = failedCount
      ? `${successCount} / ${total} réussis · ${failedCount} échec(s)`
      : `${successCount} / ${total} réussis`;
    el.toast.classList.toggle("toast--error", failedCount > 0);

    if (!failedCount) {
      toastTimeout = setTimeout(hideToast, 4000);
    }
  }

  function hideToast() {
    clearTimeout(toastTimeout);
    el.toast.hidden = true;
  }

  function showInfoModal(title, lines, variant) {
    el.modalTitle.textContent = title;
    el.modalList.innerHTML = lines.map((line) => `<li>${line}</li>`).join("");
    el.modal.classList.toggle("modal--error", variant === "error");
    el.modal.hidden = false;
  }

  function hideInfoModal() {
    el.modal.hidden = true;
  }

  function initiales(dossier) {
    const p = (dossier.prenom || "").trim()[0] || "";
    const n = (dossier.nom || "").trim()[0] || "";
    return (p + n).toUpperCase() || "—";
  }

  function matches(dossier) {
    const etab = el.filterEtab.value;
    if (etab && dossier.etablissement !== etab) return false;

    const complet = dossier.envoye_pedagogique && dossier.envoye_financier;
    if (filterComplet === "complets" && !complet) return false;
    if (filterComplet === "incomplets" && complet) return false;
    const envoye = Boolean(dossier[DOCUMENTS[documentActif].champ]);
    if (filterStatut === "envoye" && !envoye) return false;
    if (filterStatut === "a_envoyer" && envoye) return false;

    const query = el.search.value.trim().toLowerCase();
    if (!query) return true;
    // numéro de dossier (saisie de chiffres) : le numéro contient la saisie
    if (/^\d+$/.test(query)) return String(dossier.dossier_number).includes(query);
    // groupes : le centre constitutif contient la saisie
    if (vue === "groupes") return (dossier.titre || "").toLowerCase().includes(query);
    // apprenants : recherche "starts with" sur nom ou prénom
    return (
      (dossier.nom || "").toLowerCase().startsWith(query) ||
      (dossier.prenom || "").toLowerCase().startsWith(query)
    );
  }

  // Dates reçues au format jj-mm-aa (ou jj-mm-aaaa) -> objet Date, ou null
  function parseDate(txt) {
    const m = /^(\d{2})[-/](\d{2})[-/](\d{2}|\d{4})$/.exec(String(txt || "").trim());
    if (!m) return null;
    const annee = m[3].length === 2 ? 2000 + Number(m[3]) : Number(m[3]);
    return Date.UTC(annee, Number(m[2]) - 1, Number(m[1]));
  }

  // Nombre de jours, bornes incluses, ex : " (29 j)" ; vide si incalculable
  function duree(debut, fin) {
    const d = parseDate(debut);
    const f = parseDate(fin);
    if (d === null || f === null || f < d) return "";
    return ` <span class="card-duree">(${Math.round((f - d) / 86400000) + 1} j)</span>`;
  }

  // ---------------------------------------------------------------------------
  // Cartes et lignes (affichage cartes / liste)
  // ---------------------------------------------------------------------------
  const svg = (paths, taille = 16) =>
    `<svg width="${taille}" height="${taille}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
  const ICO = {
    calendrier: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    avion: '<path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z"/>',
    groupe: '<path d="M17 21a5 5 0 00-10 0"/><path d="M22 10.5a3.5 3.5 0 00-5.507-2.868"/><path d="M7.507 7.632A3.5 3.5 0 002 10.5"/><circle cx="12" cy="13" r="3"/><circle cx="18.5" cy="4.5" r="2.5"/><circle cx="5.5" cy="4.5" r="2.5"/>',
    personne: '<circle cx="12" cy="8" r="5"/><path d="M20 21a8 8 0 0 0-16 0"/>',
    maison: '<path d="M3 10.5 12 3l9 7.5V21H3z"/>',
    badge: '<path d="M16 20V4a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/><rect width="20" height="14" x="2" y="6" rx="2"/>',
    lieu: '<path d="M20 10c0 4.99-5.54 10.19-7.4 11.8a1 1 0 0 1-1.2 0C9.54 20.19 4 14.99 4 10a8 8 0 0 1 16 0"/><circle cx="12" cy="10" r="3"/>',
    telecharger: '<path d="M12 15V3"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
    coche: '<path d="M5 12l4 4 10-10"/>',
    bus: '<path d="M8 6v6"/><path d="M15 6v6"/><path d="M2 12h19.6"/><path d="M18 18h3s.5-1.7.8-2.8c.1-.4.2-.8.2-1.2 0-.4-.1-.8-.2-1.2l-1.4-5C20.1 6.8 19.1 6 18 6H4a2 2 0 0 0-2 2v10h3"/><circle cx="7" cy="18" r="2"/><path d="M9 18h5"/><circle cx="16" cy="18" r="2"/>',
    bateau: '<path d="M12 10.189V14"/><path d="M12 2v3"/><path d="M19 13V7a2 2 0 0 0-2-2H7a2 2 0 0 0-2 2v6"/><path d="M19.38 20A11.6 11.6 0 0 0 21 14l-8.188-3.639a2 2 0 0 0-1.624 0L3 14a11.6 11.6 0 0 0 2.81 7.76"/><path d="M2 21c.6.5 1.2 1 2.5 1 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1s1.2 1 2.5 1c2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1"/>',
    train: '<path d="M8 3.1V7a4 4 0 0 0 8 0V3.1"/><path d="m9 15-1-1"/><path d="m15 15 1-1"/><path d="M9 19c-2.8 0-5-2.2-5-5v-4a8 8 0 0 1 16 0v4c0 2.8-2.2 5-5 5Z"/><path d="m8 19-2 3"/><path d="m16 19 2 3"/>',
    voiture: '<path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5c-.6 0-1.1.4-1.4.9l-1.4 2.9A3.7 3.7 0 0 0 2 12v4c0 .6.4 1 1 1h2"/><circle cx="7" cy="17" r="2"/><path d="M9 17h6"/><circle cx="17" cy="17" r="2"/>',
    trajet: '<circle cx="6" cy="19" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/><circle cx="18" cy="5" r="3"/>',
    alerte: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  };
  // Type de transport (colonne Grist type_de_transport) -> icône + libellé court
  function transport(type) {
    const t = (type || "").toLowerCase();
    if (!t) return { ic: ICO.trajet, court: "" };
    if (t.startsWith("autocar")) return { ic: ICO.bus, court: "autocar" };
    if (t.startsWith("avion")) return { ic: ICO.avion, court: "avion" };
    if (t.startsWith("bateau")) return { ic: ICO.bateau, court: "bateau" };
    if (t.startsWith("train")) return { ic: ICO.train, court: "train" };
    if (t.startsWith("covoiturage")) return { ic: ICO.voiture, court: "covoiturage" };
    if (t.includes("location")) return { ic: ICO.voiture, court: "location" };
    if (t.includes("eplefpa")) return { ic: ICO.voiture, court: "EPLEFPA" };
    if (t.startsWith("véhicule") || t.startsWith("vehicule")) return { ic: ICO.voiture, court: "véhicule perso." };
    return { ic: ICO.trajet, court: type };
  }
  const MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];

  // « 19 – 23 oct. 2026 », « 28 oct. – 3 nov. 2026 » ; texte brut si une date manque
  function periode(debut, fin, avecAnnee = true) {
    const d = parseDate(debut);
    const f = parseDate(fin);
    if (d === null || f === null) return [debut, fin].filter(Boolean).join(" → ") || "";
    const D = new Date(d);
    const F = new Date(f);
    const an = avecAnnee ? ` ${F.getUTCFullYear()}` : "";
    if (D.getUTCMonth() === F.getUTCMonth() && D.getUTCFullYear() === F.getUTCFullYear())
      return `${D.getUTCDate()} – ${F.getUTCDate()} ${MOIS[F.getUTCMonth()]}${an}`;
    const anD = D.getUTCFullYear() !== F.getUTCFullYear() && avecAnnee ? ` ${D.getUTCFullYear()}` : "";
    return `${D.getUTCDate()} ${MOIS[D.getUTCMonth()]}${anD} – ${F.getUTCDate()} ${MOIS[F.getUTCMonth()]}${an}`;
  }
  function nbJours(debut, fin) {
    const d = parseDate(debut);
    const f = parseDate(fin);
    if (d === null || f === null || f < d) return "";
    const n = Math.round((f - d) / 86400000) + 1;
    return `${n} jour${n > 1 ? "s" : ""}`;
  }

  // Documents de l'onglet actif : à générer / généré (cliquable) / envoyé (+ cliquable si généré)
  function documentsHtml(d) {
    const doc = DOCUMENTS[documentActif];
    const envoye = Boolean(d[doc.champ]);
    const genere = ((d.statuts || {})[documentActif] || "non_genere") !== "non_genere";
    return doc.pdfs.map(([pdf, nom]) => {
      const libelle = nom.charAt(0).toUpperCase() + nom.slice(1);
      const badge = envoye ? '<em class="doc-envoye">Envoyé</em>' : "";
      if (genere) {
        return `<a class="doc is-genere${envoye ? " is-envoye" : ""}" href="/api/kits/${d.dossier_number}/download?document=${pdf}"
                   title="Télécharger le PDF (${nom})">
                  <span class="doc-ic">${svg(envoye ? ICO.coche : ICO.telecharger, 12)}</span><span class="doc-nom">${libelle}</span>${badge}</a>`;
      }
      return `<span class="doc${envoye ? " is-envoye" : ""}">
                <span class="doc-ic">${envoye ? svg(ICO.coche, 12) : ""}</span><span class="doc-nom">${libelle}</span>${badge}</span>`;
    }).join("");
  }

  function lienDossier(d) {
    return `<a class="lien-dossier" href="https://demarche.numerique.gouv.fr/procedures/${d.demarche || 128447}/a-suivre/dossiers/${d.dossier_number}"
              target="_blank" rel="noopener noreferrer">Dossier <span class="num-dossier">${d.dossier_number}</span></a>`;
  }

  // Données affichées selon la page : titre, avatar, deux paires d'infos
  function contenu(d) {
    const dates = { ic: ICO.calendrier, haut: periode(d.date_debut_activite, d.date_fin_activite) || "Dates ?", bas: nbJours(d.date_debut_activite, d.date_fin_activite) };
    const tr = transport(d.type_transport);
    const basTrajet = tr.court ? `trajet · ${tr.court}` : "trajet";
    const trajet = d.date_trajet_aller || d.date_trajet_retour
      ? { ic: tr.ic, haut: periode(d.date_trajet_aller, d.date_trajet_retour, false), bas: basTrajet, trajet: true, titre: d.type_transport }
      : null;
    if (vue === "groupes") {
      return {
        titre: d.titre || "Centre non renseigné",
        avatar: svg(ICO.groupe, 20),
        infos: [dates, trajet || { ic: tr.ic, haut: "Non renseigné", bas: basTrajet, trajet: true, titre: d.type_transport },
          { ic: ICO.groupe, haut: d.effectif ?? "?", bas: `apprenant${d.effectif > 1 ? "s" : ""}` },
          { ic: ICO.personne, haut: d.accompagnateurs || "?", bas: "accompagnateurs" }],
        resume: `${d.effectif ?? "?"} + ${d.accompagnateurs || "?"}`,
        resumeBas: "apprenants + acc.",
      };
    }
    const nom = d.nom || d.prenom ? `${d.nom || ""} ${d.prenom || ""}`.trim() : "Nom inconnu";
    const infos = [dates];
    if (vue === "personnel") {
      infos.push({ ic: ICO.badge, haut: d.type_mobilite || "Type ?", bas: "type de mobilité" });
      if (d.ville_accueil) infos.push({ ic: ICO.lieu, haut: d.ville_accueil, bas: "ville d'accueil" });
      if (d.type_transport) infos.push({ ic: tr.ic, haut: d.type_transport, bas: "transport", trajet: true });
    } else if (vue === "experts") {
      // mobilité entrante : format (présentiel, distanciel…) et ville d'origine de l'expert
      infos.push({ ic: ICO.badge, haut: d.format_mobilite || "Format ?", bas: "format de la mobilité" });
      if (d.ville_expert) infos.push({ ic: ICO.lieu, haut: d.ville_expert, bas: "ville de l'expert" });
    } else if (trajet) infos.push(trajet);
    const resumes = {
      personnel: [d.type_mobilite || "", "type de mobilité"],
      experts: [d.format_mobilite || "", "format"],
    };
    const [resume, resumeBas] = resumes[vue] || (trajet ? [trajet.haut, "trajet"] : ["", ""]);
    return { titre: nom, avatar: initiales(d), infos, resume, resumeBas };
  }

  // Vue globale d'un dossier : les deux documents, quel que soit l'onglet actif
  // Tous les documents du dossier envoyés (statuts Grist, recalés sur DN par « Vérifier avec DN »)
  const estComplet = (d) => Boolean(d.envoye_pedagogique && d.envoye_financier);

  function etatGlobal(d) {
    const complet = estComplet(d);
    if (complet) {
      return `<span class="etat-global is-complet" title="Tous les documents ont été envoyés">${svg(ICO.coche, 12)}Complet</span>`;
    }
    const pastille = (ok, court, long) =>
      `<span class="etat-doc${ok ? " is-ok" : ""}" title="${long} : ${ok ? "envoyé" : "à envoyer"}">${ok ? svg(ICO.coche, 10) : ""}${court}</span>`;
    return `<span class="etat-global">${pastille(d.envoye_pedagogique, "Péda", VUES[vue].libellePedagogique)}${pastille(d.envoye_financier, "Fin.", "Contrat financier")}</span>`;
  }

  // Badges de l'en-tête et compteurs des onglets (vue globale des envois)
  function renderSynthese() {
    const total = allDossiers.length;
    const peda = allDossiers.filter((d) => d.envoye_pedagogique).length;
    const fin = allDossiers.filter((d) => d.envoye_financier).length;
    const complets = allDossiers.filter((d) => d.envoye_pedagogique && d.envoye_financier).length;
    document.getElementById("count-complets").textContent = complets;
    document.getElementById("libelle-complets").textContent = complets > 1 ? "complets" : "complet";
    document.getElementById("libelle-dossiers").textContent = total > 1 ? "dossiers" : "dossier";
    document.getElementById("compte-pedagogique").textContent = total ? `${peda}/${total}` : "";
    document.getElementById("compte-financier").textContent = total ? `${fin}/${total}` : "";
    const bc = document.getElementById("badge-complets");
    bc.classList.toggle("is-active", filterComplet === "complets");
    bc.setAttribute("aria-pressed", filterComplet === "complets");
    const ba = document.getElementById("badge-a-traiter");
    ba.classList.toggle("is-active", filterStatut === "a_envoyer");
    ba.setAttribute("aria-pressed", filterStatut === "a_envoyer");
  }

  function carteHtml(d) {
    const c = contenu(d);
    const sel = selected.has(String(d.dossier_number));
    const infos = c.infos.map((i) => `<div class="info${i.trajet ? " info--trajet" : ""}"${i.titre ? ` title="${i.titre}"` : ""}>${svg(i.ic)}<div><b>${i.haut}</b>${i.bas ? `<small>${i.bas}</small>` : ""}</div></div>`).join("");
    return `
      <article class="carte${sel ? " is-selected" : ""}" data-dossier="${d.dossier_number}">
        <div class="carte-entete">
          <input class="carte-coche" type="checkbox" data-dossier="${d.dossier_number}" ${sel ? "checked" : ""}
                 aria-label="Sélectionner le dossier ${d.dossier_number}">
          <span class="carte-avatar${estComplet(d) ? " is-complet" : ""}" aria-hidden="true">${c.avatar}</span>
          <div class="carte-nom">
            <h3>${c.titre}</h3>
            <p class="carte-sous-titre">${lienDossier(d)}</p>
          </div>
          <span class="carte-pays" title="${d.pays_accueil || ""}">${d.pays_accueil || "Pays ?"}</span>
        </div>
        <div class="carte-infos">${infos}</div>
        <div class="carte-docs">${documentsHtml(d)}</div>
        ${alerteManquants(d)}
        <div class="carte-pied">
          <p class="carte-etab">${svg(ICO.maison, 14)}${d.etablissement}</p>
          ${etatGlobal(d)}
        </div>
      </article>`;
  }

  function ligneHtml(d) {
    const c = contenu(d);
    const sel = selected.has(String(d.dossier_number));
    return `
      <article class="ligne${sel ? " is-selected" : ""}" data-dossier="${d.dossier_number}">
        <input class="carte-coche" type="checkbox" data-dossier="${d.dossier_number}" ${sel ? "checked" : ""}
               aria-label="Sélectionner le dossier ${d.dossier_number}">
        <span class="carte-avatar carte-avatar--petit${estComplet(d) ? " is-complet" : ""}" aria-hidden="true">${c.avatar}</span>
        <div class="ligne-nom"><h3>${c.titre}</h3><small>${lienDossier(d)} · ${d.etablissement}</small></div>
        <span class="carte-pays" title="${d.pays_accueil || ""}">${d.pays_accueil || "Pays ?"}</span>
        <div class="ligne-col"><b>${c.infos[0].haut}</b><small>${c.infos[0].bas || ""}</small></div>
        <div class="ligne-col"><b>${c.resume || "—"}</b><small>${c.resumeBas || ""}</small></div>
        <div class="ligne-docs">${documentsHtml(d)}${alerteManquants(d)}</div>
        ${etatGlobal(d)}
      </article>`;
  }

  function render() {
    const visible = allDossiers.filter(matches);
    el.countVisible.textContent = visible.length;
    el.countTotal.textContent = allDossiers.length;
    const champ = DOCUMENTS[documentActif].champ;
    el.countATraiter.textContent = allDossiers.filter((d) => !d[champ]).length;
    renderSynthese();

    el.cards.innerHTML = visible.length
      ? visible.map(modeAffichage === "liste" ? ligneHtml : carteHtml).join("")
      : '<p class="empty-state">Aucun dossier ne correspond à ces filtres.</p>';

    el.cards.querySelectorAll('input[type="checkbox"]').forEach((box) => {
      box.addEventListener("change", () => {
        const id = box.dataset.dossier;
        if (box.checked) selected.add(id);
        else selected.delete(id);
        box.closest("[data-dossier].carte, [data-dossier].ligne")?.classList.toggle("is-selected", box.checked);
        updateSelectionUI();
      });
    });

    updateSelectionUI();
  }

  function updateSelectionUI() {
    const n = selected.size;
    el.selCount.textContent = `(${n})`;
    el.selCountBis.textContent = `(${n})`;
    el.selNombre.textContent = n;
    // Barre d'actions : visible dès qu'un dossier est sélectionné
    el.barreActions.hidden = n === 0 || vue === "dashboard" || Boolean(VUES[vue].bientot);
    // Boutons grisés si le service nécessaire est en échec
    el.btnGenerate.disabled = n === 0 || !sante.grist;
    const envoiOk = envoiConfigure[documentActif] !== false;
    el.btnSend.disabled = n === 0 || !sante.grist || !sante.dn || !envoiOk;
    el.btnSend.title = envoiOk ? "" : MESSAGE_NON_CONFIGURE;
    el.btnSyncDn.disabled = !sante.dn || !sante.grist || !synchroConfiguree;
    el.btnSyncDn.title = synchroConfiguree ? "" : MESSAGE_NON_CONFIGURE;
    // Sélection contenant des dossiers incomplets : prévenir avant de lancer
    const incomplets = allDossiers.filter((d) => selected.has(String(d.dossier_number)) && manquantsDe(d).length).length;
    const alerte = document.getElementById("sel-manquants");
    alerte.hidden = !incomplets;
    alerte.textContent = incomplets
      ? `${incomplets} dossier${incomplets > 1 ? "s" : ""} à compléter dans DN : ${incomplets > 1 ? "ils ne seront" : "il ne sera"} ni généré${incomplets > 1 ? "s" : ""} ni envoyé${incomplets > 1 ? "s" : ""}`
      : "";

    const visibleIds = allDossiers
      .filter(matches)
      .map((d) => String(d.dossier_number));
    const selectedVisible = visibleIds.filter((id) => selected.has(id));
    el.toggleSelectAll.checked =
      visibleIds.length > 0 && selectedVisible.length === visibleIds.length;
    el.toggleSelectAll.indeterminate =
      selectedVisible.length > 0 && selectedVisible.length < visibleIds.length;
  }

  // Libellé du filtre d'envoi = document de l'onglet actif
  function majLibelleStatut() {
    const actif = document.querySelector('[data-filter="document"].is-active');
    const financier = actif && actif.dataset.value === "financier";
    el.statutLibelle.textContent = financier ? "Contrat financier" : VUES[vue].libellePedagogique;
  }

  // Affichage cartes / liste, mémorisé par page (localStorage, facultatif)
  function lireAffichage() {
    try {
      return localStorage.getItem(`pony-affichage-${vue}`) === "liste" ? "liste" : "cartes";
    } catch {
      return "cartes";
    }
  }
  function appliquerAffichage() {
    el.cards.classList.toggle("card-grid", modeAffichage === "cartes");
    el.cards.classList.toggle("liste-dossiers", modeAffichage === "liste");
    el.vueCartes.classList.toggle("is-active", modeAffichage === "cartes");
    el.vueListe.classList.toggle("is-active", modeAffichage === "liste");
    el.vueCartes.setAttribute("aria-pressed", modeAffichage === "cartes");
    el.vueListe.setAttribute("aria-pressed", modeAffichage === "liste");
  }
  function choisirAffichage(mode) {
    modeAffichage = mode;
    try {
      localStorage.setItem(`pony-affichage-${vue}`, mode);
    } catch {
      /* stockage indisponible : le choix vaut pour la session */
    }
    appliquerAffichage();
    render();
  }

  function populateEtablissements(etablissements) {
    etablissements.forEach((nom) => {
      const opt = document.createElement("option");
      opt.value = nom;
      opt.textContent = nom;
      el.filterEtab.appendChild(opt);
    });
  }

  async function loadDossiers(refresh) {
    if (vue === "dashboard") return loadDashboard(refresh);
    if (VUES[vue].bientot) return;
    const vueChargee = vue;
    const api = VUES[vue].api;
    const url = refresh ? `${api}?refresh=1` : api;
    el.btnRefresh.disabled = true;
    if (refresh) el.btnRefresh.classList.add("is-loading");

    const res = await fetch(url);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      el.cards.innerHTML = `<p class="empty-state">Erreur de chargement des dossiers.${err.error ? `<br>${err.error}` : ""}</p>`;
      el.btnRefresh.disabled = false;
      el.btnRefresh.classList.remove("is-loading");
      return;
    }
    const data = await res.json();
    if (vueChargee !== vue) return; // la page a changé pendant le chargement
    noterVersion(data.evenements);
    // PDF générés pendant la session : conservés au rechargement et au changement de page
    // (le serveur ne les mémorise pas ; sans ça, les liens de téléchargement disparaissent)
    const generes = statutsSession[vueChargee] || {};
    allDossiers = data.dossiers.map((d) => {
      const avant = generes[String(d.dossier_number)];
      return avant ? { ...d, statuts: { ...(d.statuts || {}), ...avant } } : d;
    });
    envoiConfigure = data.envoi || {};
    synchroConfiguree = data.synchro !== false;
    const etabChoisi = el.filterEtab.value; // conservé quand la liste est rechargée (mise à jour en direct)
    el.filterEtab.innerHTML =
      '<option value="">Tous les établissements</option>';
    populateEtablissements(data.etablissements);
    if ([...el.filterEtab.options].some((o) => o.value === etabChoisi)) el.filterEtab.value = etabChoisi;
    render();
    el.btnRefresh.disabled = false;
    el.btnRefresh.classList.remove("is-loading");
  }

  // --- Mises à jour en direct : générations et envois faits par les collègues -------------
  // Toutes les 8 s (onglet visible), on demande au serveur ce qui a changé depuis la dernière
  // version connue : requête légère, sans Grist ni DN. Rien à faire pour l'utilisateur.
  const moi = document.body.dataset.utilisateur || "";
  let evt = { version: null, instance: null };
  let delaiNotice;

  function noterVersion(info) {
    if (!info) return;
    if (evt.instance !== info.instance) evt = { version: info.version, instance: info.instance };
    else evt.version = Math.max(evt.version ?? 0, info.version);
  }

  function annoncer(parQui) {
    const phrases = Object.entries(parQui).map(([qui, c]) => {
      const actions = [];
      if (c.envoye) actions.push(`envoyé ${c.envoye} document${c.envoye > 1 ? "s" : ""} vers DN`);
      if (c.genere) actions.push(`généré ${c.genere} document${c.genere > 1 ? "s" : ""}`);
      if (c.recharger) actions.push("actualisé la liste");
      return `${qui} a ${actions.join(" et ")}`;
    });
    if (!phrases.length) return;
    const zone = document.getElementById("maj-collegues");
    zone.textContent = `${phrases.join(" · ")}. Affichage mis à jour.`;
    zone.hidden = false;
    clearTimeout(delaiNotice);
    delaiNotice = setTimeout(() => (zone.hidden = true), 6000);
  }

  function surligner(ids) {
    ids.forEach((id) => {
      const bloc = el.cards.querySelector(`[data-dossier="${CSS.escape(id)}"].carte, [data-dossier="${CSS.escape(id)}"].ligne`);
      if (!bloc) return;
      bloc.classList.remove("is-maj");
      void bloc.offsetWidth; // relance l'animation
      bloc.classList.add("is-maj");
    });
  }

  function appliquerEvenements(liste) {
    const touches = new Set();
    const parQui = {};
    let recharger = false;
    for (const e of liste) {
      const deMoi = e.par === moi;
      if (e.type === "genere") {
        const parVue = (statutsSession[e.vue] = statutsSession[e.vue] || {});
        parVue[e.dossier] = { ...(parVue[e.dossier] || {}), [e.document]: "genere" };
      }
      if (e.vue !== vue) continue; // autre page : elle sera à jour à son ouverture
      if (e.type === "recharger") {
        if (!deMoi) recharger = true;
      } else {
        const d = allDossiers.find((x) => String(x.dossier_number) === e.dossier);
        if (!d) continue;
        if (e.type === "genere") d.statuts = { ...(d.statuts || {}), [e.document]: "genere" };
        if (e.type === "envoye") d[e.champ] = true;
        d.manquants = { ...(d.manquants || {}), [typeDoc(e.document)]: [] }; // vérifié complet côté serveur
        if (!deMoi) touches.add(e.dossier);
      }
      if (!deMoi) {
        const c = (parQui[e.qui] = parQui[e.qui] || {});
        c[e.type] = (c[e.type] || 0) + 1;
      }
    }
    if (recharger) {
      loadDossiers(false).then(() => annoncer(parQui));
      return;
    }
    if (touches.size) {
      render();
      surligner(touches);
    }
    annoncer(parQui);
  }

  async function suivreCollegues() {
    if (document.visibilityState !== "visible" || evt.version === null) return;
    let data;
    try {
      const res = await fetch(`/api/evenements?depuis=${evt.version}`);
      if (res.status === 401) {
        // session expirée (12 h) ou compte désactivé : retour à la connexion plutôt qu'une page figée
        window.location.href = "/connexion";
        return;
      }
      if (!res.ok) return; // serveur en redémarrage… on réessaiera
      data = await res.json();
    } catch {
      return;
    }
    if (data.instance !== evt.instance || data.recharger) {
      // serveur redémarré ou trop de retard : on repart de la liste complète
      evt = { version: data.version, instance: data.instance };
      if (VUES[vue] && VUES[vue].api) loadDossiers(false);
      return;
    }
    evt.version = data.version;
    if (data.evenements.length) appliquerEvenements(data.evenements);
  }
  setInterval(suivreCollegues, 8000);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") suivreCollegues();
  });

  // Fenêtre récapitulative : dossiers incomplets (à compléter dans DN) puis autres échecs
  function signalerEchecs(action, participe, failed, incomplets) {
    const nbIncomplets = Object.keys(incomplets).length;
    const lignes = [
      ...lignesManquants(incomplets),
      ...Object.entries(failed).map(([n, msg]) => `<strong>#${n}</strong> — ${msg}`),
    ];
    if (!lignes.length) return;
    if (nbIncomplets) {
      lignes.push(`<em>Complétez les annotations privées de ${nbIncomplets > 1 ? "ces dossiers" : "ce dossier"} dans DN, puis relancez : les données sont relues à chaque ${action}.</em>`);
    }
    showInfoModal(
      nbIncomplets && !Object.keys(failed).length
        ? `${nbIncomplets} dossier${nbIncomplets > 1 ? "s" : ""} non ${participe} : éléments manquants dans DN`
        : `Échec ${action === "envoi" ? "d'envoi" : "de génération"}`,
      lignes,
      "error",
    );
  }

  async function generateSelection() {
    const ids = Array.from(selected);
    if (ids.length === 0) return;
    el.btnGenerate.disabled = true;

    const doc = documentActif;
    showToastProgress(`Génération du ${DOCUMENTS[doc].nom}…`, 0, ids.length);
    let successCount = 0;
    const failed = {};
    const incomplets = {};

    for (let i = 0; i < ids.length; i++) {
      const id = ids[i];
      try {
        const res = await fetch("/api/kits/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ dossier_numbers: [id], document: doc }),
        });
        const data = await res.json();
        if (data.manquants && data.manquants[id]) {
          // vérifié côté serveur sur les données fraîches : rien n'a été généré
          incomplets[id] = data.manquants[id];
          noterManquants(id, doc, data.manquants[id]);
          updateToastProgress(i + 1, ids.length);
          render();
          continue;
        }
        if (!res.ok) throw new Error(data.error || "erreur inconnue");
        noterManquants(id, doc, []);
        if (!data.generated || !data.generated.length)
          throw new Error("PDF non généré (filtré par should_be_exported ?)");
        const dossier = allDossiers.find(
          (d) => String(d.dossier_number) === id,
        );
        if (dossier) dossier.statuts = { ...(dossier.statuts || {}), [doc]: "genere" };
        const parVue = (statutsSession[vue] = statutsSession[vue] || {});
        parVue[String(id)] = { ...(parVue[String(id)] || {}), [doc]: "genere" };
        successCount++;
      } catch (err) {
        failed[id] = err.message;
      }
      updateToastProgress(i + 1, ids.length);
      render();
    }

    showToastResult(
      "Génération terminée",
      successCount,
      ids.length,
      Object.keys(failed).length + Object.keys(incomplets).length,
    );
    signalerEchecs("génération", "générés", failed, incomplets);
    updateSelectionUI();
  }

  function selectAllVisible() {
    allDossiers
      .filter(matches)
      .forEach((d) => selected.add(String(d.dossier_number)));
    render();
    updateSelectionUI();
  }

  function selectNone() {
    selected.clear();
    render();
    updateSelectionUI();
  }

  function wireSegmented(groupSelector, onChange) {
    const buttons = document.querySelectorAll(groupSelector);
    buttons.forEach((btn) => {
      btn.addEventListener("click", () => {
        buttons.forEach((b) => b.classList.remove("is-active"));
        btn.classList.add("is-active");
        onChange(btn.dataset.value);
        render();
      });
    });
  }

  async function sendSelection() {
    const ids = Array.from(selected);
    if (ids.length === 0) return;
    el.btnSend.disabled = true;

    const doc = documentActif;
    showToastProgress(`Envoi du ${DOCUMENTS[doc].nom}…`, 0, ids.length);
    let successCount = 0;
    const failed = {};
    const incomplets = {};

    for (let i = 0; i < ids.length; i++) {
      const id = ids[i];
      try {
        const res = await fetch("/api/kits/send", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ dossier_numbers: [id], document: doc }),
        });
        const data = await res.json();
        if (data.manquants && data.manquants[id]) {
          incomplets[id] = data.manquants[id];
          noterManquants(id, doc, data.manquants[id]);
          updateToastProgress(i + 1, ids.length);
          render();
          continue;
        }
        if (data.failed && data.failed[id]) throw new Error(data.failed[id]);
        if (!res.ok && res.status !== 207)
          throw new Error(data.error || "erreur inconnue");
        const dossier = allDossiers.find(
          (d) => String(d.dossier_number) === id,
        );
        if (dossier) {
          dossier[DOCUMENTS[doc].champ] = true;
        }
        noterManquants(id, doc, []);
        successCount++;
      } catch (err) {
        failed[id] = err.message;
      }
      updateToastProgress(i + 1, ids.length);
      render();
    }

    showToastResult(
      "Envoi terminé",
      successCount,
      ids.length,
      Object.keys(failed).length + Object.keys(incomplets).length,
    );
    signalerEchecs("envoi", "envoyés", failed, incomplets);
    updateSelectionUI();
  }

  async function syncWithDn() {
    el.btnSyncDn.disabled = true;
    showToastProgress("Vérification avec DN en cours…", 0, 1);

    try {
      const res = await fetch("/api/dossiers/sync-dn", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ demarche: vue }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "erreur inconnue");

      showToastResult("Vérification terminée", 1, 1, 0);
      const lines = [];
      if (data.corriges && data.corriges.length) {
        lines.push(
          `Kit pédagogique : ${data.corriges.length} dossier(s) corrigé(s) : #${data.corriges.join(", #")}`,
        );
      }
      if (data.corriges_financier && data.corriges_financier.length) {
        lines.push(
          `Contrat financier : ${data.corriges_financier.length} dossier(s) corrigé(s) : #${data.corriges_financier.join(", #")}`,
        );
      }
      if (data.erreurs && Object.keys(data.erreurs).length) {
        Object.entries(data.erreurs).forEach(([n, msg]) => {
          lines.push(`<strong>${n}</strong> — ${msg}`);
        });
      }
      if (lines.length) {
        const hasErrors = data.erreurs && Object.keys(data.erreurs).length;
        showInfoModal(
          "Résultat de la vérification",
          lines,
          hasErrors ? "error" : null,
        );
      }
      await loadDossiers(true);
    } catch (err) {
      showToastResult("Échec de la vérification", 0, 1, 1);
      showInfoModal("Erreur", [`Vérification : ${err.message}`], "error");
    } finally {
      el.btnSyncDn.disabled = !sante.dn || !sante.grist || !synchroConfiguree;
    }
  }

  el.filterEtab.addEventListener("change", render);
  el.search.addEventListener("input", render);
  el.btnGenerate.addEventListener("click", generateSelection);
  el.btnRefresh.addEventListener("click", () => {
    loadDossiers(true);
    verifierSante(false);
  });
  ["grist", "dn"].forEach((k) =>
    document
      .getElementById(`sante-${k}`)
      .addEventListener("click", () => verifierSante(false)),
  );
  el.btnSyncDn.addEventListener("click", syncWithDn);
  el.btnSend.addEventListener("click", sendSelection);
  el.toastClose.addEventListener("click", hideToast);
  el.modalClose.addEventListener("click", hideInfoModal);
  el.modal.addEventListener("click", (e) => {
    if (e.target === el.modal) hideInfoModal();
  });
  el.toggleSelectAll.addEventListener("change", () => {
    if (el.toggleSelectAll.checked) selectAllVisible();
    else selectNone();
  });
  wireSegmented('[data-filter="statut"]', (value) => (filterStatut = value));
  // Onglets : le document traité change, le filtre d'envoi repart sur « Tous »
  wireSegmented('[data-filter="document"]', (value) => {
    setDocument(VUES[vue].documents[value]);
    majLibelleStatut();
    filterStatut = "tous";
    document.querySelectorAll('[data-filter="statut"]').forEach((b) =>
      b.classList.toggle("is-active", b.dataset.value === "tous"));
  });
  // Badges cliquables : « complets » et « à traiter » filtrent la liste (second clic = tout)
  document.getElementById("badge-complets").addEventListener("click", () => {
    filterComplet = filterComplet === "complets" ? "" : "complets";
    render();
  });
  document.getElementById("badge-a-traiter").addEventListener("click", () => {
    filterStatut = filterStatut === "a_envoyer" ? "tous" : "a_envoyer";
    document.querySelectorAll('[data-filter="statut"]').forEach((b) =>
      b.classList.toggle("is-active", b.dataset.value === filterStatut));
    render();
  });
  // Ctrl+K (ou Cmd+K) : recherche
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && !document.body.classList.contains("vue-dashboard")) {
      e.preventDefault();
      el.search.focus();
      el.search.select();
    }
  });
  el.btnTout.addEventListener("click", selectAllVisible);
  el.btnAucun.addEventListener("click", selectNone);
  el.vueCartes.addEventListener("click", () => choisirAffichage("cartes"));
  el.vueListe.addEventListener("click", () => choisirAffichage("liste"));
  // Clic sur une carte / ligne : (dé)sélection, sauf sur un lien (document, dossier DN)
  el.cards.addEventListener("click", (e) => {
    if (e.target.closest("a, input, button")) return;
    const carte = e.target.closest("[data-dossier]");
    if (!carte) return;
    const id = String(carte.dataset.dossier);
    if (selected.has(id)) selected.delete(id);
    else selected.add(id);
    const coche = carte.querySelector('input[type="checkbox"]');
    if (coche) coche.checked = selected.has(id);
    carte.classList.toggle("is-selected", selected.has(id));
    updateSelectionUI();
  });

  // Navigation entre les pages par le rail (#apprenants, #groupes)
  // --- Tableau de bord du consortium ---

  const COULEURS_TYPES = { apprenants: "#1E1CC8", groupes: "#D1215D", personnel: "#4DC2EF", experts: "#9C9AE8" };
  const nf = (n) => Number(n || 0).toLocaleString("fr-FR");
  const euros = (n) => `${nf(Math.round(n || 0))} €`;
  const pct = (a, b) => (b ? Math.round((a / b) * 100) : 0);
  const dash = {
    projet: document.getElementById("filter-projet"),
    annee: document.getElementById("filter-annee-dash"),
    type: document.getElementById("filter-type-dash"),
  };
  // Menu déroulant multichoix (<details> + cases à cocher). Ensemble vide = pas de filtre.
  function multiChoix(details, libelleTous) {
    const mc = { choisis: new Set(), options: [] };
    const libelle = details.querySelector("summary span");
    const menu = details.querySelector(".multi-choix-menu");
    mc.libelle = () => (mc.choisis.size
      ? mc.options.filter((o) => mc.choisis.has(o.valeur)).map((o) => o.libelle).join(", ")
      : libelleTous);
    mc.rendre = () => {
      libelle.textContent = mc.libelle();
      menu.innerHTML = mc.options.map((o) =>
        `<label><input type="checkbox" value="${o.valeur}" ${mc.choisis.has(o.valeur) ? "checked" : ""}> ${o.libelle}</label>`).join("") +
        `<button type="button" class="multi-choix-tous" ${mc.choisis.size ? "" : "disabled"}>${libelleTous}</button>`;
    };
    mc.changer = (maj) => {
      maj(mc.choisis);
      // Tout cocher = aucun filtre
      if (mc.options.length > 1 && mc.choisis.size === mc.options.length) mc.choisis.clear();
      mc.rendre();
      loadDashboard();
    };
    mc.basculer = (v) => mc.changer((s) => (s.has(v) ? s.delete(v) : s.add(v)));
    menu.addEventListener("change", (e) => {
      const box = e.target.closest('input[type="checkbox"]');
      if (box) mc.changer((s) => (box.checked ? s.add(box.value) : s.delete(box.value)));
    });
    menu.addEventListener("click", (e) => {
      if (e.target.closest(".multi-choix-tous")) { details.open = false; mc.changer((s) => s.clear()); }
    });
    document.addEventListener("click", (e) => {
      if (details.open && !details.contains(e.target)) details.open = false;
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && details.open) { details.open = false; details.querySelector("summary").focus(); }
    });
    return mc;
  }
  // Types (aussi pilotés par les tuiles) et pays d'accueil (aussi pilotés par la carte)
  const typesMC = multiChoix(dash.type, "Tous les types");
  const typesChoisis = typesMC.choisis;
  const paysMC = multiChoix(document.getElementById("filter-pays-dash"), "Tous les pays");
  const TYPES_DASH = [
    ["apprenants", "Apprenants"],
    ["groupes", "Groupes"],
    ["personnel", "Personnel"],
    ["experts", "Experts invités"],
  ];

  function remplirSelect(sel, libelleTous, valeurs) {
    const courant = sel.value;
    sel.innerHTML = `<option value="">${libelleTous}</option>` +
      valeurs.map((v) => `<option value="${v}">${v}</option>`).join("");
    sel.value = valeurs.includes(courant) ? courant : "";
  }

  const ICONES_KPI = {
    mobilites: '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
    apprenants: '<path d="M21.42 10.922a1 1 0 0 0-.019-1.838L12.83 5.18a2 2 0 0 0-1.66 0L2.6 9.08a1 1 0 0 0 0 1.832l8.57 3.908a2 2 0 0 0 1.66 0z"/><path d="M22 10v6"/><path d="M6 12.5V16a6 3 0 0 0 12 0v-3.5"/>',
    personnel: '<path d="M11.5 15H7a4 4 0 0 0-4 4v2"/><path d="M21.4 16.6a1 1 0 0 0-3-3l-4 4a2 2 0 0 0-.5.9l-.8 2.9a.5.5 0 0 0 .6.6l2.9-.8a2 2 0 0 0 .9-.5z"/><circle cx="10" cy="7" r="4"/>',
    groupes: '<path d="M17 21a5 5 0 0 0-10 0"/><path d="M22 10.5a3.5 3.5 0 0 0-5.5-2.9"/><path d="M7.5 7.6A3.5 3.5 0 0 0 2 10.5"/><circle cx="12" cy="13" r="3"/><circle cx="18.5" cy="4.5" r="2.5"/><circle cx="5.5" cy="4.5" r="2.5"/>',
    experts: '<circle cx="15" cy="7" r="4"/><path d="M13 15h5a4 4 0 0 1 4 4v2"/><path d="M2 14h7"/><path d="m6 11 3 3-3 3"/>',
  };

  // Tuile chiffrée. Cliquable (filtre de type) sauf « Experts invités » tant qu'il n'y a pas de données :
  // un type ajouté ou retiré de la sélection ; « Mobilités » remet tous les types.
  function kpi(cle, libelle, valeur, detail, teinte) {
    const filtrable = cle === "mobilites" || TYPES_DASH.some(([t]) => t === cle);
    const actif = cle === "mobilites" ? typesChoisis.size === 0 : typesChoisis.has(cle);
    const attenue = filtrable && cle !== "mobilites" && typesChoisis.size > 0 && !actif;
    const balise = filtrable ? "button" : "div";
    const attrs = filtrable
      ? ` type="button" data-kpi-type="${cle}" aria-pressed="${actif}" title="${cle === "mobilites" ? "Tous les types" : `Filtrer : ${libelle.toLowerCase()} (ajouter / retirer)`}"`
      : "";
    return `<${balise} class="dash-card dash-kpi${filtrable ? " dash-kpi--filtre" : ""}${actif && typesChoisis.size ? " is-actif" : ""}${attenue ? " is-attenue" : ""}"${attrs}>
        <div class="dash-kpi-icone dash-kpi-icone--${teinte}">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONES_KPI[cle]}</svg>
        </div>
        <div><div class="dash-kpi-libelle">${libelle}</div><div class="dash-kpi-valeur">${valeur == null ? "—" : nf(valeur)}</div><div class="dash-kpi-detail">${detail}</div></div>
      </${balise}>`;
  }



  // Infobulles façon Metabase : fond foncé, pastille, valeur, %, total
  let infobulles = [];
  function infobulle(titre, lignes, active) {
    infobulles.push({ titre, lignes, active });
    return `data-tip="${infobulles.length - 1}"`;
  }
  const tipEl = document.createElement("div");
  tipEl.className = "dash-tip";
  tipEl.hidden = true;
  document.body.appendChild(tipEl);
  function afficherInfobulle(ev) {
    const cible = ev.target.closest("[data-tip]");
    const tip = cible && infobulles[cible.dataset.tip];
    if (!tip) { tipEl.hidden = true; return; }
    const total = tip.lignes.reduce((t, l) => t + l.valeur, 0);
    tipEl.innerHTML = `<div class="dash-tip-titre">${tip.titre}</div><table>${
      tip.lignes.map((l, i) => `<tr class="${i === tip.active ? "actif" : ""}">
        <td><span class="dash-puce" style="background:${l.couleur}"></span>${l.libelle}</td>
        <td>${nf(l.valeur)}</td><td>${pct(l.valeur, total)} %</td></tr>`).join("")
    }<tr class="total"><td>Total</td><td>${nf(total)}</td><td>100 %</td></tr></table>`;
    tipEl.hidden = false;
    const m = 14, w = tipEl.offsetWidth, h = tipEl.offsetHeight;
    let x = ev.clientX + m, y = ev.clientY + m;
    if (x + w > innerWidth - 8) x = ev.clientX - w - m;
    if (y + h > innerHeight - 8) y = ev.clientY - h - m;
    tipEl.style.left = `${x}px`;
    tipEl.style.top = `${y}px`;
  }
  document.getElementById("view-dashboard").addEventListener("mousemove", afficherInfobulle);
  document.getElementById("view-dashboard").addEventListener("mouseleave", () => { tipEl.hidden = true; });

  // Donut SVG : segments [{libelle, valeur, couleur}] séparés de 2 px
  function donut(segments, centre, sousCentre, aria) {
    const total = segments.reduce((t, s) => t + s.valeur, 0) || 1;
    const r = 54;
    const c = 2 * Math.PI * r;
    let debut = 0;
    const lignes = segments.map(({ libelle, valeur, couleur }) => ({ libelle, valeur, couleur }));
    const arcs = segments.map((s, i) => {
      const longueur = (s.valeur / total) * c;
      const arc = `<circle class="dash-seg" cx="64" cy="64" r="${r}" stroke="${s.couleur}" stroke-dasharray="${Math.max(0, longueur - 2).toFixed(2)} ${c.toFixed(2)}" stroke-dashoffset="${(-debut).toFixed(2)}" ${infobulle(aria, lignes, i)}></circle>`;
      debut += longueur;
      return arc;
    }).join("");
    const legende = segments.map((s) =>
      `<li><span class="dash-puce" style="background:${s.couleur}"></span>${s.libelle}<strong>${s.legende ?? `${pct(s.valeur, total)} %`}</strong></li>`).join("");
    return `<svg width="128" height="128" viewBox="0 0 128 128" role="img" aria-label="${aria}">
        <g transform="rotate(-90 64 64)" fill="none" stroke-width="16">${arcs}</g>
        <text x="64" y="62" text-anchor="middle" class="dash-donut-centre">${centre}</text>
        <text x="64" y="80" text-anchor="middle" class="dash-donut-sous">${sousCentre}</text>
      </svg><ul class="dash-legende">${legende}</ul>`;
  }

  function renderDashboard(d) {
    const t = d.totaux;
    infobulles = [];
    document.getElementById("dash-exemple").hidden = !d.exemple;
    const filtres = [
      el.filterEtab.value || "tous établissements",
      dash.projet.value || "tous projets",
      dash.annee.value || "toutes années",
      typesChoisis.size ? typesMC.libelle().toLowerCase() : "tous types",
      paysMC.choisis.size ? paysMC.libelle() : "tous pays",
    ];
    document.getElementById("dash-sous-titre").textContent = `Mobilités Erasmus+ : ${filtres.join(", ")}`;
    // Temps de lecture Grist (test de performance)
    const ch = d.chargement;
    const chronoEl = document.getElementById("dash-chrono");
    if (ch && chronoEl) {
      chronoEl.textContent = ch.memoire
        ? `Données en mémoire (lues dans Grist en ${(ch.ms / 1000).toFixed(1).replace(".", ",")} s)`
        : `Lu dans Grist en ${(ch.ms / 1000).toFixed(1).replace(".", ",")} s (${ch.mode === "sql" ? `${ch.tables.length} requêtes ciblées` : `${ch.tables.length} tables complètes`})`;
      chronoEl.title = ch.tables.map((t) => `${t.table} : ${t.ms} ms, ${t.lignes} lignes`).join("\n") +
        (ch.erreur_sql ? `\n\nSQL indisponible : ${ch.erreur_sql}` : "");
    }

    document.getElementById("dash-kpis").innerHTML =
      kpi("mobilites", "Mobilités", t.mobilites, "tous types confondus", "violet") +
      // Tuiles par type : comptées hors filtre de type, pour voir ce qu'on peut ajouter à la sélection
      kpi("apprenants", "Apprenants", d.par_type?.apprenants ?? t.apprenants, "mobilités individuelles", "violet") +
      kpi("personnel", "Personnel", d.par_type?.personnel ?? t.personnel, "mobilités du personnel", "bleu") +
      kpi("groupes", "Groupes", d.par_type?.groupes ?? t.groupes, `${nf(d.participants_groupes_tous ?? t.participants_groupes)} participants`, "violet") +
      kpi("experts", "Experts invités", d.par_type?.experts ?? t.experts, "mobilités entrantes", "bleu");

    // Barres empilées par type (violet / orange / bleu), info-bulle par segment
    const max = Math.max(1, ...d.par_etablissement.map((e) => e.mobilites));
    const typesVisibles = TYPES_DASH.filter(([cle]) => !typesChoisis.size || typesChoisis.has(cle));
    document.getElementById("dash-etabs-legende").innerHTML = typesVisibles
      .map(([cle, lib]) => `<li><span class="dash-puce" style="background:${COULEURS_TYPES[cle]}"></span>${lib}</li>`)
      .join("");
    document.getElementById("dash-etabs").innerHTML = d.par_etablissement.length
      ? d.par_etablissement.map((e) => {
          const lignes = typesVisibles.map(([cle, lib]) => ({ libelle: lib, valeur: e[cle], couleur: COULEURS_TYPES[cle] }));
          const segments = typesVisibles
            .map(([cle], i) => e[cle] > 0
              ? `<span class="dash-barre-seg" style="flex:${e[cle]} 1 0;background:${COULEURS_TYPES[cle]}" ${infobulle(e.nom, lignes, i)}></span>`
              : "")
            .join("");
          return `
        <div class="dash-barre">
          <span class="dash-barre-nom" title="${e.nom}">${e.nom}</span>
          <div class="dash-barre-piste"><div class="dash-barre-val" style="width:${(e.mobilites / max) * 100}%">${segments}</div></div>
          <span class="dash-barre-nb" ${infobulle(e.nom, lignes, -1)}>${nf(e.mobilites)}</span>
          <span class="dash-barre-montant">${euros(e.montant_engage)}</span>
        </div>`;
        }).join("")
      : '<p class="empty-state">Aucune mobilité pour ces filtres.</p>';

    document.getElementById("dash-donut-type").innerHTML = donut(
      [
        { cle: "apprenants", libelle: "Apprenants", valeur: t.apprenants, couleur: COULEURS_TYPES.apprenants },
        { cle: "groupes", libelle: "Groupes", valeur: t.groupes, couleur: COULEURS_TYPES.groupes },
        { cle: "personnel", libelle: "Personnel", valeur: t.personnel, couleur: COULEURS_TYPES.personnel },
        { cle: "experts", libelle: "Experts invités", valeur: t.experts, couleur: COULEURS_TYPES.experts },
      ].filter((seg) => !typesChoisis.size || typesChoisis.has(seg.cle)), // types filtrés : pas de ligne à 0 %
      nf(t.mobilites), "mobilités", "Mobilités par type");
    const st = d.statut;
    const blocStatut = document.getElementById("dash-donut-statut");
    blocStatut.hidden = !st;
    if (st) blocStatut.innerHTML = donut(
      [
        { libelle: "Public", valeur: st.public, couleur: COULEURS_TYPES.apprenants, legende: nf(st.public) },
        { libelle: "Privé", valeur: st.prive, couleur: COULEURS_TYPES.groupes, legende: nf(st.prive) },
      ],
      `${pct(st.public, st.public + st.prive)} %`, "public", "Établissements publics et privés");

    const sub = d.subvention;
    const taux = pct(sub.engagee, sub.accordee);
    const r = 70;
    const c = 2 * Math.PI * r;
    document.getElementById("dash-anneau").innerHTML = `
      <svg width="190" height="190" viewBox="0 0 190 190" role="img" aria-label="Subvention consommée : ${taux} %">
        <circle cx="95" cy="95" r="${r}" fill="none" stroke="#eeeefc" stroke-width="18"></circle>
        <circle cx="95" cy="95" r="${r}" fill="none" stroke="#1e1cc8" stroke-width="18" stroke-linecap="round"
          stroke-dasharray="${((Math.min(taux, 100) / 100) * c).toFixed(2)} ${c.toFixed(2)}" transform="rotate(-90 95 95)"></circle>
        <text x="95" y="96" text-anchor="middle" class="dash-anneau-val">${taux} %</text>
        <text x="95" y="118" text-anchor="middle" class="dash-donut-sous">de la subvention</text>
      </svg>`;
    const ligne = (libelle, montant, part, couleur) => `
      <div class="dash-card dash-montant">
        <div class="dash-montant-tete"><span>${libelle}</span>${part != null ? `<strong style="color:${couleur}">${part} %</strong>` : ""}</div>
        <div class="dash-montant-val">${euros(montant)}</div>
        ${part != null ? `<div class="dash-piste"><div style="width:${Math.min(part, 100)}%;background:${couleur}"></div></div>` : ""}
      </div>`;
    const ligneDetail = (libelle, montant, detail) => `
      <div class="dash-card dash-montant">
        <div class="dash-montant-tete"><span>${libelle}</span></div>
        <div class="dash-montant-val">${euros(montant)}</div>
        <div class="dash-montant-detail">${detail}</div>
      </div>`;
    document.getElementById("dash-montants").innerHTML =
      ligne("Subvention accordée", sub.accordee) +
      ligne("Montant engagé", sub.engagee, taux, "#1e1cc8") +
      (sub.versee != null ? ligne("Montant versé", sub.versee, pct(sub.versee, sub.accordee), "#d1215d") : "") +
      ligne("Reste à engager", Math.max(0, sub.accordee - sub.engagee)) +
      `<h3 class="dash-sous-titre">Autres montants</h3>` +
      ligneDetail("Montant PAMO", sub.pamo, sub.pamo_participants == null
        ? `forfait ${euros(sub.pamo_forfait)} par participant (participants PAMO à brancher)`
        : `${euros(sub.pamo_forfait)} × ${nf(sub.pamo_participants)} participants`) +
      `<h3 class="dash-sous-titre">Soutien organisationnel</h3>` +
      ligneDetail("OS établissement", sub.os_etablissement, "part des établissements") +
      ligneDetail("OS ENSFEA", sub.os_ensfea, "part de l'ENSFEA") +
      ligneDetail("OS experts invités", sub.os_experts || 0,
        `${euros(sub.os_expert_forfait ?? 100)} × ${nf(sub.experts_os || 0)} expert${(sub.experts_os || 0) > 1 ? "s" : ""}`) +
      ligneDetail("OS total", sub.os_etablissement + sub.os_ensfea + (sub.os_experts || 0),
        `${nf(sub.participants_indiv)} participants individuels, ${nf(sub.participants_groupes)} en groupe, ${nf(sub.experts_os || 0)} experts`);
  }

  // --- Carte des pays d'accueil --------------------------------------------------
  // Fond de carte Europe pré-projeté (scripts/carte/generer.mjs), chargé une seule fois
  let fondCarte = null;
  const PALETTE_CARTE = ["#E6E6FA", "#BDBCF0", "#8E8CE2", "#5754D6", "#1E1CC8"];
  const GRIS_CARTE = "#E6E4EF";

  async function chargerFondCarte() {
    if (!fondCarte) fondCarte = await (await fetch("/static/data/carte-europe.json")).json();
    return fondCarte;
  }

  function nomPays(code) {
    if (!code) return "Non renseigné";
    return (fondCarte && fondCarte.noms[code]) || code;
  }

  async function renderCarte(parPays) {
    const fond = await chargerFondCarte();
    const index = Object.fromEntries(parPays.map((p) => [p.code, p]));
    const max = Math.max(1, ...parPays.map((p) => p.total));
    // 5 classes de même largeur entre 1 et le maximum
    const couleur = (n) => (n > 0 ? PALETTE_CARTE[Math.min(4, Math.floor((n / max) * 5 - 1e-9))] : GRIS_CARTE);
    const lignesPays = (p) => TYPES_DASH.map(([cle, lib]) => ({ libelle: lib, valeur: p[cle], couleur: COULEURS_TYPES[cle] }));

    const surCarte = new Set();
    // Pays sélectionnés : contour violet ; les autres pays à mobilités restent cliquables mais atténués
    const etatPays = (code) => (!paysMC.choisis.size ? "" : paysMC.choisis.has(code || "-") ? " is-choisi" : " is-attenue");
    const paths = fond.pays.map((f) => {
      const p = index[f.iso2];
      if (p) surCarte.add(f.iso2);
      const tip = p ? infobulle(f.nom, lignesPays(p), -1) : "";
      return `<path class="carte-pays${p ? ` carte-pays--actif${etatPays(f.iso2)}` : ""}" d="${f.d}" fill="${couleur(p ? p.total : 0)}" ${p ? `data-pays="${f.iso2}"` : ""} ${tip}></path>`;
    }).join("");
    // Petits pays avec des mobilités (Malte, Luxembourg…) : pastille au centre, au-dessus des autres
    const reperes = fond.pays.filter((f) => f.c && index[f.iso2]).map((f) =>
      `<circle class="carte-pays carte-pays--actif carte-repere${etatPays(f.iso2)}" cx="${f.c[0]}" cy="${f.c[1]}" r="6" fill="${couleur(index[f.iso2].total)}" data-pays="${f.iso2}" ${infobulle(f.nom, lignesPays(index[f.iso2]), -1)}></circle>`).join("");
    document.getElementById("dash-carte").innerHTML =
      `<svg viewBox="0 0 ${fond.largeur} ${fond.hauteur}" role="img" aria-label="Carte des mobilités par pays (pays d'accueil, pays d'origine pour les experts invités)">${paths}${reperes}</svg>`;
    document.getElementById("dash-carte-legende").innerHTML =
      `<span>1</span>${PALETTE_CARTE.map((c) => `<i style="background:${c}"></i>`).join("")}<span>${nf(max)} mobilités</span>` +
      `<i class="carte-legende-aucune" style="background:${GRIS_CARTE}"></i><span>aucune</span>`;

    const ligneListe = (p, barre) => `<li class="carte-ligne${etatPays(p.code)}" data-pays="${p.code || "-"}" role="button" tabindex="0" ${infobulle(nomPays(p.code), lignesPays(p), -1)}><span>${nomPays(p.code)}</span><strong>${nf(p.total)}</strong>` +
      (barre ? `<div class="carte-barre"><span style="width:${(p.total / max) * 100}%"></span></div>` : "") + "</li>";
    // le classement ignore les pays non renseignés (listés sous « Hors de la carte »)
    const classes = parPays.filter((p) => p.code);
    document.getElementById("dash-carte-top").innerHTML = classes.length
      ? classes.slice(0, 5).map((p) => ligneListe(p, true)).join("")
      : '<li class="carte-vide">Aucune mobilité</li>';
    const hors = parPays.filter((p) => !surCarte.has(p.code));
    document.getElementById("dash-carte-hors-bloc").hidden = !hors.length;
    document.getElementById("dash-carte-hors").innerHTML = hors.map((p) => ligneListe(p, false)).join("");
  }

  async function loadDashboard(refresh) {
    const params = new URLSearchParams({
      ...(refresh ? { refresh: "1" } : {}),
      etablissement: el.filterEtab.value,
      code_projet: dash.projet.value,
      annee: dash.annee.value,
      type: [...typesChoisis].join(","),
      pays: [...paysMC.choisis].join(","),
    });
    try {
      const res = await fetch(`/api/dashboard?${params}`);
      const d = await res.json();
      if (!res.ok) throw new Error(d.error || `HTTP ${res.status}`);
      if (vue !== "dashboard") return;
      remplirSelect(el.filterEtab, "Tous les établissements", d.filtres.etablissements);
      remplirSelect(dash.projet, "Tous les projets", d.filtres.codes_projet);
      // Premier affichage : code projet par défaut (l'utilisateur peut choisir « Tous »)
      if (!dash.projetInitialise && d.filtres.code_projet_defaut) {
        dash.projetInitialise = true;
        if (d.filtres.codes_projet.includes(d.filtres.code_projet_defaut)) {
          dash.projet.value = d.filtres.code_projet_defaut;
          return loadDashboard();
        }
      }
      remplirSelect(dash.annee, "Toutes les années", d.filtres.annees);
      typesMC.options = d.filtres.types;
      typesMC.rendre();
      await chargerFondCarte(); // noms des pays
      paysMC.options = (d.filtres.pays || [])
        .map((c) => ({ valeur: c, libelle: c === "-" ? "Non renseigné" : nomPays(c) }))
        .sort((a, b) => (a.valeur === "-") - (b.valeur === "-") || a.libelle.localeCompare(b.libelle, "fr"));
      paysMC.rendre();
      renderDashboard(d);
      renderCarte(d.par_pays || []);
    } catch (err) {
      showInfoModal("Tableau de bord", [`Chargement impossible : ${err.message}`], "error");
    }
  }

  [el.filterEtab, dash.projet, dash.annee].forEach((sel) =>
    sel.addEventListener("change", () => {
      if (vue === "dashboard") loadDashboard();
    }),
  );

  // Carte et listes de pays : un clic ajoute / retire le pays du filtre
  ["dash-carte", "dash-carte-top", "dash-carte-hors"].forEach((id) =>
    document.getElementById(id).addEventListener("click", (e) => {
      const cible = e.target.closest("[data-pays]");
      if (cible) paysMC.basculer(cible.dataset.pays);
    }));
  ["dash-carte-top", "dash-carte-hors"].forEach((id) =>
    document.getElementById(id).addEventListener("keydown", (e) => {
      const cible = e.target.closest("[data-pays]");
      if (cible && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); paysMC.basculer(cible.dataset.pays); }
    }));

  // Tuiles cliquables : ajoute / retire un type ; « Mobilités » = tous les types
  document.getElementById("dash-kpis").addEventListener("click", (e) => {
    const tuile = e.target.closest("[data-kpi-type]");
    if (!tuile) return;
    const cle = tuile.dataset.kpiType;
    typesMC.changer((s) => {
      if (cle === "mobilites") s.clear();
      else if (s.has(cle)) s.delete(cle);
      else s.add(cle);
    });
  });

  function setVue() {
    const h = location.hash.slice(1);
    vue = VUES[h] ? h : "apprenants";
    document.body.classList.toggle("vue-groupes", vue === "groupes");
    document.body.classList.toggle("vue-dashboard", vue === "dashboard");
    // Pages pas encore construites : message « Bientôt disponible »
    document.body.classList.toggle("vue-bientot", Boolean(VUES[vue].bientot));
    if (VUES[vue].bientot) {
      document.getElementById("bientot-titre").textContent = VUES[vue].titre;
      document.getElementById("bientot-texte").textContent = VUES[vue].bientot;
    }
    // Le sélecteur garde son choix (péda / financier) d'une page à l'autre
    const actif = document.querySelector('[data-filter="document"].is-active');
    setDocument(VUES[vue].documents[(actif && actif.dataset.value) || "pedagogique"]);
    document.getElementById("doc-option-pedagogique").innerHTML =
      `${VUES[vue].libellePedagogique} <small>+ attestation</small>`;
    majLibelleStatut();
    filterStatut = "tous";
    document.querySelectorAll('[data-filter="statut"]').forEach((b) =>
      b.classList.toggle("is-active", b.dataset.value === "tous"));
    modeAffichage = lireAffichage();
    appliquerAffichage();
    document.getElementById("page-title").textContent = VUES[vue].titre;
    el.search.placeholder = VUES[vue].recherche;
    document.querySelectorAll(".rail-icon[data-view]").forEach((a) => {
      const on = a.dataset.view === vue;
      a.classList.toggle("rail-icon--active", on);
      if (on) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
    selected.clear();
    el.countVisible.textContent = "0";
    el.countTotal.textContent = "0";
    el.countATraiter.textContent = "0";
    filterComplet = "";
    el.search.value = "";
    el.filterEtab.value = "";
    allDossiers = [];
    if (vue === "dashboard") {
      loadDashboard();
      return;
    }
    if (VUES[vue].bientot) return;
    el.cards.innerHTML = '<p class="empty-state">Chargement des dossiers…</p>';
    loadDossiers(false);
  }
  window.addEventListener("hashchange", setVue);

  setVue();
  verifierSante(false);
})();
