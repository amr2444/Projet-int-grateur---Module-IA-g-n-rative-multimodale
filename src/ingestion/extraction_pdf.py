"""Extraction des éléments d'un document du corpus avec PyMuPDF (outil imposé).

pdf_texte  : passages (découpés selon les titres), tableaux (page.find_tables), figures
             (images intégrées, recadrées sur la page avec leur légende), rendu de chaque page.
pdf_scanne : rendu de chaque page en image + OCR local -> passages (source_texte = "ocr")
             et élément « page » indexé par l'encodeur texte-image.
image      : la photo elle-même (élément « photo ») + sa description d'inventaire.

Chaque image produite est enregistrée sur disque (data/objets/...) avec une clé identique
à sa future clé MinIO, et reliée à la page d'origine (page_objet_minio).
"""
from __future__ import annotations

import io
import re
import shutil
from pathlib import Path

import pymupdf
from PIL import Image

from .decoupage import Bloc, decouper, entete_contexte, est_titre_probable
from .elements import Element
from .inventaire import DocumentInventaire
from .ocr import ocr

DPI_PAGE = 110          # rendu de page conservé pour l'affichage et le VLM (semaine 3)
DPI_FIGURE = 150        # recadrage des figures
DPI_OCR = 200           # rendu des pages scannées avant OCR
MARGE_ENTETE = 45       # points : en-tête et pied de page répétés, exclus du texte
LIGNES_PAR_PARTIE = 6   # les grands tableaux sont découpés en parties de 6 lignes

_LEGENDE = re.compile(r"^(Figure|Fig\.|Tableau|Table|Planche|Folio|Schéma|Schema)\s+[\w.]+", re.IGNORECASE)
_LEGENDE_TABLEAU = re.compile(r"^(Tableau|Table)\s+[\w.]+", re.IGNORECASE)
_LEGENDE_FIGURE = re.compile(r"^(Figure|Fig\.|Planche|Folio|Schéma|Schema)\s+[\w.]+", re.IGNORECASE)


def _cle_page(document_id: str, page: int) -> str:
    return f"pages/{document_id}/p{page:03d}.png"


def _enregistrer(pix_ou_image, objets: Path, cle: str) -> Path:
    chemin = objets / cle
    chemin.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(pix_ou_image, Image.Image):
        pix_ou_image.save(chemin)
    else:
        pix_ou_image.save(str(chemin))
    return chemin


def _blocs_texte(page: "pymupdf.Page") -> list[dict]:
    """Blocs de texte avec boîte, taille de police dominante et gras (via get_text('dict'))."""
    blocs = []
    for b in page.get_text("dict", sort=True)["blocks"]:
        if b.get("type") != 0:
            continue
        lignes, tailles, gras = [], [], []
        for ligne in b["lines"]:
            spans = [s for s in ligne["spans"] if s["text"].strip()]
            if not spans:
                continue
            lignes.append("".join(s["text"] for s in ligne["spans"]).strip())
            for s in spans:
                tailles.append((len(s["text"]), s["size"]))
                gras.append(bool(s["flags"] & 16) or "Bold" in s.get("font", ""))
        if not lignes:
            continue
        total = sum(n for n, _ in tailles) or 1
        taille = sum(n * t for n, t in tailles) / total
        blocs.append({"bbox": pymupdf.Rect(b["bbox"]), "texte": " ".join(lignes),
                      "taille": taille, "gras": bool(gras) and all(gras)})
    return blocs


def _legende_proche(rect: "pymupdf.Rect", blocs: list[dict], deja: set[int],
                    motif: "re.Pattern" = _LEGENDE) -> tuple[int, str] | None:
    """Légende numérotée du bon type (tableau ou figure) juste sous ou juste au-dessus de la zone."""
    candidats = []
    for i, b in enumerate(blocs):
        if i in deja or not motif.match(b["texte"]):
            continue
        dessous = 0 <= b["bbox"].y0 - rect.y1 <= 40
        dessus = 0 <= rect.y0 - b["bbox"].y1 <= 25
        chevauche_x = b["bbox"].x1 > rect.x0 and b["bbox"].x0 < rect.x1
        if (dessous or dessus) and chevauche_x:
            candidats.append((abs(b["bbox"].y0 - rect.y1), i))
    if not candidats:
        return None
    _, i = min(candidats)
    return i, blocs[i]["texte"]


def _numero(legende: str) -> str:
    m = _LEGENDE.match(legende)
    return m.group(0) if m else ""


