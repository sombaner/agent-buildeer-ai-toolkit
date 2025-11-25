# Azure DevOps Health Assessment Agent

An AI-powered agent that analyzes Azure DevOps work items and SharePoint documents to assess project health and identify requirements gaps.

## Features

- **Work Item Health Assessment**: Analyzes Azure DevOps work items for completeness, staleness, and dependency health
- **SharePoint Integration**: Searches and extracts requirements from SharePoint documents
- **Requirements Gap Analysis**: Identifies missing work items for documented requirements
- **Comprehensive Reporting**: Generates reports in JSON, HTML, and Markdown formats
- **Actionable Recommendations**: Provides specific recommendations for improving project health

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                 Azure AI Foundry Agent                       │
│                (devops_health_agent.py)                      │
└───────────────────┬─────────────────────────────────────────┘
                    │
        ┌───────────┼───────────┐
        │           │           │
        ▼           ▼           ▼
┌──────────┐  ┌──────────┐  ┌──────────┐
│ Playwright│  │ Azure    │  │SharePoint│
│   MCP    │  │DevOps MCP│  │   MCP    │
└──────────┘  └──────────┘  └──────────┘
     │             │              │
     ▼             ▼              ▼
┌─────────┐  ┌──────────┐  ┌──────────┐
│ Browser │  │Azure     │  │SharePoint│
│Automation│  │DevOps API│  │Graph API │
└─────────┘  └──────────┘  └──────────┘
```

## Prerequisites

- Python 3.11+
- Node.js 18+
- Azure DevOps organization with Personal Access Token
- SharePoint site with service principal access
- Azure AI Foundry project (optional, for LLM-powered analysis)

## Installation

### Python Dependencies

```bash
pip install -r requirements-agent.txt
```

### Node.js MCP Servers

```bash
# Azure DevOps MCP Server
cd mcp-servers/azure-devops-mcp
npm install

# SharePoint MCP Server
cd mcp-servers/sharepoint-mcp
npm install
```

## Configuration

1. Copy the example environment file:

```bash
cp .env.example .env
```

2. Fill in your configuration values in `.env`:

### Required Environment Variables

| Variable | Description |
|----------|-------------|
| `AZURE_DEVOPS_ORG_URL` | Azure DevOps organization URL (e.g., `https://dev.azure.com/your-org`) |
| `AZURE_DEVOPS_PROJECT` | Azure DevOps project name |
| `AZURE_DEVOPS_PAT` | Personal Access Token with work item permissions |
| `SHAREPOINT_SITE_URL` | SharePoint site URL |
| `SHAREPOINT_TENANT_ID` | Azure AD tenant ID |
| `SHAREPOINT_CLIENT_ID` | Application (client) ID |
| `SHAREPOINT_CLIENT_SECRET` | Application client secret |
| `AZURE_AI_PROJECT_ENDPOINT` | Azure AI project endpoint |
| `AZURE_AI_MODEL_DEPLOYMENT` | Model deployment name |

### Optional Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `AZURE_DEVOPS_WORK_ITEM_TYPES` | `Bug,User Story,Task` | Work item types to analyze |
| `AZURE_DEVOPS_AREA_PATH` | - | Filter by area path |
| `AZURE_DEVOPS_ITERATION_PATH` | - | Filter by iteration path |
| `SHAREPOINT_DOCUMENT_LIBRARY` | `Documents` | Document library to search |
| `REQUIREMENT_KEYWORDS` | `shall,must,should,requirement` | Keywords for requirement extraction |
| `STALENESS_THRESHOLD_DAYS` | `30` | Days until a work item is stale |

## Usage

### Run Health Assessment

```bash
# Basic assessment (JSON output)
python main.py assess

# Generate HTML report
python main.py assess --format html --output report

# Generate Markdown report
python main.py assess --format markdown --output report

# Skip gap analysis
python main.py assess --no-gap-analysis
```

### Create Work Items for Gaps

```bash
# Dry run (show what would be created)
python main.py create-work-items --gap-file gaps.json --dry-run

# Actually create work items
python main.py create-work-items --gap-file gaps.json
```

### List Projects

```bash
python main.py list-projects
```

## Health Metrics

### Work Item Completeness

The agent checks for:
- Missing or short titles
- Missing or insufficient descriptions
- Missing acceptance criteria (for User Stories)
- Unassigned work items
- Missing priority
- Missing tags

### Staleness Assessment

- **Healthy**: Updated within the last 15 days
- **Warning**: Updated between 15-30 days ago
- **Critical**: Not updated for more than 60 days

### Dependency Health

- Orphaned work items (no parent for non-epic items)
- Blocked work items
- Work items with too many children

## Report Formats

### JSON

Complete machine-readable output with all metrics and data.

### HTML

Interactive report with:
- Summary cards with health statistics
- Progress bar for overall health score
- Detailed work items table
- Requirements gap analysis (if enabled)
- Color-coded status indicators

### Markdown

Formatted report suitable for:
- Wiki pages
- README files
- Documentation
- Pull request descriptions

## Development

### Project Structure

```
.
├── main.py                          # CLI entry point
├── requirements-agent.txt           # Python dependencies
├── .env.example                     # Environment variable template
├── src/
│   ├── __init__.py
│   ├── config.py                    # Configuration schemas
│   ├── agent/
│   │   ├── __init__.py
│   │   └── devops_health_agent.py   # Main agent implementation
│   ├── mcp/
│   │   ├── __init__.py
│   │   ├── azure_devops_integration.py  # Azure DevOps MCP client
│   │   └── sharepoint_integration.py    # SharePoint MCP client
│   └── reports/
│       ├── __init__.py
│       ├── requirements_analyzer.py     # Gap analysis module
│       └── devops_health_report.py      # Report generator
└── mcp-servers/
    ├── azure-devops-mcp/
    │   ├── package.json
    │   └── src/
    │       └── index.js             # Azure DevOps MCP server
    └── sharepoint-mcp/
        ├── package.json
        └── src/
            └── index.js             # SharePoint MCP server
```

### Running Tests

```bash
# Python tests (when added)
pytest tests/

# Node.js MCP server tests
cd mcp-servers/azure-devops-mcp && npm test
cd mcp-servers/sharepoint-mcp && npm test
```

## Azure AD App Registration

To use SharePoint integration, you need to register an application in Azure AD:

1. Go to Azure Portal > Azure Active Directory > App registrations
2. Create a new registration
3. Add the following API permissions:
   - Microsoft Graph
     - `Sites.Read.All` (Application)
     - `Files.Read.All` (Application)
4. Create a client secret
5. Grant admin consent for the permissions

## Security Considerations

- Store credentials in environment variables, never in code
- Use least-privilege permissions for service principals
- Rotate PATs and client secrets regularly
- Review and audit access logs periodically

## License

MIT
