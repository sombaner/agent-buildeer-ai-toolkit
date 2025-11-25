"""Azure DevOps Health Assessment Agent.

This module implements the main agent that orchestrates Azure DevOps health
assessment, SharePoint integration, and requirements gap analysis.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Optional

from ..config import AgentConfig
from ..mcp.azure_devops_integration import AzureDevOpsMCPClient, WorkItem
from ..mcp.sharepoint_integration import (
    ExtractedRequirement,
    SharePointDocument,
    SharePointMCPClient,
)

logger = logging.getLogger(__name__)


class HealthStatus(Enum):
    """Health status levels for work items."""

    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


@dataclass
class WorkItemHealthMetrics:
    """Health metrics for a single work item.

    Attributes:
        work_item_id: The work item ID.
        title: The work item title.
        work_item_type: Type of work item.
        completeness_score: Score for completeness (0.0 to 1.0).
        staleness_score: Score for staleness (0.0 to 1.0, higher is worse).
        dependency_score: Score for dependency health (0.0 to 1.0).
        overall_score: Combined health score (0.0 to 1.0).
        status: Overall health status.
        issues: List of identified issues.
        recommendations: List of recommended actions.
    """

    work_item_id: int
    title: str
    work_item_type: str
    completeness_score: float = 0.0
    staleness_score: float = 0.0
    dependency_score: float = 1.0
    overall_score: float = 0.0
    status: HealthStatus = HealthStatus.UNKNOWN
    issues: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert metrics to dictionary."""
        return {
            "work_item_id": self.work_item_id,
            "title": self.title,
            "work_item_type": self.work_item_type,
            "completeness_score": self.completeness_score,
            "staleness_score": self.staleness_score,
            "dependency_score": self.dependency_score,
            "overall_score": self.overall_score,
            "status": self.status.value,
            "issues": self.issues,
            "recommendations": self.recommendations,
        }


