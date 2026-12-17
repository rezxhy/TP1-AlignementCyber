
import os
import requests
from pathlib import Path
from dotenv import dotenv_values

BASE_DIR = Path(__file__).parent
env = dotenv_values(BASE_DIR / ".env")

TOKEN = env.get("NOTION_TOKEN")
VERSION = "2022-06-28"

DATABASES = {
    "Textes": env.get("NOTION_DB_TEXTES"),
    "Exigences": env.get("NOTION_DB_EXIGENCES"),
    "Contrôles": env.get("NOTION_DB_CONTROLES"),
    "Risques": env.get("NOTION_DB_RISQUES"),
    "Jurisprudence": env.get("NOTION_DB_JURISPRUDENCE"),
    "Lots d'action": env.get("NOTION_DB_LOTS"),
}

headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Notion-Version": VERSION,
    "Content-Type": "application/json",
}

if not TOKEN:
    raise SystemExit("NOTION_TOKEN absent du fichier .env")

for name, db_id in DATABASES.items():
    print(f"\n{'=' * 55}")
    print(f"BASE : {name}")
    print("=" * 55)

    if not db_id:
        print("Identifiant absent dans .env")
        continue

    response = requests.get(
        f"https://api.notion.com/v1/databases/{db_id}",
        headers=headers,
        timeout=30
    )

    if not response.ok:
        print(f"Erreur API : {response.status_code}")
        print(response.text[:500])
        continue

    database = response.json()

    for prop_name, prop in database.get("properties", {}).items():
        prop_type = prop.get("type")
        details = ""

        if prop_type == "relation":
            details = f" -> cible : {prop.get('relation', {}).get('database_id', '?')}"

        if prop_type in ("select", "status"):
            options = prop.get(prop_type, {}).get("options", [])
            details = " -> options : " + ", ".join(
                option["name"] for option in options
            )

        print(f"- {prop_name} | {prop_type}{details}")
