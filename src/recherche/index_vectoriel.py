"""Accès aux index vectoriels avec FILTRE PAR GROUPE intégré à la requête.

- IndexQdrant  : production (collections maintidoc_textes / maintidoc_images).
- IndexMemoire : même comportement en mémoire (numpy), pour les tests automatiques rapides.

Dans les deux cas, les éléments non autorisés sont exclus AVANT le classement : ils ne sont
jamais candidats, donc jamais renvoyés, quel que soit k et quelle que soit la question.
"""
from __future__ import annotations

from typing import Protocol

import numpy as np


class IndexVectoriel(Protocol):
    def chercher(self, vecteur: list[float], groupes: tuple[str, ...], k: int) -> list[tuple[dict, float]]: ...


class IndexQdrant:
    def __init__(self, client, collection: str):
        self.client = client
        self.collection = collection

    @staticmethod
    def filtre_groupes(groupes: tuple[str, ...]):
        from qdrant_client import models
        if not groupes:
            raise ValueError("aucun groupe : recherche interdite")
        return models.Filter(must=[models.FieldCondition(key="groupes_acces", match=models.MatchAny(any=list(groupes)))])

    def chercher(self, vecteur, groupes, k):
        reponse = self.client.query_points(self.collection, query=vecteur, query_filter=self.filtre_groupes(groupes),
                                           limit=k, with_payload=True)
        return [(p.payload, float(p.score)) for p in reponse.points]


class IndexMemoire:
    def __init__(self, payloads: list[dict], vecteurs: list[list[float]]):
        self.payloads = payloads
        self.vecteurs = np.asarray(vecteurs, dtype=float)
        self.requetes_recues: list[tuple[str, ...]] = []      # pour vérifier le filtrage dans les tests

    def chercher(self, vecteur, groupes, k):
        if not groupes:
            raise ValueError("aucun groupe : recherche interdite")
        self.requetes_recues.append(tuple(groupes))
        autorises = [i for i, p in enumerate(self.payloads) if set(p["groupes_acces"]) & set(groupes)]
        if not autorises:
            return []
        scores = self.vecteurs[autorises] @ np.asarray(vecteur, dtype=float)
        ordre = np.argsort(-scores)[:k]
        return [(self.payloads[autorises[i]], float(scores[i])) for i in ordre]
