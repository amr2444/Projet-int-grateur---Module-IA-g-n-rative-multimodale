"""API FastAPI de MaintiDoc (livrable 2).

Lancement :
    uvicorn src.recherche.api:creer_app_production --factory --port 8000
Documentation interactive : http://localhost:8000/docs

Identité : en-tête HTTP « X-Utilisateur » (utilisateurs fictifs de config/utilisateurs.yaml).
C'est une authentification de démonstration ; une version réelle utiliserait des jetons signés.

Points d'entrée :
  POST /search                                  recherche multimodale (question, photo facultative)
  GET  /elements/{element_id}/image             image d'une figure ou photo   (403 si non autorisé)
  GET  /documents/{document_id}/pages/{page}    rendu d'une page              (403 si non autorisé)
  GET  /utilisateurs                            liste des identités de démonstration
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, Response, UploadFile

from src.acces.controle import AccesRefuse, Annuaire, UtilisateurInconnu, verifier_acces
from src.recherche.moteur import CONFIGS, MoteurRecherche


def creer_app(moteur: MoteurRecherche, annuaire: Annuaire, registre, objets) -> FastAPI:
    app = FastAPI(title="MaintiDoc – recherche multimodale", version="0.2-L2")

    def identifier(x_utilisateur: Optional[str]):
        try:
            return annuaire.utilisateur(x_utilisateur)
        except UtilisateurInconnu:
            raise HTTPException(401, "Utilisateur inconnu : fournir l'en-tête X-Utilisateur") from None

    def servir(utilisateur, element: dict | None, ressource: str) -> Response:
        if element is None:
            raise HTTPException(404, "Ressource introuvable")
        try:
            verifier_acces(utilisateur, element)
        except AccesRefuse:
            registre.journaliser(utilisateur.identifiant, ressource, "refuse")
            raise HTTPException(403, "Accès refusé : ce document n'est pas autorisé pour vos groupes") from None
        cle = element.get("objet_minio")
        if not cle:
            raise HTTPException(404, "Aucune image pour cet élément")
        registre.journaliser(utilisateur.identifiant, ressource, "autorise")
        media = "image/jpeg" if cle.lower().endswith((".jpg", ".jpeg")) else "image/png"
        return Response(objets.lire(cle), media_type=media)

    @app.get("/utilisateurs")
    def utilisateurs():
        return {u: list(annuaire.utilisateur(u).groupes) for u in annuaire.identifiants()}

    @app.post("/search")
    async def search(question: str = Form(""), config: str = Form("texte_images"), k: int = Form(5),
                     photo: Optional[UploadFile] = File(None), x_utilisateur: Optional[str] = Header(None)):
        utilisateur = identifier(x_utilisateur)
        if config not in CONFIGS:
            raise HTTPException(422, f"config doit valoir {' ou '.join(CONFIGS)}")
        chemin_photo = None
        try:
            if photo is not None and photo.filename:
                suffixe = Path(photo.filename).suffix or ".jpg"
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffixe) as f:
                    f.write(await photo.read())
                    chemin_photo = f.name
            reponse = moteur.rechercher(question, utilisateur.identifiant, chemin_photo, config, max(1, min(k, 20)))
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        finally:
            if chemin_photo:
                Path(chemin_photo).unlink(missing_ok=True)
        for r in reponse["resultats"]:
            r["url_page"] = f"/documents/{r['document_id']}/pages/{r['page']}"
            r["url_image"] = f"/elements/{r['element_id']}/image" if r["a_image"] else None
        return reponse

    @app.get("/elements/{element_id}/image")
    def image_element(element_id: str, x_utilisateur: Optional[str] = Header(None)):
        utilisateur = identifier(x_utilisateur)
        return servir(utilisateur, registre.element(element_id), f"element:{element_id}")

    @app.get("/documents/{document_id}/pages/{page}")
    def page_document(document_id: str, page: int, x_utilisateur: Optional[str] = Header(None)):
        utilisateur = identifier(x_utilisateur)
        return servir(utilisateur, registre.page(document_id, page), f"page:{document_id}:{page}")

    return app


def creer_app_production() -> FastAPI:
    """Assemble l'application avec les vrais services (Qdrant, PostgreSQL, MinIO) et modèles."""
    from src.config import REGLAGES as R
    from src.recherche.depots import ObjetsMinio, RegistrePostgres
    from src.recherche.fabrique import construire_moteur

    moteur = construire_moteur()
    return creer_app(moteur, moteur.annuaire, RegistrePostgres(R.pg_dsn),
                     ObjetsMinio(R.minio_endpoint, R.minio_access_key, R.minio_secret_key, R.minio_bucket))
