# Amplifier Module: SAGE Evaluation Tool

AI-powered evaluation for artifacts against criteria - binary pass/fail or rubric-based scoring.

## Overview

This tool provides two evaluation modes:
- **binary**: Simple pass/fail - ALL criteria must pass
- **rubric**: Multi-criterion scoring with configurable thresholds

## Installation

Add to your bundle:

```yaml
tools:
  - module: tool-sage-eval
    source: git+https://github.com/michaeljabbour/amplifier-module-tool-sage-eval@main
```

## Usage

### Binary Evaluation (Pass/Fail)

```json
{
  "mode": "binary",
  "artifact": "def add(a, b): return a + b",
  "criteria": [
    "Function has type hints",
    "Function has docstring",
    "Function handles edge cases"
  ]
}
```

Returns:
```json
{
  "verdict": "FAIL",
  "criteria_results": [
    {"criterion": "Function has type hints", "passed": false, "reason": "No type hints present"},
    {"criterion": "Function has docstring", "passed": false, "reason": "No docstring"},
    {"criterion": "Function handles edge cases", "passed": false, "reason": "No edge case handling"}
  ],
  "summary": "Function lacks type hints, documentation, and edge case handling",
  "confidence": 0.95
}
```

### Rubric Evaluation (Scored)

```json
{
  "mode": "rubric",
  "artifact": "API design document...",
  "criteria": [
    {"name": "Completeness", "weight": 2.0},
    {"name": "Clarity", "weight": 1.5},
    {"name": "Consistency", "weight": 1.0}
  ],
  "threshold": 3.5
}
```

Returns:
```json
{
  "verdict": "PASS",
  "overall_score": 4.2,
  "threshold": 3.5,
  "criteria_scores": [
    {"criterion": "Completeness", "score": 4, "weight": 2.0, "evidence": "..."},
    {"criterion": "Clarity", "score": 5, "weight": 1.5, "evidence": "..."},
    {"criterion": "Consistency", "score": 4, "weight": 1.0, "evidence": "..."}
  ],
  "strengths": ["Well-structured", "Clear naming"],
  "improvements": ["Add more examples"],
  "summary": "..."
}
```

## Configuration

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `default_provider` | string | `"gemini"` | Default AI provider |
| `default_model` | string | `"gemini-2.0-flash"` | Default model |
| `default_threshold` | number | `3.0` | Default rubric threshold |

## Related

- [amplifier-bundle-sage](https://github.com/michaeljabbour/amplifier-bundle-sage) - SAGE strategic advisor
- [amplifier-module-tool-sage](https://github.com/michaeljabbour/amplifier-module-tool-sage) - SAGE consultation tool
