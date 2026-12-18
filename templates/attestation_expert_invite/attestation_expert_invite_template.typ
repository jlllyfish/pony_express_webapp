#import "../erasmus_plus_utils/erasmus_plus_editorial.typ" : *

// taille des paragraphes d'introduction (FR + traduction) sous les titres
#let intro(body) = { set par(spacing: 0.5em, leading: 0.65em); text(size: 8pt, body) }

// Attestation de présence d'un expert invité (démarche 162163) : signée par l'organisme d'accueil
#let attestation_expert_invite(
  code_projet: missing_data,
  date_debut: missing_data,
  date_fin: missing_data,
  date_debut_en: missing_data,  // format américain mm/dd/yyyy
  date_fin_en: missing_data,
  duree: missing_data,
  expert_nom: missing_data,
  expert_prenom: missing_data,
  expert_premier_prenom: "",
  expert_pays: missing_data,
  organisation_accueil_nom: missing_data,
  organisation_accueil_adresse: missing_data,
  accueil_direction_nom: missing_data,
  accueil_direction_prenom: "",
  date_signature_accueil: none,  // pré-remplie : date de fin de l'activité
  ..superfluous_arguments
 ) = [

#show: doc => erasmus_plus_layout(
  header_note: code_projet,
  title: "Attestation de présence · expert invité",
  show_title: false,
  doc
)

#let parts = if type(code_projet) == str { code_projet.split("-") } else { () }
#couverture(
  kicker: [ERASMUS+ #if parts.len() >= 5 [#h(3pt)·#h(3pt) #parts.at(3) #parts.at(4)] #h(3pt)·#h(3pt) EXPERT INVITÉ],
  title: "Attestation de présence",
  translation: "Certificate of attendance",
  participant: [#expert_premier_prenom #text(weight: "bold", expert_nom)],
  participant_label: "EXPERT·E INVITÉ·E",
  code: code_projet,
  cles: (
    ("Origine", expert_pays),
    ("Début", date_debut),
    ("Fin", date_fin),
    ("Durée", duree),
  ),
  compact: true,
)

= Attestation de participation
#chap[
  #intro[
  Après l’activité : la signature de l’organisme d’accueil est obligatoire.

  _#englishStyling[Post-activity: signature of the hosting organisation is obligatory.]_
  #v(4pt)
  L’organisme soussigné certifie la validité et l’exactitude des informations contenues dans le présent document.

  _#englishStyling[The undersigned organisation certifies the validity and accuracy of the information contained in this document.]_
  #v(4pt)
  Le signataire confirme que l’expert invité a dispensé le programme d’apprentissage décrit dans le contrat Erasmus+ annexé, au sein de l’organisme d’accueil.

  _#englishStyling[The signatory confirms that the invited expert has provided the learning programme described in the annexed Erasmus+ agreement at the hosting organisation.]_
  ]

  #v(6pt)
  Expert invité : *#expert_prenom #expert_nom* #h(4pt) #text(8pt, en("Invited expert"))

  L’activité s’est déroulée du *#date_debut* au *#date_fin*. \
  #text(8pt, en[The activity took place from #date_debut_en to #date_fin_en.])
]

#block(breakable: false)[
= Signatures
#chap[
  #signatures((
    (titre: "Organisme d’accueil", organisme: organisation_accueil_nom, adresse: organisation_accueil_adresse,
     nom: accueil_direction_nom, prenom: accueil_direction_prenom,
     fonction: [Personne responsable · #en("Responsible person")], date_label: "Date",
     date: date_signature_accueil),
  ))
]
]

]
