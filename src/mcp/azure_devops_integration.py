"""Azure DevOps MCP Server Integration.

This module provides MCP (Model Context Protocol) tool integration for Azure DevOps,
enabling the agent to interact with Azure DevOps services for work item health assessment.
"""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


@dataclass
class WorkItem:
    """Represents an Azure DevOps work item.

    Attributes:
        id: Work item ID.
        title: Work item title.
        work_item_type: Type of work item (e.g., Bug, User Story, Task).
        state: Current state of the work item.
        assigned_to: Person assigned to the work item.
        description: Work item description.
        acceptance_criteria: Acceptance criteria (for user stories).
        priority: Priority level.
        created_date: Date when the work item was created.
        changed_date: Date when the work item was last changed.
        area_path: Area path.
        iteration_path: Iteration path.
        parent_id: ID of the parent work item.
        child_ids: List of child work item IDs.
        related_ids: List of related work item IDs.
        tags: List of tags.
    """

    id: int
    title: str
    work_item_type: str
    state: str
    assigned_to: Optional[str] = None
    description: Optional[str] = None
    acceptance_criteria: Optional[str] = None
    priority: Optional[int] = None
    created_date: Optional[str] = None
    changed_date: Optional[str] = None
    area_path: Optional[str] = None
    iteration_path: Optional[str] = None
    parent_id: Optional[int] = None
    child_ids: list[int] = None
    related_ids: list[int] = None
    tags: list[str] = None

    def __post_init__(self):
        """Initialize optional list fields."""
        if self.child_ids is None:
            self.child_ids = []
        if self.related_ids is None:
            self.related_ids = []
        if self.tags is None:
            self.tags = []

    def to_dict(self) -> dict[str, Any]:
        """Convert work item to dictionary."""
        return {
            "id": self.id,
            "title": self.title,
            "work_item_type": self.work_item_type,
            "state": self.state,
            "assigned_to": self.assigned_to,
            "description": self.description,
            "acceptance_criteria": self.acceptance_criteria,
            "priority": self.priority,
            "created_date": self.created_date,
            "changed_date": self.changed_date,
            "area_path": self.area_path,
            "iteration_path": self.iteration_path,
            "parent_id": self.parent_id,
            "child_ids": self.child_ids,
            "related_ids": self.related_ids,
            "tags": self.tags,
        }


