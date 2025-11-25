"""DevOps Health Report Generator.

This module generates comprehensive health assessment reports in various formats
(JSON, HTML, Markdown) with sections for work item health, requirements gap
analysis, and recommendations.
"""

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from ..agent.devops_health_agent import (
    HealthStatus,
    ProjectHealthSummary,
    WorkItemHealthMetrics,
)
from .requirements_analyzer import GapAnalysisResult, RequirementMatch

logger = logging.getLogger(__name__)


class ReportFormat(Enum):
    """Supported report formats."""

    JSON = "json"
    HTML = "html"
    MARKDOWN = "markdown"


@dataclass
class ReportSection:
    """A section in the report.

    Attributes:
        title: Section title.
        content: Section content (format-specific).
        subsections: Nested subsections.
    """

    title: str
    content: Any
    subsections: list["ReportSection"] = field(default_factory=list)


@dataclass
class HealthReport:
    """Complete health assessment report.

    Attributes:
        title: Report title.
        project_name: Azure DevOps project name.
        generated_at: Report generation timestamp.
        health_summary: Project health summary.
        gap_analysis: Requirements gap analysis results.
        sections: Report sections.
        metadata: Additional metadata.
    """

    title: str
    project_name: str
    generated_at: str
    health_summary: Optional[ProjectHealthSummary] = None
    gap_analysis: Optional[GapAnalysisResult] = None
    sections: list[ReportSection] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class DevOpsHealthReportGenerator:
    """Generator for DevOps health assessment reports.

    This class generates comprehensive reports in JSON, HTML, and Markdown
    formats, including visualizations and actionable recommendations.
    """

    def __init__(self, project_name: str):
        """Initialize the report generator.

        Args:
            project_name: Azure DevOps project name.
        """
        self.project_name = project_name

    def generate_report(
        self,
        health_summary: ProjectHealthSummary,
        gap_analysis: Optional[GapAnalysisResult] = None,
        documents_analyzed: Optional[list[dict[str, Any]]] = None,
        format: ReportFormat = ReportFormat.JSON,
    ) -> str:
        """Generate a complete health report.

        Args:
            health_summary: Project health summary.
            gap_analysis: Optional requirements gap analysis results.
            documents_analyzed: Optional list of analyzed documents metadata.
            format: Output format (JSON, HTML, or Markdown).

        Returns:
            Report content as string.
        """
        report = HealthReport(
            title=f"Azure DevOps Health Assessment - {self.project_name}",
            project_name=self.project_name,
            generated_at=datetime.now(timezone.utc).isoformat(),
            health_summary=health_summary,
            gap_analysis=gap_analysis,
            metadata={
                "documents_analyzed": len(documents_analyzed) if documents_analyzed else 0,
                "report_version": "1.0.0",
            },
        )

        if format == ReportFormat.JSON:
            return self._generate_json_report(report, documents_analyzed)
        elif format == ReportFormat.HTML:
            return self._generate_html_report(report, documents_analyzed)
        elif format == ReportFormat.MARKDOWN:
            return self._generate_markdown_report(report, documents_analyzed)
        else:
            raise ValueError(f"Unsupported report format: {format}")

    def _generate_json_report(
        self,
        report: HealthReport,
        documents_analyzed: Optional[list[dict[str, Any]]] = None,
    ) -> str:
        """Generate JSON format report.

        Args:
            report: The report object.
            documents_analyzed: Optional list of analyzed documents.

        Returns:
            JSON string.
        """
        report_dict = {
            "title": report.title,
            "project_name": report.project_name,
            "generated_at": report.generated_at,
            "metadata": report.metadata,
            "health_summary": (
                report.health_summary.to_dict() if report.health_summary else None
            ),
            "gap_analysis": (
                report.gap_analysis.to_dict() if report.gap_analysis else None
            ),
            "documents_analyzed": documents_analyzed or [],
        }

        return json.dumps(report_dict, indent=2)

    def _generate_html_report(
        self,
        report: HealthReport,
        documents_analyzed: Optional[list[dict[str, Any]]] = None,
    ) -> str:
        """Generate HTML format report.

        Args:
            report: The report object.
            documents_analyzed: Optional list of analyzed documents.

        Returns:
            HTML string.
        """
        health = report.health_summary
        gap = report.gap_analysis

        # Generate status colors
        def get_status_color(status: HealthStatus) -> str:
            colors = {
                HealthStatus.HEALTHY: "#28a745",
                HealthStatus.WARNING: "#ffc107",
                HealthStatus.CRITICAL: "#dc3545",
                HealthStatus.UNKNOWN: "#6c757d",
            }
            return colors.get(status, "#6c757d")

        # Build work items table rows
        work_items_rows = ""
        if health and health.work_item_metrics:
            for metric in health.work_item_metrics:
                status_color = get_status_color(metric.status)
                work_items_rows += f"""
                <tr>
                    <td>{metric.work_item_id}</td>
                    <td>{self._escape_html(metric.title)}</td>
                    <td>{metric.work_item_type}</td>
                    <td>{metric.overall_score:.2f}</td>
                    <td style="color: {status_color}; font-weight: bold;">
                        {metric.status.value.upper()}
                    </td>
                </tr>
                """

        # Build gaps table rows
        gaps_rows = ""
        if gap and gap.gaps:
            for req_gap in gap.gaps:
                gaps_rows += f"""
                <tr>
                    <td>{self._escape_html(req_gap.requirement_id)}</td>
                    <td>{self._escape_html(req_gap.requirement_text[:100])}...</td>
                    <td>No match</td>
                </tr>
                """

        html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{self._escape_html(report.title)}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            line-height: 1.6;
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            background-color: white;
            border-radius: 8px;
            padding: 30px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        h1 {{
            color: #0078d4;
            border-bottom: 2px solid #0078d4;
            padding-bottom: 10px;
        }}
        h2 {{
            color: #333;
            margin-top: 30px;
        }}
        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin: 20px 0;
        }}
        .card {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            border-radius: 8px;
            text-align: center;
        }}
        .card.healthy {{ background: linear-gradient(135deg, #28a745 0%, #20c997 100%); }}
        .card.warning {{ background: linear-gradient(135deg, #ffc107 0%, #fd7e14 100%); }}
        .card.critical {{ background: linear-gradient(135deg, #dc3545 0%, #e83e8c 100%); }}
        .card h3 {{
            margin: 0;
            font-size: 2em;
        }}
        .card p {{
            margin: 5px 0 0;
            opacity: 0.9;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }}
        th {{
            background-color: #0078d4;
            color: white;
        }}
        tr:hover {{
            background-color: #f5f5f5;
        }}
        .recommendations {{
            background-color: #fff3cd;
            border: 1px solid #ffc107;
            border-radius: 8px;
            padding: 15px;
            margin: 20px 0;
        }}
        .recommendations h3 {{
            margin-top: 0;
            color: #856404;
        }}
        .recommendations ul {{
            margin-bottom: 0;
        }}
        .footer {{
            text-align: center;
            color: #6c757d;
            margin-top: 30px;
            font-size: 0.9em;
        }}
        .progress-bar {{
            background-color: #e9ecef;
            border-radius: 4px;
            height: 20px;
            overflow: hidden;
        }}
        .progress-fill {{
            height: 100%;
            transition: width 0.5s ease;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>{self._escape_html(report.title)}</h1>
        <p>Generated: {report.generated_at}</p>

        <h2>📊 Health Summary</h2>
        <div class="summary-cards">
            <div class="card">
                <h3>{health.total_work_items if health else 0}</h3>
                <p>Total Work Items</p>
            </div>
            <div class="card healthy">
                <h3>{health.healthy_count if health else 0}</h3>
                <p>Healthy</p>
            </div>
            <div class="card warning">
                <h3>{health.warning_count if health else 0}</h3>
                <p>Warning</p>
            </div>
            <div class="card critical">
                <h3>{health.critical_count if health else 0}</h3>
                <p>Critical</p>
            </div>
        </div>

        <h3>Overall Health Score</h3>
        <div class="progress-bar">
            <div class="progress-fill" style="width: {(health.overall_health_score * 100) if health else 0}%; background-color: {'#28a745' if health and health.overall_health_score >= 0.8 else '#ffc107' if health and health.overall_health_score >= 0.5 else '#dc3545'};"></div>
        </div>
        <p style="text-align: center;">{f'{health.overall_health_score * 100:.1f}%' if health else 'N/A'}</p>

        <h2>📋 Work Items Details</h2>
        <table>
            <thead>
                <tr>
                    <th>ID</th>
                    <th>Title</th>
                    <th>Type</th>
                    <th>Score</th>
                    <th>Status</th>
                </tr>
            </thead>
            <tbody>
                {work_items_rows if work_items_rows else '<tr><td colspan="5">No work items analyzed</td></tr>'}
            </tbody>
        </table>

        {"<h2>📝 Requirements Gap Analysis</h2>" if gap else ""}
        {f'''
        <div class="summary-cards">
            <div class="card">
                <h3>{gap.total_requirements}</h3>
                <p>Total Requirements</p>
            </div>
            <div class="card healthy">
                <h3>{gap.matched_requirements}</h3>
                <p>Matched</p>
            </div>
            <div class="card critical">
                <h3>{gap.unmatched_requirements}</h3>
                <p>Gaps</p>
            </div>
            <div class="card">
                <h3>{gap.coverage_percentage:.1f}%</h3>
                <p>Coverage</p>
            </div>
        </div>

        <h3>Requirement Gaps</h3>
        <table>
            <thead>
                <tr>
                    <th>Requirement ID</th>
                    <th>Text</th>
                    <th>Status</th>
                </tr>
            </thead>
            <tbody>
                {gaps_rows if gaps_rows else '<tr><td colspan="3">No gaps identified</td></tr>'}
            </tbody>
        </table>
        ''' if gap else ""}

        <div class="recommendations">
            <h3>💡 Recommendations</h3>
            <ul>
                {"".join(f'<li>{self._escape_html(rec)}</li>' for rec in (health.top_recommendations if health else []))}
                {"".join(f'<li>{self._escape_html(rec)}</li>' for rec in (gap.recommendations if gap else []))}
            </ul>
        </div>

        <div class="footer">
            <p>Report generated by Azure DevOps Health Assessment Agent</p>
            <p>Documents analyzed: {report.metadata.get('documents_analyzed', 0)}</p>
        </div>
    </div>
</body>
</html>
        """

        return html

    def _generate_markdown_report(
        self,
        report: HealthReport,
        documents_analyzed: Optional[list[dict[str, Any]]] = None,
    ) -> str:
        """Generate Markdown format report.

        Args:
            report: The report object.
            documents_analyzed: Optional list of analyzed documents.

        Returns:
            Markdown string.
        """
        health = report.health_summary
        gap = report.gap_analysis

        md = f"""# {report.title}

**Project:** {report.project_name}
**Generated:** {report.generated_at}

---

## 📊 Health Summary

| Metric | Value |
|--------|-------|
| Total Work Items | {health.total_work_items if health else 'N/A'} |
| Healthy | {health.healthy_count if health else 'N/A'} |
| Warning | {health.warning_count if health else 'N/A'} |
| Critical | {health.critical_count if health else 'N/A'} |
| Overall Score | {f'{health.overall_health_score:.1%}' if health else 'N/A'} |

"""

        # Work items section
        if health and health.work_item_metrics:
            md += """## 📋 Work Items Details

| ID | Title | Type | Score | Status |
|----|-------|------|-------|--------|
"""
            for metric in health.work_item_metrics:
                status_emoji = {
                    HealthStatus.HEALTHY: "✅",
                    HealthStatus.WARNING: "⚠️",
                    HealthStatus.CRITICAL: "❌",
                    HealthStatus.UNKNOWN: "❓",
                }.get(metric.status, "❓")

                md += f"| {metric.work_item_id} | {metric.title[:50]}{'...' if len(metric.title) > 50 else ''} | {metric.work_item_type} | {metric.overall_score:.2f} | {status_emoji} {metric.status.value} |\n"

        # Common issues
        if health and health.common_issues:
            md += "\n### Common Issues\n\n"
            for issue in health.common_issues:
                md += f"- {issue}\n"

        # Gap analysis section
        if gap:
            md += f"""
---

## 📝 Requirements Gap Analysis

| Metric | Value |
|--------|-------|
| Total Requirements | {gap.total_requirements} |
| Matched | {gap.matched_requirements} |
| Gaps | {gap.unmatched_requirements} |
| Coverage | {gap.coverage_percentage:.1f}% |

"""

            if gap.gaps:
                md += """### Requirement Gaps

| ID | Requirement Text |
|----|------------------|
"""
                for req_gap in gap.gaps[:10]:  # Limit to first 10
                    text = req_gap.requirement_text[:80].replace("|", "\\|")
                    md += f"| {req_gap.requirement_id} | {text}{'...' if len(req_gap.requirement_text) > 80 else ''} |\n"

                if len(gap.gaps) > 10:
                    md += f"\n*...and {len(gap.gaps) - 10} more gaps*\n"

        # Recommendations
        md += "\n---\n\n## 💡 Recommendations\n\n"

        if health and health.top_recommendations:
            for rec in health.top_recommendations:
                md += f"- {rec}\n"

        if gap and gap.recommendations:
            for rec in gap.recommendations:
                md += f"- {rec}\n"

        # Documents analyzed
        if documents_analyzed:
            md += f"""
---

## 📄 Documents Analyzed

Total documents: {len(documents_analyzed)}

| Name | Modified | Size |
|------|----------|------|
"""
            for doc in documents_analyzed[:10]:
                name = doc.get("name", "Unknown")[:40]
                modified = doc.get("modified_date", "N/A")[:10]
                size = doc.get("size", 0)
                size_str = f"{size / 1024:.1f} KB" if size else "N/A"
                md += f"| {name} | {modified} | {size_str} |\n"

        md += f"""
---

*Report generated by Azure DevOps Health Assessment Agent v{report.metadata.get('report_version', '1.0.0')}*
"""

        return md

    def _escape_html(self, text: str) -> str:
        """Escape HTML special characters.

        Args:
            text: Text to escape.

        Returns:
            Escaped text.
        """
        if not text:
            return ""
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#039;")
        )

    def save_report(
        self,
        content: str,
        output_path: str,
        format: ReportFormat,
    ) -> str:
        """Save report to a file.

        Args:
            content: Report content.
            output_path: Output file path (without extension).
            format: Report format.

        Returns:
            Full path to the saved file.
        """
        extensions = {
            ReportFormat.JSON: ".json",
            ReportFormat.HTML: ".html",
            ReportFormat.MARKDOWN: ".md",
        }

        extension = extensions.get(format, ".txt")
        full_path = f"{output_path}{extension}"

        Path(full_path).parent.mkdir(parents=True, exist_ok=True)

        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)

        logger.info(f"Report saved to: {full_path}")
        return full_path
