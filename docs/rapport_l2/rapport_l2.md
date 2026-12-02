# 1. Architecture réalisée et écarts par rapport au livrable 1

Le livrable 2 couvre les blocs **8 (ingestion)**, **5 (recherche documentaire)** et une première version du bloc **2 (API, avec les points de contrôle PC1, PC2 et PC3)** de l'architecture du livrable 1. Il ajoute une page de test Streamlit. Tout tourne sur nos PC, sur processeur seul, avec Docker Compose pour les trois services de stockage.

[[FIGURE_PIPELINE]]

Le même assemblage (`src/recherche/fabrique.py`) sert à l'API, à la commande `scripts/rechercher.py` et au script d'évaluation. Les résultats mesurés sont donc ceux que voit l'utilisateur.

| Élément | Prévu au livrable 1 | Réalisé au livrable 2 | Justification |
|---|---|---|---|
| OCR | Tesseract `fra` contre PaddleOCR | Tesseract `fra` contre **EasyOCR** ; Tesseract retenu | EasyOCR repose sur PyTorch, déjà installé pour BGE-M3 et CLIP. PaddleOCR aurait ajouté un second framework (PaddlePaddle) à installer sous Windows. Le benchmark (§4.3) répond à notre question Q5 du livrable 1 |
| Découpage | non détaillé | découpage **selon la structure** (titres, tableaux, figures) avec un en-tête de contexte | Nos manuels sont organisés en sections et en tableaux numérotés. Le découpage en blocs fixes du TP coupait les tableaux (voir la veille, fiche 1) |
| Encodeur texte-image | « type CLIP multilingue » | OpenCLIP **xlm-roberta-base-ViT-B-32** (laion5b) | Meilleur des 3 encodeurs comparés sur nos 20 requêtes en français (§4.4) |
| Calcul des embeddings | Colab ou Kaggle si besoin | **sur processeur**, sur nos PC | 351 éléments seulement : l'index texte se construit en 4 minutes sans GPU. On garde Colab pour le modèle vision-langage (semaine 3) |
| MinIO | image Docker officielle | image `cgr.dev/chainguard/minio` | MinIO ne publie plus d'image Docker officielle depuis octobre 2025. L'image Chainguard est construite à partir du code source officiel de MinIO |
| Authentification (PC1) | utilisateurs et groupes en base | en-tête de démonstration `X-Utilisateur` et annuaire `config/utilisateurs.yaml` (4 utilisateurs fictifs) | Suffisant pour tester le filtrage. Une vraie authentification par jeton est prévue avec l'interface (semaine 4) |
| Reranker | prévu | pas encore | Prévu en semaine 5 (adaptation et comparaison), comme dans le planning |

**Points d'attention que nous avons ajoutés.**
- Chaque point de Qdrant enregistre le nom du modèle qui l'a encodé. Au démarrage, l'API vérifie que ce modèle est bien celui indiqué dans `.env`. Sans cette vérification, une erreur passerait inaperçue : nos trois encodeurs d'images produisent tous des vecteurs de 512 dimensions, donc une incohérence ne déclencherait aucune erreur et donnerait seulement des résultats absurdes.
- Aucun secret n'est commité : les mots de passe sont dans `.env`, exclu par `.gitignore`, et `docker-compose.yml` refuse de démarrer s'ils sont absents.

# 2. Résumé de la veille

La veille fait l'objet d'un document séparé (`L2_MaintiDoc_ELBELLAOUI-ELYOUNESSI_Veille.pdf`, 5 fiches, 7 sources dont 6 primaires). Nous l'avons menée **après** nos premières mesures, pour confronter chaque pratique à nos résultats. Les principales décisions :

- **Découpage selon la structure, avec contexte : appliqué.** Anthropic montre qu'ajouter devant chaque passage un court contexte réduit les échecs de recherche [S1]. Nous en appliquons une forme simple et gratuite, l'en-tête « titre | section | page ». La génération de ce contexte par un LLM est écartée : elle coûte un appel au modèle par passage, pour un corpus dont les sections sont déjà titrées.
- **Fusion RRF : appliquée** [S3]. La veille et nos mesures montrent sa limite : toutes les listes ont le même poids. Le RRF pondéré, et l'appel à la liste image seulement quand l'intention est visuelle, sont **reportés en semaine 3**.
- **Recherche hybride dense et lexicale : reportée en semaine 5.** BGE-M3 sait produire des vecteurs creux [S2]. Nous la testerons avec le reranker, sur des questions plus difficiles que les codes d'alarme, que la recherche dense trouve déjà.
- **Encodeur texte-image multilingue : appliqué.** La recherche directe sur l'image de la page (ColPali [S6]) est **écartée** : nous n'avons pas de GPU local et son index multi-vecteurs sort de notre architecture. Nous retenons tout de même son constat : la qualité de l'ingestion compte plus que le choix du modèle d'embedding.
- **Filtre d'accès dans la requête Qdrant, index de payload créés avant l'ingestion, défense en profondeur dans l'API : appliqués** [S4], [S5], [S7].
- **Seuil de pertinence et abstention : reportés en semaine 3.** C'est un constat interne : une question hors corpus (le budget) renvoie quand même des documents sans rapport.

