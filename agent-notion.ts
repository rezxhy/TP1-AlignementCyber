
import { generateText, Output, tool, stepCountIs } from "ai";
import { google } from "@ai-sdk/google";
import { z } from "zod";
import {
  readFileSync,
  writeFileSync,
  existsSync,
} from "node:fs";

// ==========================================
// 1. CONFIGURATION ET CHARGEMENT DU SKILL
// ==========================================

const skillPath =
  ".agents/skills/total-data-security-audit/SKILL.md";

if (!existsSync(skillPath)) {
  throw new Error(`Skill introuvable : ${skillPath}`);
}

const skill = readFileSync(skillPath, "utf8");

// ==========================================
// 2. RÉCUPÉRATION DE L'ID NOTION
// ==========================================

const [rawTexteId] = process.argv.slice(2);

if (!rawTexteId) {
  throw new Error(
    "Usage : node --env-file=.env --import tsx agent-notion.ts ID_PAGE_NOTION"
  );
}

// Normalisation des identifiants Notion au format UUID.
function normalizeNotionId(id: string): string {
  const clean = id.replace(/-/g, "");

  if (!/^[0-9a-fA-F]{32}$/.test(clean)) {
    throw new Error(`Identifiant Notion invalide : ${id}`);
  }

  return [
    clean.slice(0, 8),
    clean.slice(8, 12),
    clean.slice(12, 16),
    clean.slice(16, 20),
    clean.slice(20),
  ].join("-");
}

const texteId = normalizeNotionId(rawTexteId);

// ==========================================
// 3. VÉRIFICATION DES VARIABLES .ENV
// ==========================================

if (!process.env.GEMINI_MODEL) {
  throw new Error("GEMINI_MODEL manquant dans .env");
}

if (!process.env.NOTION_TOKEN) {
  throw new Error("NOTION_TOKEN manquant dans .env");
}

if (!process.env.NOTION_DB_EXIGENCES) {
  throw new Error("NOTION_DB_EXIGENCES manquant dans .env");
}

const notionDbId = normalizeNotionId(
  process.env.NOTION_DB_EXIGENCES
);

const notionHeaders = {
  Authorization: `Bearer ${process.env.NOTION_TOKEN}`,
  "Notion-Version": "2022-06-28",
  "Content-Type": "application/json",
};

// ==========================================
// 4. FONCTION DE RÉCUPÉRATION DU CONTENU
// ==========================================

async function getNotionPageText(
  pageId: string
): Promise<string> {

  console.log("Connexion à l'API Notion...");
  console.log("Récupération de la page :", pageId);

  // Vérification de l'existence et de l'accès à la page.
  const pageResponse = await fetch(
    `https://api.notion.com/v1/pages/${pageId}`,
    {
      method: "GET",
      headers: notionHeaders,
    }
  );

  const page = await pageResponse.json() as any;

  if (!pageResponse.ok) {
    throw new Error(
      `Impossible de récupérer la page Notion : ${page.message || pageResponse.status}`
    );
  }

  // Récupération paginée des blocs.
  async function getBlocks(blockId: string): Promise<any[]> {
    const allBlocks: any[] = [];
    let cursor: string | undefined;

    do {
      const url = new URL(
        `https://api.notion.com/v1/blocks/${blockId}/children`
      );

      url.searchParams.set("page_size", "100");

      if (cursor) {
        url.searchParams.set("start_cursor", cursor);
      }

      const response = await fetch(url, {
        method: "GET",
        headers: notionHeaders,
      });

      const result = await response.json() as any;

      if (!response.ok) {
        throw new Error(
          `Erreur lors de la lecture des blocs : ${result.message || response.status}`
        );
      }

      allBlocks.push(...result.results);

      cursor = result.has_more
        ? result.next_cursor ?? undefined
        : undefined;

    } while (cursor);

    return allBlocks;
  }

  // Extraction du texte, y compris les blocs imbriqués.
  async function extractBlocks(
    blockId: string,
    depth = 0
  ): Promise<string[]> {

    if (depth > 8) {
      return ["[Profondeur maximale de blocs atteinte]"];
    }

    const blocks = await getBlocks(blockId);
    const lines: string[] = [];

    for (const block of blocks) {
      const type = block.type;
      const content = block[type];

      // Paragraphes, titres, listes et autres blocs rich_text.
      if (content?.rich_text) {
        const text = content.rich_text
          .map((item: any) => item.plain_text ?? "")
          .join("");

        if (text.trim()) {
          lines.push(text);
        }
      }

      // Légendes des images et fichiers.
      if (content?.caption?.length) {
        const caption = content.caption
          .map((item: any) => item.plain_text ?? "")
          .join("");

        if (caption.trim()) {
          lines.push(`[Légende] ${caption}`);
        }
      }

      // Contenu des tableaux.
      if (type === "table_row" && content?.cells) {
        const cells = content.cells.map((cell: any[]) =>
          cell.map((item: any) => item.plain_text ?? "").join("")
        );

        lines.push(cells.join(" | "));
      }

      // Contenu des blocs enfants.
      if (block.has_children) {
        const children = await extractBlocks(
          block.id,
          depth + 1
        );

        lines.push(...children);
      }
    }

    return lines;
  }

  const lines = await extractBlocks(pageId);
  const text = lines.join("\n").trim();

  if (!text) {
    throw new Error(
      "La page Notion est vide ou ne contient aucun texte exploitable."
    );
  }

  return text;
}

