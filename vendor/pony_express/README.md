# 🐴 PonyExpress — kits Erasmus+ (DRAAF Occitanie)

PonyExpress lit les dossiers Erasmus+ synchronisés depuis **Démarches Numériques (DN)** vers **Grist**, et produit les documents de chaque mobilité en PDF avec **Typst** : contrat pédagogique, contrat financier et attestation de présence.

```
DN ──(synchro OTP)──▶ Grist ──(mapping Python)──▶ Typst ──▶ PDF
```

Ce dépôt est une adaptation de [PonyExpress (multi.coop)](https://multi-coop.github.io/ponyexpress/). Il sert de moteur de génération à la future webapp (développement sur Railway, production sur Scalingo), qui déposera les PDF dans les annotations privées DN.

---

## Sommaire

1. [Les 12 kits](#1-les-12-kits)
2. [Installation (Windows)](#2-installation-windows)
3. [Commandes : `lancer.ps1`](#3-commandes--lancerps1)
4. [Lire le rapport de vérification](#4-lire-le-rapport-de-vérification)
5. [Quand les champs DN changent](#5-quand-les-champs-dn-changent)
6. [Référence et comparaison (avant / après)](#6-référence-et-comparaison-avant--après)
7. [Organisation du code](#7-organisation-du-code)
8. [Anatomie d'un kit (mapping)](#8-anatomie-dun-kit-mapping)
9. [Modèles Typst et mise en page](#9-modèles-typst-et-mise-en-page)
10. [Ajouter un nouveau kit](#10-ajouter-un-nouveau-kit)
11. [Règles de gestion à connaître](#11-règles-de-gestion-à-connaître)
12. [Performances](#12-performances)
13. [Crédits](#13-crédits)

---

## 1. Les 12 kits

| Démarche DN | Mobilité | Contrat pédagogique | Contrat financier | Attestation de présence |
|---|---|---|---|---|
| 128447 | Apprenant individuel | `contrat_pedagogique` | `contrat_financier` | `attestation_presence` |
| 156967 | Groupe | `contrat_pedagogique_groupe` | `contrat_financier_groupe` | `attestation_presence_groupe` |
| 156966 | Personnel | `contrat_pedagogique_personnel` | `contrat_financier_personnel` | `attestation_presence_personnel` |
| 162163 | Expert invité | `contrat_expert_invite` | `contrat_financier_expert` | `attestation_presence_expert` |

Chaque nom correspond à un module Python, `src/pony_express/templates/<kit>.py`, qui contient le mapping, et à un modèle Typst dans `templates/`. Plusieurs kits partagent le même modèle : par exemple, les quatre contrats financiers individuels (apprenant, personnel, expert) utilisent `templates/contrat_financier/`.

Le **document Grist** est le même pour toutes les démarches. Pour chaque démarche, la synchro OTP crée les tables suivantes :

- `Demarche_<n°>_champs` : une ligne par dossier, avec les champs saisis par l'usager ;
- `Demarche_<n°>_annotations` : une ligne par dossier, avec les annotations privées (code projet, montants…) ;
- `Demarche_<n°>_repetable_<bloc>` : une ligne par bloc répétable (jours d'activité, acquis…).

À ces tables s'ajoute **`Etablissements`**, une table de référence commune à toutes les démarches. Un dossier y est rattaché par la colonne `ref_etab_DN`, qui doit être égale à la valeur du champ DN « Votre établissement ».

---

## 2. Installation (Windows)

Prérequis : Python 3.13 et Git.

```powershell
git clone https://github.com/jlllyfish/Pony_express.git ponyexpress
cd ponyexpress
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install python-slugify pygrister "typst>=0.15,<0.16"
copy .env.example .env      # puis remplir .env
```

Le moteur Typst est fourni par la bibliothèque Python `typst` : **il n'y a pas de programme `typst` à installer**.

### Le fichier `.env`

Il n'est jamais versionné.

| Variable | Rôle |
|---|---|
| `GRIST_SERVER` | `https://grist.numerique.gouv.fr` |
| `GRIST_TEAM_SITE` | `docs` |
| `GRIST_DOC_ID` | identifiant du document Grist (dans l'URL : `/o/docs/<ID>/`) |
| `GRIST_API_KEY` | clé API personnelle Grist (Profil → API) |
| `GRIST_TABLE` | table principale des apprenants individuels : `Demarche_128447_annotations` |
| `GRIST_TABLE_GROUPE` | facultatif, par défaut `Demarche_156967_champs` |
| `GRIST_TABLE_PERSONNEL` | facultatif, par défaut `Demarche_156966_champs` |
| `GRIST_TABLE_EXPERT` | facultatif, par défaut `Demarche_162163_champs` |

### Mise à jour

```powershell
git pull
```

Si `pyproject.toml` a changé, relancez la commande `pip install` ci-dessus.

---

## 3. Commandes : `lancer.ps1`

Le script `lancer.ps1` charge `.env`, utilise le Python de `.venv` et trouve le code sans installation supplémentaire.

| Commande | Effet |
|---|---|
| `.\lancer.ps1 <kit>` | Vérifie un kit : mapping, colonnes Grist, données, compilation des PDF dans `generated\_check\`. |
| `.\lancer.ps1 -tout` | Vérifie les 12 kits en une fois. Le rapport complet est enregistré dans `verification.txt`, avec un BILAN à la fin. |
| `.\lancer.ps1 -tout -reference` | Comme `-tout`, et enregistre l'empreinte de référence ([§ 6](#6-référence-et-comparaison-avant--après)). |
| `.\lancer.ps1 -tout -comparer` | Comme `-tout`, puis compare avec la référence. |
| `.\lancer.ps1 -colonnes -tables "<tables>"` | Liste les colonnes Grist (identifiant et libellé DN) dans `colonnes_grist.txt`. Un préfixe suffit (`"Demarche_162163"`), ou une liste séparée par des virgules. |
| `.\lancer.ps1 <kit> -generer` | Génère les PDF définitifs dans `generated\` et ouvre le dossier. |

Exemples :

```powershell
.\lancer.ps1 contrat_financier_groupe
.\lancer.ps1 -colonnes -tables "Demarche_156966_champs,Demarche_156966_annotations"
.\lancer.ps1 contrat_expert_invite -generer
```

---

## 4. Lire le rapport de vérification

Pour chaque kit, la vérification (`check_mapping.py`) déroule 5 étapes :

1. **Enum** : le mapping ne déclare pas deux fois le même paramètre.
2. **Template** : les paramètres du mapping existent dans le modèle Typst. Le message « Clés absentes du template (ignorées) » est normal : il s'agit de colonnes lues pour un calcul (pays, tuteurs…), mais qui ne sont pas imprimées telles quelles.
3. **Colonnes Grist** : chaque colonne mappée existe. Si ce n'est pas le cas, une ligne ✘ indique la colonne la plus proche, par exemple `proche de : ['nom_tuteur_organisme_d_accueil']`.
   **3b. Tables annexes** : blocs répétables et `Etablissements`.
4. **Données** : pour chaque dossier, la vérification affiche le nom du PDF et les alertes :
   - `⚠ « [donnée manquante] » imprimé pour : …` : la donnée est vide dans DN ou Grist. Elle apparaîtra en rouge dans le PDF.
   - `⚠ etablissement = '…' : aucun Etablissements.ref_etab_DN identique (proches : …)` : la valeur de « Votre établissement » ne correspond à aucune ligne de `Etablissements`, souvent à cause d'une faute de frappe.
   - `listes vides (rien d'affiché)` : une section facultative est vide, par exemple sans accompagnateur. C'est normal.
5. **Compilation** : un PDF par dossier dans `generated\_check\`. La vérification signale aussi les traductions manquantes du dictionnaire.

La ligne **Durées** donne le temps de chaque étape. Le **Résultat** vaut OK, ou indique le nombre d'erreurs ✘. Les ⚠ ne sont pas des erreurs : ce sont des données à compléter.

---

## 5. Quand les champs DN changent

Une modification de formulaire dans DN (champ renommé, ajouté ou supprimé) change les colonnes Grist après la synchro. Marche à suivre :

1. **Resynchroniser** DN → Grist. Grist ne voit le changement qu'après la synchro.
2. **Vérifier** avec `.\lancer.ps1 -tout`, puis repérer les lignes ✘ (colonne introuvable, avec la colonne la plus proche).
3. **Lister les colonnes** de la table concernée avec `.\lancer.ps1 -colonnes -tables "Demarche_<n°>_champs"`. Le fichier `colonnes_grist.txt` donne pour chaque colonne son identifiant et son **libellé DN**, ce qui lève les ambiguïtés (`nom`, `nom_1`, `traduction_1`…).
4. **Corriger le mapping** dans `src/pony_express/templates/<kit>.py` : remplacer l'ancien identifiant de colonne par le nouveau ([§ 8](#8-anatomie-dun-kit-mapping)).
5. **Revérifier** avec `.\lancer.ps1 -tout`. Le résultat doit être OK partout.

Pièges fréquents :

- DN réutilise le même libellé pour deux champs. La synchro ajoute alors `_1`, `_2`… : c'est le **libellé dans `colonnes_grist.txt`** et l'ordre des champs dans DN qui disent lequel est lequel.
- Une option de liste déroulante mal saisie dans DN, par exemple `LA CAZOTTE_ST_AFFRIQUE` au lieu de `LA_CAZOTTE_ST_AFFRIQUE`, n'est pas une erreur de code. La vérification la signale (⚠ etablissement) : il faut corriger l'option dans DN ou `ref_etab_DN` dans Grist.
- Une table « introuvable » alors qu'elle existe : vérifier que `GRIST_DOC_ID` est bien celui du document affiché.

---

## 6. Référence et comparaison (avant / après)

### Le principe

La **référence** est une photo des données exactes reçues par chaque PDF (noms, dates, montants, listes…) à un instant donné. Elle est enregistrée dans `snapshots\reference\`, un fichier par kit.

`-comparer` refait la vérification, prend une nouvelle photo (`snapshots\dernier\`) et la compare à la référence, PDF par PDF :

- **✔ identique** : chaque contrat reçoit exactement les mêmes informations qu'au moment de la référence ;
- **✘ différent** : la comparaison montre le paramètre qui a changé, avec l'ancienne et la nouvelle valeur :
  ```
  ✘ contrat_financier      1 PDF différent(s)
      durand-alexandre-jules-5-financier :
        -participant_email:"a@x.fr",
        +participant_email:"b@x.fr",
  ```

Deux limites à garder en tête :

- **La comparaison porte sur les données, pas sur la mise en page.** Une modification d'un modèle Typst (texte, taille, couleur) ne s'y voit pas : ouvrez les PDF de `generated\_check\`.
- **Elle détecte aussi les changements dans Grist.** Si un dossier est ajouté ou une valeur corrigée entre-temps, une différence apparaît même si le code n'a pas bougé. Prenez donc la référence **juste avant** de modifier le code, et comparez **juste après**.

> `snapshots\` contient des données personnelles : le dossier est exclu de Git.

### Cas 1 : modification qui ne doit rien changer aux contrats

Optimisation, nettoyage du code, mise à jour d'une bibliothèque :

```powershell
.\lancer.ps1 -tout -reference    # photo avant
git pull                          # (ou modification du code)
.\lancer.ps1 -tout -comparer     # attendu : « identique » pour les 12 kits
```

Une différence révèle un effet de bord à corriger.

### Cas 2 : modification qui doit changer les contrats

Nouveau champ DN, colonne renommée, nouvelle option :

```powershell
.\lancer.ps1 -tout -reference
# … modification du mapping …
.\lancer.ps1 -tout -comparer
```

Les différences attendues apparaissent (le nouveau champ sur les PDF concernés) et **rien d'autre**. Une différence inattendue, comme un kit qui n'aurait pas dû bouger, signale une erreur. Si tout est conforme, la nouvelle situation devient la référence :

```powershell
.\lancer.ps1 -tout -reference
```

### Cas 3 : simple contrôle après un changement dans DN

`.\lancer.ps1 -tout` suffit. La comparaison ne sert que lorsque le code ou le mapping change.

---

## 7. Organisation du code

```
lancer.ps1                     commandes (Windows)
check_mapping.py               vérification d'un ou plusieurs kits (rapport, PDF de contrôle, empreinte)
compare_snapshots.py           comparaison référence / dernier
lister_colonnes.py             liste des colonnes Grist (identifiant + libellé DN)
.env.example                   modèle de configuration

src/pony_express/
  service/
    grist.py                   accès Grist (pygrister), jointure des tables par dossier_number
    kit.py                     OUTILS COMMUNS à tous les kits (dates, montants, adresses,
                               blocs répétables, tables de référence, construction du mapping)
    pdf.py                     données Python -> appel Typst -> PDF (Typst intégré, polices Marianne)
    ponyexpress.py             génération : Grist -> transformation -> PDF
    utils.py                   conversions de base (dates Grist, nettoyage de texte)
  templates/
    <kit>.py                   UN FICHIER PAR KIT : mapping + transformation propre au kit

templates/
  erasmus_plus_utils/
    erasmus_plus_editorial.typ mise en page commune (design « éditorial »)
    erasmus_translation.typ    dictionnaire FR -> EN des libellés
    legal_template_utils.typ   articles et mentions des contrats financiers
    assets/                    logos d'en-tête et de pied de page
  <modèle>/<modèle>_template.typ   un modèle Typst par type de document
  <modèle>/test_<modèle>.typ       aperçu avec données fictives
  _fonts/Marianne_2022/            police Marianne (TTF utilisée)

generated/                     PDF produits (generated\_check\ : PDF de vérification)
snapshots/                     empreintes référence / dernier (non versionné)
```

Le principe : **un module de kit ne contient que ce qui lui est propre**. Tout ce qui sert à plusieurs kits est dans `service/kit.py`, en un seul exemplaire. Corriger un outil le corrige donc pour les 12 kits.

---

## 8. Anatomie d'un kit (mapping)

Un module `src/pony_express/templates/<kit>.py` suit toujours la même structure. Le mapping associe un **paramètre du modèle Typst** à une **colonne Grist** :

```python
# Template Typst utilisé
TEMPLATE_NAME = "contrat_financier"              # fonction Typst appelée
TEMPLATE_FILENAME = "contrat_financier_template" # fichier .typ
TEMPLATE_FOLDERNAME = "contrat_financier"        # dossier dans templates/

# Tables de la démarche
DEMARCHE = "156966"
GRIST_TABLE = os.environ.get("GRIST_TABLE_PERSONNEL", f"Demarche_{DEMARCHE}_champs")
TABLE_ANNOTATIONS = f"Demarche_{DEMARCHE}_annotations"

# 1. Table principale (une ligne par dossier) : {paramètre Typst : colonne Grist}
PRINCIPALE = {
    "participant_nom": "nom",
    "participant_email": "adresse_electronique_du_participant",
    "etablissement": "votre_etablissement",
}

# 2. Tables jointes par numéro de dossier (une ligne par dossier)
JOINTES = {
    TABLE_ANNOTATIONS: {"code_projet": "code_projet", "montant_bourse": "montant_bourse"},
}

# 3. Blocs répétables (plusieurs lignes par dossier, dans l'ordre DN)
BLOCS = {
    "acquis_list": (TABLE_ACQUIS, {"texte": "acquis", "traduction": "traduction_acquis"}),
}

# 4. Tables de référence : UNE ligne choisie pour le dossier
REFERENCES = {
    "Etablissements": {
        "lien": ("etablissement", "ref_etab_DN"),   # paramètre du dossier -> colonne de la référence
        "champs": {"organisme_envoi_nom": "Nom_etablissement", "organisme_envoi_statut_juridique": "Statut"},
    },
}

# 5. Valeurs fixes pour tous les dossiers
CONSTANTES = {"accompte_pourcentage": "80", "limite_prolongation": "89"}

# 6. Paramètres légitimement absents (pas d'alerte « donnée manquante »)
OPTIONNELS = {"tuteur_2_nom"}
```

Viennent ensuite deux fonctions :

- `apply_data_transformation(data)` : les calculs propres au kit (durée, nom complet, option de prise en charge, liste des participants…). Elle s'appuie sur les outils de `kit.py` : `set_date`, `set_duree`, `set_montant`, `set_people`, `apply_references`…
- `name_pdf(record)` : le nom du fichier PDF.

**Donnée vide = « [donnée manquante] » en rouge.** Un paramètre absent des données prend la valeur par défaut du modèle Typst, `missing_data`. C'est voulu : une donnée oubliée se voit dans le PDF et dans le rapport.

**Corriger une colonne renommée** revient presque toujours à remplacer une chaîne à droite des `:` dans `PRINCIPALE`, `JOINTES` ou `BLOCS`.

---

## 9. Modèles Typst et mise en page

- **Design commun** : `templates/erasmus_plus_utils/erasmus_plus_editorial.typ`. Il définit la page de garde (`couverture`), les titres numérotés FR + EN, les fiches (`form`), les tableaux (`tableau`), les blocs de signature (`signatures`, dont l'option `ou: true` pour des signataires alternatifs) et le rendu des données (`custom_data` : données Grist en gras noir, données manquantes en rouge).
- **Traductions** : `erasmus_translation.typ`, sous la forme `"Libellé FR": "English label"`. Une clé absente s'affiche « missing translation » en rouge, et la vérification liste les clés à ajouter. Attention aux apostrophes : utilisez `’` comme dans le modèle.
- **Aperçu sans Grist** : chaque modèle a un `test_<modèle>.typ` avec des données fictives. Pour le compiler, ouvrez-le dans l'application Typst ou avec l'extension VS Code Tinymist.
- **Police** : Marianne, en TTF, dans `templates/_fonts/Marianne_2022/fontes desktop/TTF`. Les polices du système ne sont pas utilisées, ce qui garantit un rendu identique partout.

---

## 10. Ajouter un nouveau kit

Exemple : une nouvelle démarche DN.

1. **Synchroniser** la démarche dans le même document Grist.
2. **Lister ses colonnes** : `.\lancer.ps1 -colonnes -tables "Demarche_<n°>"`.
3. **Modèle Typst** : réutilisez un modèle existant si le document est le même (les contrats financiers partagent `contrat_financier`). Sinon, copiez un dossier de `templates/` et adaptez-le. Les paramètres sont déclarés en tête de la fonction, avec `missing_data` par défaut.
4. **Module Python** : copiez le kit le plus proche dans `src/pony_express/templates/`, changez `DEMARCHE`, `TEMPLATE_*` et le mapping, puis adaptez `apply_data_transformation` et `name_pdf`.
5. **L'ajouter à `-tout`** : complétez la liste `$kits` dans `lancer.ps1`.
6. **Vérifier** avec `.\lancer.ps1 <nouveau_kit>`, puis `.\lancer.ps1 -tout`.

---

## 11. Règles de gestion à connaître

- **Établissement** : « Votre établissement » (DN) doit être égal à `Etablissements.ref_etab_DN`, casse et espaces de début et de fin ignorés. C'est l'**organisme d'envoi** pour les apprenants, groupes et personnels, et l'**organisme d'accueil** pour les experts invités.
- **Contrats financiers, choix de la modalité de prise en charge** : le libellé DN est lu ; seul le numéro d'option compte.
  - **Option 1** : paiement du montant global ; RIB affiché.
  - **Option 2** : contribution en nature ; **RIB masqué**.
  - **Option 2 bis** : transport et hébergement pris en charge, reliquat des frais de séjour versé au participant ; **RIB affiché**.
  - **Option 3** : contribution en nature pour le transport *ou* le séjour (détecté dans le libellé), paiement du reste.
  - Les totaux du contrat groupe ne s'affichent que si **tous** les montants sont renseignés.
- **Traductions des blocs** (acquis, activités, tutorat) : quand la colonne de traduction est remplie, le texte anglais s'affiche en gris italique sous le français.
- **Tuteurs légaux** (apprenants mineurs) : seuls les tuteurs renseignés apparaissent ; à deux tuteurs, ils sont séparés par « ou » dans les signatures.
- **Attestations** : la signature de l'organisme d'accueil est pré-datée du dernier jour d'activité, et les dates anglaises sont au format américain. Pour les experts invités, seul l'organisme d'accueil signe.
- **Dates** : `jj.mm.aaaa`. La durée compte les jours d'activité, bornes incluses, hors jours de voyage.

---

## 12. Performances

Mesures sur `-tout`, 12 kits et 63 PDF :

| | Avant | Après |
|---|---|---|
| Durée totale | ~70 s | ~15 s |
| Compilation d'un PDF | 0,3 – 0,6 s | 0,01 – 0,07 s |
| Lecture Grist | chaque table relue par chaque kit | chaque table lue une seule fois |

Ce qui a changé :

- **Typst intégré à Python** (bibliothèque `typst`) au lieu d'un programme relancé à chaque PDF, et chargement de la seule police Marianne. Le rendu a été vérifié identique au pixel près.
- **Vérification groupée** : les 12 kits tournent dans un seul processus, avec un cache Grist partagé.
- **Code commun** regroupé dans `service/kit.py` : environ 1 350 lignes dupliquées en moins. Le résultat a été vérifié identique avec `-comparer`.

---

## 13. Crédits

- [PonyExpress](https://multi-coop.github.io/ponyexpress/) par [multi.coop](https://multi.coop), projet d'origine.
- [pygrister](https://github.com/ricpol/pygrister), API Grist.
- [Typst](https://typst.app/) et [typst-py](https://github.com/messense/typst-py), composition des PDF.
- Police [Marianne](https://www.systeme-de-design.gouv.fr/) (Système de design de l'État).
