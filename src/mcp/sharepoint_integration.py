"""SharePoint MCP Server Integration.

This module provides MCP (Model Context Protocol) tool integration for SharePoint,
enabling the agent to search and read requirement documents from SharePoint sites.
"""

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


@dataclass
class SharePointDocument:
    """Represents a SharePoint document.

    Attributes:
        id: Document ID.
        name: Document name.
        web_url: Web URL to access the document.
        content_type: Content type (e.g., Document, PDF).
        size: Document size in bytes.
        created_date: Date when the document was created.
        modified_date: Date when the document was last modified.
        created_by: Person who created the document.
        modified_by: Person who last modified the document.
        library_name: Name of the document library.
        folder_path: Path within the library.
        content: Document content (when extracted).
    """

    id: str
    name: str
    web_url: str
    content_type: Optional[str] = None
    size: Optional[int] = None
    created_date: Optional[str] = None
    modified_date: Optional[str] = None
    created_by: Optional[str] = None
    modified_by: Optional[str] = None
    library_name: Optional[str] = None
    folder_path: Optional[str] = None
    content: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert document to dictionary."""
        return {
            "id": self.id,
            "name": self.name,
            "web_url": self.web_url,
            "content_type": self.content_type,
            "size": self.size,
            "created_date": self.created_date,
            "modified_date": self.modified_date,
            "created_by": self.created_by,
            "modified_by": self.modified_by,
            "library_name": self.library_name,
            "folder_path": self.folder_path,
            "content": self.content,
        }


@dataclass
class ExtractedRequirement:
    """Represents a requirement extracted from a SharePoint document.

    Attributes:
        id: Unique requirement identifier (generated or from document).
        text: The requirement text.
        source_document: Name of the source document.
        source_url: URL to the source document.
        page_number: Page number where the requirement was found (if applicable).
        section: Section or heading where the requirement was found.
        confidence: Confidence score for the extraction (0.0 to 1.0).
        requirement_type: Type of requirement (functional, non-functional, etc.).
        keywords_matched: Keywords that triggered the extraction.
    """

    id: str
    text: str
    source_document: str
    source_url: str
    page_number: Optional[int] = None
    section: Optional[str] = None
    confidence: float = 1.0
    requirement_type: Optional[str] = None
    keywords_matched: list[str] = None

    def __post_init__(self):
        """Initialize optional list fields."""
        if self.keywords_matched is None:
            self.keywords_matched = []

    def to_dict(self) -> dict[str, Any]:
        """Convert requirement to dictionary."""
        return {
            "id": self.id,
            "text": self.text,
            "source_document": self.source_document,
            "source_url": self.source_url,
            "page_number": self.page_number,
            "section": self.section,
            "confidence": self.confidence,
            "requirement_type": self.requirement_type,
            "keywords_matched": self.keywords_matched,
        }


class SharePointMCPClient:
    """MCP Client for SharePoint integration.

    This client communicates with the SharePoint MCP server to provide
    tools for searching and reading documents from SharePoint sites.
    """

    def __init__(
        self,
        site_url: str,
        tenant_id: str,
        client_id: str,
        client_secret: str,
        mcp_server_path: Optional[str] = None,
    ):
        """Initialize the SharePoint MCP client.

        Args:
            site_url: SharePoint site URL.
            tenant_id: Azure AD tenant ID.
            client_id: Application (client) ID.
            client_secret: Application client secret.
            mcp_server_path: Path to the MCP server script (optional).
        """
        self.site_url = site_url
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.client_secret = client_secret
        self._mcp_server_path = mcp_server_path or self._get_default_server_path()

    def _get_default_server_path(self) -> str:
        """Get the default path to the MCP server."""
        current_dir = Path(__file__).parent.parent.parent
        return str(current_dir / "mcp-servers" / "sharepoint-mcp" / "src" / "index.js")

    def _send_request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        """Send a request to the MCP server.

        Args:
            method: The MCP method to call.
            params: Parameters for the method.

        Returns:
            The response from the MCP server.
        """
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params,
        }

        env = os.environ.copy()
        env["SHAREPOINT_SITE_URL"] = self.site_url
        env["SHAREPOINT_TENANT_ID"] = self.tenant_id
        env["SHAREPOINT_CLIENT_ID"] = self.client_id
        env["SHAREPOINT_CLIENT_SECRET"] = self.client_secret

        try:
            result = subprocess.run(
                ["node", self._mcp_server_path],
                input=json.dumps(request),
                capture_output=True,
                text=True,
                env=env,
                timeout=120,
            )
            if result.returncode != 0:
                raise RuntimeError(f"MCP server error: {result.stderr}")
            return json.loads(result.stdout)
        except subprocess.TimeoutExpired:
            raise TimeoutError("MCP server request timed out")
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON response from MCP server: {e}")

    def search_documents(
        self,
        query: str,
        library_name: Optional[str] = None,
        file_types: Optional[list[str]] = None,
        max_results: int = 50,
    ) -> list[SharePointDocument]:
        """Search for documents in SharePoint.

        Args:
            query: Search query string.
            library_name: Filter by document library name.
            file_types: Filter by file extensions (e.g., ['docx', 'pdf']).
            max_results: Maximum number of results to return.

        Returns:
            List of SharePointDocument objects.
        """
        response = self._send_request("tools/call", {
            "name": "search_documents",
            "arguments": {
                "query": query,
                "libraryName": library_name,
                "fileTypes": file_types or [],
                "maxResults": max_results,
            },
        })

        documents = []
        for doc_data in response.get("result", {}).get("content", []):
            documents.append(SharePointDocument(
                id=doc_data.get("id", ""),
                name=doc_data.get("name", ""),
                web_url=doc_data.get("webUrl", ""),
                content_type=doc_data.get("contentType"),
                size=doc_data.get("size"),
                created_date=doc_data.get("createdDate"),
                modified_date=doc_data.get("modifiedDate"),
                created_by=doc_data.get("createdBy"),
                modified_by=doc_data.get("modifiedBy"),
                library_name=doc_data.get("libraryName"),
                folder_path=doc_data.get("folderPath"),
            ))
        return documents

    def get_document_content(
        self,
        document_id: str,
        extract_text: bool = True,
    ) -> SharePointDocument:
        """Get document content from SharePoint.

        Args:
            document_id: The document ID.
            extract_text: Whether to extract text content from the document.

        Returns:
            SharePointDocument with content populated.
        """
        response = self._send_request("tools/call", {
            "name": "get_document_content",
            "arguments": {
                "documentId": document_id,
                "extractText": extract_text,
            },
        })

        doc_data = response.get("result", {}).get("content", {})
        return SharePointDocument(
            id=doc_data.get("id", document_id),
            name=doc_data.get("name", ""),
            web_url=doc_data.get("webUrl", ""),
            content_type=doc_data.get("contentType"),
            size=doc_data.get("size"),
            created_date=doc_data.get("createdDate"),
            modified_date=doc_data.get("modifiedDate"),
            created_by=doc_data.get("createdBy"),
            modified_by=doc_data.get("modifiedBy"),
            library_name=doc_data.get("libraryName"),
            folder_path=doc_data.get("folderPath"),
            content=doc_data.get("content"),
        )

    def list_document_libraries(self) -> list[dict[str, Any]]:
        """List all document libraries in the SharePoint site.

        Returns:
            List of document library information dictionaries.
        """
        response = self._send_request("tools/call", {
            "name": "list_document_libraries",
            "arguments": {},
        })
        return response.get("result", {}).get("content", [])

    def list_library_contents(
        self,
        library_name: str,
        folder_path: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """List contents of a document library or folder.

        Args:
            library_name: Name of the document library.
            folder_path: Optional path to a specific folder.

        Returns:
            List of files and folders.
        """
        response = self._send_request("tools/call", {
            "name": "list_library_contents",
            "arguments": {
                "libraryName": library_name,
                "folderPath": folder_path,
            },
        })
        return response.get("result", {}).get("content", [])

    def extract_requirements(
        self,
        document_id: str,
        patterns: Optional[list[str]] = None,
    ) -> list[ExtractedRequirement]:
        """Extract requirements from a document.

        Args:
            document_id: The document ID.
            patterns: Regex patterns for identifying requirements.

        Returns:
            List of ExtractedRequirement objects.
        """
        response = self._send_request("tools/call", {
            "name": "extract_requirements",
            "arguments": {
                "documentId": document_id,
                "patterns": patterns or [],
            },
        })

        requirements = []
        for req_data in response.get("result", {}).get("content", []):
            requirements.append(ExtractedRequirement(
                id=req_data.get("id", ""),
                text=req_data.get("text", ""),
                source_document=req_data.get("sourceDocument", ""),
                source_url=req_data.get("sourceUrl", ""),
                page_number=req_data.get("pageNumber"),
                section=req_data.get("section"),
                confidence=req_data.get("confidence", 1.0),
                requirement_type=req_data.get("requirementType"),
                keywords_matched=req_data.get("keywordsMatched", []),
            ))
        return requirements
