# Veille sur les bonnes pratiques RAG multimodal – MaintiDoc

## 1. Méthode

**Questions de départ.** Nous sommes partis des choix déjà faits dans le code du livrable 2 et des échecs observés pendant l'évaluation. Cinq questions guident la veille :

1. Comment découper des manuels techniques qui contiennent des sections numérotées, des tableaux et des figures ?
2. Faut-il ajouter une recherche par mots-clés aux embeddings ? Comment fusionner plusieurs listes de résultats ?
3. Pour les figures et les photos : un encodeur texte-image suffit-il, ou faut-il chercher directement sur l'image de la page ?
4. Où appliquer le filtre d'accès pour qu'aucun document interdit ne remonte ?
5. Comment mesurer la qualité de la recherche avec un petit jeu de test ?

**Outils.** Nous avons utilisé un moteur de recherche web, la documentation officielle des outils (Qdrant), arXiv pour les articles et un assistant IA (Claude). L'assistant a proposé des pistes et des liens. Chaque source retenue a ensuite été ouverte et lue par un membre de l'équipe (colonne `verifie_par` de `sources_veille.csv`). Les sources secondaires (blogs, tutoriels) ont servi à trouver les sources primaires, mais elles ne sont pas citées.

**Période.** Semaine du 23 novembre 2026, après les mesures du livrable 2. Nous pouvions donc confronter chaque pratique à nos propres résultats.

**Critères.** Les sources sont primaires (article, documentation officielle, rapport technique) et datent de 2023 ou après. Une seule exception : l'article fondateur sur RRF (2009), que nous gardons parce que notre fusion en applique exactement la formule.

## 2. Fiches thématiques

### Fiche 1 – Découpage des documents

**Problème.** Un passage coupé au hasard perd son contexte. Par exemple, une ligne « 4,5 bar » ne dit pas de quelle pompe ni de quelle section elle vient. L'embedding de ce passage est alors pauvre, et la citation est imprécise.

**Approches courantes.**
- Blocs de taille fixe avec chevauchement : c'est l'approche du TP RAG.
- Découpage selon la structure (titres, tableaux, figures).
- Ajout d'un contexte au passage avant l'encodage. Anthropic propose d'ajouter devant chaque passage un court texte de contexte propre à ce passage, avant le calcul de l'embedding et avant l'index BM25 [S1]. Ce contexte fait en général 50 à 100 tokens et il est généré par un LLM [S1]. Sur leurs jeux de test, ce contexte seul réduit de 35 % le taux d'échec de recherche dans les 20 premiers passages [S1].

**Avantages et limites.**
- Taille fixe : simple et prévisible, mais coupe les tableaux et mélange les sections.
- Structure : passages cohérents et citables, mais dépend de la qualité de l'extraction. Sur les pages scannées, l'OCR ne restitue pas les titres de façon fiable.
- Contexte généré par un LLM : gain mesuré par [S1], mais il faut un appel au modèle par passage.

**Ce que nous retenons.** Le découpage par structure est appliqué. Nos manuels sont organisés en sections et en tableaux numérotés. Les tableaux sont gardés entiers, ou coupés par blocs de 6 lignes avec l'en-tête répété. Nous appliquons aussi l'idée de [S1] sous une forme déterministe et gratuite : chaque passage indexé commence par l'en-tête « titre du document | section | page ». La génération du contexte par un LLM est écartée : elle coûte un appel au modèle par passage, sur Colab, pour un corpus court dont les sections sont déjà titrées. Nous ne mettons pas de chevauchement, car l'en-tête répète déjà le contexte utile. BGE-M3 accepte des entrées jusqu'à 8192 tokens [S2]. Nous limitons pourtant les passages à environ 900 caractères, pour que la citation désigne une zone précise de la page.

### Fiche 2 – Recherche hybride et fusion des résultats

**Problème.** Les embeddings captent le sens, mais ratent parfois un terme exact : un code d'alarme (« A-31 »), un repère (« P-21 ») ou une référence de pièce. À l'inverse, la recherche par mots-clés ne comprend pas les reformulations.

