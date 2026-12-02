"""Encodeurs : BGE-M3 pour le texte (imposé) et encodeurs texte-image compatibles CLIP.

Tous les vecteurs sont normalisés (norme 1) : la similarité cosinus est alors un produit scalaire,
ce qui correspond à la distance COSINE des collections Qdrant.

Encodeurs texte-image comparés dans le benchmark (même espace pour textes et images) :
  st:clip-ViT-B-32-multilingual-v1                     texte multilingue (distillé, 50+ langues)
  openclip:xlm-roberta-base-ViT-B-32/laion5b_s13b_b90k  CLIP multilingue entraîné sur LAION-5B
  openclip:ViT-B-32/laion2b_s34b_b79k                   CLIP du TP du cours (texte surtout anglais)
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from PIL import Image

ENCODEURS_IMAGE = {
    "st:clip-ViT-B-32-multilingual-v1": "Apache-2.0",
    "openclip:xlm-roberta-base-ViT-B-32/laion5b_s13b_b90k": "MIT",
    "openclip:ViT-B-32/laion2b_s34b_b79k": "MIT",
}


class EncodeurTexteImage(Protocol):
    nom: str
    dim: int

    def encoder_images(self, chemins: list[str | Path]) -> list[list[float]]: ...
    def encoder_textes(self, textes: list[str]) -> list[list[float]]: ...


def _ouvrir(chemin) -> Image.Image:
    with Image.open(chemin) as im:
        return im.convert("RGB")


class EncodeurTexteBGE:
    """BGE-M3 (vecteurs denses, 1024 dimensions, multilingue). Pas de préfixe de requête nécessaire."""

    def __init__(self, nom: str = "BAAI/bge-m3", longueur_max: int = 512, appareil: str = "cpu"):
        from sentence_transformers import SentenceTransformer

        self.nom = nom
        self.modele = SentenceTransformer(nom, device=appareil)
        # Nos passages font au plus ~400 tokens : 512 suffit et réduit fortement temps et mémoire.
        self.modele.max_seq_length = longueur_max
        self.dim = self.modele.get_sentence_embedding_dimension()

    def encoder(self, textes: list[str], lot: int = 16) -> list[list[float]]:
        return self.modele.encode(textes, batch_size=lot, normalize_embeddings=True,
                                  show_progress_bar=len(textes) > 64).tolist()


class EncodeurSentenceTransformersCLIP:
    """Encodeur texte multilingue distillé + encodeur image CLIP ViT-B/32 d'origine (même espace)."""

    def __init__(self, nom_texte: str = "sentence-transformers/clip-ViT-B-32-multilingual-v1",
                 nom_image: str = "sentence-transformers/clip-ViT-B-32", appareil: str = "cpu"):
        from sentence_transformers import SentenceTransformer

        self.nom = "st:" + nom_texte.split("/")[-1]
        self.modele_texte = SentenceTransformer(nom_texte, device=appareil)
        self.modele_image = SentenceTransformer(nom_image, device=appareil)
        self.dim = self.modele_image.get_sentence_embedding_dimension() or 512

    def encoder_images(self, chemins, lot: int = 16):
        images = [_ouvrir(c) for c in chemins]
        return self.modele_image.encode(images, batch_size=lot, normalize_embeddings=True).tolist()

    def encoder_textes(self, textes):
        return self.modele_texte.encode(textes, normalize_embeddings=True).tolist()


class EncodeurOpenCLIP:
    """Modèle OpenCLIP (comme dans le TP), ex. architecture ViT-B-32, poids laion2b_s34b_b79k."""

    def __init__(self, architecture: str, poids: str, appareil: str = "cpu"):
        import open_clip
        import torch

        self.torch = torch
        self.nom = f"openclip:{architecture}/{poids}"
        self.appareil = appareil
        self.modele, _, self.preprocess = open_clip.create_model_and_transforms(architecture, pretrained=poids)
        self.modele = self.modele.to(appareil).eval()
        self.tokenizer = open_clip.get_tokenizer(architecture)
        with torch.inference_mode():
            self.dim = int(self.modele.encode_text(self.tokenizer(["test"]).to(appareil)).shape[-1])

    def _normaliser(self, v):
        return (v / v.norm(dim=-1, keepdim=True).clamp_min(1e-12)).float().cpu().tolist()

    def encoder_images(self, chemins, lot: int = 16):
        sortie = []
        with self.torch.inference_mode():
            for i in range(0, len(chemins), lot):
                t = self.torch.stack([self.preprocess(_ouvrir(c)) for c in chemins[i:i + lot]]).to(self.appareil)
                sortie += self._normaliser(self.modele.encode_image(t))
        return sortie

    def encoder_textes(self, textes):
        with self.torch.inference_mode():
            return self._normaliser(self.modele.encode_text(self.tokenizer(textes).to(self.appareil)))


def charger_encodeur_image(spec: str) -> EncodeurTexteImage:
    """spec : 'st:<modèle texte>' ou 'openclip:<architecture>/<poids>'."""
    if spec.startswith("st:"):
        return EncodeurSentenceTransformersCLIP("sentence-transformers/" + spec[3:])
    if spec.startswith("openclip:"):
        architecture, poids = spec[len("openclip:"):].split("/", 1)
        return EncodeurOpenCLIP(architecture, poids)
    raise ValueError(f"Encodeur inconnu : {spec}")
