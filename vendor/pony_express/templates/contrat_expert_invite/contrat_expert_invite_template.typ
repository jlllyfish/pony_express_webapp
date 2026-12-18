#import "../erasmus_plus_utils/erasmus_plus_editorial.typ" : *

// taille des paragraphes d'introduction (FR + traduction) sous les titres
#let intro(body) = { set par(spacing: 0.55em); text(size: 8pt, body) }

// texte sur plusieurs lignes (liste de lignes) : une puce par ligne
#let puces(lignes) = if type(lignes) == array { list(tight: true, ..lignes) } else { lignes }

// Contrat Erasmus+ avec les experts invités (modèle AE 2026, 3 pages)
// L'établissement (table Etablissements) est ici l'organisme d'ACCUEIL.

#let contrat_expert_invite(
  code_projet: missing_data,
  mobilite_id: none,            // ID attribué dans Beneficiary Module, si disponible
  secteur: "Enseignement et formation professionnels",
  format_mobilite: missing_data,  // Physique / Hybride / Virtuel
  date_debut: missing_data,
  date_fin: missing_data,
  duree: missing_data,
  // expert invité
  expert_nom: missing_data,
  expert_prenom: missing_data,
  expert_premier_prenom: missing_data,
  expert_adresse: missing_data,
  expert_email: missing_data,
  expert_telephone: missing_data,
  expert_qualifications: missing_data,
  expert_pays: missing_data,      // pays d'origine de l'expert (page de garde)
  // organisme d'accueil (Etablissements)
  organisation_accueil_nom: missing_data,
  organisation_accueil_adresse: missing_data,
  // calendrier : une ligne par jour (jour, matin, après-midi)
  calendrier: ((missing_data, missing_data, missing_data),),
  methodologie: missing_data,
  objectifs: missing_data,
  // signataire de l'organisme d'accueil
  signature_accueil_nom: missing_data,
  signature_accueil_prenom: "",
  signature_accueil_fonction: missing_data,
  ..superfluous_arguments
 ) = [

#show: doc => erasmus_plus_layout(
  header_note: code_projet,
  title: "Contrat · expert invité",
  show_title: false,
  doc
)

// « ERASMUS+ · KA121 VET » d'après le code projet (2026-1-FR01-KA121-VET-000435983)
#let parts = if type(code_projet) == str { code_projet.split("-") } else { () }
#couverture(
  kicker: [ERASMUS+ #if parts.len() >= 5 [#h(3pt)·#h(3pt) #parts.at(3) #parts.at(4)] #h(3pt)·#h(3pt) EXPERT INVITÉ],
  title: "Programme d’apprentissage",
  translation: "Learning programme provided by an invited expert",
  participant: [#expert_premier_prenom #text(weight: "bold", expert_nom)],
  participant_label: "EXPERT·E INVITÉ·E",
  code: code_projet,
  cles: (
    ("Origine", expert_pays),
    ("Début", date_debut),
    ("Fin", date_fin),
    ("Durée", duree),
  ),
)

= Information sur l’activité
#chap[
  #form((
    "Secteur": secteur,
    "Type d’activité": "Experts invités",
    "Format": format_mobilite,
    "Date de début": date_debut,
    "Date de fin": date_fin,
    ..if mobilite_id != none { ("ID de la mobilité": mobilite_id) } else { (:) },
  ))
]

== Information sur l’expert invité
#chap(level: 2)[
  #form((
    "Nom": expert_nom,
    "Prénom": expert_prenom,
    "Adresse": expert_adresse,
    "Adresse mail": expert_email,
    "Téléphone": expert_telephone,
    "Qualifications": expert_qualifications,
  ))
]

== Organisme d’accueil
#chap(level: 2)[
  #form((
    "Nom de l'organisme": organisation_accueil_nom,
    "Adresse": organisation_accueil_adresse,
  ))
]

= Calendrier des activités
#chap[
  #intro[
  Calendrier complet des activités réalisées par l’expert invité au sein de l’organisme d’accueil.

  #englishStyling[Full timetable of the activities that the invited expert has performed at the hosting organisation.]
  ]
  #tableau(("Jour", "Matin", "Après-midi"), calendrier, columns: (16%, 1fr, 1fr))
]

= Méthodologie et objectifs
#chap[
  #intro[
  Le programme d’apprentissage dispensé par l’expert invité a été réalisé de la manière suivante :

  #englishStyling[The learning programme provided by the invited expert has been performed in the following way:]
  ]

  === Méthodologie
  #puces(methodologie)

  === Objectifs
  #puces(objectifs)
]

// titre, texte et signatures restent ensemble (saut de page si besoin)
#block(breakable: false)[
= Signatures

#chap[
  #intro[
  Les signataires confirment que l’activité a été mise en œuvre comme décrite dans ce document.

  #englishStyling[Signatories confirm that the activity has been implemented as described in this document.]
  ]

  #signatures((
    ("Expert invité", expert_nom, expert_prenom),
    ("Pour l’organisme d’accueil", signature_accueil_nom, signature_accueil_prenom, organisation_accueil_nom, signature_accueil_fonction),
  ))
]
]

]
