# MaintiDoc – Assistant documentaire multimodal et agentique pour la maintenance

Projet intégrateur du module **IA générative multimodale** (EMSI 2026, Pr. Mariam CHERRABI).

**Équipe ELBELLAOUI-ELYOUNESSI :** Amr EL BELLAOUI, Soulaimane ELYOUNESSI

MaintiDoc aide les techniciens de maintenance à retrouver, dans un corpus documentaire autorisé, les passages, tableaux et figures qui répondent à une question en français, avec ou sans photo d'un équipement. Périmètre : deux familles d'équipements fictifs, **pompes centrifuges** et **compresseurs d'air** (corpus synthétique de 42 documents).

## Avancement

- [x] **Livrable 1** : cadrage, corpus, architecture, flux et accès, risques, planning (`docs/rapport/`)
- [x] **Livrable 2** (tag `v0.2-L2`) : ingestion, indexation texte et images, recherche multimodale, contrôle d'accès, première évaluation
- [ ] Livrables 3 à 6

---

## Installation (livrable 2)

### Prérequis

| Outil | Version | Rôle |
|---|---|---|
| Python | **3.11** (3.10 à 3.12 acceptés) | exécution du code |
| Docker Desktop | récent, avec Docker Compose | Qdrant, PostgreSQL et MinIO |
| Tesseract OCR | 5.x **avec la langue française** | OCR n°1 des documents scannés |
| Git | récent | clonage du dépôt |

Matériel : **aucun GPU requis**. Tout tourne sur processeur avec 16 Go de RAM (voir les temps mesurés plus bas).

**Installer Tesseract sous Windows** : télécharger l'installateur de l'UB Mannheim (lien depuis la documentation officielle de Tesseract), cocher **French** dans « Additional language data » pendant l'installation, puis renseigner `TESSERACT_CMD` dans `.env` si Tesseract n'est pas dans le `PATH` (par défaut `C:\Program Files\Tesseract-OCR\tesseract.exe`).

### Étapes

```bash
# 1. Cloner le dépôt
git clone https://github.com/amr2444/Projet-int-grateur---Module-IA-g-n-rative-multimodale.git maintidoc
cd maintidoc

# 2. Environnement Python
python -m venv .venv
# Windows (PowerShell) :
.venv\Scripts\Activate.ps1
# Linux / macOS :
source .venv/bin/activate
pip install -r requirements.txt

# 3. Variables d'environnement (mots de passe à choisir, jamais commités)
copy .env.example .env        # Windows   (Linux/macOS : cp .env.example .env)
# puis éditer .env : POSTGRES_PASSWORD, MINIO_ACCESS_KEY, MINIO_SECRET_KEY (≥ 8 caractères)

# 4. Services de stockage
docker compose up -d
docker compose ps             # les 3 services doivent être « running »

# 5. Vérification complète de l'environnement
python scripts/verifier_installation.py
```

Interfaces web utiles : tableau de bord Qdrant <http://localhost:6333/dashboard>, console MinIO <http://localhost:9001>.

> **Note MinIO.** MinIO a cessé de publier son image Docker officielle en octobre 2025 (distribution « source uniquement »). Le `docker-compose.yml` utilise l'image `cgr.dev/chainguard/minio`, construite depuis le code source officiel de MinIO (AGPLv3). Le service reste MinIO, conformément au cahier des charges.

---

## Ingestion (partie 2.1)

```bash
# Commencer petit : 5 documents représentatifs (texte, scanné, photo, tableau, historique)
python scripts/ingest.py --corpus corpus/ --documents manuel_pompe_cp50 proc_vidange_cp50_v1 photo_panneau_pompe_a01 codes_alarme_pompes historique_pompe_a_01

# Puis tout le corpus (OCR : tesseract par défaut, ou --ocr easyocr)
python scripts/ingest.py --corpus corpus/

# Contrôle de cohérence avec l'inventaire
python scripts/verifier_ingestion.py
```

| Étape | Outil | Détail |
|---|---|---|
| Métadonnées et droits | `corpus/inventaire.csv` | document_id, version, équipements, famille, **groupes d'accès** : toujours lus dans l'inventaire, jamais dans le document |
| PDF texte | PyMuPDF | texte par blocs avec police (titres détectés), tableaux (`find_tables`, découpés en parties de 6 lignes), figures (images intégrées recadrées avec leur légende), rendu de chaque page |
| PDF scannés | PyMuPDF + OCR local | page rendue à 200 dpi, OCR (Tesseract `fra` ou EasyOCR), en-têtes et pieds de page répétés retirés, confiance OCR conservée |
| Photos | — | la photo elle-même + sa description d'inventaire |
| Découpage | `src/ingestion/decoupage.py` | coupe aux titres de section et entre paragraphes, ~900 caractères (max 1 400), sans chevauchement mais avec un en-tête de contexte (document, section, page) ajouté au texte encodé |
| Stockage | PostgreSQL + MinIO | tables `documents` et `elements` ; bucket `maintidoc` : `originaux/`, `pages/`, `figures/`, `photos/` |

