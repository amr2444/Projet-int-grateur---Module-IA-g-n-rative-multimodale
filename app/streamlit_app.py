"""Page de test MaintiDoc (livrable 2) : recherche multimodale et contrôle d'accès.

Lancement (l'API doit tourner) :
    uvicorn src.recherche.api:creer_app_production --factory --port 8000
    streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import os

import requests
import streamlit as st

API = os.getenv("MAINTIDOC_API", "http://localhost:8000")
TYPES = {"passage": "📄 Passage", "tableau": "📊 Tableau", "figure": "🖼️ Figure", "photo": "📷 Photo", "page": "🗂️ Page"}

st.set_page_config(page_title="MaintiDoc – recherche", page_icon="🔧", layout="wide")
st.title("MaintiDoc – recherche multimodale")
st.caption("Livrable 2 : ingestion, recherche texte + images, contrôle d'accès. "
           "La génération de réponse par le modèle vision-langage arrive en semaine 3.")

try:
    utilisateurs = requests.get(f"{API}/utilisateurs", timeout=5).json()
except requests.RequestException:
    st.error(f"API injoignable sur {API}. Lancez : uvicorn src.recherche.api:creer_app_production --factory --port 8000")
    st.stop()

with st.sidebar:
    st.header("Identité (fictive)")
    utilisateur = st.selectbox("Utilisateur", list(utilisateurs))
    st.write("Groupes :", ", ".join(utilisateurs[utilisateur]))
    st.header("Réglages")
    config = st.radio("Configuration", ["texte_images", "texte"],
                      format_func=lambda c: "Texte + images (RRF)" if c == "texte_images" else "Texte seul")
    k = st.slider("Nombre de résultats", 1, 10, 5)

entete = {"X-Utilisateur": utilisateur}
onglet_recherche, onglet_acces = st.tabs(["🔎 Recherche", "🔒 Ouvrir une page ou une image"])

with onglet_recherche:
    question = st.text_input("Question", placeholder="Ex. : Que signifie le voyant orange fixe avec le code P-21 ?")
    photo = st.file_uploader("Photo (facultatif)", type=["jpg", "jpeg", "png"])
    if photo:
        st.image(photo, width=260, caption="Photo envoyée")
    if st.button("Rechercher", type="primary") and (question or photo):
        fichiers = {"photo": (photo.name, photo.getvalue(), photo.type)} if photo else None
        r = requests.post(f"{API}/search", data={"question": question, "config": config, "k": k},
                          files=fichiers, headers=entete, timeout=120)
        if r.status_code != 200:
            st.error(f"Erreur {r.status_code} : {r.json().get('detail')}")
        else:
            rep = r.json()
            st.success(f"{len(rep['resultats'])} résultat(s) en {rep['duree_ms']} ms – listes fusionnées : "
                       f"{', '.join(rep['listes'])} – recherche limitée aux groupes : {', '.join(rep['groupes'])}")
            if not rep["resultats"]:
                st.info("Aucun document accessible ne correspond à cette question.")
            for res in rep["resultats"]:
                with st.container(border=True):
                    col_texte, col_image = st.columns([3, 1])
                    with col_texte:
                        st.markdown(f"**{res['rang']}. {TYPES.get(res['type_element'], res['type_element'])}"
                                    f"{' – ' + res['numero_element'] if res['numero_element'] else ''}**  \n"
                                    f"`{res['document_id']}` · page **{res['page']}** · version {res['version']} · "
                                    f"score RRF {res['score']:.4f}")
                        st.caption(" ; ".join(f"{nom} : rang {v['rang']} (cos {v['score']:.3f})"
                                              for nom, v in res["listes"].items()))
                        if res["extrait"]:
                            st.text(res["extrait"][:350])
                    with col_image:
                        url = res["url_image"] or res["url_page"]
                        img = requests.get(f"{API}{url.replace('#', '%23')}", headers=entete, timeout=30)
                        if img.status_code == 200:
                            st.image(img.content, use_container_width=True)

with onglet_acces:
    st.write("Tentative d'ouverture directe d'une page de document (contrôle à l'ouverture, PC3).")
    doc = st.text_input("document_id", value="plan_maintenance_pompes_2026")
    page = st.number_input("page", min_value=1, value=1)
    if st.button("Ouvrir la page"):
        r = requests.get(f"{API}/documents/{doc}/pages/{int(page)}", headers=entete, timeout=30)
        if r.status_code == 200:
            st.image(r.content, caption=f"{doc} – page {int(page)}", width=500)
        elif r.status_code == 403:
            st.error(f"⛔ Accès refusé (403) : « {doc} » n'est pas autorisé pour {utilisateur} "
                     f"({', '.join(utilisateurs[utilisateur])}). Tentative journalisée.")
        else:
            st.warning(f"Erreur {r.status_code} : {r.json().get('detail')}")
