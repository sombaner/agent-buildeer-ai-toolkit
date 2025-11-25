#!/usr/bin/env node

/**
 * SharePoint MCP Server
 *
 * This MCP server provides tools for interacting with SharePoint,
 * including searching documents, reading content, and extracting requirements.
 */

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import { ConfidentialClientApplication } from "@azure/msal-node";
import { Client } from "@microsoft/microsoft-graph-client";

// Environment configuration
const SHAREPOINT_SITE_URL = process.env.SHAREPOINT_SITE_URL;
const SHAREPOINT_TENANT_ID = process.env.SHAREPOINT_TENANT_ID;
const SHAREPOINT_CLIENT_ID = process.env.SHAREPOINT_CLIENT_ID;
const SHAREPOINT_CLIENT_SECRET = process.env.SHAREPOINT_CLIENT_SECRET;

// Validate required environment variables
function validateEnv() {
  if (!SHAREPOINT_SITE_URL) {
    throw new Error("SHAREPOINT_SITE_URL environment variable is required");
  }
  if (!SHAREPOINT_TENANT_ID) {
    throw new Error("SHAREPOINT_TENANT_ID environment variable is required");
  }
  if (!SHAREPOINT_CLIENT_ID) {
    throw new Error("SHAREPOINT_CLIENT_ID environment variable is required");
  }
  if (!SHAREPOINT_CLIENT_SECRET) {
    throw new Error("SHAREPOINT_CLIENT_SECRET environment variable is required");
  }
}

// Create Microsoft Graph client with MSAL authentication
async function getGraphClient() {
  validateEnv();

  const msalConfig = {
    auth: {
      clientId: SHAREPOINT_CLIENT_ID,
      authority: `https://login.microsoftonline.com/${SHAREPOINT_TENANT_ID}`,
      clientSecret: SHAREPOINT_CLIENT_SECRET,
    },
  };

  const cca = new ConfidentialClientApplication(msalConfig);

  const tokenRequest = {
    scopes: ["https://graph.microsoft.com/.default"],
  };

  const response = await cca.acquireTokenByClientCredential(tokenRequest);

  return Client.init({
    authProvider: (done) => {
      done(null, response.accessToken);
    },
  });
}

// Extract site ID from SharePoint URL
function extractSiteInfo() {
  const url = new URL(SHAREPOINT_SITE_URL);
  const hostname = url.hostname;
  const sitePath = url.pathname;

  return {
    hostname,
    sitePath,
  };
}

// Tool definitions
const TOOLS = [
  {
    name: "search_documents",
    description: "Search for documents in SharePoint",
    inputSchema: {
      type: "object",
      properties: {
        query: {
          type: "string",
          description: "Search query string",
        },
        libraryName: {
          type: "string",
          description: "Filter by document library name",
        },
        fileTypes: {
          type: "array",
          items: { type: "string" },
          description: "Filter by file extensions (e.g., docx, pdf)",
        },
        maxResults: {
          type: "number",
          description: "Maximum number of results (default: 50)",
        },
      },
      required: ["query"],
    },
  },
  {
    name: "get_document_content",
    description: "Get document content and metadata from SharePoint",
    inputSchema: {
      type: "object",
      properties: {
        documentId: {
          type: "string",
          description: "The document ID",
        },
        extractText: {
          type: "boolean",
          description: "Whether to extract text content (default: true)",
        },
      },
      required: ["documentId"],
    },
  },
  {
    name: "list_document_libraries",
    description: "List all document libraries in the SharePoint site",
    inputSchema: {
      type: "object",
      properties: {},
      required: [],
    },
  },
  {
    name: "list_library_contents",
    description: "List contents of a document library or folder",
    inputSchema: {
      type: "object",
      properties: {
        libraryName: {
          type: "string",
          description: "Name of the document library",
        },
        folderPath: {
          type: "string",
          description: "Path to a specific folder within the library",
        },
      },
      required: ["libraryName"],
    },
  },
  {
    name: "extract_requirements",
    description:
      "Extract requirements from a document using pattern matching",
    inputSchema: {
      type: "object",
      properties: {
        documentId: {
          type: "string",
          description: "The document ID",
        },
        patterns: {
          type: "array",
          items: { type: "string" },
          description: "Regex patterns for identifying requirements",
        },
      },
      required: ["documentId"],
    },
  },
];

