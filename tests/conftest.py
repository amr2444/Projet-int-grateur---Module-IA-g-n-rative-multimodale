"""Fixtures des tests : un index construit à partir du VRAI inventaire (vrais groupes d'accès),
avec des encodeurs factices déterministes (pas de téléchargement de modèle, tests en secondes)."""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

import numpy as np
import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from src.acces.controle import Annuaire  # noqa: E402
from src.ingestion.inventaire import lire_inventaire  # noqa: E402
from src.recherche.index_vectoriel import IndexMemoire  # noqa: E402
from src.recherche.moteur import MoteurRecherche  # noqa: E402

DIM = 512


def vecteur_mots(texte: str) -> list[float]:
    """Sac de mots haché : deux textes qui partagent des mots ont des vecteurs proches."""
    v = np.zeros(DIM)
    for mot in re.findall(r"\w+", texte.lower()):
        v[int(hashlib.md5(mot.encode()).hexdigest(), 16) % DIM] += 1.0
    n = np.linalg.norm(v)
    return (v / n if n else v).tolist()


class EncodeurTexteFactice:
    nom, dim = "factice-texte", DIM

    def encoder(self, textes):
        return [vecteur_mots(t) for t in textes]


class EncodeurImageFactice:
    """L'« image » est représentée par le texte associé à son chemin (même espace que le texte)."""
    nom, dim = "factice-image", DIM

    def __init__(self, description_par_chemin: dict[str, str]):
        self.descriptions = description_par_chemin

    def encoder_textes(self, textes):
        return [vecteur_mots(t) for t in textes]

    def encoder_images(self, chemins):
        return [vecteur_mots(self.descriptions.get(str(c), str(c))) for c in chemins]


@pytest.fixture(scope="session")
def inventaire():
    return lire_inventaire(RACINE / "corpus" / "inventaire.csv")


@pytest.fixture(scope="session")
def annuaire():
    return Annuaire(RACINE / "config" / "utilisateurs.yaml")


@pytest.fixture(scope="session")
def elements(inventaire):
    """Un passage par document + une image par document (figure ou photo), groupes réels."""
    els = []
    for d in inventaire:
        commun = {"document_id": d.document_id, "titre_document": d.titre, "version": d.version,
                  "groupes_acces": list(d.groupes_acces), "famille": d.famille, "equipement_id": d.equipement_id}
        els.append(commun | {"element_id": f"{d.document_id}#p01#passage01", "page": 1, "type_element": "passage",
                             "texte": f"{d.titre}. {d.elements_visuels}", "objet_minio": ""})
        els.append(commun | {"element_id": f"{d.document_id}#p01#figure01", "page": 1, "type_element": "figure",
                             "texte": d.titre, "objet_minio": f"figures/{d.document_id}.png",
                             "image_locale": f"/images/{d.document_id}.png"})
        els.append(commun | {"element_id": f"{d.document_id}#p01#page01", "page": 1, "type_element": "page",
                             "texte": "", "objet_minio": f"pages/{d.document_id}/p001.png"})
    return els


@pytest.fixture(scope="session")
def moteur_et_index(annuaire, elements):
    textes = [e for e in elements if e["type_element"] == "passage"]
    images = [e for e in elements if e["type_element"] == "figure"]
    enc_t = EncodeurTexteFactice()
    enc_i = EncodeurImageFactice({e["image_locale"]: e["texte"] for e in images})
    index_t = IndexMemoire(textes, enc_t.encoder([e["texte"] for e in textes]))
    index_i = IndexMemoire(images, enc_i.encoder_images([e["image_locale"] for e in images]))
    return MoteurRecherche(annuaire, enc_t, enc_i, index_t, index_i), index_t, index_i