# 3. Choix d'ingestion

## 3.1 Chaîne de traitement

La commande `python scripts/ingest.py --corpus corpus/` traite les 42 documents en **68,5 s** pour l'extraction et **13,5 s** pour le stockage. Elle produit **351 éléments** : 115 pages, 107 passages, 95 tableaux, 28 figures et 6 photos. Parmi eux, 234 sont indexés en texte et 44 en image.

| Cas | Traitement |
|---|---|
| PDF texte (32 docs) | PyMuPDF : texte par blocs avec la police, pour détecter les titres. Tableaux extraits avec `find_tables()` et convertis en Markdown ; les grands tableaux sont coupés en parties de 6 lignes, avec l'en-tête répété. Figures recadrées **avec leur légende** (150 dpi). Rendu de chaque page (110 dpi) pour l'affichage des sources |
| PDF scannés (4 docs, 10 pages) | Page rendue à 200 dpi, puis OCR Tesseract `fra`. Les lignes répétées d'une page à l'autre (en-têtes, pieds, « Page X/Y ») sont retirées. La confiance OCR est conservée dans les métadonnées |
| Photos (6) | L'image est indexée en image. Sa description d'inventaire est indexée en texte (`source_texte = inventaire`) |

**Découpage.** On coupe aux titres de section et entre paragraphes. La cible est d'environ 900 caractères, avec un maximum de 1 400. Il n'y a pas de chevauchement. En revanche, le texte encodé (`texte_index`) commence par un **en-tête de contexte** « titre du document | section | page ». Le texte affiché (`texte`) reste le texte d'origine.

**Légendes.** Au départ, un tableau pouvait « prendre » la légende d'une figure voisine (cas de la planche 1). Nous utilisons maintenant une expression régulière par type : une légende « Tableau/Table » ne peut être rattachée qu'à un tableau, et une légende « Figure/Schéma/Planche » qu'à une image. Résultat : plus aucune figure sans légende.

**Contrôle.** `scripts/verifier_ingestion.py` compare les éléments extraits à la colonne `elements_visuels` de l'inventaire. **85 éléments visuels sur 88 sont retrouvés.** Les 3 manquants sont tous dans des documents scannés : le tableau 1 de la checklist, et le schéma 1 des deux procédures de vidange v1. L'OCR ne rend pas la structure d'un tableau ou d'un schéma : ces pages restent trouvables par leur texte OCR et par l'image de la page entière.

## 3.2 Métadonnées

Les métadonnées viennent **toujours de `corpus/inventaire.csv`**, jamais du texte du document. C'est essentiel pour les groupes d'accès : un document piégé ne doit pas pouvoir déclarer lui-même ses droits. L'inventaire est contrôlé à la lecture : un groupe vide ou un identifiant en double arrêtent l'ingestion. Chaque élément reçoit un identifiant lisible et stable, `document#pNN#typeNN`. Dans Qdrant, l'identifiant du point est un UUID5 dérivé de cet identifiant : une réindexation remplace donc les points au lieu de les dupliquer. Les originaux, les rendus de pages et les images sont déposés dans MinIO (42 originaux, 149 images). Les métadonnées sont aussi écrites dans PostgreSQL (tables `documents` et `elements`).

## 3.3 Exemple d'élément indexé