// Tool implementations
async function searchDocuments(args) {
  const client = await getGraphClient();
  const { hostname, sitePath } = extractSiteInfo();

  // Build search query
  let searchQuery = args.query;

  if (args.fileTypes && args.fileTypes.length > 0) {
    const fileTypeFilter = args.fileTypes
      .map((ext) => `FileExtension:${ext}`)
      .join(" OR ");
    searchQuery += ` (${fileTypeFilter})`;
  }

  try {
    // Get site ID
    const site = await client
      .api(`/sites/${hostname}:${sitePath}`)
      .get();

    // Search for documents
    const searchResponse = await client
      .api("/search/query")
      .post({
        requests: [
          {
            entityTypes: ["driveItem"],
            query: {
              queryString: searchQuery,
            },
            from: 0,
            size: args.maxResults || 50,
            fields: [
              "id",
              "name",
              "webUrl",
              "createdDateTime",
              "lastModifiedDateTime",
              "createdBy",
              "lastModifiedBy",
              "size",
              "parentReference",
            ],
          },
        ],
      });

    const results = [];
    const hits = searchResponse.value?.[0]?.hitsContainers?.[0]?.hits || [];

    for (const hit of hits) {
      const resource = hit.resource;
      results.push({
        id: resource.id,
        name: resource.name,
        webUrl: resource.webUrl,
        contentType: resource.file?.mimeType,
        size: resource.size,
        createdDate: resource.createdDateTime,
        modifiedDate: resource.lastModifiedDateTime,
        createdBy: resource.createdBy?.user?.displayName,
        modifiedBy: resource.lastModifiedBy?.user?.displayName,
        libraryName: resource.parentReference?.name,
        folderPath: resource.parentReference?.path,
      });
    }

    return results;
  } catch (error) {
    // Fallback to direct drive item listing if search fails
    console.error("Search failed, falling back to drive listing:", error.message);

    const site = await client
      .api(`/sites/${hostname}:${sitePath}`)
      .get();

    const drives = await client
      .api(`/sites/${site.id}/drives`)
      .get();

    const results = [];

    for (const drive of drives.value) {
      if (args.libraryName && drive.name !== args.libraryName) {
        continue;
      }

      const items = await client
        .api(`/drives/${drive.id}/root/children`)
        .get();

      for (const item of items.value) {
        if (item.file) {
          const name = item.name.toLowerCase();
          const matchesQuery = name.includes(args.query.toLowerCase());
          const matchesType =
            !args.fileTypes ||
            args.fileTypes.some((ext) => name.endsWith(`.${ext}`));

          if (matchesQuery && matchesType) {
            results.push({
              id: item.id,
              name: item.name,
              webUrl: item.webUrl,
              contentType: item.file.mimeType,
              size: item.size,
              createdDate: item.createdDateTime,
              modifiedDate: item.lastModifiedDateTime,
              createdBy: item.createdBy?.user?.displayName,
              modifiedBy: item.lastModifiedBy?.user?.displayName,
              libraryName: drive.name,
              driveId: drive.id,
            });
          }
        }
      }
    }

    return results.slice(0, args.maxResults || 50);
  }
}

async function getDocumentContent(args) {
  const client = await getGraphClient();
  const { hostname, sitePath } = extractSiteInfo();

  try {
    // Get site ID
    const site = await client
      .api(`/sites/${hostname}:${sitePath}`)
      .get();

    // Try to get item by ID from all drives
    const drives = await client
      .api(`/sites/${site.id}/drives`)
      .get();

    let item = null;
    let driveId = null;

    for (const drive of drives.value) {
      try {
        item = await client
          .api(`/drives/${drive.id}/items/${args.documentId}`)
          .get();
        driveId = drive.id;
        break;
      } catch {
        // Item not in this drive, continue
      }
    }

    if (!item) {
      throw new Error(`Document not found: ${args.documentId}`);
    }

    let content = null;

    if (args.extractText !== false) {
      try {
        // Try to get text content (works for some file types)
        const contentResponse = await client
          .api(`/drives/${driveId}/items/${args.documentId}/content`)
          .responseType("text")
          .get();

        content = contentResponse;
      } catch (contentError) {
        // Content extraction not available for this file type
        content = `[Content extraction not available for ${item.file?.mimeType}]`;
      }
    }

    return {
      id: item.id,
      name: item.name,
      webUrl: item.webUrl,
      contentType: item.file?.mimeType,
      size: item.size,
      createdDate: item.createdDateTime,
      modifiedDate: item.lastModifiedDateTime,
      createdBy: item.createdBy?.user?.displayName,
      modifiedBy: item.lastModifiedBy?.user?.displayName,
      content,
    };
  } catch (error) {
    throw new Error(`Failed to get document content: ${error.message}`);
  }
}

