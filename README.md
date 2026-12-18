# Pony Express — webapp

Interface web qui prépare et envoie les documents Erasmus+ du consortium :

1. elle **lit les dossiers** des démarches Démarche Numérique (DN) recopiés dans **Grist** ;
2. elle **génère les PDF** (contrats pédagogiques, attestations, contrats financiers) avec les gabarits de
   [Pony_express](https://github.com/jlllyfish/Pony_express) ;
3. elle **dépose les PDF dans DN**, dans les pièces jointes des annotations privées, coche la case
   « envoyé », ajoute le libellé, puis met à jour le statut dans Grist ;
4. elle affiche un **tableau de bord** du consortium (mobilités, subvention, PAMO, soutien organisationnel, carte).

Développement local, recette sur `pony-express-pro-preprod`, production sur `pony-express-pro` (Scalingo).

---

## 1. Comment ça marche

```
DN (dossiers + annotations privées)
   │  synchro automatique DN → Grist (outil OTP, hors webapp)
   ▼
Grist : un document, 3 tables par démarche (Demarche_<n>_champs / _annotations / _dossiers)
        + tables de référence (Etablissements, Financier_Erasmus)
   │  lecture SQL ciblée (service/grist_lecture.py), mémoire jusqu'au clic sur ↻
   ▼
Webapp : cartes de dossiers ──► Générer (Pony_express + Typst) ──► PDF
                                                           │
                                       Envoyer ────────────┘
                                          │  API GraphQL DN (service/dn.py)
                                          ▼
                     DN : PJ déposées, case « envoyé » cochée, libellé ajouté
                                          │
                                          ▼
                     Grist : case « envoyé » mise à jour tout de suite (sans attendre la synchro)
```

**Les démarches**

| Page | Démarche DN | Documents (onglet 1 / onglet 2) | Code |
|---|---|---|---|
| Apprenants | 128447 | kit pédagogique + attestation / contrat financier | `service/dossiers.py` |
| Groupes | 156967 | contrat pédagogique + attestation / contrat financier | `service/groupes.py` |
| Personnel | 156966 | kit pédagogique + attestation / contrat financier | `service/personnel.py` |
| Experts invités | 162163 | contrat expert + attestation / contrat financier | `service/experts.py` |

**Règles communes**

- Seuls les dossiers **en instruction** ou **acceptés** apparaissent, dans les pages comme dans le
  tableau de bord (variable `ETATS_AFFICHES`).
- Avant de générer ou d'envoyer, l'app vérifie que les annotations privées nécessaires sont remplies
  (code projet, et pour le financier : jours de voyage, montants). Ce qui manque s'affiche en jaune sur
  la carte. Liste : `service/prerequis.py`.
- Les PDF ne restent pas sur le serveur : ils sont supprimés après téléchargement ou envoi.
- « Envoyé » vient de Grist. **Vérifier avec DN** (bouton ⇄) compare avec les pièces jointes réellement
  présentes dans DN et corrige Grist si besoin (ex. : PJ supprimée à la main dans DN).
- Une carte est « Complet » (avatar coloré) quand ses deux documents sont envoyés.
- Les statuts « généré » sont partagés entre les utilisateurs connectés (`service/evenements.py`).

**Les fichiers**

| Fichier | Rôle |
|---|---|
| `app.py` | Routes web et API, mémoire des listes |
| `service/dossiers.py`, `groupes.py`, `personnel.py`, `experts.py` | Lecture des dossiers de chaque démarche |
| `service/grist_lecture.py` | Requêtes SQL Grist, repli en lecture complète, filtre des états |
| `service/prerequis.py` | Annotations obligatoires avant génération / envoi |
| `service/generation.py` | Choix des gabarits Pony_express par document |
| `service/pdf.py` | Compilation Typst, dossiers temporaires |
| `service/dn.py` | **Identifiants DN**, envoi, vérification avec DN |
| `service/dashboard.py` | Lecture Grist du tableau de bord (mémoire 5 min) |
| `service/dashboard_calculs.py` | **Toutes les règles de calcul du tableau de bord** |
| `service/sante.py` | Pastilles Grist / DN (tables présentes, accès API) |
| `service/auth.py`, `utilisateurs.py`, `totp.py`, `courriel.py` | Connexion, comptes, double authentification, e-mails |
| `service/journal.py` | Journal des envois et téléchargements |
| `service/securite.py` | HTTPS, en-têtes de sécurité |
| `vendor/pony_express/` | Copie de Pony_express (gabarits Typst + mapping Grist) |
| `static/js/app.js`, `static/css/app.css`, `templates/` | Interface |

---

## 2. Installation locale (Windows)

```powershell
git clone https://github.com/jlllyfish/pony_express_webapp.git
cd pony_express_webapp
python -m poetry install
copy .env.example .env        # puis remplir GRIST_API_KEY, DN_API_TOKEN, INSTRUCTEUR_ID, SECRET_KEY
python -m poetry run flask --app app run --debug
```

Ouvrir http://127.0.0.1:5000. En local, `TOTP_OBLIGATOIRE=0` dans `.env` évite la double authentification.
Typst n'a pas à être installé : il est fourni par le paquet Python `typst`.

Créer un compte local : `python -m poetry run flask --app app utilisateurs ajouter prenom.nom@exemple.fr --admin`.

**Mettre à jour Pony_express** (après un push sur `main` de Pony_express) :

```powershell
git checkout -b chore/maj-pony-express
git subtree pull --prefix=vendor/pony_express https://github.com/jlllyfish/Pony_express.git main --squash
python -m poetry install
```

Pony_express est copié (git subtree) et non en sous-module, car Scalingo ne récupère pas les sous-modules.

---

## 3. Déploiement Scalingo

- Buildpack Python (`poetry.lock`, version dans `.python-version`), lancé par le `Procfile` :
  gunicorn, **1 processus / 8 threads** (mémoire, évènements et compteur d'essais sont en mémoire).
- Addon **PostgreSQL** : fournit `DATABASE_URL` (comptes, journal).
- Déploiement automatique : chaque fusion sur `main` redéploie l'app liée (onglet *Code*).
- Variables : onglet *Environment* (voir section 4). Une variable modifiée redémarre l'app.
- Contrôle : `https://<app>.osc-fr1.scalingo.io/health` répond `{"status":"ok"}`.
- Commande sur le serveur : `scalingo --app <app> run flask --app app utilisateurs lister`.

---

## 4. Variables d'environnement

Local : fichier `.env`. Scalingo : onglet *Environment*. Les identifiants DN ont tous une valeur par
défaut dans `service/dn.py` : une variable n'est utile que pour la remplacer sans toucher au code.

### Accès (obligatoires)

| Variable | Rôle |
|---|---|
| `GRIST_SERVER` | Adresse du serveur Grist (ex. `https://grist.numerique.gouv.fr`) |
| `GRIST_TEAM_SITE` | Espace d'équipe Grist |
| `GRIST_DOC_ID` | **Document Grist de toutes les démarches** |
| `GRIST_API_KEY` | Clé API Grist |
| `GRIST_TABLE` | Table des annotations apprenants : `Demarche_128447_annotations` |
| `DN_API_TOKEN` | Jeton API DN (obligatoire au démarrage) |
| `INSTRUCTEUR_ID` | Identifiant de l'instructeur DN qui dépose les PJ (obligatoire au démarrage) |
| `SECRET_KEY` | Clé secrète des sessions (`python -c "import secrets; print(secrets.token_hex(32))"`) |

### Grist

| Variable | Défaut | Rôle |
|---|---|---|
| `GRIST_DOC_ID_GROUPE`, `GRIST_DOC_ID_PERSONNEL`, `GRIST_DOC_ID_EXPERT` | = `GRIST_DOC_ID` | Lecture des pages et du tableau de bord dans un autre document (voir 5.1) |
| `GRIST_TABLE_FINANCIER` | `Financier_Erasmus` | Table des montants du projet (tableau de bord) |
| `GRIST_TABLE_EXPERT` | `Demarche_162163_champs` | Table principale des gabarits experts |
| `GRIST_ENVOYE_PEDAGOGIQUE` | `contrat_pedagogique_et_attestation_de_presence_envoyes_par_l_ensfea` | Case « envoyé » (péda) des apprenants |
| `GRIST_GROUPE_ENVOYE_PEDAGOGIQUE`, `GRIST_PERSONNEL_ENVOYE_PEDAGOGIQUE`, `GRIST_EXPERT_ENVOYE_PEDAGOGIQUE` | idem | Même case pour les autres démarches |
| `GRIST_PERSONNEL_ENVOYE_FINANCIER`, `GRIST_EXPERT_ENVOYE_FINANCIER` | `contrat_financier_envoye_par_l_ensfea` | Case « envoyé » (financier) |
| `ETATS_AFFICHES` | `en_instruction,accepte` | États DN affichés et comptés (pages et tableau de bord) |

### DN : identifiants des annotations privées

Un identifiant ressemble à `Q2hhbXAt…` (champ) ou `TGFiZWwt…` (libellé). Pour chaque démarche :

| Rôle | Apprenants | Groupes | Personnel | Experts |
|---|---|---|---|---|
| PJ contrat / kit péda | `DN_ANNOTATION_PJ_PEDAGOGIQUE` | `DN_GROUPE_PJ_PEDAGOGIQUE` | `DN_PERSONNEL_PJ_PEDAGOGIQUE` | `DN_EXPERT_PJ_PEDAGOGIQUE` |
| PJ attestation | `DN_ANNOTATION_PJ_ATTESTATION` | `DN_GROUPE_PJ_ATTESTATION` | `DN_PERSONNEL_PJ_ATTESTATION` | `DN_EXPERT_PJ_ATTESTATION` |
| PJ contrat financier | `DN_ANNOTATION_PJ_FINANCIER` | `DN_GROUPE_PJ_FINANCIER` | `DN_PERSONNEL_PJ_FINANCIER` | `DN_EXPERT_PJ_FINANCIER` |
| Case « péda envoyé » | `DN_ANNOTATION_ENVOYE_PEDAGOGIQUE` | `DN_GROUPE_ENVOYE_PEDAGOGIQUE` | `DN_PERSONNEL_ENVOYE_PEDAGOGIQUE` | `DN_EXPERT_ENVOYE_PEDAGOGIQUE` |
| Case « financier envoyé » | `DN_ANNOTATION_ENVOYE_FINANCIER` | `DN_GROUPE_ENVOYE_FINANCIER` | `DN_PERSONNEL_ENVOYE_FINANCIER` | `DN_EXPERT_ENVOYE_FINANCIER` |
| Libellé « Kit péda envoyé » | `DN_LABEL_PEDAGOGIQUE` | `DN_GROUPE_LABEL_PEDAGOGIQUE` | `DN_PERSONNEL_LABEL_PEDAGOGIQUE` | `DN_EXPERT_LABEL_PEDAGOGIQUE` |
| Libellé « Kit financier envoyé » | `DN_LABEL_FINANCIER` | `DN_GROUPE_LABEL_FINANCIER` | `DN_PERSONNEL_LABEL_FINANCIER` | `DN_EXPERT_LABEL_FINANCIER` |

`DN_API_URL` : adresse de l'API (défaut `https://demarche.numerique.gouv.fr/api/v2/graphql`).

### Tableau de bord

| Variable | Défaut | Rôle |
|---|---|---|
| `FORFAIT_OS_EXPERT` | `100` | Soutien organisationnel par expert invité (€) |

Les autres forfaits sont dans Grist (voir 5.2).

### Comptes, sécurité, e-mails

| Variable | Rôle |
|---|---|
| `DATABASE_URL` | Base des comptes (fournie par Scalingo ; vide en local = SQLite `instance/pony_express.db`) |
| `TOTP_OBLIGATOIRE` | `1` (défaut) : double authentification obligatoire ; `0` pour la couper (local, dépannage) |
| `TOTP_CLE` | Clé de chiffrement des secrets TOTP. **À définir avant le premier enrôlement**, ne plus la changer |
| `SESSION_COOKIE_SECURE` | `0` en HTTP local sans `--debug` |
| `PREMIER_COMPTE` | Crée un compte admin au démarrage si la base est vide (puis supprimer la variable) |
| `JOURNAL_RETENTION_JOURS` | Durée de conservation du journal (365) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_TLS` | Envoi des e-mails (invitation, mot de passe oublié). Sans `SMTP_HOST`, le lien est écrit dans les logs |

---

## 5. Je dois…

### 5.1 Changer de document Grist

1. Vérifier que le nouveau document contient, **avec les mêmes noms** :
   - les tables de chaque démarche : `Demarche_128447_*`, `Demarche_156966_*`, `Demarche_156967_*`,
     `Demarche_162163_*` (`_champs`, `_annotations`, `_dossiers`, et les tables de blocs répétables) ;
   - `Etablissements` (organismes, signataires) et `Financier_Erasmus` (montants du projet).
2. Remplacer **`GRIST_DOC_ID`** par l'identifiant du nouveau document (il est dans l'adresse :
   `…/o/<équipe>/<GRIST_DOC_ID>/…`). Si l'équipe change : `GRIST_TEAM_SITE` ; si la clé API change : `GRIST_API_KEY`.
3. Laisser `GRIST_DOC_ID_GROUPE`, `GRIST_DOC_ID_PERSONNEL` et `GRIST_DOC_ID_EXPERT` **vides**.
   Attention : ces trois variables ne changent que la lecture des pages et du tableau de bord.
   La génération des PDF (Pony_express) lit toujours `GRIST_DOC_ID`. Les démarches doivent donc rester
   dans un seul et même document.
4. Redémarrer (automatique sur Scalingo), puis contrôler la pastille **Grist** en haut à droite :
   au survol, elle liste les tables manquantes. Ouvrir chaque page et le tableau de bord, cliquer sur ↻.

Une colonne renommée dans Grist n'empêche pas l'affichage (l'app relit alors les tables entières, plus
lentement, et écrit « lecture ciblée impossible » dans les logs), mais il faut corriger son nom dans le
fichier de la démarche (section 1) ou dans les gabarits Pony_express.

### 5.2 Modifier les montants PAMO ou le soutien organisationnel (OS)

**Les montants sont dans Grist, pas dans le code** : table `Financier_Erasmus`, une ligne par code projet.

| Colonne Grist | Utilisée pour |
|---|---|
| `Projet` | Code projet (le filtre « code projet » du tableau de bord) |
| `Subvention` | Subvention accordée (€) |
| `PAMO` | Forfait PAMO par participant (€) |
| `OS_indiv` | Forfait OS individuel (= établissement + ENSFEA) |
| `OS_Etablissement_indiv` / `OS_Ensfea_indiv` | Parts établissement / ENSFEA du forfait individuel |
| `OS_groupe` | Forfait OS par participant de groupe |
| `OS_Etablissement_groupe` / `OS_Ensfea_groupe` | Parts établissement / ENSFEA du forfait groupe |

1. Modifier la valeur dans Grist.
2. Sur le tableau de bord, cliquer sur ↻ (sinon les chiffres sont gardés 5 minutes).

Les noms de colonnes sont comparés sans majuscules, espaces, `_` ni accents (`OS _Ensfea_indiv` convient).
Pour en renommer une côté webapp : `COLONNES_FINANCIER` dans `service/dashboard_calculs.py`.

**Exception** : le forfait OS des experts invités est fixe, variable `FORFAIT_OS_EXPERT` (100 € par défaut).

**Changer une règle** (qui compte pour le PAMO, qui ouvre droit à l'OS…) : tout est dans
`service/dashboard_calculs.py`, une fonction par règle, avec son explication :

| Règle | Fonction / constante |
|---|---|
| Participants PAMO (critère apprenant, `nombre_de_pamo` des groupes) | `participants_pamo()` |
| Participants OS (accompagnateur sans OS, experts à part) | `participants_os()`, `TYPE_PERSONNEL_SANS_OS` |
| Calcul OS établissement / ENSFEA / experts | `soutien_organisationnel()` |
| Montant engagé (somme des `montant_bourse`) | `montant_engage()` |
| Code projet sélectionné par défaut | `CODE_PROJET_DEFAUT` |

Après une modification, vérifier les règles : `python -m poetry run python -m service.dashboard_calculs`
(exemple chiffré, doit afficher « Règles vérifiées »).

### 5.3 Le formulaire des annotations privées a changé dans DN

- **Champ renommé** dans DN : son identifiant ne change pas, mais la colonne Grist change de nom à la
  synchro suivante. Mettre le nouveau nom dans la variable `GRIST_…_ENVOYE_…` correspondante (cases
  « envoyé ») ou dans `service/prerequis.py` (annotations obligatoires), et dans les gabarits Pony_express.
- **Nouveau champ** (PJ ou case) : son identifiant change. Mettre le nouvel identifiant dans la variable
  `DN_…` correspondante (section 4). En cas d'erreur « Annotation PJ … introuvable dans DN », c'est ce cas.
- **Nouveau libellé** : variable `DN_…_LABEL_…`.

### 5.4 Changer les annotations obligatoires avant génération

`REQUIS` dans `service/prerequis.py` : pour chaque démarche, la liste `(colonne Grist, libellé affiché)`
du document pédagogique et du document financier.

### 5.5 Afficher d'autres états de dossier

Variable `ETATS_AFFICHES`, valeurs séparées par des virgules, parmi `en_construction`, `en_instruction`,
`accepte`, `refuse`, `sans_suite`. Elle s'applique aux pages et au tableau de bord.

### 5.6 Modifier un PDF

Les gabarits sont dans le dépôt Pony_express : les modifier là-bas, pousser sur `main`, puis les
récupérer ici (section 2, « Mettre à jour Pony_express »), tester en local et fusionner.

---

## 6. Comptes utilisateurs et sécurité

- Pas d'inscription libre. **Page « Utilisateurs »** (admins) : inviter (lien valable 7 jours), renvoyer un
  lien, activer / désactiver, rôle admin, réinitialiser la double authentification, supprimer.
- **Double authentification** obligatoire (application FreeOTP, Aegis, Google/Microsoft Authenticator) :
  QR code au premier passage, puis 10 codes de secours.
- **Page « Journal »** (admins) : envois DN et téléchargements, avec l'utilisateur, le document et le
  numéro de dossier (jamais le nom de la personne).
- Mots de passe chiffrés (scrypt), lien « mot de passe oublié » valable 1 h et à usage unique,
  5 essais ratés en 15 min = blocage 15 min.
- HTTPS forcé, en-têtes de sécurité, aucune ressource externe (`service/securite.py`).

En ligne de commande (ajouter `scalingo --app <app> run` devant sur Scalingo) :

```
flask --app app utilisateurs ajouter prenom.nom@exemple.fr [--admin]
flask --app app utilisateurs lister
flask --app app utilisateurs admin prenom.nom@exemple.fr [--retirer]
flask --app app utilisateurs reinitialiser-2fa prenom.nom@exemple.fr
flask --app app utilisateurs desactiver | activer | supprimer prenom.nom@exemple.fr
```

Plus aucun admin ne peut se connecter : `TOTP_OBLIGATOIRE=0` le temps de se connecter et de
réinitialiser, puis remettre `1`.

---

## 7. Vérifier que tout marche

1. `/health` répond `{"status":"ok"}`.
2. Pastilles **Grist** et **DN** vertes en haut à droite (au survol : détail et tables manquantes).
3. Chaque page liste les dossiers en instruction ou acceptés de sa démarche.
4. Générer un document : les noms des PDF deviennent des liens, les PDF utilisent la police Marianne.
5. Envoyer : dans DN, les PJ sont déposées, la case est cochée, le libellé ajouté ; la carte passe en « Envoyé ».
6. ⇄ **Vérifier avec DN** : aucune correction attendue si rien n'a été modifié à la main dans DN.
7. Tableau de bord : chiffres cohérents avec les pages, ↻ pour relire Grist.

**Dépannage rapide**

| Symptôme | Cause probable |
|---|---|
| `400 Client Error … /records` à l'envoi | Case « envoyé » renommée dans Grist (5.3) ; le message donne la colonne |
| « Annotation PJ … introuvable dans DN » | Nouveau champ PJ dans DN : nouvel identifiant (5.3) |
| « lecture ciblée impossible » dans les logs | Colonne absente ou renommée dans Grist (5.1) |
| Code TOTP toujours refusé | Heure du téléphone ou du PC, ou entrée d'une autre instance dans l'application |
| Dossier absent d'une page | État DN en construction, refusé ou sans suite (5.5) |