class AzureDevOpsMCPClient:
    """MCP Client for Azure DevOps integration.

    This client communicates with the Azure DevOps MCP server to provide
    tools for interacting with Azure DevOps services.
    """

    def __init__(
        self,
        organization_url: str,
        project_name: str,
        pat_token: str,
        mcp_server_path: Optional[str] = None,
    ):
        """Initialize the Azure DevOps MCP client.

        Args:
            organization_url: Azure DevOps organization URL.
            project_name: Azure DevOps project name.
            pat_token: Personal Access Token for authentication.
            mcp_server_path: Path to the MCP server script (optional).
        """
        self.organization_url = organization_url
        self.project_name = project_name
        self.pat_token = pat_token
        self._mcp_server_path = mcp_server_path or self._get_default_server_path()
        self._process: Optional[subprocess.Popen] = None

    def _get_default_server_path(self) -> str:
        """Get the default path to the MCP server."""
        current_dir = Path(__file__).parent.parent.parent
        return str(current_dir / "mcp-servers" / "azure-devops-mcp" / "src" / "index.js")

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
        env["AZURE_DEVOPS_ORG_URL"] = self.organization_url
        env["AZURE_DEVOPS_PROJECT"] = self.project_name
        env["AZURE_DEVOPS_PAT"] = self.pat_token

        try:
            result = subprocess.run(
                ["node", self._mcp_server_path],
                input=json.dumps(request),
                capture_output=True,
                text=True,
                env=env,
                timeout=60,
            )
            if result.returncode != 0:
                raise RuntimeError(f"MCP server error: {result.stderr}")
            return json.loads(result.stdout)
        except subprocess.TimeoutExpired:
            raise TimeoutError("MCP server request timed out")
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON response from MCP server: {e}")

    def list_projects(self) -> list[dict[str, Any]]:
        """List all projects in the Azure DevOps organization.

        Returns:
            List of project information dictionaries.
        """
        response = self._send_request("tools/call", {
            "name": "list_projects",
            "arguments": {},
        })
        return response.get("result", {}).get("content", [])

    def query_work_items(
        self,
        work_item_types: Optional[list[str]] = None,
        area_path: Optional[str] = None,
        iteration_path: Optional[str] = None,
        states: Optional[list[str]] = None,
    ) -> list[WorkItem]:
        """Query work items from Azure DevOps.

        Args:
            work_item_types: Filter by work item types.
            area_path: Filter by area path.
            iteration_path: Filter by iteration path.
            states: Filter by states.

        Returns:
            List of WorkItem objects.
        """
        response = self._send_request("tools/call", {
            "name": "query_work_items",
            "arguments": {
                "project": self.project_name,
                "work_item_types": work_item_types or [],
                "area_path": area_path,
                "iteration_path": iteration_path,
                "states": states or [],
            },
        })

        work_items = []
        for item_data in response.get("result", {}).get("content", []):
            work_items.append(WorkItem(
                id=item_data.get("id"),
                title=item_data.get("title", ""),
                work_item_type=item_data.get("workItemType", ""),
                state=item_data.get("state", ""),
                assigned_to=item_data.get("assignedTo"),
                description=item_data.get("description"),
                acceptance_criteria=item_data.get("acceptanceCriteria"),
                priority=item_data.get("priority"),
                created_date=item_data.get("createdDate"),
                changed_date=item_data.get("changedDate"),
                area_path=item_data.get("areaPath"),
                iteration_path=item_data.get("iterationPath"),
                parent_id=item_data.get("parentId"),
                child_ids=item_data.get("childIds", []),
                related_ids=item_data.get("relatedIds", []),
                tags=item_data.get("tags", []),
            ))
        return work_items

    def get_work_item(self, work_item_id: int) -> Optional[WorkItem]:
        """Get a specific work item by ID.

        Args:
            work_item_id: The ID of the work item.

        Returns:
            WorkItem object or None if not found.
        """
        response = self._send_request("tools/call", {
            "name": "get_work_item",
            "arguments": {
                "id": work_item_id,
            },
        })

        item_data = response.get("result", {}).get("content")
        if not item_data:
            return None

        return WorkItem(
            id=item_data.get("id"),
            title=item_data.get("title", ""),
            work_item_type=item_data.get("workItemType", ""),
            state=item_data.get("state", ""),
            assigned_to=item_data.get("assignedTo"),
            description=item_data.get("description"),
            acceptance_criteria=item_data.get("acceptanceCriteria"),
            priority=item_data.get("priority"),
            created_date=item_data.get("createdDate"),
            changed_date=item_data.get("changedDate"),
            area_path=item_data.get("areaPath"),
            iteration_path=item_data.get("iterationPath"),
            parent_id=item_data.get("parentId"),
            child_ids=item_data.get("childIds", []),
            related_ids=item_data.get("relatedIds", []),
            tags=item_data.get("tags", []),
        )

    def get_work_item_relationships(
        self, work_item_id: int
    ) -> dict[str, list[int]]:
        """Get relationships for a work item.

        Args:
            work_item_id: The ID of the work item.

        Returns:
            Dictionary with relationship types and related work item IDs.
        """
        response = self._send_request("tools/call", {
            "name": "get_work_item_relationships",
            "arguments": {
                "id": work_item_id,
            },
        })
        return response.get("result", {}).get("content", {})

    def create_work_item(
        self,
        work_item_type: str,
        title: str,
        description: Optional[str] = None,
        assigned_to: Optional[str] = None,
        area_path: Optional[str] = None,
        iteration_path: Optional[str] = None,
        priority: Optional[int] = None,
        tags: Optional[list[str]] = None,
    ) -> WorkItem:
        """Create a new work item.

        Args:
            work_item_type: Type of work item to create.
            title: Work item title.
            description: Work item description.
            assigned_to: Person to assign the work item to.
            area_path: Area path for the work item.
            iteration_path: Iteration path for the work item.
            priority: Priority level.
            tags: List of tags.

        Returns:
            Created WorkItem object.
        """
        response = self._send_request("tools/call", {
            "name": "create_work_item",
            "arguments": {
                "project": self.project_name,
                "workItemType": work_item_type,
                "title": title,
                "description": description,
                "assignedTo": assigned_to,
                "areaPath": area_path,
                "iterationPath": iteration_path,
                "priority": priority,
                "tags": tags or [],
            },
        })

        item_data = response.get("result", {}).get("content", {})
        return WorkItem(
            id=item_data.get("id"),
            title=item_data.get("title", title),
            work_item_type=work_item_type,
            state=item_data.get("state", "New"),
            assigned_to=assigned_to,
            description=description,
            priority=priority,
            area_path=area_path,
            iteration_path=iteration_path,
            tags=tags or [],
        )

    def get_board_configuration(self) -> dict[str, Any]:
        """Get Azure Boards configuration for the project.

        Returns:
            Board configuration dictionary.
        """
        response = self._send_request("tools/call", {
            "name": "get_board_configuration",
            "arguments": {
                "project": self.project_name,
            },
        })
        return response.get("result", {}).get("content", {})