**Approches courantes.**
- Combiner un index dense et un index lexical (BM25 ou vecteurs creux). Selon [S1], l'ajout de BM25 aux embeddings contextualisés porte la réduction des échecs à 49 %, et à 67 % avec un reranker.
- BGE-M3 produit dans un même modèle trois types de représentations : dense, creuse (lexicale) et multi-vecteurs [S2].
- Pour fusionner les listes, la méthode la plus simple est le Reciprocal Rank Fusion (RRF). Cette méthode non supervisée fait mieux que chacun des systèmes combinés et que Condorcet Fuse sur des expériences TREC [S3]. Elle n'utilise que les rangs : il n'est donc pas nécessaire de rendre comparables des scores issus de modèles différents.

**Avantages et limites.**
- RRF : simple et sans entraînement. En revanche, chaque liste a le même poids : une liste peu pertinente peut faire descendre la bonne réponse.
- Recherche hybride : utile pour les codes, mais elle ajoute un index et un paramètre de fusion à régler.

**Ce que nous retenons.**
- RRF est appliqué (k = 60, 20 candidats par liste) pour fusionner trois listes : texte, images via une requête texte, images via une photo.
- Nos mesures montrent sa limite. En mode `texte_images`, le MRR@10 baisse de 0,831 à 0,727. Pour Q04, des figures sans rapport font passer la bonne réponse au rang 6. Le RRF pondéré, et la liste image utilisée seulement si une photo est fournie ou si la question a une intention visuelle, sont reportés à la semaine 3.
- La recherche hybride avec les vecteurs creux de BGE-M3 est reportée à la semaine 5, avec le reranker. Dans notre jeu de test, les codes d'alarme sont déjà trouvés par la recherche dense. L'hybride doit donc être mesuré sur des questions plus difficiles avant d'être ajouté.

### Fiche 3 – Recherche multimodale

**Problème.** Une partie de l'information est visuelle : vues éclatées, schémas électriques, courbes, photos de panneaux. Le technicien peut aussi poser sa question avec une photo.

**Approches courantes.**
1. Encoder les images et le texte dans un même espace, avec un modèle de type CLIP.
2. Décrire chaque image en texte avec un modèle vision-langage, puis indexer cette description.
3. Chercher directement sur l'image de la page entière. ColPali encode les images des pages avec un modèle vision-langage et compare la requête par interaction tardive (multi-vecteurs) [S6]. Les auteurs observent que les systèmes classiques reposent sur une chaîne d'extraction longue et fragile, qui exploite mal les indices visuels [S6]. Ils créent aussi le benchmark ViDoRe pour évaluer ces cas [S6].

**Avantages et limites.**
- CLIP : léger et utilisable sur CPU, mais il lit mal les petits textes et les schémas.
- Description par un VLM : bonne pour le texte, mais il faut un VLM au moment de l'ingestion.
- Approche page entière [S6] : la plus performante sur les documents riches visuellement, mais elle demande un modèle vision-langage et des index multi-vecteurs plus lourds.

**Ce que nous retenons.**
- L'approche 1 est appliquée, avec OpenCLIP `xlm-roberta-base-ViT-B-32` (multilingue, licence MIT). Nous l'avons choisi sur mesure : Recall@5 de 90 %, contre 70 % pour le CLIP anglais du TP, sur 20 requêtes françaises. Les figures sont découpées avec leur légende, ce qui garde un lien avec le texte.
- La description des images par le VLM est reportée à la semaine 3, quand le VLM sera disponible.
- ColPali est écarté pour ce livrable : nous travaillons sans GPU local, et un index multi-vecteurs ne rentre pas dans notre architecture Qdrant actuelle. Nous retenons tout de même son constat [S6] : la qualité de l'ingestion compte plus que le choix du modèle d'embedding. C'est cohérent avec nos échecs, qui viennent surtout des pages scannées.

