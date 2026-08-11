import re
from urllib.parse import urlparse

from .models import DeterministicScore, EvalCase, SourceSnapshot


CITATION_PATTERN = re.compile(r"\[(S\d+)\]")
INVALID_EVIDENCE_MARKERS = (
    "未从该网页正文中提取到",
    "网页正文证据提取失败",
)


def score_result(
    case: EvalCase,
    report: str,
    sources: list[SourceSnapshot],
    iteration: int,
) -> DeterministicScore:
    available_ids = {source.source_id for source in sources}
    cited_ids = set(CITATION_PATTERN.findall(report))
    invalid_ids = cited_ids - available_ids

    report_present = bool(report.strip())
    source_count_in_range = case.min_sources <= len(sources) <= case.max_sources
    has_citations = bool(cited_ids)
    citations_valid = has_citations and not invalid_ids
    source_utilization = (
        len(cited_ids & available_ids) / len(available_ids) if available_ids else 0
    )
    evidence_integrity = bool(sources) and all(
        source.has_evidence
        and source.content.strip()
        and not any(marker in source.content for marker in INVALID_EVIDENCE_MARKERS)
        for source in sources
    )
    iteration_within_limit = iteration <= 3
    source_hosts = {
        (urlparse(source.url).hostname or "").lower() for source in sources
    }
    missing_required_domains = [
        domain
        for domain in case.required_domains
        if not any(host == domain or host.endswith(f".{domain}") for host in source_hosts)
    ]
    required_domain_coverage = (
        (len(case.required_domains) - len(missing_required_domains))
        / len(case.required_domains)
        if case.required_domains
        else 1.0
    )

    score = (
        20 * report_present
        + 15 * source_count_in_range
        + 10 * has_citations
        + 20 * citations_valid
        + 15 * source_utilization
        + 15 * evidence_integrity
        + 5 * iteration_within_limit
    )
    score = round(float(score), 2)

    return DeterministicScore(
        report_present=report_present,
        source_count_in_range=source_count_in_range,
        has_citations=has_citations,
        citations_valid=citations_valid,
        source_utilization=round(source_utilization, 4),
        evidence_integrity=evidence_integrity,
        iteration_within_limit=iteration_within_limit,
        cited_source_ids=sorted(cited_ids),
        invalid_citation_ids=sorted(invalid_ids),
        required_domain_coverage=round(required_domain_coverage, 4),
        missing_required_domains=missing_required_domains,
        score=score,
        passed=score >= 80,
    )
