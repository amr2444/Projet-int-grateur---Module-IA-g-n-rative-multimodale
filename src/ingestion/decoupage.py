"""Découpage du texte en passages, en suivant la structure du document.

Choix (justifiés dans le rapport et la veille) :
- On coupe aux TITRES de section et entre les blocs (paragraphes, étapes), jamais au milieu
  d'une phrase : les manuels du corpus sont organisés en chapitres, listes d'étapes et tableaux.
- Taille cible ~ 900 caractères (environ 200 à 250 tokens en français), maximum 1 400 :
  assez court pour une citation précise (une page, une section), assez long pour garder
  une procédure ou une explication complète. BGE-M3 accepterait 8 192 tokens, mais un passage
  trop long dilue le sens et rend la citation imprécise.
- Pas de chevauchement mécanique : chaque passage reçoit à la place un « en-tête de contexte »
  (titre du document, section, page) ajouté au texte encodé, ce qui évite qu'un passage isolé
  perde son sens (ex. une étape « Serrer à 35 N·m » sans savoir de quelle pièce il s'agit).
- Les tableaux et les légendes de figures sont des éléments à part (voir extraction_pdf.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

TAILLE_CIBLE = 900
TAILLE_MAX = 1400

_TITRE_NUMEROTE = re.compile(r"^(\d+(\.\d+)*\.?|[A-Z]\.\d+)\s+\S")


@dataclass
class Bloc:
    texte: str
    est_titre: bool = False


def est_titre_probable(texte: str, taille_police: float, gras: bool, taille_corps: float) -> bool:
    """Un titre : police plus grande que le corps, ou gras et court, ou numérotation de section."""
    court = len(texte) <= 90 and not texte.rstrip().endswith((".", ";", ":"))
    if taille_police >= taille_corps + 1.0 and len(texte) <= 120:
        return True
    if gras and court:
        return True
    return bool(_TITRE_NUMEROTE.match(texte)) and court and gras


def decouper(blocs: list[Bloc], section_initiale: str = "") -> list[tuple[str, str]]:
    """Regroupe les blocs d'une page en passages. Renvoie [(section, texte_du_passage)]."""
    passages: list[tuple[str, str]] = []
    section = section_initiale
    courant: list[str] = []

    def vider() -> None:
        texte = "\n".join(courant).strip()
        if len(texte) >= 40:               # ignore les fragments vides de sens
            passages.append((section, texte))
        courant.clear()

    for bloc in blocs:
        t = bloc.texte.strip()
        if not t:
            continue
        if bloc.est_titre:
            vider()
            section = t
            continue
        taille = sum(len(c) for c in courant)
        if courant and taille + len(t) > TAILLE_CIBLE:
            vider()
        if len(t) > TAILLE_MAX:            # bloc géant : coupe aux fins de phrase
            for morceau in _couper_phrases(t):
                courant.append(morceau)
                vider()
        else:
            courant.append(t)
    vider()
    return passages


def _couper_phrases(texte: str) -> list[str]:
    phrases = re.split(r"(?<=[.!?])\s+", texte)
    morceaux, courant = [], ""
    for p in phrases:
        if courant and len(courant) + len(p) > TAILLE_CIBLE:
            morceaux.append(courant)
            courant = ""
        courant = f"{courant} {p}".strip()
    if courant:
        morceaux.append(courant)
    return morceaux


def entete_contexte(titre_document: str, section: str, page: int) -> str:
    """Contexte ajouté au texte encodé (pas au texte affiché)."""
    morceaux = [titre_document]
    if section:
        morceaux.append(section)
    morceaux.append(f"page {page}")
    return " | ".join(morceaux)
