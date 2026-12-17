
import json
from pathlib import Path
from datetime import date, datetime

import requests
import streamlit as st
import pandas as pd
from dotenv import dotenv_values

# =========================================================
# 1. CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="Cockpit Cyber - TotalEnergies",
    page_icon="🔐",
    layout="wide"
)

BASE_DIR = Path(__file__).parent
DB_FILE = BASE_DIR / "veille_ds.json"
ENV_FILE = BASE_DIR / ".env"

env = dotenv_values(ENV_FILE)

TOKEN = env.get("NOTION_TOKEN")
VERSION = "2022-06-28"

DBS = {
    "Textes": env.get("NOTION_DB_TEXTES"),
    "Exigences": env.get("NOTION_DB_EXIGENCES"),
    "Contrôles": env.get("NOTION_DB_CONTROLES"),
    "Risques": env.get("NOTION_DB_RISQUES"),
    "Jurisprudence": env.get("NOTION_DB_JURISPRUDENCE"),
    "Lots d'action": env.get("NOTION_DB_LOTS"),
}

STATUTS = ["À valider", "Validée", "Corrigée", "Rejetée"]

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Notion-Version": VERSION,
    "Content-Type": "application/json"
}

# =========================================================
# 2. DONNEES LOCALES
# =========================================================

