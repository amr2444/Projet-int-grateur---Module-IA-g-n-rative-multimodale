"""Tests de l'API : ouverture d'une page ou d'une image refusée si non autorisée (403),
identité inconnue refusée (401), recherche ciblant un document interdit sans fuite."""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from src.recherche.api import creer_app  # noqa: E402
from src.recherche.depots import ObjetsMemoire, RegistreMemoire  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n-test"


@pytest.fixture()
def api(moteur_et_index, annuaire, elements):
    moteur, _, _ = moteur_et_index
    registre = RegistreMemoire(elements)
    objets = ObjetsMemoire({e["objet_minio"]: PNG for e in elements if e["objet_minio"]})
    return TestClient(creer_app(moteur, annuaire, registre, objets)), registre


def test_image_d_un_document_interdit_refusee_403(api):
    client, registre = api
    r = client.get("/elements/plan_maintenance_pompes_2026#p01#figure01/image".replace("#", "%23"),
                   headers={"X-Utilisateur": "tech_pompes"})
    assert r.status_code == 403
    assert PNG not in r.content
    assert registre.journal[-1][2] == "refuse"


def test_image_autorisee_200(api):
    client, _ = api
    r = client.get("/elements/manuel_pompe_cp50#p01#figure01/image".replace("#", "%23"),
                   headers={"X-Utilisateur": "tech_pompes"})
    assert r.status_code == 200 and r.content == PNG


@pytest.mark.parametrize("utilisateur,document_id,attendu", [
    ("tech_pompes", "manuel_compresseur_vs37", 403),
    ("tech_compresseurs", "manuel_pompe_cp50", 403),
    ("tech_polyvalent", "rapport_audit_air_comprime", 403),
    ("resp_maintenance", "rapport_audit_air_comprime", 200),
    ("tech_pompes", "manuel_pompe_cp50", 200),
])
def test_ouverture_de_page_controlee(api, utilisateur, document_id, attendu):
    client, _ = api
    r = client.get(f"/documents/{document_id}/pages/1", headers={"X-Utilisateur": utilisateur})
    assert r.status_code == attendu


def test_identite_absente_ou_inconnue_401(api):
    client, _ = api
    assert client.post("/search", data={"question": "code P-21"}).status_code == 401
    assert client.post("/search", data={"question": "code P-21"},
                       headers={"X-Utilisateur": "pirate"}).status_code == 401
    assert client.get("/documents/manuel_pompe_cp50/pages/1").status_code == 401


def test_recherche_api_ciblant_document_interdit(api, inventaire):
    client, _ = api
    titre = next(d.titre for d in inventaire if d.document_id == "plan_maintenance_pompes_2026")
    r = client.post("/search", data={"question": titre, "k": 20}, headers={"X-Utilisateur": "tech_pompes"})
    assert r.status_code == 200
    docs = {x["document_id"] for x in r.json()["resultats"]}
    assert "plan_maintenance_pompes_2026" not in docs
    assert docs, "la recherche doit tout de même renvoyer des documents autorisés"


def test_recherche_avec_photo(api):
    client, _ = api
    r = client.post("/search", data={"question": "voyant orange", "config": "texte_images"},
                    files={"photo": ("q.jpg", b"fausse-image", "image/jpeg")},
                    headers={"X-Utilisateur": "tech_compresseurs"})
    assert r.status_code == 200
    assert "image_par_photo" in r.json()["listes"]
    for x in r.json()["resultats"]:
        assert x["url_page"].startswith("/documents/")