Sortie intermédiaire : `data/elements.jsonl` (un élément par ligne, régénérable, ignoré par Git) et `data/ingestion_resume.json`.

Exemple d'identifiant d'élément : `manuel_pompe_cp50#p09#tableau01` (document, page, type, numéro).

---

## Benchmarks et indexation (partie 2.2)

Ordre recommandé (les modèles sont téléchargés au premier lancement puis gardés en cache) :

```bash
# 1. Benchmark OCR : Tesseract (fra) contre EasyOCR (fr), sur les 4 documents scannés
python scripts/benchmark_ocr.py
#    -> mettre le moteur retenu dans .env (OCR_ENGINE=...), puis réingérer si besoin

# 2. Benchmark des encodeurs texte-image : 3 modèles, 20 requêtes en français, 44 images
python scripts/benchmark_encodeurs.py
#    -> mettre l'encodeur retenu dans .env (CLIP_MODEL=...)

# 3. Indexation dans Qdrant : index texte (BGE-M3) + index images (encodeur retenu)
python scripts/index.py
```

| Index | Modèle | Contenu | Collection Qdrant |
|---|---|---|---|
| Texte | `BAAI/bge-m3` (imposé), vecteurs denses 1024 dim., longueur max 512 tokens | passages, tableaux, textes OCR, légendes des figures, descriptions des photos | `maintidoc_textes` |
| Images | encodeur retenu au benchmark (voir `eval/benchmark_outils.csv`), 512 dim. | figures, schémas, photos, pages scannées | `maintidoc_images` |

Les deux collections utilisent la distance cosinus et des index de charge utile sur `groupes_acces`, `document_id`, `type_element` et `famille` (filtrage avant recherche).

Benchmarks (mêmes documents, mêmes requêtes, même machine, un processus séparé par option) :

| Composant | Options comparées | Qualité mesurée | Fichiers |
|---|---|---|---|
| OCR | Tesseract 5 `fra`, EasyOCR `fr` | CER, WER par rapport au texte de référence (`eval/ocr_reference/`), valeurs clés retrouvées | `eval/benchmark_outils.csv`, `eval/benchmark_ocr_details.csv` |
| Encodeur texte-image | `st:clip-ViT-B-32-multilingual-v1`, `openclip:xlm-roberta-base-ViT-B-32/laion5b_s13b_b90k`, `openclip:ViT-B-32/laion2b_s34b_b79k` (celui du TP) | Recall@5, MRR@10 sur 20 requêtes en français (`eval/requetes_benchmark_images.csv`) | `eval/benchmark_outils.csv`, `eval/benchmark_encodeurs_details.csv` |

Temps et mémoire mesurés sur notre machine (PC Windows, processeur seul sans GPU, 16 Go de RAM ; Python 3.11.4, torch 2.5.1 CPU) :

| Étape | Temps | Mémoire (pic) |
|---|---|---|
| Ingestion du corpus (42 documents → 351 éléments, OCR Tesseract) | extraction 68,5 s + stockage 13,5 s | — |
| Index texte BGE-M3 (234 vecteurs) | 248,6 s, dont 96,8 s de chargement du modèle (premier téléchargement de 2,27 Go inclus) | 2 148 Mo |
| Index images OpenCLIP xlm-roberta (44 vecteurs) | 4,9 s d'encodage + 11 s de chargement | 3 621 Mo (inclut la mémoire laissée par BGE-M3, même processus) |
| Recherche (une question, modèles déjà chargés) | ≈ 1,3 s | — |

Résultats des benchmarks (détails dans `eval/`) :

| Composant | Option | Qualité | Temps | Mémoire | Licence | Décision |
|---|---|---|---|---|---|---|
| OCR | **Tesseract 5 `fra`** | CER 8,9 %, WER 20,7 %, 20/20 valeurs clés | 26,9 s (10 pages) | 390 Mo | Apache-2.0 | **retenu** |
| OCR | EasyOCR `fr` | CER 28,2 %, WER 42,6 %, 18/20 | 277,5 s | 3 765 Mo | Apache-2.0 | écarté |
| Encodeur image | **OpenCLIP xlm-roberta-base-ViT-B-32** | Recall@5 90 %, MRR@10 0,72 | 126,6 s* | 3 422 Mo | MIT | **retenu** |
| Encodeur image | OpenCLIP ViT-B-32 laion2b (TP) | Recall@5 70 %, MRR@10 0,58 | 54,2 s* | 1 435 Mo | MIT | écarté |
| Encodeur image | clip-ViT-B-32-multilingual-v1 | Recall@5 65 %, MRR@10 0,48 | 170,9 s* | 1 006 Mo | Apache-2.0 | écarté |

\* temps du premier lancement, téléchargement du modèle inclus.

---