### Fiche 4 – Métadonnées et contrôle d'accès

**Problème.** Si plusieurs groupes partagent la même base vectorielle, un passage d'un document interdit peut remonter dans les résultats, puis dans la réponse. L'OWASP classe ce risque dans LLM08:2025 « Vector and Embedding Weaknesses ». Il parle d'un risque de fuite de contexte entre utilisateurs qui partagent une même base vectorielle [S7]. L'OWASP recommande un contrôle d'accès fin, une base vectorielle « consciente des permissions » et un cloisonnement logique des données par groupe [S7].

**Approches courantes.**
- **Post-filtrage** : on cherche, puis on retire les résultats interdits. Le risque est de renvoyer moins de k résultats, ou de renvoyer des résultats interdits si on oublie le filtre.
- **Filtrage dans la requête vectorielle.** Qdrant applique le filtre pendant le parcours du graphe HNSW. Pour cela, il ajoute des liens supplémentaires entre les points qui partagent une valeur d'un champ indexé [S4]. Les index de payload servent aussi au planificateur de requêtes : il estime combien de points passent le filtre, puis choisit sa stratégie [S4]. La documentation recommande de créer ces index avant l'ingestion, car les liens filtrables ne sont ajoutés que pour les champs déjà indexés au moment où le graphe est construit [S5].
- **Collections séparées par groupe** : l'isolation est forte, mais les documents partagés entre plusieurs groupes sont dupliqués.

**Ce que nous retenons.**
- Appliqué : un filtre `MatchAny` sur `groupes_acces` est passé à Qdrant dans la requête, donc avant le classement.
- Appliqué : les index de payload (`groupes_acces`, `document_id`, `type_element`, `famille`) sont créés juste après la collection et avant l'insertion des points (`recreer_collection` dans `qdrant_store.py`), comme le demande [S5].
- Appliqué : une défense en profondeur. L'API revérifie chaque résultat et chaque ouverture de page (erreur 403 journalisée dans PostgreSQL). Les groupes viennent toujours de `inventaire.csv`, jamais du texte du document.
- Le test de mutation montre que la défense tient : si l'on supprime le filtre, 10 tests sur 16 échouent.

### Fiche 5 – Évaluation de la recherche

**Problème.** Sans mesure, on ne peut ni comparer deux configurations ni savoir si une modification améliore le système.

**Approches courantes.**
- Mesures de rang sur un jeu de questions annoté : Recall@k et MRR. [S1] mesure, par exemple, le taux d'échec dans les 20 premiers passages.
- Des benchmarks spécialisés, comme ViDoRe pour les documents visuels [S6]. Selon ses auteurs, on ne doit pas évaluer un système documentaire seulement sur les capacités du modèle d'embedding texte [S6].
- Pour les réponses générées : mesures de fidélité et vérification des citations (pas encore utile au livrable 2).

**Avantages et limites.** Nos 20 questions donnent des tendances, mais une question représente 5,6 points de Recall@5. Il faut donc analyser chaque échec plutôt que comparer des moyennes très proches.

**Ce que nous retenons.**
- Appliqué : Recall@5 et MRR@10 sur 20 questions de 5 types (texte, photo, contradictoire, ambiguë, accès), avec un résultat pour chaque configuration. Nous avons aussi un benchmark séparé pour l'encodeur d'images (B01–B20) et pour l'OCR (CER et WER sur 10 pages de référence).
- Reporté à la semaine 5 : l'extension à environ 150 scénarios et des questions avec photo seule. Nos questions photo actuelles atteignent 100 % même en mode texte seul, donc elles ne testent pas vraiment l'image.
- Reporté à la semaine 3 : la vérification des citations des réponses générées.

## 3. Tableau de synthèse