@dataclass
class ProjectHealthSummary:
    """Health summary for an entire project.

    Attributes:
        project_name: Name of the Azure DevOps project.
        total_work_items: Total number of work items analyzed.
        healthy_count: Number of healthy work items.
        warning_count: Number of work items with warnings.
        critical_count: Number of critical work items.
        overall_health_score: Overall project health score (0.0 to 1.0).
        work_item_metrics: Individual work item metrics.
        common_issues: Most common issues across work items.
        top_recommendations: Top recommendations for improvement.
        assessed_at: Timestamp of the assessment.
    """

    project_name: str
    total_work_items: int = 0
    healthy_count: int = 0
    warning_count: int = 0
    critical_count: int = 0
    overall_health_score: float = 0.0
    work_item_metrics: list[WorkItemHealthMetrics] = field(default_factory=list)
    common_issues: list[str] = field(default_factory=list)
    top_recommendations: list[str] = field(default_factory=list)
    assessed_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert summary to dictionary."""
        return {
            "project_name": self.project_name,
            "total_work_items": self.total_work_items,
            "healthy_count": self.healthy_count,
            "warning_count": self.warning_count,
            "critical_count": self.critical_count,
            "overall_health_score": self.overall_health_score,
            "work_item_metrics": [m.to_dict() for m in self.work_item_metrics],
            "common_issues": self.common_issues,
            "top_recommendations": self.top_recommendations,
            "assessed_at": self.assessed_at,
        }


class DevOpsHealthAgent:
    """Agent for assessing Azure DevOps work item health.

    This agent connects to Azure DevOps and SharePoint to:
    1. Analyze work item health (completeness, staleness, dependencies)
    2. Extract requirements from SharePoint documents
    3. Identify gaps between requirements and work items
    4. Generate comprehensive health reports
    """

    def __init__(self, config: AgentConfig):
        """Initialize the DevOps Health Agent.

        Args:
            config: Complete agent configuration.
        """
        self.config = config
        self._devops_client: Optional[AzureDevOpsMCPClient] = None
        self._sharepoint_client: Optional[SharePointMCPClient] = None

    @property
    def devops_client(self) -> AzureDevOpsMCPClient:
        """Get or create the Azure DevOps MCP client."""
        if self._devops_client is None:
            self._devops_client = AzureDevOpsMCPClient(
                organization_url=self.config.azure_devops.organization_url,
                project_name=self.config.azure_devops.project_name,
                pat_token=self.config.azure_devops.pat_token,
            )
        return self._devops_client

    @property
    def sharepoint_client(self) -> SharePointMCPClient:
        """Get or create the SharePoint MCP client."""
        if self._sharepoint_client is None:
            self._sharepoint_client = SharePointMCPClient(
                site_url=self.config.sharepoint.site_url,
                tenant_id=self.config.sharepoint.tenant_id,
                client_id=self.config.sharepoint.client_id,
                client_secret=self.config.sharepoint.client_secret,
            )
        return self._sharepoint_client

    def assess_work_item_completeness(self, work_item: WorkItem) -> tuple[float, list[str]]:
        """Assess the completeness of a work item.

        Args:
            work_item: The work item to assess.

        Returns:
            Tuple of (completeness score, list of issues).
        """
        issues = []
        score_components = []

        # Check title
        if not work_item.title or len(work_item.title.strip()) < 5:
            issues.append("Title is missing or too short")
            score_components.append(0.0)
        else:
            score_components.append(1.0)

        # Check description
        if not work_item.description or len(work_item.description.strip()) < 20:
            issues.append("Description is missing or insufficient")
            score_components.append(0.0)
        else:
            score_components.append(1.0)

        # Check acceptance criteria (for User Stories)
        if work_item.work_item_type == "User Story":
            if not work_item.acceptance_criteria or len(work_item.acceptance_criteria.strip()) < 10:
                issues.append("Acceptance criteria is missing or insufficient")
                score_components.append(0.0)
            else:
                score_components.append(1.0)

        # Check assignment
        if not work_item.assigned_to:
            issues.append("Work item is not assigned to anyone")
            score_components.append(0.5)  # Partial score
        else:
            score_components.append(1.0)

        # Check priority
        if work_item.priority is None:
            issues.append("Priority is not set")
            score_components.append(0.5)
        else:
            score_components.append(1.0)

        # Check tags
        if not work_item.tags:
            issues.append("No tags assigned (consider adding for better categorization)")
            score_components.append(0.8)
        else:
            score_components.append(1.0)

        # Calculate average score
        completeness_score = sum(score_components) / len(score_components) if score_components else 0.0
        return completeness_score, issues

    def assess_work_item_staleness(self, work_item: WorkItem) -> tuple[float, list[str]]:
        """Assess the staleness of a work item.

        Args:
            work_item: The work item to assess.

        Returns:
            Tuple of (staleness score, list of issues). Higher score = more stale.
        """
        issues = []

        if not work_item.changed_date:
            return 0.5, ["Unable to determine last modified date"]

        try:
            # Parse the changed date
            changed_date = datetime.fromisoformat(work_item.changed_date.replace("Z", "+00:00"))
            now = datetime.now(timezone.utc)
            days_since_update = (now - changed_date).days

            threshold = self.config.staleness_threshold_days

            if days_since_update > threshold * 2:
                staleness_score = 1.0
                issues.append(f"Work item has not been updated in {days_since_update} days (critical)")
            elif days_since_update > threshold:
                staleness_score = 0.7
                issues.append(f"Work item has not been updated in {days_since_update} days (warning)")
            elif days_since_update > threshold // 2:
                staleness_score = 0.3
                issues.append(f"Work item may become stale soon ({days_since_update} days since update)")
            else:
                staleness_score = 0.0

            return staleness_score, issues

        except (ValueError, TypeError) as e:
            logger.warning(f"Error parsing changed date for work item {work_item.id}: {e}")
            return 0.5, ["Unable to parse last modified date"]

    def assess_work_item_dependencies(self, work_item: WorkItem) -> tuple[float, list[str]]:
        """Assess the dependency health of a work item.

        Args:
            work_item: The work item to assess.

        Returns:
            Tuple of (dependency score, list of issues). Higher score = healthier.
        """
        issues = []
        score = 1.0

        # Check for orphaned work items (no parent and not a top-level epic)
        if work_item.parent_id is None and work_item.work_item_type not in ["Epic", "Feature"]:
            issues.append("Work item has no parent (consider linking to a feature or epic)")
            score -= 0.2

        # Check for blocked state
        if work_item.state.lower() == "blocked":
            issues.append("Work item is in blocked state")
            score -= 0.5

        # Check for too many children (might indicate need for breakdown)
        if len(work_item.child_ids) > 10:
            issues.append(f"Work item has {len(work_item.child_ids)} children (consider splitting)")
            score -= 0.1

        return max(0.0, score), issues

    def calculate_overall_health(
        self,
        completeness_score: float,
        staleness_score: float,
        dependency_score: float,
    ) -> tuple[float, HealthStatus]:
        """Calculate overall health score and status.

        Args:
            completeness_score: Completeness score (0-1).
            staleness_score: Staleness score (0-1, higher = worse).
            dependency_score: Dependency score (0-1).

        Returns:
            Tuple of (overall score, health status).
        """
        weights = self.config.health_score_weights

        # Invert staleness score (higher staleness = lower health)
        adjusted_staleness = 1.0 - staleness_score

        overall_score = (
            completeness_score * weights.get("completeness", 0.3)
            + adjusted_staleness * weights.get("staleness", 0.2)
            + dependency_score * weights.get("dependencies", 0.2)
        )

        # Normalize score
        total_weight = (
            weights.get("completeness", 0.3)
            + weights.get("staleness", 0.2)
            + weights.get("dependencies", 0.2)
        )
        overall_score = overall_score / total_weight if total_weight > 0 else 0.0

        # Determine status
        if overall_score >= 0.8:
            status = HealthStatus.HEALTHY
        elif overall_score >= 0.5:
            status = HealthStatus.WARNING
        else:
            status = HealthStatus.CRITICAL

        return overall_score, status

    def assess_work_item(self, work_item: WorkItem) -> WorkItemHealthMetrics:
        """Assess the health of a single work item.

        Args:
            work_item: The work item to assess.

        Returns:
            WorkItemHealthMetrics with assessment results.
        """
        all_issues = []
        recommendations = []

        # Assess completeness
        completeness_score, completeness_issues = self.assess_work_item_completeness(work_item)
        all_issues.extend(completeness_issues)

        # Assess staleness
        staleness_score, staleness_issues = self.assess_work_item_staleness(work_item)
        all_issues.extend(staleness_issues)

        # Assess dependencies
        dependency_score, dependency_issues = self.assess_work_item_dependencies(work_item)
        all_issues.extend(dependency_issues)

        # Calculate overall health
        overall_score, status = self.calculate_overall_health(
            completeness_score, staleness_score, dependency_score
        )

        # Generate recommendations based on issues
        if completeness_score < 0.7:
            recommendations.append("Improve work item completeness by adding description and acceptance criteria")
        if staleness_score > 0.5:
            recommendations.append("Review and update work item to ensure it reflects current status")
        if dependency_score < 0.8:
            recommendations.append("Review work item relationships and resolve any blocking issues")

        return WorkItemHealthMetrics(
            work_item_id=work_item.id,
            title=work_item.title,
            work_item_type=work_item.work_item_type,
            completeness_score=completeness_score,
            staleness_score=staleness_score,
            dependency_score=dependency_score,
            overall_score=overall_score,
            status=status,
            issues=all_issues,
            recommendations=recommendations,
        )

    def assess_project_health(self) -> ProjectHealthSummary:
        """Assess the health of all work items in the project.

        Returns:
            ProjectHealthSummary with overall assessment.
        """
        logger.info(f"Starting health assessment for project: {self.config.azure_devops.project_name}")

        # Query all work items
        work_items = self.devops_client.query_work_items(
            work_item_types=self.config.azure_devops.work_item_types,
            area_path=self.config.azure_devops.area_path,
            iteration_path=self.config.azure_devops.iteration_path,
        )

        logger.info(f"Found {len(work_items)} work items to assess")

        # Assess each work item
        metrics = []
        issue_counts: dict[str, int] = {}

        for work_item in work_items:
            work_item_metrics = self.assess_work_item(work_item)
            metrics.append(work_item_metrics)

            # Count issues for common issues list
            for issue in work_item_metrics.issues:
                issue_counts[issue] = issue_counts.get(issue, 0) + 1

        # Calculate summary statistics
        healthy_count = sum(1 for m in metrics if m.status == HealthStatus.HEALTHY)
        warning_count = sum(1 for m in metrics if m.status == HealthStatus.WARNING)
        critical_count = sum(1 for m in metrics if m.status == HealthStatus.CRITICAL)

        overall_score = (
            sum(m.overall_score for m in metrics) / len(metrics) if metrics else 0.0
        )

        # Get top common issues
        sorted_issues = sorted(issue_counts.items(), key=lambda x: x[1], reverse=True)
        common_issues = [issue for issue, _ in sorted_issues[:5]]

        # Generate top recommendations
        top_recommendations = []
        if critical_count > 0:
            top_recommendations.append(
                f"Address {critical_count} critical work items immediately"
            )
        if warning_count > len(work_items) * 0.3:
            top_recommendations.append(
                "Review and improve work item completeness across the project"
            )
        if any("stale" in issue.lower() for issue in common_issues):
            top_recommendations.append(
                "Implement regular work item review process to prevent staleness"
            )

        summary = ProjectHealthSummary(
            project_name=self.config.azure_devops.project_name,
            total_work_items=len(work_items),
            healthy_count=healthy_count,
            warning_count=warning_count,
            critical_count=critical_count,
            overall_health_score=overall_score,
            work_item_metrics=metrics,
            common_issues=common_issues,
            top_recommendations=top_recommendations,
            assessed_at=datetime.now(timezone.utc).isoformat(),
        )

        logger.info(f"Health assessment complete. Overall score: {overall_score:.2f}")
        return summary

    def get_requirement_documents(
        self,
        search_query: str = "requirement",
        file_types: Optional[list[str]] = None,
    ) -> list[SharePointDocument]:
        """Get requirement documents from SharePoint.

        Args:
            search_query: Search query for finding documents.
            file_types: File types to search for.

        Returns:
            List of SharePointDocument objects.
        """
        logger.info(f"Searching SharePoint for requirement documents: {search_query}")

        file_types = file_types or ["docx", "pdf", "doc"]
        documents = []

        for library in self.config.sharepoint.document_libraries:
            library_docs = self.sharepoint_client.search_documents(
                query=search_query,
                library_name=library,
                file_types=file_types,
            )
            documents.extend(library_docs)

        logger.info(f"Found {len(documents)} requirement documents")
        return documents

    def extract_requirements_from_documents(
        self,
        documents: list[SharePointDocument],
    ) -> list[ExtractedRequirement]:
        """Extract requirements from SharePoint documents.

        Args:
            documents: List of documents to extract requirements from.

        Returns:
            List of ExtractedRequirement objects.
        """
        logger.info(f"Extracting requirements from {len(documents)} documents")

        all_requirements = []
        patterns = self.config.sharepoint.requirement_patterns

        for doc in documents:
            try:
                requirements = self.sharepoint_client.extract_requirements(
                    document_id=doc.id,
                    patterns=patterns,
                )
                all_requirements.extend(requirements)
            except Exception as e:
                logger.warning(f"Error extracting requirements from {doc.name}: {e}")

        logger.info(f"Extracted {len(all_requirements)} requirements")
        return all_requirements

    def run_full_assessment(self) -> dict[str, Any]:
        """Run a complete health assessment including requirements gap analysis.

        Returns:
            Dictionary containing complete assessment results.
        """
        logger.info("Starting full DevOps health assessment")

        # Assess project health
        health_summary = self.assess_project_health()

        # Get and extract requirements from SharePoint
        requirement_docs = self.get_requirement_documents()
        requirements = self.extract_requirements_from_documents(requirement_docs)

        return {
            "health_summary": health_summary.to_dict(),
            "requirements": [req.to_dict() for req in requirements],
            "documents_analyzed": len(requirement_docs),
            "assessment_timestamp": datetime.now(timezone.utc).isoformat(),
        }
