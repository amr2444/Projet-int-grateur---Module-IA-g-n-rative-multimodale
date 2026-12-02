"""Collections Qdrant : une pour le texte (BGE-M3), une pour les images (encodeur texte-image).

La charge utile (payload) de chaque point reprend les métadonnées de l'élément ; des index de
charge utile sur groupes_acces, document_id, type_element et famille rendent le filtrage
rapide. C'est ce filtre sur groupes_acces qui applique le contrôle d'accès AVANT la recherche.
"""
from __future__ import annotations

import uuid

from qdrant_client import QdrantClient, models

CHAMPS_INDEXES = ("groupes_acces", "document_id", "type_element", "famille")


def connecter(url: str) -> QdrantClient:
    if url == ":memory:":                         # tests automatiques : Qdrant local en mémoire
        return QdrantClient(location=":memory:")
    return QdrantClient(url=url, timeout=60)


def point_id(element_id: str) -> str:
    """Qdrant exige un entier ou un UUID : UUID déterministe dérivé de l'element_id."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "maintidoc:" + element_id))


def recreer_collection(client: QdrantClient, nom: str, dim: int) -> None:
    if client.collection_exists(nom):
        client.delete_collection(nom)
    client.create_collection(nom, vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE))
    for champ in CHAMPS_INDEXES:
        client.create_payload_index(nom, field_name=champ, field_schema=models.PayloadSchemaType.KEYWORD)


def inserer(client: QdrantClient, nom: str, payloads: list[dict], vecteurs: list[list[float]], lot: int = 64) -> None:
    if len(payloads) != len(vecteurs):
        raise ValueError("autant de vecteurs que d'éléments attendus")
    for i in range(0, len(payloads), lot):
        client.upsert(nom, points=[
            models.PointStruct(id=point_id(p["element_id"]), vector=v, payload=p)
            for p, v in zip(payloads[i:i + lot], vecteurs[i:i + lot])
        ])
