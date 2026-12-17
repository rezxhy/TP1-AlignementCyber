
import { generateText, Output, tool, stepCountIs } from "ai";
import { google } from "@ai-sdk/google";
import { z } from "zod";
import { readFileSync, writeFileSync, existsSync } from "node:fs";

// 1. Chargement du Skill Cyber
const skillPath = ".agents/skills/total-data-security-audit/SKILL.md";

if (!existsSync(skillPath)) {
  throw new Error(`Skill introuvable : ${skillPath}`);
}

const skill = readFileSync(skillPath, "utf8");

// 2. Récupération des arguments
const [fichier, texteId] = process.argv.slice(2);

if (!fichier || !texteId) {
  throw new Error(
    "Usage : node --env-file=.env --import tsx agent.ts texte.txt ID_TEXTE"
  );
}

if (!existsSync(fichier)) {
  throw new Error(`Fichier de veille introuvable : ${fichier}`);
}

// 3. Vérification des variables d'environnement
if (!process.env.GEMINI_MODEL) {
  throw new Error("GEMINI_MODEL manquant dans .env");
}

if (!process.env.NOTION_TOKEN) {
  throw new Error("NOTION_TOKEN manquant dans .env");
}

if (!process.env.NOTION_DB_EXIGENCES) {
  throw new Error("NOTION_DB_EXIGENCES manquant dans .env");
}

// 4. Initialisation du modèle Gemini
const model = google(process.env.GEMINI_MODEL);

// 5. Schéma de sortie structurée
const schema = z.object({
  libelle: z.string(),
  axe: z.enum([
    "Stockage",
    "Accès IAM",
    "Chiffrement",
    "Exfiltration",
  ]),
  gravite: z.enum([
    "Critique",
    "Haute",
    "Moyenne",
  ]),
  justification: z.string(),
});

// 6. Génération de l'exigence
console.log("Analyse du texte de veille en cours...");

const { output } = await generateText({
  model,
  instructions: skill,
  prompt: readFileSync(fichier, "utf8"),
  output: Output.object({ schema }),
});

if (!output) {
  throw new Error("Gemini n'a pas généré d'exigence.");
}

console.log("Exigence générée :", output);

// 7. Sauvegarde locale dans veille_ds.json
const DB = "veille_ds.json";

const data = existsSync(DB)
  ? JSON.parse(readFileSync(DB, "utf8"))
  : [];

const entree = {
  id: crypto.randomUUID(),
  ...output,
  statut: "À valider",
  commentaire: "",
  texte_id: texteId,
  notion_page_id: "",
};

data.push(entree);

const save = () => {
  writeFileSync(DB, JSON.stringify(data, null, 2));
};

save();

console.log("Exigence sauvegardée localement.");

// 8. Préparation de la création Notion avec protection anti-doublons

type NotionResult = {
  success: boolean;
  id?: string;
  message: string;
};

// Cette promesse garantit une seule création,
// même si Gemini appelle plusieurs fois le même outil.
let creationPromise: Promise<NotionResult> | undefined;

const createNotionPage = async (): Promise<NotionResult> => {
  console.log("Envoi de l'exigence vers Notion...");

  const res = await fetch("https://api.notion.com/v1/pages", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${process.env.NOTION_TOKEN}`,
      "Notion-Version": "2022-06-28",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      parent: {
        database_id: process.env.NOTION_DB_EXIGENCES,
      },
      properties: {
        "Libellé": {
          title: [
            {
              text: {
                content: output.libelle,
              },
            },
          ],
        },
        "Statut validation": {
          select: {
            name: "À valider",
          },
        },
        "Textes": {
          relation: [
            {
              id: texteId,
            },
          ],
        },
      },
    }),
  });

  const page = await res.json();

  if (!res.ok) {
    console.error("Erreur Notion API :", res.status);
    console.error(JSON.stringify(page, null, 2));

    throw new Error(
      page.message || "Erreur inconnue de l'API Notion"
    );
  }

  entree.notion_page_id = page.id;
  save();

  console.log("Page Notion créée :", page.id);

  return {
    success: true,
    id: page.id,
    message: "Exigence ajoutée dans Notion.",
  };
};

// 9. Appel du Tool Calling avec Gemini
const pushNotion = tool({
  description:
    "Ajoute l'exigence analysée dans la base Notion Exigences. Une seule page doit être créée.",

  inputSchema: z.object({
    confirmer: z.boolean().describe(
      "Confirmer la création de l'exigence dans Notion."
    ),
  }),

  execute: async ({ confirmer }) => {
    if (!confirmer) {
      return {
        success: false,
        message: "Création annulée.",
      };
    }

    // Tous les appels simultanés partagent
    // la même promesse de création.
    if (!creationPromise) {
      creationPromise = createNotionPage();
    }

    return await creationPromise;
  },
});

console.log("Appel du Tool Calling avec Gemini...");

await generateText({
  model,
  instructions: skill,
  prompt: `Ajoute cette exigence dans la base Notion Exigences :

${output.libelle}

Utilise l'outil pushNotion pour effectuer la création.
Confirme la création avec le paramètre confirmer à true.`,
  tools: {
    pushNotion,
  },
  toolChoice: "required",
  stopWhen: stepCountIs(1),
});

// 10. Résultat final
console.log("================================");

if (entree.notion_page_id) {
  console.log("SUCCÈS : Exigence créée dans Notion");
  console.log("Une seule page a été créée.");
  console.log("ID Notion :", entree.notion_page_id);
} else {
  console.log("Échec du push Notion");
  console.log("L'exigence est conservée localement.");
}

console.log("================================");
console.log("Exigence finale :", entree);
