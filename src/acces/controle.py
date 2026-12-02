"""Contrôle d'accès par groupe (livrable 2, partie 2.4).

Principe : un utilisateur voit un élément si au moins un de ses groupes figure dans les
groupes_acces de l'élément (recopiés depuis l'inventaire à l'ingestion).
Le filtre est appliqué À L'INTÉRIEUR de la requête vectorielle (avant le classement), et
l'ouverture d'une page ou d'une image est revérifiée par l'API. Le modèle n'intervient jamais
dans la décision d'accès.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


class UtilisateurInconnu(Exception):
    """Identité absente de config/utilisateurs.yaml -> 401."""


class AccesRefuse(Exception):
    """Élément hors des groupes de l'utilisateur -> 403."""


@dataclass(frozen=True)
class Utilisateur:
    identifiant: str
    nom: str
    groupes: tuple[str, ...]


class Annuaire:
    """Utilisateurs fictifs et groupes, lus dans config/utilisateurs.yaml."""

    def __init__(self, chemin: Path):
        donnees = yaml.safe_load(Path(chemin).read_text(encoding="utf-8"))
        groupes_connus = set(donnees["groupes"])
        self._utilisateurs = {}
        for ident, u in donnees["utilisateurs"].items():
            inconnus = set(u["groupes"]) - groupes_connus
            if inconnus or not u["groupes"]:
                raise ValueError(f"utilisateurs.yaml : groupes invalides pour {ident} : {sorted(inconnus)}")
            self._utilisateurs[ident] = Utilisateur(ident, u.get("nom", ident), tuple(u["groupes"]))

    def utilisateur(self, identifiant: str | None) -> Utilisateur:
        if not identifiant or identifiant not in self._utilisateurs:
            raise UtilisateurInconnu(identifiant or "(aucune identité)")
        return self._utilisateurs[identifiant]

    def identifiants(self) -> list[str]:
        return list(self._utilisateurs)


def peut_voir(utilisateur: Utilisateur, groupes_element: list[str] | tuple[str, ...]) -> bool:
    return bool(set(utilisateur.groupes) & set(groupes_element or ()))


def verifier_acces(utilisateur: Utilisateur, element: dict) -> None:
    if not peut_voir(utilisateur, element.get("groupes_acces", [])):
        raise AccesRefuse(f"{utilisateur.identifiant} -> {element.get('element_id')}")