def charger_json():
    if not DB_FILE.exists():
        return []

    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def sauvegarder_json(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# =========================================================
# 3. API NOTION
# =========================================================

def notion_get(url):
    response = requests.get(
        url, headers=HEADERS, timeout=30
    )
    if not response.ok:
        raise Exception(
            f"Notion {response.status_code}: {response.text[:400]}"
        )
    return response.json()


def notion_query(database_id):
    """Récupère toutes les pages d'une base avec pagination."""

    if not TOKEN:
        raise Exception("NOTION_TOKEN absent du fichier .env")

    if not database_id:
        raise Exception("Identifiant de base absent du fichier .env")

    url = f"https://api.notion.com/v1/databases/{database_id}/query"
    results = []
    cursor = None

    while True:
        payload = {"page_size": 100}

        if cursor:
            payload["start_cursor"] = cursor

        response = requests.post(
            url,
            headers=HEADERS,
            json=payload,
            timeout=30
        )

        if not response.ok:
            raise Exception(
                f"Notion {response.status_code}: {response.text[:400]}"
            )

        result = response.json()
        results.extend(result.get("results", []))

        if not result.get("has_more"):
            break

        cursor = result.get("next_cursor")

    return results


def get_title(page):
    properties = page.get("properties", {})

    for name, prop in properties.items():
        if prop.get("type") == "title":
            return "".join(
                item.get("plain_text", "")
                for item in prop.get("title", [])
            )

    return "(Sans titre)"


def get_value(prop):
    """Convertit les propriétés Notion en valeurs lisibles."""

    if not prop:
        return ""

    kind = prop.get("type")

    if kind == "title":
        return "".join(
            x.get("plain_text", "") for x in prop.get("title", [])
        )

    if kind == "rich_text":
        return "".join(
            x.get("plain_text", "") for x in prop.get("rich_text", [])
        )

    if kind == "select":
        value = prop.get("select")
        return value.get("name", "") if value else ""

    if kind == "status":
        value = prop.get("status")
        return value.get("name", "") if value else ""

    if kind == "date":
        value = prop.get("date")
        return value.get("start", "") if value else ""

    if kind == "number":
        return prop.get("number")

    if kind == "url":
        return prop.get("url") or ""

    if kind == "relation":
        return [x["id"] for x in prop.get("relation", [])]

    if kind == "people":
        return [
            x.get("name", "Utilisateur")
            for x in prop.get("people", [])
        ]

    if kind == "checkbox":
        return prop.get("checkbox", False)

    return ""


def get_prop(page, name):
    return get_value(page.get("properties", {}).get(name))


@st.cache_data(ttl=60, show_spinner=False)
def charger_notion():
    """Charge les six bases Notion."""

    donnees = {}

    for name, database_id in DBS.items():
        donnees[name] = notion_query(database_id)

    return donnees


def mettre_a_jour_exigence(page_id, statut, commentaire, libelle=None):
    """Synchronise les propriétés de validation dans Notion."""

    properties = {
        "Statut validation": {
            "select": {"name": statut}
        },
        "Commentaire relecteur": {
            "rich_text": [
                {"type": "text", "text": {"content": commentaire[:2000]}}
            ] if commentaire else []
        }
    }

    if libelle is not None:
        properties["Libellé"] = {
            "title": [
                {"type": "text", "text": {"content": libelle[:2000]}}
            ]
        }

    response = requests.patch(
        f"https://api.notion.com/v1/pages/{page_id}",
        headers=HEADERS,
        json={"properties": properties},
        timeout=30
    )

    if not response.ok:
        raise Exception(
            f"Erreur Notion {response.status_code}: {response.text[:400]}"
        )

    return response.json()


# =========================================================
# 4. OUTILS D'AFFICHAGE
# =========================================================

def relation_names(ids, index):
    return ", ".join(
        index.get(page_id, page_id[:8])
        for page_id in ids
    )


def construire_index(pages):
    return {
        page["id"]: get_title(page)
        for collection in pages.values()
        for page in collection
    }


def table_base(pages, relation_index):
    lignes = []

    for page in pages:
        props = page.get("properties", {})
        ligne = {"Nom": get_title(page)}

        for name, prop in props.items():
            value = get_value(prop)

            if prop.get("type") == "relation":
                value = relation_names(value, relation_index)

            elif isinstance(value, list):
                value = ", ".join(str(x) for x in value)

            ligne[name] = value

        lignes.append(ligne)

    return pd.DataFrame(lignes)


def titre_section(emoji, titre, description):
    st.subheader(f"{emoji} {titre}")
    st.caption(description)


# =========================================================
# 5. EN-TETE ET NAVIGATION
# =========================================================

st.title("🔐 Cockpit Cyber - TotalEnergies")
st.caption(
    "Plateforme de veille, d'analyse et de validation "
    "des exigences de sécurité des données."
)

vue = st.sidebar.radio(
    "Navigation",
    [
        "1 - Fil de veille",
        "2 - Textes et matrices",
        "3 - Validation humaine",
        "4 - Pilotage et échéances"
    ]
)

st.sidebar.divider()
st.sidebar.caption("Référentiel cyber connecté à Notion")

# =========================================================
# 6. CHARGEMENT DES DONNEES
# =========================================================

data_json = charger_json()

if not TOKEN:
    st.error("Le NOTION_TOKEN est absent du fichier .env.")
    st.stop()

try:
    with st.spinner("Chargement des six bases Notion..."):
        bases = charger_notion()

except Exception as error:
    st.error(f"Impossible de charger Notion : {error}")
    st.stop()

index = construire_index(bases)

textes = bases["Textes"]
exigences = bases["Exigences"]
controles = bases["Contrôles"]
risques = bases["Risques"]
jurisprudence = bases["Jurisprudence"]
lots = bases["Lots d'action"]

# =========================================================
# 7. INDICATEURS GENERAUX
# =========================================================

statuts = [
    get_prop(page, "Statut validation")
    for page in exigences
]

a_valider = statuts.count("À valider")
validees = statuts.count("Validée")
corrigees = statuts.count("Corrigée")
rejetees = statuts.count("Rejetée")

c1, c2, c3, c4 = st.columns(4)

c1.metric("Exigences", len(exigences))
c2.metric("À valider", a_valider)
c3.metric("Validées", validees)
c4.metric("Rejetées", rejetees)

st.divider()

# =========================================================
# 8. VUE 1 - FIL DE VEILLE
# =========================================================

if vue == "1 - Fil de veille":

    titre_section(
        "📡",
        "Fil de veille",
        "Consultation des sources documentaires et des exigences cyber."
    )

    gravites = sorted(set(
        get_prop(page, "Gravité")
        for page in textes
        if get_prop(page, "Gravité")
    ))

    types = sorted(set(
        get_prop(page, "Type")
        for page in textes
        if get_prop(page, "Type")
    ))

    col1, col2 = st.columns(2)

    with col1:
        filtre_gravite = st.multiselect(
            "Filtrer par gravité",
            gravites,
            default=gravites
        )

    with col2:
        filtre_type = st.multiselect(
            "Filtrer par type",
            types,
            default=types
        )

    recherche = st.text_input("Rechercher une source ou une exigence")

    index_textes = {
        page["id"]: get_title(page)
        for page in textes
    }

    resultats = []

    for page in textes:
        gravite = get_prop(page, "Gravité")
        type_source = get_prop(page, "Type")
        titre = get_title(page)

        if gravite not in filtre_gravite:
            continue

        if type_source not in filtre_type:
            continue

        if recherche and recherche.lower() not in titre.lower():
            continue

        resultats.append(page)

    st.write(f"**{len(resultats)} source(s) affichée(s)**")

    for page in resultats:
        with st.container(border=True):
            st.markdown(f"### {get_title(page)}")

            col1, col2, col3 = st.columns(3)
            col1.write(f"**Type :** {get_prop(page, 'Type') or '—'}")
            col2.write(f"**Gravité :** {get_prop(page, 'Gravité') or '—'}")
            col3.write(f"**Date :** {get_prop(page, 'Date') or '—'}")

            resume = get_prop(page, "Résumé")
            if resume:
                st.write(resume)

            url = get_prop(page, "Source/URL")
            if url:
                st.markdown(f"[Consulter la source]({url})")

            exigences_liees = get_prop(page, "Exigences")
            if exigences_liees:
                st.markdown("**Exigences associées :**")
                for identifiant in exigences_liees:
                    st.write("- " + index.get(identifiant, identifiant))

# =========================================================
# 9. VUE 2 - TEXTES ET MATRICES
# =========================================================

elif vue == "2 - Textes et matrices":

    titre_section(
        "🔗",
        "Textes et matrices",
        "Exploration des six bases et de leurs relations."
    )

    onglets = st.tabs([
        "Textes",
        "Exigences",
        "Contrôles",
        "Risques",
        "Jurisprudence",
        "Lots d'action"
    ])

    collections = [
        textes,
        exigences,
        controles,
        risques,
        jurisprudence,
        lots
    ]

    for onglet, collection in zip(onglets, collections):
        with onglet:
            df = table_base(collection, index)
            st.write(f"**{len(df)} enregistrement(s)**")
            st.dataframe(
                df,
                width="stretch",
                hide_index=True
            )

    st.divider()
    st.markdown("### Cartographie des relations")

    relations = [
        ("Textes", "Exigences", "Exigences"),
        ("Textes", "Risques", "Risques"),
        ("Textes", "Jurisprudence", "Jurisprudence"),
        ("Exigences", "Contrôles", "Contrôles"),
        ("Contrôles", "Risques", "Risques"),
        ("Contrôles", "Lots d'action", "Lots d'action"),
        ("Risques", "Jurisprudence", "Jurisprudence"),
        ("Risques", "Lots d'action", "Lots d'action")
    ]

    for source, cible, propriete in relations:
        st.write(f"**{source} → {cible}**")

        for page in bases[source]:
            ids = get_prop(page, propriete)

            if ids:
                st.caption(
                    f"{get_title(page)} → "
                    f"{relation_names(ids, index)}"
                )

# =========================================================
# 10. VUE 3 - VALIDATION HUMAINE
# =========================================================

elif vue == "3 - Validation humaine":

    titre_section(
        "🧑‍⚖️",
        "Validation humaine",
        "Décision de l'analyste sur les exigences proposées."
    )

    filtre_statut = st.multiselect(
        "Filtrer par statut",
        STATUTS,
        default=STATUTS
    )

    for page in exigences:

        page_id = page["id"]
        libelle = get_title(page)
        statut_actuel = get_prop(page, "Statut validation") or "À valider"
        axe = get_prop(page, "Axe")
        commentaire_actuel = get_prop(page, "Commentaire relecteur")

        if statut_actuel not in filtre_statut:
            continue

        with st.container(border=True):

            st.markdown(f"### {libelle}")
            st.write(f"**Axe :** {axe or '—'}")
            st.write(f"**Statut actuel :** {statut_actuel}")

            with st.form(key=f"validation_{page_id}"):

                action = st.selectbox(
                    "Décision de l'analyste",
                    ["Aucune action", "Valider", "Corriger", "Rejeter"],
                    key=f"action_{page_id}"
                )

                nouveau_libelle = st.text_input(
                    "Libellé corrigé (pour l'action Corriger)",
                    value=libelle,
                    key=f"libelle_{page_id}"
                )

                commentaire = st.text_area(
                    "Commentaire de l'analyste",
                    value=commentaire_actuel,
                    key=f"commentaire_{page_id}"
                )

                envoyer = st.form_submit_button("Enregistrer la décision")

                if envoyer:

                    if action == "Aucune action":
                        st.warning("Choisis une action.")
                        continue

                    if action == "Valider":
                        nouveau_statut = "Validée"
                        libelle_final = None

                    elif action == "Corriger":
                        if not nouveau_libelle.strip():
                            st.error("Le libellé corrigé est obligatoire.")
                            continue

                        nouveau_statut = "Corrigée"
                        libelle_final = nouveau_libelle.strip()

                    else:
                        if not commentaire.strip():
                            st.error(
                                "Un commentaire est obligatoire pour rejeter."
                            )
                            continue

                        nouveau_statut = "Rejetée"
                        libelle_final = None

                    try:
                        # Mise à jour Notion
                        mettre_a_jour_exigence(
                            page_id,
                            nouveau_statut,
                            commentaire,
                            libelle_final
                        )

                        # Mise à jour JSON local
                        trouve = False

                        for element in data_json:
                            if element.get("notion_page_id") == page_id:
                                element["statut"] = nouveau_statut
                                element["commentaire"] = commentaire

                                if libelle_final is not None:
                                    element["libelle"] = libelle_final

                                trouve = True

                        if not trouve:
                            data_json.append({
                                "id": page_id,
                                "notion_page_id": page_id,
                                "libelle": libelle_final or libelle,
                                "axe": axe,
                                "statut": nouveau_statut,
                                "commentaire": commentaire
                            })

                        sauvegarder_json(data_json)
                        st.success(
                            f"Exigence enregistrée : {nouveau_statut}"
                        )
                        st.rerun()

                    except Exception as error:
                        st.error(
                            f"Échec de la synchronisation : {error}"
                        )

# =========================================================
# 11. VUE 4 - PILOTAGE ET ECHEANCES
# =========================================================

elif vue == "4 - Pilotage et échéances":

    titre_section(
        "📊",
        "Pilotage et échéances",
        "Suivi opérationnel des lots d'action et des mesures correctives."
    )

    avancements = [
        get_prop(page, "Avancement %")
        for page in lots
        if get_prop(page, "Avancement %") is not None
    ]

    moyenne = (
        sum(avancements) / len(avancements)
        if avancements else 0
    )

    col1, col2, col3 = st.columns(3)

    col1.metric("Lots d'action", len(lots))
    col2.metric("Avancement moyen", f"{moyenne:.1f} %")
    col3.metric("Exigences corrigées", corrigees)

    st.divider()
    st.markdown("### Suivi des lots")

    lignes = []

    for page in lots:
        lignes.append({
            "Lot": get_title(page),
            "Responsable": ", ".join(get_prop(page, "Responsable") or []),
            "Échéance": get_prop(page, "Échéance") or "",
            "Avancement (%)": get_prop(page, "Avancement %"),
            "Contrôles": relation_names(
                get_prop(page, "Contrôles"), index
            ),
            "Risques": relation_names(
                get_prop(page, "Risques"), index
            )
        })

    df_lots = pd.DataFrame(lignes)

    if not df_lots.empty:
        st.dataframe(
            df_lots,
            width="stretch",
            hide_index=True
        )

        if "Avancement (%)" in df_lots.columns:
            graphique = df_lots.dropna(
                subset=["Avancement (%)"]
            ).set_index("Lot")["Avancement (%)"]

            if not graphique.empty:
                st.markdown("### Progression des actions")
                st.bar_chart(graphique)

        st.markdown("### Échéances")

        aujourd_hui = date.today()

        for page in lots:
            echeance = get_prop(page, "Échéance")

            if not echeance:
                continue

            try:
                date_echeance = date.fromisoformat(echeance[:10])
                jours = (date_echeance - aujourd_hui).days

                if jours < 0:
                    st.error(
                        f"{get_title(page)} : échéance dépassée "
                        f"({date_echeance})"
                    )
                elif jours <= 30:
                    st.warning(
                        f"{get_title(page)} : échéance dans {jours} jour(s)"
                    )
                else:
                    st.info(
                        f"{get_title(page)} : échéance le {date_echeance}"
                    )

            except ValueError:
                st.write(f"{get_title(page)} : date non reconnue.")

    else:
        st.info("Aucun lot d'action enregistré dans Notion.")

# =========================================================
# 12. PIED DE PAGE
# =========================================================

st.divider()
st.caption(
    "Cockpit Cyber - TotalEnergies | "
    "Veille, analyse, validation humaine et pilotage."
)
