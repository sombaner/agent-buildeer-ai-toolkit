#!/usr/bin/env node

/**
 * Azure DevOps MCP Server
 *
 * This MCP server provides tools for interacting with Azure DevOps,
 * including listing projects, querying work items, and creating new work items.
 */

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import * as azdev from "azure-devops-node-api";

// Environment configuration
const AZURE_DEVOPS_ORG_URL = process.env.AZURE_DEVOPS_ORG_URL;
const AZURE_DEVOPS_PAT = process.env.AZURE_DEVOPS_PAT;
const AZURE_DEVOPS_PROJECT = process.env.AZURE_DEVOPS_PROJECT;

// Validate required environment variables
function validateEnv() {
  if (!AZURE_DEVOPS_ORG_URL) {
    throw new Error("AZURE_DEVOPS_ORG_URL environment variable is required");
  }
  if (!AZURE_DEVOPS_PAT) {
    throw new Error("AZURE_DEVOPS_PAT environment variable is required");
  }
}

// Create Azure DevOps connection
async function getConnection() {
  validateEnv();
  const authHandler = azdev.getPersonalAccessTokenHandler(AZURE_DEVOPS_PAT);
  return new azdev.WebApi(AZURE_DEVOPS_ORG_URL, authHandler);
}

// Tool definitions
const TOOLS = [
  {
    name: "list_projects",
    description: "List all projects in the Azure DevOps organization",
    inputSchema: {
      type: "object",
      properties: {},
      required: [],
    },
  },
  {
    name: "query_work_items",
    description:
      "Query work items from Azure DevOps using WIQL or filters",
    inputSchema: {
      type: "object",
      properties: {
        project: {
          type: "string",
          description: "Project name",
        },
        work_item_types: {
          type: "array",
          items: { type: "string" },
          description: "Filter by work item types (e.g., Bug, User Story, Task)",
        },
        area_path: {
          type: "string",
          description: "Filter by area path",
        },
        iteration_path: {
          type: "string",
          description: "Filter by iteration path",
        },
        states: {
          type: "array",
          items: { type: "string" },
          description: "Filter by states",
        },
      },
      required: [],
    },
  },
  {
    name: "get_work_item",
    description: "Get a specific work item by ID with all details",
    inputSchema: {
      type: "object",
      properties: {
        id: {
          type: "number",
          description: "Work item ID",
        },
      },
      required: ["id"],
    },
  },
  {
    name: "get_work_item_relationships",
    description: "Get relationships (parent, children, related) for a work item",
    inputSchema: {
      type: "object",
      properties: {
        id: {
          type: "number",
          description: "Work item ID",
        },
      },
      required: ["id"],
    },
  },
  {
    name: "create_work_item",
    description: "Create a new work item in Azure DevOps",
    inputSchema: {
      type: "object",
      properties: {
        project: {
          type: "string",
          description: "Project name",
        },
        workItemType: {
          type: "string",
          description: "Type of work item (e.g., Bug, User Story, Task)",
        },
        title: {
          type: "string",
          description: "Work item title",
        },
        description: {
          type: "string",
          description: "Work item description",
        },
        assignedTo: {
          type: "string",
          description: "Person to assign the work item to",
        },
        areaPath: {
          type: "string",
          description: "Area path",
        },
        iterationPath: {
          type: "string",
          description: "Iteration path",
        },
        priority: {
          type: "number",
          description: "Priority (1-4)",
        },
        tags: {
          type: "array",
          items: { type: "string" },
          description: "Tags to add",
        },
      },
      required: ["project", "workItemType", "title"],
    },
  },
  {
    name: "get_board_configuration",
    description: "Get Azure Boards configuration for a project",
    inputSchema: {
      type: "object",
      properties: {
        project: {
          type: "string",
          description: "Project name",
        },
      },
      required: ["project"],
    },
  },
];

// Tool implementations
async function listProjects() {
  const connection = await getConnection();
  const coreApi = await connection.getCoreApi();
  const projects = await coreApi.getProjects();

  return projects.map((p) => ({
    id: p.id,
    name: p.name,
    description: p.description,
    state: p.state,
    url: p.url,
  }));
}

