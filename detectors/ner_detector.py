"""
Optional unstructured free-text NER detector (Presidio / spaCy) with
graceful degradation to deterministic regex/heuristic checks when unavailable.
"""

from detectors.column_classifier import classify_column


def detect_unstructured_pii(texts: list[str]) -> dict:
    """
    Scan free-text strings for unstructured PII (names, locations) using
    Microsoft Presidio if installed, or fall back cleanly to regex detectors.
    """
    non_empty = [t for t in texts if isinstance(t, str) and t.strip()]
    if not non_empty:
        return {"engine": "none", "findings": []}

    try:
        from presidio_analyzer import AnalyzerEngine  # type: ignore

        analyzer = AnalyzerEngine()
        entities = {}
        for sample in non_empty[:100]:
            for res in analyzer.analyze(text=sample, entities=["PERSON", "LOCATION"], language="en"):
                entities[res.entity_type] = entities.get(res.entity_type, 0) + 1
        return {
            "engine": "presidio",
            "findings": [
                {"category": k, "matched_count": v}
                for k, v in sorted(entities.items())
            ],
        }
    except Exception:
        # Graceful degradation (NFR 5.3): fall back to deterministic regex/heuristic rules
        counts: dict[str, int] = {}
        for sample in non_empty[:100]:
            for raw_tok in sample.split():
                tok = raw_tok.strip(".,;:!?()[]{}\"'")
                if not tok:
                    continue
                for f in classify_column("free_text", [tok]):
                    counts[f.category] = counts.get(f.category, 0) + f.matched_count
        return {
            "engine": "regex_fallback",
            "findings": [
                {"category": k, "matched_count": v}
                for k, v in sorted(counts.items())
            ],
        }