def _markdown(lignes: list[list]) -> str:
    propre = [[(c or "").replace("\n", " ").strip() for c in l] for l in lignes]
    if not propre:
        return ""
    entete, corps = propre[0], propre[1:]
    md = ["| " + " | ".join(entete) + " |", "|" + "---|" * len(entete)]
    md += ["| " + " | ".join(l) + " |" for l in corps]
    return "\n".join(md)


def extraire_pdf_texte(doc_inv: DocumentInventaire, chemin: Path, objets: Path) -> list[Element]:
    elements: list[Element] = []
    with pymupdf.open(chemin) as pdf:
        for index_page, page in enumerate(pdf, start=1):
            hauteur = page.rect.height
            cle_page = _cle_page(doc_inv.document_id, index_page)
            _enregistrer(page.get_pixmap(dpi=DPI_PAGE), objets, cle_page)
            elements.append(Element.depuis_document(
                doc_inv, index_page, "page", 1, objet_minio=cle_page, page_objet_minio=cle_page,
                texte=f"Page {index_page} de « {doc_inv.titre} »"))

            blocs = [b for b in _blocs_texte(page)
                     if b["bbox"].y1 > MARGE_ENTETE and b["bbox"].y0 < hauteur - MARGE_ENTETE]
            utilises: set[int] = set()
            zones_exclues: list[pymupdf.Rect] = []
            taille_corps = sorted(b["taille"] for b in blocs)[len(blocs) // 2] if blocs else 9.6
            section_page = next((b["texte"] for b in blocs
                                 if est_titre_probable(b["texte"], b["taille"], b["gras"], taille_corps)), "")

            # --- Tableaux ---
            n_tab = 0
            for table in page.find_tables().tables:
                lignes = table.extract()
                if len(lignes) < 2 or len(lignes[0]) < 2:
                    continue                       # cadre décoratif, pas un tableau
                rect = pymupdf.Rect(table.bbox)
                zones_exclues.append(rect)
                legende = _legende_proche(rect, blocs, utilises, _LEGENDE_TABLEAU)
                titre_tab = ""
                if legende:
                    utilises.add(legende[0])
                    titre_tab = legende[1]
                entete, corps = lignes[0], lignes[1:]
                parties = [corps[i:i + LIGNES_PAR_PARTIE] for i in range(0, len(corps), LIGNES_PAR_PARTIE)] or [[]]
                for k, partie in enumerate(parties, start=1):
                    n_tab += 1
                    md = _markdown([entete] + partie)
                    numero = _numero(titre_tab)
                    if len(parties) > 1:
                        numero = f"{numero or 'Tableau'} (partie {k}/{len(parties)})"
                    texte = (titre_tab + "\n" if titre_tab else "") + md
                    elements.append(Element.depuis_document(
                        doc_inv, index_page, "tableau", n_tab, numero_element=numero, section=section_page,
                        texte=texte, texte_index=entete_contexte(doc_inv.titre, section_page, index_page) + "\n" + texte,
                        index_texte=True, page_objet_minio=cle_page, bbox=list(rect)))

            # --- Figures (images intégrées) ---
            n_fig = 0
            for info in page.get_images(full=True):
                xref = info[0]
                for rect in page.get_image_rects(xref):
                    if rect.width < 60 or rect.height < 40:
                        continue                   # icône ou décoration
                    n_fig += 1
                    zones_exclues.append(rect)
                    legende = _legende_proche(rect, blocs, utilises, _LEGENDE_FIGURE)
                    texte_leg = ""
                    if legende:
                        utilises.add(legende[0])
                        texte_leg = legende[1]
                        rect_capture = rect | blocs[legende[0]]["bbox"]   # figure + légende
                    else:
                        rect_capture = rect
                    el = Element.depuis_document(
                        doc_inv, index_page, "figure", n_fig, numero_element=_numero(texte_leg),
                        section=section_page, texte=texte_leg or f"Figure sans légende, page {index_page}",
                        page_objet_minio=cle_page, bbox=list(rect))
                    el.objet_minio = f"figures/{el.element_id.replace('#', '_')}.png"
                    chemin_img = _enregistrer(page.get_pixmap(dpi=DPI_FIGURE, clip=rect_capture), objets, el.objet_minio)
                    el.image_locale = str(chemin_img)
                    el.index_image = True
                    if texte_leg:          # la légende rend la figure retrouvable par l'index texte
                        el.texte_index = entete_contexte(doc_inv.titre, section_page, index_page) + "\n" + texte_leg
                        el.index_texte = True
                    elements.append(el)

            # --- Passages de texte (hors tableaux, figures et légendes) ---
            restants = []
            for i, b in enumerate(blocs):
                if i in utilises or any(b["bbox"].intersects(z) for z in zones_exclues):
                    continue
                restants.append(Bloc(b["texte"], est_titre_probable(b["texte"], b["taille"], b["gras"], taille_corps)))
            for n, (section, texte) in enumerate(decouper(restants), start=1):
                elements.append(Element.depuis_document(
                    doc_inv, index_page, "passage", n, section=section, texte=texte,
                    texte_index=entete_contexte(doc_inv.titre, section, index_page) + "\n" + texte,
                    index_texte=True, page_objet_minio=cle_page))
    return elements


_NUMERO_PAGE = re.compile(r"\bpage\s*\d+\s*/\s*\d+\b", re.IGNORECASE)


def _normaliser(ligne: str) -> str:
    return re.sub(r"\W+", "", ligne).lower()


def extraire_pdf_scanne(doc_inv: DocumentInventaire, chemin: Path, objets: Path,
                        moteur_ocr: str, tesseract_cmd: str = "") -> list[Element]:
    elements: list[Element] = []
    pages_ocr = []
    with pymupdf.open(chemin) as pdf:
        for index_page, page in enumerate(pdf, start=1):
            cle_page = _cle_page(doc_inv.document_id, index_page)
            chemin_page = _enregistrer(page.get_pixmap(dpi=DPI_PAGE), objets, cle_page)
            pix = page.get_pixmap(dpi=DPI_OCR)
            image = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
            pages_ocr.append((index_page, cle_page, chemin_page, ocr(image, moteur_ocr, tesseract_cmd)))

    # En-têtes et pieds de page : lignes répétées sur plusieurs pages du document -> retirées.
    compte: dict[str, int] = {}
    for *_, res in pages_ocr:
        for ligne in {_normaliser(l) for l in res.texte.splitlines() if l.strip()}:
            compte[ligne] = compte.get(ligne, 0) + 1
    repetees = {l for l, n in compte.items() if n >= 2 and len(pages_ocr) >= 2}

    for index_page, cle_page, chemin_page, res in pages_ocr:
        el_page = Element.depuis_document(
            doc_inv, index_page, "page", 1, texte=f"Page scannée {index_page} de « {doc_inv.titre} »",
            objet_minio=cle_page, page_objet_minio=cle_page, source_texte="ocr",
            confiance_ocr=round(res.confiance, 3))
        el_page.image_locale = str(chemin_page)
        el_page.index_image = True            # une page scannée est elle-même une image
        elements.append(el_page)

        lignes = [l for l in res.texte.splitlines()
                  if not l.strip() or (_normaliser(l) not in repetees and not _NUMERO_PAGE.search(l))]
        paragraphes = [p.replace("\n", " ").strip() for p in "\n".join(lignes).split("\n\n")]
        blocs = [Bloc(p, est_titre=bool(len(p) < 80 and p.isupper())) for p in paragraphes if p]
        for n, (section, texte) in enumerate(decouper(blocs), start=1):
            elements.append(Element.depuis_document(
                doc_inv, index_page, "passage", n, section=section, texte=texte,
                texte_index=entete_contexte(doc_inv.titre, section, index_page) + "\n" + texte,
                index_texte=True, source_texte="ocr", confiance_ocr=round(res.confiance, 3),
                page_objet_minio=cle_page))
    return elements


def extraire_photo(doc_inv: DocumentInventaire, chemin: Path, objets: Path) -> list[Element]:
    cle = f"photos/{doc_inv.document_id}{chemin.suffix.lower()}"
    cible = objets / cle
    cible.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(chemin, cible)
    description = f"{doc_inv.titre}. Éléments visibles : {doc_inv.elements_visuels}"
    el = Element.depuis_document(
        doc_inv, 1, "photo", 1, texte=description, source_texte="inventaire",
        texte_index=description, index_texte=True, objet_minio=cle, page_objet_minio=cle)
    el.image_locale = str(cible)
    el.index_image = True
    return [el]


def extraire(doc_inv: DocumentInventaire, corpus: Path, objets: Path,
             moteur_ocr: str = "tesseract", tesseract_cmd: str = "") -> list[Element]:
    chemin = doc_inv.chemin(corpus)
    if not chemin.is_file():
        raise FileNotFoundError(f"{doc_inv.document_id} : fichier introuvable {chemin}")
    if doc_inv.format == "pdf_texte":
        return extraire_pdf_texte(doc_inv, chemin, objets)
    if doc_inv.format == "pdf_scanne":
        return extraire_pdf_scanne(doc_inv, chemin, objets, moteur_ocr, tesseract_cmd)
    return extraire_photo(doc_inv, chemin, objets)