| # | Bonne pratique | Sources | Décision | Justification pour MaintiDoc |
|---|---|---|---|---|
| 1 | Découper selon la structure (titres, tableaux, figures) plutôt qu'en blocs fixes | [S1] | **Appliquée** | Manuels en sections et tableaux numérotés ; tableaux par blocs de 6 lignes avec en-tête |
| 2 | Ajouter un contexte à chaque passage avant l'embedding | [S1] | **Appliquée** (forme déterministe) | En-tête « titre \| section \| page » dans `texte_index`, sans coût de génération |
| 3 | Générer ce contexte avec un LLM | [S1] | **Écartée** | Un appel au modèle par passage sur Colab ; les sections de notre corpus sont déjà titrées |
| 4 | Fusionner plusieurs listes par RRF | [S3] | **Appliquée** | Trois listes (texte, image par texte, image par photo), k = 60 |
| 5 | Pondérer la fusion, liste image seulement si l'intention est visuelle | [S3] | **Reportée (S3)** | MRR@10 de 0,831 à 0,727 en `texte_images` ; Q04 au rang 6 |
| 6 | Recherche hybride dense + lexicale (vecteurs creux BGE-M3) | [S1], [S2] | **Reportée (S5)** | Utile pour les codes d'alarme ; à mesurer avec le reranker |
| 7 | Encodeur texte-image multilingue pour les figures et les photos | [S6] | **Appliquée** | xlm-roberta ViT-B-32 : Recall@5 de 90 % contre 70 % pour le CLIP du TP |
| 8 | Recherche directe sur l'image de la page (ColPali) | [S6] | **Écartée** | Pas de GPU local ; index multi-vecteurs hors de l'architecture actuelle |
| 9 | Filtre d'accès dans la requête vectorielle, index de payload créés avant l'ingestion | [S4], [S5], [S7] | **Appliquée** | `MatchAny` sur `groupes_acces` ; 2/2 questions d'accès respectées ; mutation : 10/16 tests échouent |
| 10 | Défense en profondeur : revérification par l'API et journal des refus | [S7] | **Appliquée** | Erreur 403 et table `journal_acces` ; revérification de chaque résultat |
| 11 | Évaluer la recherche par Recall@k et MRR sur un jeu annoté | [S1], [S6] | **Appliquée** | 20 questions, deux configurations ; analyse de chaque échec |
| 12 | Seuil de pertinence et abstention si aucun passage n'est assez proche | – (constat interne) | **Reportée (S3)** | La question « budget » renvoie des documents sans rapport (score RRF d'environ 0,016) |

## 4. Sources

Liste détaillée (dates, liens, vérification) dans `sources_veille.csv`.

- **[S1]** Anthropic, *Introducing Contextual Retrieval*, rapport technique, septembre 2024. https://www.anthropic.com/news/contextual-retrieval
- **[S2]** J. Chen, S. Xiao, P. Zhang, K. Luo, D. Lian, Z. Liu (BAAI, USTC), *BGE M3-Embedding: Multi-Lingual, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation*, arXiv:2402.03216, février 2024. https://arxiv.org/abs/2402.03216
- **[S3]** G. V. Cormack, C. L. A. Clarke, S. Büttcher, *Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods*, SIGIR 2009, p. 758-759. https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf. **Texte fondateur**, gardé parce que notre fusion en applique la formule.
- **[S4]** Qdrant, *Filtering in Vector Search: When to Use What*, documentation officielle. https://qdrant.tech/documentation/search-design/vector-search-filtering/
- **[S5]** Qdrant, *Indexing* (index de payload), documentation officielle. https://qdrant.tech/documentation/manage-data/indexing/
- **[S6]** M. Faysse, H. Sibille, T. Wu, B. Omrani, G. Viaud, C. Hudelot, P. Colombo, *ColPali: Efficient Document Retrieval with Vision Language Models*, arXiv:2407.01449, juin 2024 (ICLR 2025). https://arxiv.org/abs/2407.01449
- **[S7]** OWASP GenAI Security Project, *LLM08:2025 Vector and Embedding Weaknesses*, OWASP Top 10 for LLM Applications 2025. https://genai.owasp.org/llmrisk/llm082025-vector-and-embedding-weaknesses/
