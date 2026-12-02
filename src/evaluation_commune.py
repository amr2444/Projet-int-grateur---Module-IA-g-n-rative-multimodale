"""Fonctions communes aux benchmarks et à l'évaluation : distances d'édition, métriques, CSV."""
from __future__ import annotations

import csv
import re
from pathlib import Path


def levenshtein(a: list | str, b: list | str) -> int:
    """Distance d'édition (insertions, suppressions, substitutions), en O(len(a)·len(b))."""
    if len(a) < len(b):
        a, b = b, a
    precedente = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        courante = [i]
        for j, cb in enumerate(b, 1):
            courante.append(min(precedente[j] + 1, courante[j - 1] + 1, precedente[j - 1] + (ca != cb)))
        precedente = courante
    return precedente[-1]


def normaliser_espaces(texte: str) -> str:
    return re.sub(r"\s+", " ", texte).strip()


def cer(reference: str, hypothese: str) -> float:
    """Taux d'erreur caractères (Character Error Rate), 0 = parfait."""
    r, h = normaliser_espaces(reference), normaliser_espaces(hypothese)
    return levenshtein(r, h) / max(1, len(r))


def wer(reference: str, hypothese: str) -> float:
    """Taux d'erreur mots (Word Error Rate)."""
    r, h = normaliser_espaces(reference).split(), normaliser_espaces(hypothese).split()
    return levenshtein(r, h) / max(1, len(r))


def compact(texte: str) -> str:
    """Pour chercher une valeur clé malgré la ponctuation : « 25 N·m » == « 25 N-m » == « 25Nm »."""
    return re.sub(r"[^0-9a-zà-ÿ]", "", texte.lower())


def rappel_a_k(rangs: list[int | None], k: int) -> float:
    """Part des questions dont un élément attendu est dans les k premiers (rang 1 = premier)."""
    return sum(1 for r in rangs if r is not None and r <= k) / max(1, len(rangs))


def mrr_a_k(rangs: list[int | None], k: int) -> float:
    """Moyenne de 1/rang du premier bon résultat ; 0 s'il est absent des k premiers."""
    return sum(1 / r for r in rangs if r is not None and r <= k) / max(1, len(rangs))


def premier_rang(resultats: list[str], attendus: set[str]) -> int | None:
    for i, r in enumerate(resultats, start=1):
        if r in attendus:
            return i
    return None


COLONNES_BENCHMARK = ["composant", "option", "qualite", "temps", "memoire", "licence", "decision", "details"]


def ecrire_benchmark(chemin: Path, composant: str, lignes: list[dict]) -> None:
    """Remplace les lignes d'un composant dans benchmark_outils.csv en gardant les autres."""
    existantes = []
    if chemin.exists():
        with open(chemin, encoding="utf-8", newline="") as f:
            existantes = [l for l in csv.DictReader(f) if l["composant"] != composant]
    with open(chemin, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLONNES_BENCHMARK)
        w.writeheader()
        w.writerows(existantes + lignes)
