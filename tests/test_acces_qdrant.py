"""Même vérification exhaustive, mais avec le VRAI filtre Qdrant (client Qdrant local en mémoire) :
prouve que IndexQdrant applique le filtre groupes_acces dans la requête, comme en production."""
from __future__ import annotations

import pytest

pytest.importorskip("qdrant_client")

from src.acces.controle import peut_voir  # noqa: E402
from src.indexation.qdrant_store import connecter, inserer, recreer_collection  # noqa: E402
from src.recherche.index_vectoriel import IndexQdrant  # noqa: E402
from src.recherche.moteur import MoteurRecherche  # noqa: E402

from .conftest import DIM, EncodeurImageFactice, EncodeurTexteFactice  # noqa: E402


@pytest.fixture(scope="module")
def moteur_qdrant(annuaire, elements):
    client = connecter(":memory:")
    textes = [e for e in elements if e["type_element"] == "passage"]
    images = [e for e in elements if e["type_element"] == "figure"]
    enc_t = EncodeurTexteFactice()
    enc_i = EncodeurImageFactice({e["image_locale"]: e["texte"] for e in images})
    recreer_collection(client, "t", DIM)
    recreer_collection(client, "i", DIM)
    inserer(client, "t", textes, enc_t.encoder([e["texte"] for e in textes]))
    inserer(client, "i", images, enc_i.encoder_images([e["image_locale"] for e in images]))
    return MoteurRecherche(annuaire, enc_t, enc_i, IndexQdrant(client, "t"), IndexQdrant(client, "i"))


@pytest.mark.parametrize("utilisateur_id", ["tech_pompes", "tech_compresseurs", "tech_polyvalent"])
def test_qdrant_aucun_document_interdit(moteur_qdrant, annuaire, inventaire, utilisateur_id):
    u = annuaire.utilisateur(utilisateur_id)
    interdits = [d for d in inventaire if not peut_voir(u, d.groupes_acces)]
    for doc in interdits:
        reponse = moteur_qdrant.rechercher(doc.titre, utilisateur_id, photo=f"/images/{doc.document_id}.png", k=20)
        assert doc.document_id not in {r["document_id"] for r in reponse["resultats"]}


def test_qdrant_refuse_une_recherche_sans_groupe():
    with pytest.raises(ValueError):
        IndexQdrant.filtre_groupes(())
