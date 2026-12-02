"""Construction du moteur de recherche de production (Qdrant + BGE-M3 + encodeur texte-image).
Utilisé par l'API, la commande scripts/rechercher.py et l'évaluation : même assemblage partout."""
from __future__ import annotations

from src.acces.controle import Annuaire
from src.config import REGLAGES as R
from src.recherche.moteur import MoteurRecherche


def construire_moteur(clip_model: str | None = None) -> MoteurRecherche:
    from src.indexation.encodeurs import EncodeurTexteBGE, charger_encodeur_image
    from src.indexation.qdrant_store import connecter
    from src.recherche.index_vectoriel import IndexQdrant

    client = connecter(R.qdrant_url)
    clip = clip_model or R.clip_model
    for collection, modele in ((R.collection_textes, R.text_model), (R.collection_images, clip)):
        if not client.collection_exists(collection):
            raise RuntimeError(f"Collection {collection} absente : lancer python scripts/index.py")
        # Garde-fou : tous les encodeurs d'images font 512 dimensions, donc un CLIP_MODEL différent de celui
        # de l'indexation ne provoquerait aucune erreur, seulement des résultats absurdes. On compare au payload.
        points, _ = client.scroll(collection, limit=1, with_payload=["modele"])
        modele_index = points[0].payload.get("modele") if points else None
        if modele_index and modele_index != modele:
            raise RuntimeError(f"{collection} a été indexée avec {modele_index}, mais .env indique {modele} : "
                               "corriger .env ou relancer python scripts/index.py")
    return MoteurRecherche(Annuaire(R.utilisateurs), EncodeurTexteBGE(R.text_model),
                           charger_encodeur_image(clip),
                           IndexQdrant(client, R.collection_textes), IndexQdrant(client, R.collection_images))
