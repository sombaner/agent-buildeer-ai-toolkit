"""Requirements Gap Analysis Module.

This module provides functionality for analyzing requirements from SharePoint
documents and identifying gaps between documented requirements and Azure DevOps
work items.
"""

import hashlib
import logging
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Optional

from ..mcp.azure_devops_integration import WorkItem
from ..mcp.sharepoint_integration import ExtractedRequirement

logger = logging.getLogger(__name__)


@dataclass
class RequirementMatch:
    """Represents a match between a requirement and a work item.

    Attributes:
        requirement_id: The requirement ID.
        requirement_text: The requirement text.
        work_item_id: The matched work item ID.
        work_item_title: The matched work item title.
        confidence: Confidence score for the match (0.0 to 1.0).
        match_type: Type of match (exact, semantic, keyword).
        matched_keywords: Keywords that contributed to the match.
    """

    requirement_id: str
    requirement_text: str
    work_item_id: Optional[int] = None
    work_item_title: Optional[str] = None
    confidence: float = 0.0
    match_type: str = "none"
    matched_keywords: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert match to dictionary."""
        return {
            "requirement_id": self.requirement_id,
            "requirement_text": self.requirement_text,
            "work_item_id": self.work_item_id,
            "work_item_title": self.work_item_title,
            "confidence": self.confidence,
            "match_type": self.match_type,
            "matched_keywords": self.matched_keywords,
        }


@dataclass
class GapAnalysisResult:
    """Results of a requirements gap analysis.

    Attributes:
        total_requirements: Total number of requirements analyzed.
        matched_requirements: Number of requirements with matching work items.
        unmatched_requirements: Number of requirements without matches.
        coverage_percentage: Percentage of requirements covered by work items.
        matches: List of requirement matches.
        gaps: List of unmatched requirements (gaps).
        recommendations: Recommended actions to address gaps.
        analyzed_at: Timestamp of the analysis.
    """

    total_requirements: int = 0
    matched_requirements: int = 0
    unmatched_requirements: int = 0
    coverage_percentage: float = 0.0
    matches: list[RequirementMatch] = field(default_factory=list)
    gaps: list[RequirementMatch] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    analyzed_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert result to dictionary."""
        return {
            "total_requirements": self.total_requirements,
            "matched_requirements": self.matched_requirements,
            "unmatched_requirements": self.unmatched_requirements,
            "coverage_percentage": self.coverage_percentage,
            "matches": [m.to_dict() for m in self.matches],
            "gaps": [g.to_dict() for g in self.gaps],
            "recommendations": self.recommendations,
            "analyzed_at": self.analyzed_at,
        }


@dataclass
class RequirementFingerprint:
    """Fingerprint for a requirement for deduplication.

    Attributes:
        requirement_id: Original requirement ID.
        fingerprint_hash: Hash of the normalized requirement text.
        normalized_text: Normalized text used for fingerprinting.
        keywords: Key terms extracted from the requirement.
    """

    requirement_id: str
    fingerprint_hash: str
    normalized_text: str
    keywords: list[str] = field(default_factory=list)


