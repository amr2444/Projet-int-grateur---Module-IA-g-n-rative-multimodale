"""Recherche multimodale (livrable 2, partie 2.3).

Pour une question (texte, avec ou sans photo) :
  1. recherche textuelle   : question -> BGE-M3 -> index texte           (corpus autorisé)
  2. recherche visuelle    : question -> encodeur texte-image -> index images
  3. recherche par photo   : photo -> encodeur texte-image -> index images (figures similaires)
  4. fusion des listes par Reciprocal Rank Fusion (RRF), restitution des 5 meilleurs.

Deux configurations (comparées à l'évaluation) :
  "texte"         : liste 1 seule ;
  "texte_images"  : listes 1 + 2 (+ 3 si une photo est fournie), fusionnées par RRF.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from src.acces.controle import Annuaire, peut_voir

K_RRF = 60              # constante usuelle de RRF (Cormack et al., 2009)
CANDIDATS = 20          # résultats demandés à chaque liste avant fusion
CONFIGS = ("texte", "texte_images")


def fusion_rrf(listes: dict[str, list[tuple[dict, float]]], k_rrf: int = K_RRF) -> list[dict]:
    """score_RRF(élément) = somme sur les listes de 1 / (k_rrf + rang). Un élément présent dans
    plusieurs listes (ex. une figure trouvée par sa légende ET par son image) est renforcé."""
    fusion: dict[str, dict] = {}
    for nom_liste, resultats in listes.items():
        for rang, (payload, score) in enumerate(resultats, start=1):
            eid = payload["element_id"]
            entree = fusion.setdefault(eid, {"payload": payload, "score_rrf": 0.0, "listes": {}})
            entree["score_rrf"] += 1.0 / (k_rrf + rang)
            entree["listes"][nom_liste] = {"rang": rang, "score": round(score, 4)}
    return sorted(fusion.values(), key=lambda e: e["score_rrf"], reverse=True)


@dataclass
class Resultat:
    rang: int
    element_id: str
    document_id: str
    titre_document: str
    version: str
    page: int
    type_element: str
    numero_element: str
    extrait: str
    score: float                            # score RRF
    listes: dict = field(default_factory=dict)
    a_image: bool = False


class MoteurRecherche:
    def __init__(self, annuaire: Annuaire, encodeur_texte, encodeur_image, index_textes, index_images):
        self.annuaire = annuaire
        self.enc_texte = encodeur_texte          # .encoder(list[str])
        self.enc_image = encodeur_image          # .encoder_textes(list[str]) / .encoder_images(list[path])
        self.index_textes = index_textes
        self.index_images = index_images

    def rechercher(self, question: str, utilisateur_id: str, photo: str | Path | None = None,
                   config: str = "texte_images", k: int = 5, candidats: int = CANDIDATS) -> dict:
        if config not in CONFIGS:
            raise ValueError(f"config inconnue : {config} ({', '.join(CONFIGS)})")
        utilisateur = self.annuaire.utilisateur(utilisateur_id)   # UtilisateurInconnu -> 401
        question = (question or "").strip()
        if not question and photo is None:
            raise ValueError("une question ou une photo est nécessaire")
        if config == "texte" and not question:
            raise ValueError("la configuration « texte » exige une question")
        t0 = time.perf_counter()
        groupes = utilisateur.groupes
        listes: dict[str, list] = {}
        if question:
            listes["texte"] = self.index_textes.chercher(self.enc_texte.encoder([question])[0], groupes, candidats)
        if config == "texte_images":
            if question:
                listes["image_par_texte"] = self.index_images.chercher(
                    self.enc_image.encoder_textes([question])[0], groupes, candidats)
            if photo is not None:
                listes["image_par_photo"] = self.index_images.chercher(
                    self.enc_image.encoder_images([photo])[0], groupes, candidats)

        resultats = []
        for entree in fusion_rrf(listes):
            p = entree["payload"]
            # Défense en profondeur : le filtre est déjà dans la requête ; on revérifie quand même.
            if not peut_voir(utilisateur, p["groupes_acces"]):
                raise RuntimeError(f"Fuite détectée : {p['element_id']} pour {utilisateur.identifiant}")
            resultats.append(Resultat(
                rang=len(resultats) + 1, element_id=p["element_id"], document_id=p["document_id"],
                titre_document=p.get("titre_document", ""), version=p.get("version", ""), page=p["page"],
                type_element=p["type_element"], numero_element=p.get("numero_element", ""),
                extrait=(p.get("texte") or "")[:400], score=round(entree["score_rrf"], 5),
                listes=entree["listes"], a_image=bool(p.get("objet_minio"))))
            if len(resultats) == k:
                break
        return {"utilisateur": utilisateur.identifiant, "groupes": list(groupes), "config": config,
                "question": question, "photo": photo is not None, "listes": list(listes),
                "duree_ms": round((time.perf_counter() - t0) * 1000), "resultats": [r.__dict__ for r in resultats]}
