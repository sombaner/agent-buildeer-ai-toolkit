"""Configuration module for Azure DevOps Health Assessment Agent.

This module provides configuration schemas for Azure DevOps and SharePoint
integration, as well as environment variable loading and validation.
"""

import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class AzureDevOpsConfig:
    """Configuration for Azure DevOps integration.

    Attributes:
        organization_url: The Azure DevOps organization URL (e.g., https://dev.azure.com/your-org).
        project_name: The Azure DevOps project name.
        pat_token: Personal Access Token for authentication.
        work_item_types: List of work item types to analyze (default: Bug, User Story, Task).
        area_path: Optional area path filter.
        iteration_path: Optional iteration path filter.
    """

    organization_url: str
    project_name: str
    pat_token: str
    work_item_types: list[str] = field(
        default_factory=lambda: ["Bug", "User Story", "Task"]
    )
    area_path: Optional[str] = None
    iteration_path: Optional[str] = None

    @classmethod
    def from_env(cls) -> "AzureDevOpsConfig":
        """Create configuration from environment variables.

        Returns:
            AzureDevOpsConfig instance populated from environment variables.

        Raises:
            ValueError: If required environment variables are not set.
        """
        organization_url = os.environ.get("AZURE_DEVOPS_ORG_URL")
        project_name = os.environ.get("AZURE_DEVOPS_PROJECT")
        pat_token = os.environ.get("AZURE_DEVOPS_PAT")

        if not organization_url:
            raise ValueError("AZURE_DEVOPS_ORG_URL environment variable is required")
        if not project_name:
            raise ValueError("AZURE_DEVOPS_PROJECT environment variable is required")
        if not pat_token:
            raise ValueError("AZURE_DEVOPS_PAT environment variable is required")

        work_item_types_str = os.environ.get("AZURE_DEVOPS_WORK_ITEM_TYPES")
        work_item_types = (
            work_item_types_str.split(",")
            if work_item_types_str
            else ["Bug", "User Story", "Task"]
        )

        return cls(
            organization_url=organization_url,
            project_name=project_name,
            pat_token=pat_token,
            work_item_types=work_item_types,
            area_path=os.environ.get("AZURE_DEVOPS_AREA_PATH"),
            iteration_path=os.environ.get("AZURE_DEVOPS_ITERATION_PATH"),
        )


@dataclass
class SharePointConfig:
    """Configuration for SharePoint integration.

    Attributes:
        site_url: The SharePoint site URL.
        tenant_id: Azure AD tenant ID.
        client_id: Application (client) ID.
        client_secret: Application client secret.
        document_libraries: List of document library names to search.
        requirement_patterns: Regex patterns for identifying requirements in documents.
    """

    site_url: str
    tenant_id: str
    client_id: str
    client_secret: str
    document_libraries: list[str] = field(default_factory=lambda: ["Documents"])
    requirement_patterns: list[str] = field(
        default_factory=lambda: [
            r"\bshall\b",
            r"\bmust\b",
            r"\bshould\b",
            r"\brequirement[s]?\b",
            r"REQ-\d+",
        ]
    )

    @classmethod
    def from_env(cls) -> "SharePointConfig":
        """Create configuration from environment variables.

        Returns:
            SharePointConfig instance populated from environment variables.

        Raises:
            ValueError: If required environment variables are not set.
        """
        site_url = os.environ.get("SHAREPOINT_SITE_URL")
        tenant_id = os.environ.get("SHAREPOINT_TENANT_ID")
        client_id = os.environ.get("SHAREPOINT_CLIENT_ID")
        client_secret = os.environ.get("SHAREPOINT_CLIENT_SECRET")

        if not site_url:
            raise ValueError("SHAREPOINT_SITE_URL environment variable is required")
        if not tenant_id:
            raise ValueError("SHAREPOINT_TENANT_ID environment variable is required")
        if not client_id:
            raise ValueError("SHAREPOINT_CLIENT_ID environment variable is required")
        if not client_secret:
            raise ValueError(
                "SHAREPOINT_CLIENT_SECRET environment variable is required"
            )

        document_library = os.environ.get("SHAREPOINT_DOCUMENT_LIBRARY", "Documents")
        document_libraries = document_library.split(",")

        requirement_keywords = os.environ.get(
            "REQUIREMENT_KEYWORDS", "shall,must,should,requirement"
        )
        requirement_patterns = [rf"\b{kw}\b" for kw in requirement_keywords.split(",")]

        return cls(
            site_url=site_url,
            tenant_id=tenant_id,
            client_id=client_id,
            client_secret=client_secret,
            document_libraries=document_libraries,
            requirement_patterns=requirement_patterns,
        )


@dataclass
class AzureAIConfig:
    """Configuration for Azure AI Foundry.

    Attributes:
        project_endpoint: Azure AI Project endpoint URL.
        model_deployment: Model deployment name.
    """

    project_endpoint: str
    model_deployment: str

    @classmethod
    def from_env(cls) -> "AzureAIConfig":
        """Create configuration from environment variables.

        Returns:
            AzureAIConfig instance populated from environment variables.

        Raises:
            ValueError: If required environment variables are not set.
        """
        project_endpoint = os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
        model_deployment = os.environ.get("AZURE_AI_MODEL_DEPLOYMENT")

        if not project_endpoint:
            raise ValueError(
                "AZURE_AI_PROJECT_ENDPOINT environment variable is required"
            )
        if not model_deployment:
            raise ValueError(
                "AZURE_AI_MODEL_DEPLOYMENT environment variable is required"
            )

        return cls(
            project_endpoint=project_endpoint,
            model_deployment=model_deployment,
        )


@dataclass
class AgentConfig:
    """Complete configuration for the DevOps Health Assessment Agent.

    Attributes:
        azure_devops: Azure DevOps configuration.
        sharepoint: SharePoint configuration.
        azure_ai: Azure AI Foundry configuration.
        staleness_threshold_days: Number of days after which a work item is considered stale.
        health_score_weights: Weights for calculating health scores.
    """

    azure_devops: AzureDevOpsConfig
    sharepoint: SharePointConfig
    azure_ai: AzureAIConfig
    staleness_threshold_days: int = 30
    health_score_weights: dict[str, float] = field(
        default_factory=lambda: {
            "completeness": 0.3,
            "staleness": 0.2,
            "dependencies": 0.2,
            "requirements_coverage": 0.3,
        }
    )

    @classmethod
    def from_env(cls) -> "AgentConfig":
        """Create complete configuration from environment variables.

        Returns:
            AgentConfig instance populated from environment variables.
        """
        staleness_threshold = int(
            os.environ.get("STALENESS_THRESHOLD_DAYS", "30")
        )

        return cls(
            azure_devops=AzureDevOpsConfig.from_env(),
            sharepoint=SharePointConfig.from_env(),
            azure_ai=AzureAIConfig.from_env(),
            staleness_threshold_days=staleness_threshold,
        )
