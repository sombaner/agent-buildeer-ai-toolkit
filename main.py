#!/usr/bin/env python3
"""
Azure DevOps Health Assessment Agent CLI

This is the main entry point for running the Azure DevOps Health Assessment
Agent from the command line.
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from src.agent.devops_health_agent import DevOpsHealthAgent
from src.config import AgentConfig
from src.reports.devops_health_report import DevOpsHealthReportGenerator, ReportFormat
from src.reports.requirements_analyzer import RequirementsAnalyzer


def setup_logging(verbose: bool = False) -> None:
    """Configure logging for the application.

    Args:
        verbose: Whether to enable verbose (DEBUG) logging.
    """
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def run_health_assessment(
    config: AgentConfig,
    output_path: str | None = None,
    output_format: str = "json",
    include_gap_analysis: bool = True,
) -> dict:
    """Run the health assessment.

    Args:
        config: Agent configuration.
        output_path: Optional path to save the report.
        output_format: Report format (json, html, markdown).
        include_gap_analysis: Whether to include requirements gap analysis.

    Returns:
        Assessment results dictionary.
    """
    logger = logging.getLogger(__name__)
    logger.info("Starting Azure DevOps Health Assessment")

    # Create the agent
    agent = DevOpsHealthAgent(config)

    # Run health assessment
    health_summary = agent.assess_project_health()

    # Run gap analysis if requested
    gap_analysis = None
    documents_analyzed = []

    if include_gap_analysis:
        logger.info("Running requirements gap analysis")

        # Get requirement documents from SharePoint
        requirement_docs = agent.get_requirement_documents()
        documents_analyzed = [doc.to_dict() for doc in requirement_docs]

        # Extract requirements
        requirements = agent.extract_requirements_from_documents(requirement_docs)

        # Analyze gaps
        work_items = agent.devops_client.query_work_items(
            work_item_types=config.azure_devops.work_item_types,
            area_path=config.azure_devops.area_path,
            iteration_path=config.azure_devops.iteration_path,
        )

        analyzer = RequirementsAnalyzer()
        gap_analysis = analyzer.analyze_gaps(requirements, work_items)

    # Generate report
    report_generator = DevOpsHealthReportGenerator(config.azure_devops.project_name)

    report_format = ReportFormat(output_format.lower())
    report_content = report_generator.generate_report(
        health_summary=health_summary,
        gap_analysis=gap_analysis,
        documents_analyzed=documents_analyzed,
        format=report_format,
    )

    # Save report if path specified
    if output_path:
        saved_path = report_generator.save_report(
            content=report_content,
            output_path=output_path,
            format=report_format,
        )
        logger.info(f"Report saved to: {saved_path}")

    # Return results
    results = {
        "health_summary": health_summary.to_dict(),
        "report_content": report_content,
    }

    if gap_analysis:
        results["gap_analysis"] = gap_analysis.to_dict()

    return results


def create_work_items_for_gaps(
    config: AgentConfig,
    gap_analysis_path: str,
    dry_run: bool = True,
) -> list[dict]:
    """Create work items for requirement gaps.

    Args:
        config: Agent configuration.
        gap_analysis_path: Path to gap analysis JSON file.
        dry_run: If True, only show what would be created without actually creating.

    Returns:
        List of created (or would-be-created) work items.
    """
    logger = logging.getLogger(__name__)

    # Load gap analysis
    with open(gap_analysis_path) as f:
        gap_data = json.load(f)

    gaps = gap_data.get("gaps", [])

    if not gaps:
        logger.info("No gaps found in the analysis")
        return []

    # Create analyzer to generate suggestions
    analyzer = RequirementsAnalyzer()

    # Convert gaps back to RequirementMatch objects
    from src.reports.requirements_analyzer import RequirementMatch

    gap_matches = [
        RequirementMatch(
            requirement_id=g["requirement_id"],
            requirement_text=g["requirement_text"],
        )
        for g in gaps
    ]

    # Generate work item suggestions
    suggestions = analyzer.suggest_work_items_for_gaps(gap_matches)

    if dry_run:
        logger.info(f"Dry run: Would create {len(suggestions)} work items")
        for suggestion in suggestions:
            logger.info(f"  - [{suggestion['work_item_type']}] {suggestion['title']}")
        return suggestions

    # Create work items
    from src.mcp.azure_devops_integration import AzureDevOpsMCPClient

    client = AzureDevOpsMCPClient(
        organization_url=config.azure_devops.organization_url,
        project_name=config.azure_devops.project_name,
        pat_token=config.azure_devops.pat_token,
    )

    created = []
    for suggestion in suggestions:
        work_item = client.create_work_item(
            work_item_type=suggestion["work_item_type"],
            title=suggestion["title"],
            description=suggestion["description"],
            priority=suggestion.get("priority"),
            tags=suggestion.get("tags"),
        )
        created.append(work_item.to_dict())
        logger.info(f"Created work item #{work_item.id}: {work_item.title}")

    return created


def main() -> int:
    """Main entry point for the CLI.

    Returns:
        Exit code (0 for success, non-zero for failure).
    """
    parser = argparse.ArgumentParser(
        description="Azure DevOps Health Assessment Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run health assessment with default settings
  python main.py assess

  # Generate HTML report
  python main.py assess --format html --output report

  # Run assessment without gap analysis
  python main.py assess --no-gap-analysis

  # Create work items for gaps (dry run)
  python main.py create-work-items --gap-file gaps.json --dry-run

Environment Variables Required:
  AZURE_DEVOPS_ORG_URL     - Azure DevOps organization URL
  AZURE_DEVOPS_PROJECT     - Azure DevOps project name
  AZURE_DEVOPS_PAT         - Personal Access Token
  SHAREPOINT_SITE_URL      - SharePoint site URL
  SHAREPOINT_TENANT_ID     - Azure AD tenant ID
  SHAREPOINT_CLIENT_ID     - Application client ID
  SHAREPOINT_CLIENT_SECRET - Application client secret
  AZURE_AI_PROJECT_ENDPOINT - Azure AI project endpoint
  AZURE_AI_MODEL_DEPLOYMENT - Azure AI model deployment name
        """,
    )

    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Assess command
    assess_parser = subparsers.add_parser(
        "assess",
        help="Run health assessment on Azure DevOps project",
    )
    assess_parser.add_argument(
        "--format",
        choices=["json", "html", "markdown"],
        default="json",
        help="Output format for the report",
    )
    assess_parser.add_argument(
        "--output",
        type=str,
        help="Output file path (without extension)",
    )
    assess_parser.add_argument(
        "--no-gap-analysis",
        action="store_true",
        help="Skip requirements gap analysis",
    )

    # Create work items command
    create_parser = subparsers.add_parser(
        "create-work-items",
        help="Create work items for requirement gaps",
    )
    create_parser.add_argument(
        "--gap-file",
        type=str,
        required=True,
        help="Path to gap analysis JSON file",
    )
    create_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be created without actually creating",
    )

    # List projects command
    subparsers.add_parser(
        "list-projects",
        help="List all projects in the Azure DevOps organization",
    )

    args = parser.parse_args()

    setup_logging(args.verbose)
    logger = logging.getLogger(__name__)

    if not args.command:
        parser.print_help()
        return 1

    try:
        # Load configuration from environment
        config = AgentConfig.from_env()

        if args.command == "assess":
            results = run_health_assessment(
                config=config,
                output_path=args.output,
                output_format=args.format,
                include_gap_analysis=not args.no_gap_analysis,
            )

            if not args.output:
                # Print results to stdout
                print(json.dumps(results["health_summary"], indent=2))

            return 0

        elif args.command == "create-work-items":
            created = create_work_items_for_gaps(
                config=config,
                gap_analysis_path=args.gap_file,
                dry_run=args.dry_run,
            )

            print(json.dumps(created, indent=2))
            return 0

        elif args.command == "list-projects":
            from src.mcp.azure_devops_integration import AzureDevOpsMCPClient

            client = AzureDevOpsMCPClient(
                organization_url=config.azure_devops.organization_url,
                project_name=config.azure_devops.project_name,
                pat_token=config.azure_devops.pat_token,
            )

            projects = client.list_projects()
            print(json.dumps(projects, indent=2))
            return 0

    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        return 1
    except Exception as e:
        logger.exception(f"Error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