async function listDocumentLibraries() {
  const client = await getGraphClient();
  const { hostname, sitePath } = extractSiteInfo();

  const site = await client
    .api(`/sites/${hostname}:${sitePath}`)
    .get();

  const drives = await client
    .api(`/sites/${site.id}/drives`)
    .get();

  return drives.value.map((drive) => ({
    id: drive.id,
    name: drive.name,
    description: drive.description,
    driveType: drive.driveType,
    webUrl: drive.webUrl,
    quota: drive.quota,
  }));
}

async function listLibraryContents(args) {
  const client = await getGraphClient();
  const { hostname, sitePath } = extractSiteInfo();

  const site = await client
    .api(`/sites/${hostname}:${sitePath}`)
    .get();

  const drives = await client
    .api(`/sites/${site.id}/drives`)
    .get();

  const drive = drives.value.find((d) => d.name === args.libraryName);

  if (!drive) {
    throw new Error(`Document library not found: ${args.libraryName}`);
  }

  let endpoint = `/drives/${drive.id}/root/children`;

  if (args.folderPath) {
    endpoint = `/drives/${drive.id}/root:/${args.folderPath}:/children`;
  }

  const items = await client.api(endpoint).get();

  return items.value.map((item) => ({
    id: item.id,
    name: item.name,
    type: item.folder ? "folder" : "file",
    webUrl: item.webUrl,
    size: item.size,
    createdDate: item.createdDateTime,
    modifiedDate: item.lastModifiedDateTime,
    mimeType: item.file?.mimeType,
    childCount: item.folder?.childCount,
  }));
}

async function extractRequirements(args) {
  const document = await getDocumentContent({
    documentId: args.documentId,
    extractText: true,
  });

  if (!document.content) {
    return [];
  }

  const patterns = args.patterns || [
    "\\bshall\\b",
    "\\bmust\\b",
    "\\bshould\\b",
    "\\brequirement[s]?\\b",
    "REQ-\\d+",
  ];

  const requirements = [];
  let reqId = 1;

  // Split content into sentences/lines using sentence boundaries and line breaks
  // This pattern splits on sentence-ending punctuation followed by whitespace/newlines
  const lines = document.content.split(/(?<=[.!?])\s+|\n+/);

  for (const line of lines) {
    const trimmedLine = line.trim();
    if (!trimmedLine || trimmedLine.length < 10) {
      continue;
    }

    const matchedKeywords = [];

    for (const pattern of patterns) {
      const regex = new RegExp(pattern, "gi");
      if (regex.test(trimmedLine)) {
        matchedKeywords.push(pattern);
      }
    }

    if (matchedKeywords.length > 0) {
      requirements.push({
        id: `REQ-${document.name}-${reqId++}`,
        text: trimmedLine,
        sourceDocument: document.name,
        sourceUrl: document.webUrl,
        confidence: Math.min(1.0, 0.5 + matchedKeywords.length * 0.2),
        keywordsMatched: matchedKeywords,
      });
    }
  }

  return requirements;
}

// Create and run the MCP server
async function main() {
  const server = new Server(
    {
      name: "sharepoint-mcp",
      version: "1.0.0",
    },
    {
      capabilities: {
        tools: {},
      },
    }
  );

  // Handle list tools request
  server.setRequestHandler(ListToolsRequestSchema, async () => {
    return { tools: TOOLS };
  });

  // Handle tool calls
  server.setRequestHandler(CallToolRequestSchema, async (request) => {
    const { name, arguments: args } = request.params;

    try {
      let result;

      switch (name) {
        case "search_documents":
          result = await searchDocuments(args);
          break;
        case "get_document_content":
          result = await getDocumentContent(args);
          break;
        case "list_document_libraries":
          result = await listDocumentLibraries();
          break;
        case "list_library_contents":
          result = await listLibraryContents(args);
          break;
        case "extract_requirements":
          result = await extractRequirements(args);
          break;
        default:
          throw new Error(`Unknown tool: ${name}`);
      }

      return {
        content: [
          {
            type: "text",
            text: JSON.stringify(result, null, 2),
          },
        ],
      };
    } catch (error) {
      return {
        content: [
          {
            type: "text",
            text: JSON.stringify({ error: error.message }),
          },
        ],
        isError: true,
      };
    }
  });

  // Start server
  const transport = new StdioServerTransport();
  await server.connect(transport);
  console.error("SharePoint MCP Server running on stdio");
}

main().catch(console.error);