## Recherche multimodale et contrôle d'accès (parties 2.3 et 2.4)

```bash
# Recherche en ligne de commande
python scripts/rechercher.py "Que signifie le code P-21 ?" --utilisateur tech_pompes
python scripts/rechercher.py "Quel est ce voyant ?" --utilisateur tech_compresseurs --photo eval/photos/q_panneau_compresseur.jpg

# API (documentation interactive : http://localhost:8000/docs)
uvicorn src.recherche.api:creer_app_production --factory --port 8000

# Page de test (dans un second terminal, l'API étant lancée)
streamlit run app/streamlit_app.py

# Tests automatiques du contrôle d'accès
pytest tests/ -v
```

**Chaîne de recherche** (`src/recherche/moteur.py`) : question → BGE-M3 → index texte ; question → encodeur texte-image → index images ; photo (facultative) → encodeur texte-image → index images ; fusion des listes par **Reciprocal Rank Fusion** (k = 60, 20 candidats par liste) ; restitution des 5 meilleurs résultats avec document, page, type d'élément, extrait ou miniature, et score. Deux configurations : `texte` (texte seul) et `texte_images` (fusion).

**API** (`src/recherche/api.py`, identité de démonstration par l'en-tête `X-Utilisateur`) :

| Point d'entrée | Rôle | Refus |
|---|---|---|
| `POST /search` | question (formulaire), photo facultative, `config`, `k` | 401 si identité inconnue |
| `GET /elements/{element_id}/image` | image d'une figure ou d'une photo (MinIO) | 403 si hors des groupes de l'utilisateur (journalisé) |
| `GET /documents/{document_id}/pages/{page}` | rendu d'une page (MinIO) | 403 si hors des groupes (journalisé) |

**Contrôle d'accès** (`src/acces/controle.py`, `config/utilisateurs.yaml`) :
1. les groupes d'un élément viennent de l'inventaire, recopiés dans la charge utile Qdrant ;
2. le filtre `groupes_acces ∈ groupes de l'utilisateur` est placé **dans la requête Qdrant** : un élément interdit n'est jamais candidat ;
3. l'ouverture d'une page ou d'une image est revérifiée par l'API (PostgreSQL) ;
4. défense en profondeur : chaque résultat est revérifié avant d'être renvoyé.

Tests (`tests/`) : pour **chaque utilisateur et chaque document qu'il n'a pas le droit de voir**, une question reprenant le titre exact du document (ciblage direct) est posée en texte, en texte + images et avec une photo ; aucun document interdit ne doit apparaître. Les mêmes tests sont rejoués avec le vrai filtre Qdrant, et l'API est testée (403 sur pages et images, 401 sans identité). Une vérification par mutation (filtre volontairement supprimé) fait échouer 10 tests sur 16 : les tests détectent bien une fuite.

---

## Évaluation de la recherche (partie 2.5)

```bash
python scripts/evaluer_recherche.py
```

- `eval/questions_test.csv` : 20 questions rédigées par l'équipe (7 avec photo, 2 contradictoires, 2 ambiguës, 2 tests d'accès refusé), avec les éléments attendus (document_id et page) ;
- `eval/photos/` : 7 photos de requête, **différentes** des photos du corpus (autre prise de vue, autre équipement ou autre alarme), pour que la recherche par photo ne retrouve pas simplement sa propre copie ;
- sorties : `eval/resultats_evaluation.csv` (rang du premier bon résultat, présence dans le top 5, top 5 obtenu, pour chaque question et chaque configuration) et `eval/resultats_metriques.json` (**Recall@5** et **MRR@10** par configuration, détail par type de question, respect de l'accès).

Configurations comparées : `texte` (recherche texte seule, photo ignorée) et `texte_images` (texte + images + photo, fusion RRF).

---

## Structure du dépôt

```
.
├── README.md, requirements.txt, docker-compose.yml, .env.example, .gitignore
├── config/utilisateurs.yaml     utilisateurs fictifs et groupes d'accès
├── src/
│   ├── config.py                réglages lus dans .env
│   ├── ingestion/               extraction PyMuPDF, OCR, découpage, métadonnées
│   ├── indexation/              encodeurs (BGE-M3, CLIP) et Qdrant
│   ├── recherche/               recherche multimodale, fusion RRF, API FastAPI
│   └── acces/                   contrôle d'accès par groupe
├── app/                         page de test Streamlit
├── scripts/                     ingest.py, evaluer_recherche.py, benchmarks, vérification
├── tests/                       tests automatiques (pytest)
├── eval/                        questions_test.csv, photos de test, benchmark_outils.csv
├── docs/                        rapports, diagrammes, veille
├── corpus/                      42 documents, inventaire.csv, prompts_corpus.md
└── tools/generation_corpus/     scripts de génération du corpus (livrable 1)
```

Aucun secret n'est versionné : les mots de passe sont dans `.env` (ignoré par Git), seul `.env.example` est commité.