async function queryWorkItems(args) {
  const connection = await getConnection();
  const witApi = await connection.getWorkItemTrackingApi();
  const project = args.project || AZURE_DEVOPS_PROJECT;

  // Build WIQL query
  let whereClause = [];

  if (project) {
    whereClause.push(`[System.TeamProject] = '${project}'`);
  }

  if (args.work_item_types && args.work_item_types.length > 0) {
    const types = args.work_item_types
      .map((t) => `'${t}'`)
      .join(", ");
    whereClause.push(`[System.WorkItemType] IN (${types})`);
  }

  if (args.area_path) {
    whereClause.push(`[System.AreaPath] UNDER '${args.area_path}'`);
  }

  if (args.iteration_path) {
    whereClause.push(`[System.IterationPath] UNDER '${args.iteration_path}'`);
  }

  if (args.states && args.states.length > 0) {
    const states = args.states.map((s) => `'${s}'`).join(", ");
    whereClause.push(`[System.State] IN (${states})`);
  }

  const wiql = {
    query: `SELECT [System.Id], [System.Title], [System.WorkItemType], [System.State], [System.AssignedTo], [System.CreatedDate], [System.ChangedDate] FROM WorkItems${whereClause.length > 0 ? " WHERE " + whereClause.join(" AND ") : ""} ORDER BY [System.ChangedDate] DESC`,
  };

  const queryResult = await witApi.queryByWiql(wiql, project);

  if (!queryResult.workItems || queryResult.workItems.length === 0) {
    return [];
  }

  // Get work item details
  const ids = queryResult.workItems.map((wi) => wi.id);
  const workItems = await witApi.getWorkItems(
    ids,
    undefined,
    undefined,
    undefined,
    undefined,
    project
  );

  return workItems.map((wi) => ({
    id: wi.id,
    title: wi.fields["System.Title"],
    workItemType: wi.fields["System.WorkItemType"],
    state: wi.fields["System.State"],
    assignedTo: wi.fields["System.AssignedTo"]?.displayName,
    description: wi.fields["System.Description"],
    acceptanceCriteria: wi.fields["Microsoft.VSTS.Common.AcceptanceCriteria"],
    priority: wi.fields["Microsoft.VSTS.Common.Priority"],
    createdDate: wi.fields["System.CreatedDate"],
    changedDate: wi.fields["System.ChangedDate"],
    areaPath: wi.fields["System.AreaPath"],
    iterationPath: wi.fields["System.IterationPath"],
    tags: wi.fields["System.Tags"]?.split("; ") || [],
  }));
}

async function getWorkItem(args) {
  const connection = await getConnection();
  const witApi = await connection.getWorkItemTrackingApi();

  const workItem = await witApi.getWorkItem(
    args.id,
    undefined,
    undefined,
    undefined,
    undefined
  );

  if (!workItem) {
    return null;
  }

  // Get relationships
  const relations = workItem.relations || [];
  const parentRel = relations.find((r) => r.rel === "System.LinkTypes.Hierarchy-Reverse");
  const childRels = relations.filter((r) => r.rel === "System.LinkTypes.Hierarchy-Forward");
  const relatedRels = relations.filter((r) => r.rel === "System.LinkTypes.Related");

  const extractId = (url) => {
    const match = url.match(/workItems\/(\d+)/);
    return match ? parseInt(match[1], 10) : null;
  };

  return {
    id: workItem.id,
    title: workItem.fields["System.Title"],
    workItemType: workItem.fields["System.WorkItemType"],
    state: workItem.fields["System.State"],
    assignedTo: workItem.fields["System.AssignedTo"]?.displayName,
    description: workItem.fields["System.Description"],
    acceptanceCriteria: workItem.fields["Microsoft.VSTS.Common.AcceptanceCriteria"],
    priority: workItem.fields["Microsoft.VSTS.Common.Priority"],
    createdDate: workItem.fields["System.CreatedDate"],
    changedDate: workItem.fields["System.ChangedDate"],
    areaPath: workItem.fields["System.AreaPath"],
    iterationPath: workItem.fields["System.IterationPath"],
    tags: workItem.fields["System.Tags"]?.split("; ") || [],
    parentId: parentRel ? extractId(parentRel.url) : null,
    childIds: childRels.map((r) => extractId(r.url)).filter(Boolean),
    relatedIds: relatedRels.map((r) => extractId(r.url)).filter(Boolean),
  };
}