Première partie du tableau 8.1 (codes d'alarme) du manuel CP-50, page 9. Charge utile Qdrant (extrait) :

```json
{
  "element_id": "manuel_pompe_cp50#p09#tableau01",
  "document_id": "manuel_pompe_cp50",   "version": "v2.1 (2025-03)",   "page": 9,
  "type_element": "tableau",            "numero_element": "Tableau 8.1 (partie 1/2)",
  "section": "8. Codes d'alarme",
  "equipement_id": ["POMPE-A-01", "POMPE-A-02"],   "famille": "pompes",
  "groupes_acces": ["techniciens_pompes", "responsables"],
  "titre_document": "Manuel d'utilisation et de maintenance – pompe centrifuge MD-Pompes CP-50",
  "langue": "fr",   "usage_test": "normal",   "source_texte": "natif",   "confiance_ocr": null,
  "texte": "Tableau 8.1 – Codes d'alarme de l'armoire pompes\n| Code | Libellé | Condition | Voyant | Réaction | Action recommandée |\n|---|---|---|---|---|---|\n| P-10 | Surintensité moteur | I > 1,15 × In pendant 5 s | H3 rouge | Arrêt | … |\n| P-21 | Température palier élevée (préalarme) | T palier ≥ 80 °C | H2 orange fixe | Aucune | … |\n…",
  "page_objet_minio": "pages/manuel_pompe_cp50/p009.png",
  "bbox": [ … ],   "modele": "BAAI/bge-m3"
}
```

Le texte encodé par BGE-M3 est le même tableau, précédé de l'en-tête `Manuel d'utilisation et de maintenance – pompe centrifuge MD-Pompes CP-50 | 8. Codes d'alarme | page 9`. C'est cet élément qui répond à la question Q01 (« Que signifie le code P-21 ? »), avec une citation au niveau de la page et du tableau.

# 4. Indexation, recherche et benchmarks

## 4.1 Deux index Qdrant

| Collection | Modèle | Dim. | Contenu | Vecteurs | Construction |
|---|---|---|---|---|---|
| `maintidoc_textes` | `BAAI/bge-m3` (imposé) | 1024 | passages, tableaux, textes OCR, légendes, descriptions de photos | 234 | 248,6 s, dont 96,8 s de chargement (premier téléchargement de 2,27 Go inclus) ; pic 2 148 Mo |
| `maintidoc_images` | OpenCLIP xlm-roberta-base-ViT-B-32 | 512 | figures, schémas, photos, pages scannées | 44 | 4,9 s + 11 s de chargement ; pic 3 621 Mo* |

\* Le pic inclut la mémoire encore occupée par BGE-M3, car les deux index sont construits dans le même processus.

Les deux collections utilisent la distance cosinus. Elles ont des index de payload sur `groupes_acces`, `document_id`, `type_element` et `famille`. Ces index sont **créés avant l'insertion des points**, comme le recommande la documentation de Qdrant [S5].

## 4.2 Recherche multimodale et fusion

Une requête produit jusqu'à trois listes de 20 candidats, **toutes filtrées par les groupes de l'utilisateur** :

1. **texte → texte** : la question est encodée par BGE-M3 et cherchée dans `maintidoc_textes` ;
2. **texte → images** : la question est encodée par l'encodeur texte de CLIP et cherchée dans `maintidoc_images` (recherche visuelle) ;
3. **photo → images** : si une photo est fournie, elle est encodée par l'encodeur image de CLIP et cherchée dans `maintidoc_images`.

Les listes sont fusionnées par **Reciprocal Rank Fusion** : score(d) = Σ 1 / (60 + rang de d dans chaque liste). Si un même élément apparaît dans plusieurs listes, ses contributions s'additionnent. RRF n'utilise que les rangs : on évite ainsi de comparer des cosinus BGE-M3 et CLIP, qui n'ont pas la même échelle. Le top 5 est renvoyé avec, pour chaque résultat, son rang et son cosinus dans chaque liste (affichés dans Streamlit). La configuration `texte` n'utilise que la liste 1. La configuration `texte_images` utilise les trois. Une requête prend entre 1,1 et 2,6 s une fois les modèles chargés (1,3 s en ligne de commande, 1,1 à 2,6 s dans l'interface, la première requête étant la plus lente).

## 4.3 Benchmark OCR (4 documents scannés, 10 pages de référence transcrites à la main)

| Option | CER | WER | Valeurs clés trouvées | Temps (10 pages) | Mémoire (pic) | Licence | Décision |
|---|---|---|---|---|---|---|---|
| **Tesseract 5 `fra`** | **8,9 %** | **20,7 %** | **20/20** | **26,9 s** (2,7 s/page) | **390 Mo** | Apache-2.0 | **Retenu** |
| EasyOCR `fr` | 28,2 % | 42,6 % | 18/20 | 277,5 s (27,8 s/page) | 3 765 Mo | Apache-2.0 | Écarté |

Tesseract est meilleur sur tous les critères. Sa pire page est la page 1 de la checklist (CER 0,196). Ce chiffre est pessimiste : Tesseract lit aussi le texte des schémas, absent de notre transcription de référence, et ces mots supplémentaires comptent comme des erreurs. La pire page d'EasyOCR est la page 2 de la vidange VS-37 v1 (CER 0,595, confiance 0,56). Pour être juste avec EasyOCR, il faut préciser une limite : c'est notre code qui reconstruit l'ordre de lecture à partir de ses boîtes, et cette étape pénalise sans doute ses résultats.

## 4.4 Benchmark des encodeurs texte-image (20 requêtes en français, 44 images)

| Option | Recall@5 | MRR@10 | Temps* | Mémoire (pic) | Licence | Décision |
|---|---|---|---|---|---|---|
| **OpenCLIP xlm-roberta-base-ViT-B-32 (laion5b)** | **90 %** (18/20) | **0,72** | 126,6 s | 3 422 Mo | MIT | **Retenu** |
| OpenCLIP ViT-B-32 laion2b (celui du TP) | 70 % (14/20) | 0,58 | 54,2 s | 1 435 Mo | MIT | Écarté |
| sentence-transformers clip-ViT-B-32-multilingual-v1 | 65 % (13/20) | 0,48 | 170,9 s | 1 006 Mo | Apache-2.0 | Écarté |

\* Temps du premier lancement : chargement du modèle, téléchargement inclus, plus l'encodage des 44 images et des 20 requêtes. Seule la comparaison de qualité est donc vraiment équitable.

L'écart vient de la langue. Le CLIP du TP est entraîné sur des légendes anglaises : il classe « manomètre » (B10) au rang 9 et B01 au rang 10, alors que xlm-roberta les place au rang 1. Le modèle multilingue de sentence-transformers fait moins bien que le CLIP anglais. Notre **hypothèse**, non vérifiée, est qu'il est obtenu par distillation : son encodeur texte imite celui du CLIP anglais et hérite donc de ses limites sur les images techniques. xlm-roberta échoue sur B20 (« étoile-triangle »), un terme d'électrotechnique trop spécialisé, et place B17 au rang 9. Nous acceptons son coût en mémoire (3,4 Go), qui reste compatible avec nos 16 Go.

# 5. Contrôle d'accès

**Principe : trois niveaux.**
1. **Dans la requête (PC2).** Les groupes de l'utilisateur sont lus dans l'annuaire, jamais dans la question. Ils sont passés à Qdrant sous forme d'un filtre `MatchAny` sur `groupes_acces`, **dans la requête vectorielle elle-même**. Le filtre agit donc avant le classement : un document interdit n'occupe jamais une place du top k.
2. **Dans l'API.** Chaque résultat est revérifié avant d'être renvoyé (défense en profondeur).
3. **À l'ouverture (PC3).** L'ouverture d'une page ou d'une image est contrôlée à partir de PostgreSQL. Un refus renvoie **403**, sans aucun contenu, et la tentative est **journalisée** dans la table `journal_acces`. Une identité absente ou inconnue renvoie **401**.

**Tests automatiques : 30 tests, 30 réussis** (`pytest tests/`).

| Fichier | Ce qui est testé |
|---|---|
| `test_acces.py` (16 cas) | Pour chaque utilisateur et chaque document interdit, on pose une question qui reprend le **titre exact** du document : il n'apparaît jamais, en texte, en texte + images ou avec photo. On vérifie aussi : une photo d'un document interdit ne contourne pas le filtre ; le filtre est transmis à chaque index avant le classement ; les 3 documents réservés aux responsables ne sont visibles que d'eux ; les identités inconnues sont refusées ; la fusion RRF est correcte |
| `test_api_acces.py` | 403 sur une image ou une page interdite ; 200 sur une ressource autorisée ; 401 sans identité ; recherche par l'API qui cible un document interdit ; recherche avec photo |
| `test_acces_qdrant.py` | Les mêmes tests de non-fuite, rejoués avec un **vrai filtre Qdrant** (mode mémoire) ; refus d'une recherche sans groupe |

**Les tests détectent-ils vraiment une fuite ?** Pour le vérifier, nous avons fait un **test de mutation** : on supprime volontairement le filtre, puis on relance les tests. **10 tests sur 16 échouent.** Les 6 qui passent encore ne dépendent pas du filtre : la fusion RRF, les 4 identités inconnues, et le responsable, qui a de toute façon accès à tout. Sur les questions d'évaluation Q18 et Q19, l'accès est respecté dans les deux configurations (2/2).

# 6. Résultats de l'évaluation

## 6.1 Jeu de test

Le jeu de test compte **20 questions**, rédigées par l'équipe avec les éléments attendus (document et page) :
- 9 questions texte (dont Q20, posée par un responsable) ;
- 7 questions avec photo ;
- 2 questions sur des versions contradictoires (v1/v2) ;
- 2 questions ambiguës (voyant orange, utilisateur polyvalent) ;
- 2 questions d'accès refusé.

Les 7 photos de requête sont **différentes** des photos du corpus : autre prise de vue, autre équipement ou autre alarme. La recherche par photo ne peut donc pas retrouver simplement sa propre copie. Recall@5 et MRR@10 sont calculés sur les 18 questions qui ont une réponse autorisée.

## 6.2 Comparaison des deux configurations

| Mesure | Texte seul | Texte + images (RRF) |
|---|---|---|
| **Recall@5** | **94,4 %** (17/18) | **94,4 %** (17/18) |
| **MRR@10** | **0,831** | 0,727 |
| Accès respecté (Q18, Q19) | 2/2 | 2/2 |
| Recall@5 : questions texte (8) | 87,5 % | 100 % |
| Recall@5 : questions photo (7) | 100 % | 100 % |
| Recall@5 : contradictoires (2) | 100 % | 50 % |
| Recall@5 : ambiguës (2) | 100 % | 100 % |

Rang du premier bon résultat, quand il n'est pas 1 dans les deux configurations :

| Question | Texte | Texte + images | Question | Texte | Texte + images |
|---|---|---|---|---|---|
| Q01 code P-21 | 1 | 3 | Q10 voyant orange fixe | 2 | 2 |
| Q02 photo voyant | 1 | 2 | Q12 courbe de performance | **8** | **1** |
| Q04 vidange VS-37 | 3 | **6** | Q14 alarme A-12 historique | 2 | 4 |
| Q05 photo contrôleur | 1 | 2 | Q17 seuil de vibrations | 2 | 3 |
| Q07 photo plaque | 1 | 2 | | | |

**Lecture.** Le Recall@5 est identique, mais les deux configurations ne ratent pas la même question. Les images aident pour les questions à intention visuelle (Q12). Pour les autres, elles font souvent descendre la bonne réponse : le MRR baisse de 0,10.

## 6.3 Analyse des échecs

- **Q12 en texte seul (rang 8) : « Montre-moi la courbe de performance de la pompe CP-50 ».** Le top 5 ne contient que les tableaux de caractéristiques de la page 3 du manuel. La figure s'appelle « Courbes caractéristiques HMT… » : c'est un **décalage de vocabulaire** entre la question (« performance ») et la légende (« caractéristiques »). En texte + images, la recherche visuelle trouve la figure au rang 1. C'est exactement le cas où l'index image est utile.
- **Q04 en texte + images (rang 6) : « Tous les combien d'heures faut-il vidanger l'huile du VS-37 ? »**. Trois figures remontent devant la réponse : l'emplacement du filtre à huile (v2 p.2), les codes d'alarme et le manuel VS-37 p.7. Elles sont proches visuellement du mot « huile », mais ne donnent pas l'intervalle de vidange. Avec RRF, la liste image pèse autant que la liste texte, même quand la question n'a rien de visuel. Nous avons aussi trouvé un **défaut d'annotation** : la page 3 de la v2 (« Prochaine vidange : dans 4000 h ») répond aussi à la question. Elle arrive au rang 2 en texte et au rang 4 en texte + images, mais elle ne figurait pas parmi les éléments attendus. Nous corrigerons l'annotation en semaine 5 sans changer les résultats de ce livrable.
- **Q01 (rang 3) et Q14 (rang 4) en texte + images.** La photo du panneau, pompe pour Q01 et compresseur pour Q14, passe en tête. Elle est indexée deux fois : en texte, par sa description d'inventaire qui contient le code, et en image. Ses deux contributions s'additionnent dans RRF. Plus largement, **une photo entre dans le top 5 pour environ 12 questions sur 20** en texte + images.

**Pistes, dans l'ordre de priorité.**
1. RRF pondéré, ou liste image utilisée seulement si une photo est fournie ou si la question a une intention visuelle (« montre-moi », « schéma », « courbe ») : semaine 3.
2. Ne plus indexer la description d'inventaire des photos dans l'index texte, ou la pénaliser : semaine 3.
3. Seuil de pertinence et abstention : la question hors corpus « budget » renvoie des documents sans rapport, avec des scores RRF d'environ 0,016 (semaine 3).
4. Ajouter des questions avec **photo seule**, sans texte : nos questions photo actuelles atteignent 100 % même en texte seul, donc elles ne mesurent pas vraiment l'apport de l'image (semaine 5).

# 7. Captures d'écran

[[CAPTURES]]

**Ce que montrent ces captures.**
- **Recherche texte (figure 2).** La photo du panneau POMPE-A-01 arrive en tête : sa description d'inventaire contient « P-21 » et « H2 orange fixe » (cos 0,550, rang 1 en texte). La figure 7.1 du manuel CP-50 suit. C'est l'effet décrit en §6.3 : la description d'une photo concurrence les passages du manuel dans l'index texte.
- **Recherche avec photo (figure 5).** La liste photo → images retrouve bien la photo du **même panneau** au rang 1 (cos 0,933), alors que la photo envoyée est une autre prise de vue. Pourtant, après fusion, ce résultat n'est que 3e : il n'est qu'au rang 19 dans la liste texte, car la question « Que signifie ce voyant ? » est trop vague. C'est la limite de RRF à poids égaux, que nous traiterons en semaine 3 (pondération quand une photo est fournie).
- **Accès (figures 3 et 4).** Les deux captures montrent le contrôle à l'ouverture (PC3) : même document, même page, résultat opposé selon le groupe de l'utilisateur.

# 8. Difficultés rencontrées et répartition du travail

## 8.1 Difficultés

| Difficulté | Solution |
|---|---|
| L'image Docker officielle de MinIO n'est plus publiée (octobre 2025) | Image Chainguard construite à partir du code source de MinIO, même service et même API |
| Un tableau pouvait prendre la légende d'une figure voisine | Expression régulière de légende propre à chaque type ; 0 figure sans légende |
| Les en-têtes et pieds de page des scans polluaient les passages OCR | Suppression des lignes répétées sur plusieurs pages et des « Page X/Y » |
| Le contrôle de l'ingestion comptait « Table 1 » ≠ « Tableau 1 » sur les documents en anglais | Normalisation des libellés avant comparaison |
| Changer de `CLIP_MODEL` sans réindexer ne provoque aucune erreur, puisque tous les encodeurs font 512 dimensions | Le nom du modèle est stocké dans chaque point, et l'API vérifie la cohérence au démarrage |
| Les temps du benchmark des encodeurs incluent le premier téléchargement des modèles | Signalé dans les tableaux. Une nouvelle mesure, modèles en cache, est prévue en semaine 6 avec les mesures de latence |
| Pas de GPU : chargement de BGE-M3 et OCR lents | Mesures dans des processus séparés ; Tesseract, 10 fois plus rapide qu'EasyOCR, est retenu ; tout le livrable tient sur processeur |

## 8.2 Répartition du travail

| Membre | Contribution au livrable 2 |
|---|---|
| **Amr EL BELLAOUI** | Docker Compose et gestion des secrets ; ingestion (PyMuPDF, OCR, découpage, stockage) ; index Qdrant ; recherche multimodale et RRF ; API FastAPI et page Streamlit ; contrôle d'accès et tests |
| **Soulaimane ELYOUNESSI** | Benchmarks OCR et encodeurs (références OCR, requêtes B01–B20) ; préparation du modèle vision-langage sur Colab pour la semaine 3 ; relecture des tests d'accès et test de mutation |
| **En commun** | 20 questions d'évaluation et 7 photos de requête ; analyse des échecs ; veille (chaque membre a vérifié une partie des sources, voir `sources_veille.csv`) ; rapport |

Un assistant IA (Claude) a servi à écrire une partie du code, à proposer des pistes de veille et à mettre en forme ce rapport. Nous avons exécuté chaque commande, mesuré chaque résultat et relu chaque source nous-mêmes. Les chiffres de ce rapport viennent de nos propres exécutions (fichiers dans `eval/` du dépôt, tag `v0.2-L2`).

**Sources citées** (détail dans le document de veille) : [S1] Anthropic, *Introducing Contextual Retrieval*, 2024 · [S2] Chen et al., *BGE M3-Embedding*, arXiv:2402.03216, 2024 · [S3] Cormack et al., *Reciprocal Rank Fusion…*, SIGIR 2009 · [S4], [S5] documentation Qdrant (filtrage, index de payload) · [S6] Faysse et al., *ColPali*, ICLR 2025 · [S7] OWASP, *LLM08:2025 Vector and Embedding Weaknesses*.
