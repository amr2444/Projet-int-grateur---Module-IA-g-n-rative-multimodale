"""Rapport L2 : Markdown -> HTML -> PDF (Playwright). Usage : python build_l2.py [dossier_captures]"""
import re, sys, base64, asyncio, os, markdown
D = "/home/claude/work/depot"; TEAM = "ELBELLAOUI-ELYOUNESSI"
GIT = "https://github.com/amr2444/Projet-int-grateur---Module-IA-g-n-rative-multimodale"
OUT = f"/home/claude/work/build/L2_MaintiDoc_{TEAM}_Rapport.pdf"
CAP = sys.argv[1] if len(sys.argv) > 1 else f"{D}/captures"

def box(x, y, w, h, titre, sous, couleur):
    return (f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='6' fill='{couleur}' stroke='#123a6b' stroke-width='1'/>"
            f"<text x='{x+w/2}' y='{y+17}' text-anchor='middle' font-size='11' font-weight='bold' fill='#123a6b'>{titre}</text>"
            + "".join(f"<text x='{x+w/2}' y='{y+32+i*12}' text-anchor='middle' font-size='9' fill='#333'>{l}</text>" for i, l in enumerate(sous)))
def fleche(x1, y1, x2, y2, label=""):
    t = f"<text x='{(x1+x2)/2}' y='{(y1+y2)/2-4}' text-anchor='middle' font-size='8' fill='#555'>{label}</text>" if label else ""
    return f"<line x1='{x1}' y1='{y1}' x2='{x2}' y2='{y2}' stroke='#123a6b' stroke-width='1.3' marker-end='url(#a)'/>{t}"
B, S, R = "#e6eef8", "#fdf3e1", "#e8f4ea"
svg = ("<svg viewBox='0 0 700 250' width='100%' xmlns='http://www.w3.org/2000/svg' font-family='DejaVu Sans'>"
 "<defs><marker id='a' markerWidth='8' markerHeight='8' refX='7' refY='3' orient='auto'><path d='M0,0 L7,3 L0,6 z' fill='#123a6b'/></marker></defs>"
 + box(5, 10, 130, 62, "Corpus", ["42 documents", "inventaire.csv"], "#f2f2f2")
 + box(170, 10, 160, 62, "Ingestion", ["PyMuPDF · Tesseract fra", "découpage structure", "351 éléments"], B)
 + box(365, 5, 150, 72, "Stockage", ["PostgreSQL : métadonnées,", "journal_acces", "MinIO : originaux, pages,", "figures, photos"], S)
 + box(170, 110, 160, 62, "Indexation", ["BGE-M3 → 234 vecteurs", "OpenCLIP xlm-roberta", "→ 44 vecteurs"], B)
 + box(365, 110, 150, 62, "Qdrant", ["maintidoc_textes (1024)", "maintidoc_images (512)", "index groupes_acces"], S)
 + box(550, 110, 145, 62, "Recherche", ["3 listes filtrées (PC2)", "fusion RRF k=60", "top 5"], B)
 + box(550, 190, 145, 55, "API FastAPI", ["/search, pages, images", "401 / 403 + journal (PC1, PC3)"], R)
 + box(365, 190, 150, 55, "Streamlit", ["page de test :", "question, photo, accès"], R)
 + box(170, 190, 160, 55, "Évaluation", ["20 questions · 2 configs", "Recall@5, MRR@10"], R)
 + fleche(135, 41, 168, 41) + fleche(330, 41, 363, 41) + fleche(250, 72, 250, 108, "elements.jsonl")
 + fleche(330, 141, 363, 141) + fleche(515, 141, 548, 141) + fleche(622, 172, 622, 188)
 + fleche(548, 217, 517, 217) + "<line x1='440' y1='77' x2='610' y2='108' stroke='#999' stroke-dasharray='3,2' stroke-width='1'/>"
 + "</svg>")
fig = f"<figure>{svg}<figcaption><b>Figure 1</b> – Chaîne réalisée au livrable 2 (bleu : traitements, orange : stockage, vert : accès et évaluation). L'API, la ligne de commande et l'évaluation utilisent le même moteur de recherche (<code>fabrique.py</code>)</figcaption></figure>"

caps = [("recherche_texte.png", "Recherche texte (tech_pompes, texte + images) : « Que signifie le voyant orange fixe avec le code P-21 ? ». Les groupes utilisés pour le filtre sont affichés dans le bandeau vert ; sous chaque résultat, son rang et son cosinus dans chaque liste", ""),
        ("acces_refuse.png", "Accès refusé : tech_pompes tente d'ouvrir plan_maintenance_pompes_2026 (réservé aux responsables) → 403, tentative journalisée", ""),
        ("acces_autorise_responsable.png", "Contre-épreuve : la même page ouverte par resp_maintenance (groupe responsables) s'affiche", "petit"),
        ("recherche_photo.png", "Recherche avec photo (q_panneau_pompe.jpg, prise de vue différente de celle du corpus) : les trois listes sont fusionnées ; la photo du même panneau dans le corpus est 1re de la liste photo→images (cos 0,933) mais 3e après fusion", "grand")]