async function getWorkItemRelationships(args) {
  const connection = await getConnection();
  const witApi = await connection.getWorkItemTrackingApi();

  const workItem = await witApi.getWorkItem(
    args.id,
    undefined,
    undefined,
    4 // WorkItemExpand.Relations
  );

  if (!workItem) {
    return { parent: null, children: [], related: [] };
  }

  const relations = workItem.relations || [];

  const extractId = (url) => {
    const match = url.match(/workItems\/(\d+)/);
    return match ? parseInt(match[1], 10) : null;
  };

  return {
    parent: relations
      .filter((r) => r.rel === "System.LinkTypes.Hierarchy-Reverse")
      .map((r) => extractId(r.url))
      .filter(Boolean)[0] || null,
    children: relations
      .filter((r) => r.rel === "System.LinkTypes.Hierarchy-Forward")
      .map((r) => extractId(r.url))
      .filter(Boolean),
    related: relations
      .filter((r) => r.rel === "System.LinkTypes.Related")
      .map((r) => extractId(r.url))
      .filter(Boolean),
  };
}

async function createWorkItem(args) {
  const connection = await getConnection();
  const witApi = await connection.getWorkItemTrackingApi();

  const patchDocument = [
    {
      op: "add",
      path: "/fields/System.Title",
      value: args.title,
    },
  ];

  if (args.description) {
    patchDocument.push({
      op: "add",
      path: "/fields/System.Description",
      value: args.description,
    });
  }

  if (args.assignedTo) {
    patchDocument.push({
      op: "add",
      path: "/fields/System.AssignedTo",
      value: args.assignedTo,
    });
  }

  if (args.areaPath) {
    patchDocument.push({
      op: "add",
      path: "/fields/System.AreaPath",
      value: args.areaPath,
    });
  }

  if (args.iterationPath) {
    patchDocument.push({
      op: "add",
      path: "/fields/System.IterationPath",
      value: args.iterationPath,
    });
  }

  if (args.priority) {
    patchDocument.push({
      op: "add",
      path: "/fields/Microsoft.VSTS.Common.Priority",
      value: args.priority,
    });
  }

  if (args.tags && args.tags.length > 0) {
    patchDocument.push({
      op: "add",
      path: "/fields/System.Tags",
      value: args.tags.join("; "),
    });
  }

  const workItem = await witApi.createWorkItem(
    null,
    patchDocument,
    args.project,
    args.workItemType
  );

  return {
    id: workItem.id,
    title: workItem.fields["System.Title"],
    workItemType: args.workItemType,
    state: workItem.fields["System.State"],
    url: workItem._links?.html?.href,
  };
}

async function getBoardConfiguration(args) {
  const connection = await getConnection();
  const workApi = await connection.getWorkApi();
  const project = args.project || AZURE_DEVOPS_PROJECT;

  const teamContext = { project };

  try {
    const boards = await workApi.getBoards(teamContext);

    return {
      boards: boards.map((b) => ({
        id: b.id,
        name: b.name,
        columns: b.columns || [],
      })),
    };
  } catch (error) {
    return { boards: [], error: error.message };
  }
}

// Create and run the MCP server
async function main() {
  const server = new Server(
    {
      name: "azure-devops-mcp",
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
        case "list_projects":
          result = await listProjects();
          break;
        case "query_work_items":
          result = await queryWorkItems(args || {});
          break;
        case "get_work_item":
          result = await getWorkItem(args);
          break;
        case "get_work_item_relationships":
          result = await getWorkItemRelationships(args);
          break;
        case "create_work_item":
          result = await createWorkItem(args);
          break;
        case "get_board_configuration":
          result = await getBoardConfiguration(args || {});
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
  console.error("Azure DevOps MCP Server running on stdio");
}

main().catch(console.error);