// ==========================================
// 5. INITIALISATION DE GEMINI
// ==========================================

const model = google(process.env.GEMINI_MODEL);

// ==========================================
// 6. SCHÉMA DE SORTIE STRUCTURÉE
// ==========================================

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

// ==========================================
// 7. SAUVEGARDE JSON
// ==========================================

const DB = "veille_ds.json";

const data: any[] = existsSync(DB)
  ? JSON.parse(readFileSync(DB, "utf8"))
  : [];

if (!Array.isArray(data)) {
  throw new Error("veille_ds.json doit contenir un tableau JSON.");
}

const save = () => {
  writeFileSync(DB, JSON.stringify(data, null, 2));
};

// ==========================================
// 8. ANALYSE DE LA PAGE NOTION
// ==========================================

console.log("================================");
console.log("AGENT CYBER - MODE NOTION");
console.log("================================");

const texte = await getNotionPageText(texteId);

console.log("Page Notion récupérée avec succès.");
console.log("Nombre de caractères :", texte.length);

console.log("Analyse Gemini en cours...");

const { output } = await generateText({
  model,
  instructions: skill,
  prompt: `
Voici le contenu d'une source documentaire récupérée
directement depuis la base Notion Textes.

Analyse cette source en respectant strictement
les consignes du SKILL.md.

Ne crée qu'une seule exigence prioritaire.
N'invente aucune information absente de la source.

CONTENU DE LA SOURCE :

${texte}
`,
  output: Output.object({ schema }),
});

if (!output) {
  throw new Error("Gemini n'a pas généré d'exigence.");
}

console.log("Exigence générée :", output);

// ==========================================
// 9. ENREGISTREMENT LOCAL
// ==========================================

const entree = {
  id: crypto.randomUUID(),
  ...output,
  statut: "À valider",
  commentaire: "",
  texte_id: texteId,
  notion_page_id: "",
};

data.push(entree);
save();

console.log("Exigence sauvegardée dans veille_ds.json.");

// ==========================================
// 10. CRÉATION DE LA PAGE NOTION
// ==========================================

type NotionResult = {
  success: boolean;
  id?: string;
  message: string;
};

let creationPromise: Promise<NotionResult> | undefined;

const createNotionPage = async (): Promise<NotionResult> => {

  console.log("Création de l'exigence dans Notion...");

  const response = await fetch(
    "https://api.notion.com/v1/pages",
    {
      method: "POST",
      headers: notionHeaders,
      body: JSON.stringify({
        parent: {
          database_id: notionDbId,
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
    }
  );

  const page = await response.json() as any;

  if (!response.ok) {
    console.error("Erreur Notion :", response.status);
    console.error(page);

    throw new Error(
      page.message || "Erreur inconnue de l'API Notion."
    );
  }

  entree.notion_page_id = page.id;
  save();

  console.log("Page créée dans Notion :", page.id);

  return {
    success: true,
    id: page.id,
    message: "Exigence ajoutée dans Notion.",
  };
};

// ==========================================
// 11. TOOL CALLING GEMINI
// ==========================================

const pushNotion = tool({
  description:
    "Ajoute une seule exigence analysée dans la base Notion Exigences.",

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

    if (!creationPromise) {
      creationPromise = createNotionPage();
    }

    return await creationPromise;
  },
});

// ==========================================
// 12. EXÉCUTION DU TOOL CALLING
// ==========================================

console.log("Appel du Tool Calling avec Gemini...");

await generateText({
  model,
  instructions: skill,
  prompt: `
Ajoute cette exigence dans la base Notion Exigences :

Libellé : ${output.libelle}
Axe : ${output.axe}
Gravité : ${output.gravite}
Justification : ${output.justification}

Utilise pushNotion pour effectuer la création.
Confirme la création avec confirmer à true.
`,
  tools: {
    pushNotion,
  },
  toolChoice: "required",
  stopWhen: stepCountIs(1),
});

// ==========================================
// 13. RÉSULTAT FINAL
// ==========================================

console.log("================================");

if (entree.notion_page_id) {
  console.log("SUCCÈS : EXIGENCE CRÉÉE DANS NOTION");
  console.log("Une seule création pendant cette exécution.");
  console.log("ID Notion :", entree.notion_page_id);
} else {
  console.log("Échec du push Notion.");
  console.log("L'exigence reste sauvegardée localement.");
}

console.log("================================");
console.log("Exigence finale :", entree);