cap_html = ""
for i, (f, t, cl) in enumerate(caps, start=2):
    p = os.path.join(CAP, f)
    if os.path.exists(p):
        src = "data:image/png;base64," + base64.b64encode(open(p, "rb").read()).decode()
        cap_html += f"<figure class='cap {cl}'><img src='{src}'><figcaption><b>Figure {i}</b> – {t}</figcaption></figure>"
    else:
        cap_html += f"<figure class='cap'><div class='manque'>Capture à insérer : captures/{f}</div><figcaption><b>Figure {i}</b> – {t}</figcaption></figure>"

md = open(f"{D}/docs/rapport_l2/rapport_l2.md", encoding="utf-8").read()
item = re.compile(r"^\s*(?:[-*]|\d+\.)\s"); res = []
for l in md.split("\n"):
    if item.match(l) and res and res[-1].strip() and not item.match(res[-1]) and not res[-1].startswith(("|", ">", " ")):
        res.append("")
    res.append(l)
md = re.sub(r"(?m)^ {2,3}- ", "    - ", "\n".join(res))
body = markdown.markdown(md, extensions=["tables", "fenced_code", "sane_lists"])
body = body.replace("<p>[[FIGURE_PIPELINE]]</p>", fig).replace("<p>[[CAPTURES]]</p>", cap_html)
body = body.replace("<h1>7. Captures", "<h1 class='nb'>7. Captures")

toc = ["Architecture réalisée et écarts par rapport au livrable 1", "Résumé de la veille", "Choix d'ingestion",
       "Indexation, recherche et benchmarks", "Contrôle d'accès", "Résultats de l'évaluation", "Captures d'écran",
       "Difficultés rencontrées et répartition du travail"]
cover = f"""<section class='cover'>
<div class='top'>EMSI 2026 · Module IA générative multimodale · Pr. Mariam CHERRABI</div>
<div class='mid'><div class='kicker'>Livrable 2 sur 6</div><h1 class='ct'>MaintiDoc</h1>
<div class='cs'>Assistant documentaire multimodal et agentique pour la maintenance</div>
<div class='cl'>Ingestion, indexation et recherche multimodale avec contrôle d'accès</div></div>
<table class='meta'><tr><td>Équipe</td><td><b>{TEAM}</b></td></tr>
<tr><td>Membres</td><td>Amr EL BELLAOUI · Soulaimane ELYOUNESSI</td></tr>
<tr><td>Période</td><td>Semaine 2 · novembre – décembre 2026</td></tr>
<tr><td>Dépôt Git · tag</td><td><a href='{GIT}'>{GIT.replace('https://', '')}</a> · <b>v0.2-L2</b></td></tr>
<tr><td>Document associé</td><td>L2_MaintiDoc_{TEAM}_Veille.pdf</td></tr></table>
<div class='chiffres'><div><b>351</b><span>éléments indexés<br>(42 documents)</span></div><div><b>94,4 %</b><span>Recall@5<br>(deux configurations)</span></div>
<div><b>0,831</b><span>MRR@10<br>texte seul</span></div><div><b>30/30</b><span>tests d'accès<br>réussis</span></div></div>
<div class='toc'><h2>Sommaire</h2><ol>{''.join(f'<li>{t}</li>' for t in toc)}</ol></div></section>"""

css = open("/home/claude/work/build/style.css").read() + """
h1 { break-before: auto; } h1.nb { break-before: page; }
.cap { margin: 6px 0 10px; } .cap img { max-width: 100%; max-height: 80mm; } .cap.grand img { max-height: 150mm; } .cap.petit img { max-height: 58mm; } .cap img { border: 0.5px solid #bbb; }
.manque { height: 55mm; border: 1.5px dashed #b02a37; color: #b02a37; display: flex; align-items: center; justify-content: center; font-size: 10pt; }
.chiffres { display: flex; gap: 8px; margin-top: 8mm; } .chiffres div { flex: 1; border: 1px solid #c8d0da; border-radius: 6px; padding: 8px; text-align: center; background: #f4f6f9; }
.chiffres b { display: block; font-size: 17pt; color: #123a6b; } .chiffres span { font-size: 8pt; color: #555; }
pre { white-space: pre-wrap; word-break: break-all; }
"""
html = f"<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'><style>{css}</style></head><body>{cover}<div style='break-before:page'></div>{body}</body></html>"
open("/home/claude/work/build/rapport_l2.html", "w").write(html)

async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page()
        await pg.goto("file:///home/claude/work/build/rapport_l2.html")
        await pg.pdf(path=OUT, format="A4", print_background=True, display_header_footer=True, header_template="<div></div>",
            footer_template=f"<div style='font-size:7px;width:100%;padding:0 15mm;color:#666;font-family:DejaVu Sans;display:flex;justify-content:space-between'><span>L2 MaintiDoc – {TEAM}</span><span>page <span class='pageNumber'></span> / <span class='totalPages'></span></span></div>",
            margin=dict(top="13mm", bottom="15mm", left="15mm", right="15mm"))
        await b.close()
asyncio.run(main()); print("PDF ->", OUT)