class RequirementsAnalyzer:
    """Analyzer for requirements gap analysis.

    This class provides functionality to:
    1. Extract and normalize requirements from documents
    2. Create fingerprints for deduplication
    3. Match requirements to work items
    4. Identify gaps in requirements coverage
    """

    # Common stop words to exclude from keyword extraction
    STOP_WORDS = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "as", "is", "was", "are", "were", "been",
        "be", "have", "has", "had", "do", "does", "did", "will", "would",
        "could", "should", "may", "might", "must", "shall", "can", "this",
        "that", "these", "those", "it", "its", "they", "them", "their",
        "we", "our", "you", "your", "he", "she", "his", "her",
    }

    def __init__(
        self,
        similarity_threshold: float = 0.6,
        min_confidence: float = 0.5,
    ):
        """Initialize the requirements analyzer.

        Args:
            similarity_threshold: Minimum similarity for a match.
            min_confidence: Minimum confidence score to consider a match.
        """
        self.similarity_threshold = similarity_threshold
        self.min_confidence = min_confidence

    def normalize_text(self, text: str) -> str:
        """Normalize text for comparison.

        Args:
            text: The text to normalize.

        Returns:
            Normalized text.
        """
        if not text:
            return ""

        # Convert to lowercase
        normalized = text.lower()

        # Remove special characters but keep spaces
        normalized = re.sub(r"[^\w\s]", " ", normalized)

        # Remove extra whitespace
        normalized = " ".join(normalized.split())

        return normalized

    def extract_keywords(self, text: str) -> list[str]:
        """Extract keywords from text.

        Args:
            text: The text to extract keywords from.

        Returns:
            List of keywords.
        """
        if not text:
            return []

        # Normalize and split into words
        normalized = self.normalize_text(text)
        words = normalized.split()

        # Filter out stop words and short words
        keywords = [
            word for word in words
            if word not in self.STOP_WORDS and len(word) > 2
        ]

        # Return unique keywords while preserving order
        seen = set()
        unique_keywords = []
        for kw in keywords:
            if kw not in seen:
                seen.add(kw)
                unique_keywords.append(kw)

        return unique_keywords

    def create_fingerprint(
        self, requirement: ExtractedRequirement
    ) -> RequirementFingerprint:
        """Create a fingerprint for a requirement.

        Args:
            requirement: The requirement to fingerprint.

        Returns:
            RequirementFingerprint object.
        """
        normalized_text = self.normalize_text(requirement.text)
        keywords = self.extract_keywords(requirement.text)

        # Create hash from normalized text
        fingerprint_hash = hashlib.sha256(normalized_text.encode()).hexdigest()[:16]

        return RequirementFingerprint(
            requirement_id=requirement.id,
            fingerprint_hash=fingerprint_hash,
            normalized_text=normalized_text,
            keywords=keywords,
        )

    def deduplicate_requirements(
        self, requirements: list[ExtractedRequirement]
    ) -> list[ExtractedRequirement]:
        """Remove duplicate requirements.

        Args:
            requirements: List of requirements to deduplicate.

        Returns:
            Deduplicated list of requirements.
        """
        seen_fingerprints: set[str] = set()
        unique_requirements = []

        for req in requirements:
            fingerprint = self.create_fingerprint(req)
            if fingerprint.fingerprint_hash not in seen_fingerprints:
                seen_fingerprints.add(fingerprint.fingerprint_hash)
                unique_requirements.append(req)

        logger.info(
            f"Deduplicated {len(requirements)} requirements to {len(unique_requirements)}"
        )
        return unique_requirements

    def calculate_text_similarity(self, text1: str, text2: str) -> float:
        """Calculate similarity between two texts.

        Args:
            text1: First text.
            text2: Second text.

        Returns:
            Similarity score (0.0 to 1.0).
        """
        if not text1 or not text2:
            return 0.0

        normalized1 = self.normalize_text(text1)
        normalized2 = self.normalize_text(text2)

        return SequenceMatcher(None, normalized1, normalized2).ratio()

    def calculate_keyword_overlap(
        self, keywords1: list[str], keywords2: list[str]
    ) -> float:
        """Calculate keyword overlap between two keyword lists.

        Args:
            keywords1: First keyword list.
            keywords2: Second keyword list.

        Returns:
            Overlap score (0.0 to 1.0).
        """
        if not keywords1 or not keywords2:
            return 0.0

        set1 = set(keywords1)
        set2 = set(keywords2)

        intersection = set1 & set2
        union = set1 | set2

        return len(intersection) / len(union) if union else 0.0

    def match_requirement_to_work_items(
        self,
        requirement: ExtractedRequirement,
        work_items: list[WorkItem],
    ) -> RequirementMatch:
        """Match a requirement to the best matching work item.

        Args:
            requirement: The requirement to match.
            work_items: List of work items to match against.

        Returns:
            RequirementMatch with the best match (or no match if below threshold).
        """
        req_keywords = self.extract_keywords(requirement.text)
        best_match = RequirementMatch(
            requirement_id=requirement.id,
            requirement_text=requirement.text,
        )

        for work_item in work_items:
            # Combine title and description for matching
            work_item_text = f"{work_item.title} {work_item.description or ''}"
            work_item_keywords = self.extract_keywords(work_item_text)

            # Calculate text similarity
            text_similarity = self.calculate_text_similarity(
                requirement.text, work_item_text
            )

            # Calculate keyword overlap
            keyword_overlap = self.calculate_keyword_overlap(
                req_keywords, work_item_keywords
            )

            # Combine scores (weighted average)
            combined_score = text_similarity * 0.6 + keyword_overlap * 0.4

            if combined_score > best_match.confidence and combined_score >= self.min_confidence:
                matched_keywords = list(set(req_keywords) & set(work_item_keywords))

                # Determine match type
                if text_similarity >= 0.8:
                    match_type = "exact"
                elif text_similarity >= 0.5:
                    match_type = "semantic"
                else:
                    match_type = "keyword"

                best_match = RequirementMatch(
                    requirement_id=requirement.id,
                    requirement_text=requirement.text,
                    work_item_id=work_item.id,
                    work_item_title=work_item.title,
                    confidence=combined_score,
                    match_type=match_type,
                    matched_keywords=matched_keywords,
                )

        return best_match

    def analyze_gaps(
        self,
        requirements: list[ExtractedRequirement],
        work_items: list[WorkItem],
    ) -> GapAnalysisResult:
        """Analyze gaps between requirements and work items.

        Args:
            requirements: List of requirements from documents.
            work_items: List of work items from Azure DevOps.

        Returns:
            GapAnalysisResult with analysis results.
        """
        logger.info(
            f"Analyzing gaps: {len(requirements)} requirements, {len(work_items)} work items"
        )

        # Deduplicate requirements
        unique_requirements = self.deduplicate_requirements(requirements)

        matches = []
        gaps = []

        for requirement in unique_requirements:
            match = self.match_requirement_to_work_items(requirement, work_items)

            if match.work_item_id is not None:
                matches.append(match)
            else:
                gaps.append(match)

        # Calculate statistics
        total = len(unique_requirements)
        matched = len(matches)
        unmatched = len(gaps)
        coverage = (matched / total * 100) if total > 0 else 0.0

        # Generate recommendations
        recommendations = self._generate_recommendations(gaps, coverage)

        from datetime import datetime, timezone
        result = GapAnalysisResult(
            total_requirements=total,
            matched_requirements=matched,
            unmatched_requirements=unmatched,
            coverage_percentage=coverage,
            matches=matches,
            gaps=gaps,
            recommendations=recommendations,
            analyzed_at=datetime.now(timezone.utc).isoformat(),
        )

        logger.info(f"Gap analysis complete: {coverage:.1f}% coverage")
        return result

    def _generate_recommendations(
        self, gaps: list[RequirementMatch], coverage: float
    ) -> list[str]:
        """Generate recommendations based on gap analysis.

        Args:
            gaps: List of unmatched requirements.
            coverage: Coverage percentage.

        Returns:
            List of recommendations.
        """
        recommendations = []

        if coverage < 50:
            recommendations.append(
                "Critical: Requirements coverage is below 50%. "
                "Significant work is needed to align work items with requirements."
            )
        elif coverage < 80:
            recommendations.append(
                "Warning: Requirements coverage is below 80%. "
                "Consider reviewing unmatched requirements and creating work items."
            )

        if gaps:
            recommendations.append(
                f"Create work items for {len(gaps)} unmatched requirements."
            )

            # Group gaps by source document if available
            unique_sources = set()
            for gap in gaps:
                # Use unique prefixes from requirement text as grouping
                unique_sources.add(gap.requirement_text[:50])

            if unique_sources:
                recommendations.append(
                    f"Review requirements from {len(unique_sources)} different areas."
                )

        if not recommendations:
            recommendations.append(
                "Good coverage. Continue maintaining alignment between "
                "requirements and work items."
            )

        return recommendations

    def suggest_work_items_for_gaps(
        self,
        gaps: list[RequirementMatch],
        default_work_item_type: str = "User Story",
    ) -> list[dict[str, Any]]:
        """Suggest work items to create for requirement gaps.

        Args:
            gaps: List of unmatched requirements.
            default_work_item_type: Default work item type for suggestions.

        Returns:
            List of suggested work item dictionaries.
        """
        suggestions = []

        for gap in gaps:
            # Extract a title from the requirement text
            title = gap.requirement_text[:100]
            if len(gap.requirement_text) > 100:
                title = title.rsplit(" ", 1)[0] + "..."

            suggestion = {
                "work_item_type": default_work_item_type,
                "title": f"[REQ] {title}",
                "description": f"Requirement: {gap.requirement_text}\n\n"
                              f"Source: Requirement ID {gap.requirement_id}",
                "tags": ["from-requirements", f"req-{gap.requirement_id}"],
                "priority": 2,  # Default medium priority
            }
            suggestions.append(suggestion)

        return suggestions
