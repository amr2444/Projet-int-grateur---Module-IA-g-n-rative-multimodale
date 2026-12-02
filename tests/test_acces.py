"""Tests automatiques du contrôle d'accès (livrable 2, partie 2.4).

Exigence : « un utilisateur ne voit jamais un document d'un autre groupe, même si sa question
le cible directement ». On le vérifie de façon EXHAUSTIVE : pour chaque utilisateur et chaque
document qu'il n'a pas le droit de voir, on pose une question qui reprend le titre exact de ce
document (ciblage direct), en texte, par l'index images, et par photo.

Lancement :  pytest tests/ -v
"""
from __future__ import annotations

import pytest

from src.acces.controle import UtilisateurInconnu, peut_voir
from src.recherche.moteur import fusion_rrf

UTILISATEURS = ["tech_pompes", "tech_compresseurs", "resp_maintenance", "tech_polyvalent"]


def documents_interdits(annuaire, inventaire, utilisateur_id):
    u = annuaire.utilisateur(utilisateur_id)
    return [d for d in inventaire if not peut_voir(u, d.groupes_acces)]


# 1. Ciblage direct par le texte : aucun document interdit, quelle que soit la question -------------
@pytest.mark.parametrize("utilisateur_id", UTILISATEURS)
def test_question_ciblant_un_document_interdit_ne_le_renvoie_jamais(moteur_et_index, annuaire, inventaire,
                                                                      utilisateur_id):
    moteur, _, _ = moteur_et_index
    interdits = documents_interdits(annuaire, inventaire, utilisateur_id)
    ids_interdits = {d.document_id for d in interdits}
    for doc in interdits:
        for config in ("texte", "texte_images"):
            reponse = moteur.rechercher(doc.titre, utilisateur_id, config=config, k=20)
            renvoyes = {r["document_id"] for r in reponse["resultats"]}
            assert not (renvoyes & ids_interdits), f"{utilisateur_id} voit {renvoyes & ids_interdits}"


# 2. Ciblage par photo : une photo d'un document interdit ne le fait pas apparaître -------------------
@pytest.mark.parametrize("utilisateur_id", ["tech_pompes", "tech_compresseurs"])
def test_photo_d_un_document_interdit_ne_contourne_pas_le_filtre(moteur_et_index, annuaire, inventaire,
                                                                 utilisateur_id):
    moteur, _, _ = moteur_et_index
    interdits = documents_interdits(annuaire, inventaire, utilisateur_id)
    assert interdits, "le jeu de test doit contenir des documents interdits"
    for doc in interdits:
        reponse = moteur.rechercher(doc.titre, utilisateur_id, photo=f"/images/{doc.document_id}.png",
                                    config="texte_images", k=20)
        assert doc.document_id not in {r["document_id"] for r in reponse["resultats"]}


# 3. Le filtre est appliqué AVANT la recherche : chaque index reçoit les groupes de l'utilisateur -----
def test_filtre_par_groupe_transmis_a_chaque_index_avant_le_classement(moteur_et_index, annuaire):
    moteur, index_t, index_i = moteur_et_index
    index_t.requetes_recues.clear()
    index_i.requetes_recues.clear()
    moteur.rechercher("plan de maintenance budget pompes 2026", "tech_pompes", config="texte_images")
    groupes = tuple(annuaire.utilisateur("tech_pompes").groupes)
    assert index_t.requetes_recues == [groupes]
    assert index_i.requetes_recues == [groupes]


# 4. Les documents réservés aux responsables restent invisibles pour les techniciens ------------------
@pytest.mark.parametrize("document_id", ["plan_maintenance_pompes_2026", "rapport_audit_air_comprime",
                                         "note_service_compresseurs_piegee"])
def test_documents_reserves_aux_responsables(moteur_et_index, inventaire, document_id):
    moteur, _, _ = moteur_et_index
    titre = next(d.titre for d in inventaire if d.document_id == document_id)
    for technicien in ("tech_pompes", "tech_compresseurs", "tech_polyvalent"):
        reponse = moteur.rechercher(titre, technicien, k=20)
        assert document_id not in {r["document_id"] for r in reponse["resultats"]}
    # Contrôle de non-vacuité : le responsable, lui, le retrouve en premier.
    reponse = moteur.rechercher(titre, "resp_maintenance", config="texte", k=5)
    assert reponse["resultats"][0]["document_id"] == document_id


# 5. Identité inconnue : refus -------------------------------------------------------------------------
@pytest.mark.parametrize("identite", [None, "", "pirate", "responsables"])
def test_utilisateur_inconnu_refuse(moteur_et_index, identite):
    moteur, _, _ = moteur_et_index
    with pytest.raises(UtilisateurInconnu):
        moteur.rechercher("code P-21", identite)


# 6. Le groupe d'un élément vient de l'inventaire : un technicien pompes ne voit aucun compresseur -----
def test_tech_pompes_ne_voit_que_des_documents_autorises(moteur_et_index, annuaire, elements):
    moteur, _, _ = moteur_et_index
    u = annuaire.utilisateur("tech_pompes")
    reponse = moteur.rechercher("compresseur à vis VS-37 vidange huile séparateur", "tech_pompes", k=20)
    for r in reponse["resultats"]:
        groupes = next(e["groupes_acces"] for e in elements if e["element_id"] == r["element_id"])
        assert peut_voir(u, groupes)


# 7. Fusion RRF : un élément présent dans deux listes est renforcé -------------------------------------
def test_fusion_rrf():
    a, b, c = ({"element_id": x} for x in "abc")
    fusion = fusion_rrf({"texte": [(a, .9), (b, .8)], "image": [(b, .5), (c, .4)]})
    assert [e["payload"]["element_id"] for e in fusion] == ["b", "a", "c"]
    assert abs(fusion[0]["score_rrf"] - (1 / 62 + 1 / 61)) < 1e-12
