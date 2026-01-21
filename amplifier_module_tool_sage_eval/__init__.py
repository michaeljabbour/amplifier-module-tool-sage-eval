"""
SAGE Evaluation Tool for Amplifier.

Provides two evaluation modes:
- **binary**: Simple pass/fail evaluation against criteria
- **rubric**: Multi-criterion scoring with configurable thresholds

Can be used standalone or integrated with recipes for workflow validation.
"""

__amplifier_module_type__ = "tool"

import json
import logging
import os
from typing import Any, Literal

from amplifier_core import ModuleCoordinator, ToolResult

logger = logging.getLogger(__name__)

# Evaluation modes
EvalMode = Literal["binary", "rubric"]

# Default models by provider
DEFAULT_MODELS = {
    "gemini": "gemini-2.0-flash",
    "openai": "gpt-4o",
    "anthropic": "claude-sonnet-4-20250514",
}

# =========================================================================
# System Prompts for Evaluation
# =========================================================================

BINARY_EVAL_PROMPT = """You are a strict evaluator. Your job is to determine if an artifact meets ALL specified criteria.

## Instructions
1. Evaluate the artifact against EACH criterion independently
2. A criterion passes only if FULLY satisfied (no partial credit)
3. ALL criteria must pass for overall PASS verdict
4. Be strict but fair - don't fail for minor issues not covered by criteria

## Output Format (JSON only)
{
  "verdict": "PASS" | "FAIL",
  "criteria_results": [
    {"criterion": "...", "passed": true|false, "reason": "brief explanation"}
  ],
  "summary": "One sentence overall assessment",
  "confidence": 0.0-1.0
}

IMPORTANT: Output ONLY valid JSON, no markdown fences, no explanation outside the JSON."""

RUBRIC_EVAL_PROMPT = """You are a thorough evaluator using a scoring rubric. Evaluate the artifact against each criterion with nuanced scores.

## Scoring Scale
- 1: Does not meet criterion at all
- 2: Partially meets with significant gaps
- 3: Meets criterion with minor issues
- 4: Fully meets criterion
- 5: Exceeds expectations

## Instructions
1. Score each criterion independently on the 1-5 scale
2. Provide specific evidence for each score
3. Calculate weighted average if weights provided, else simple average
4. Compare to threshold for final verdict

## Output Format (JSON only)
{
  "verdict": "PASS" | "FAIL",
  "overall_score": 0.0-5.0,
  "threshold": X.X,
  "criteria_scores": [
    {"criterion": "...", "score": 1-5, "weight": 1.0, "evidence": "specific evidence"}
  ],
  "strengths": ["strength 1", "strength 2"],
  "improvements": ["improvement 1", "improvement 2"],
  "summary": "Overall assessment paragraph"
}

IMPORTANT: Output ONLY valid JSON, no markdown fences, no explanation outside the JSON."""


async def mount(coordinator: ModuleCoordinator, config: dict[str, Any] | None = None):
    """Mount the SAGE evaluation tool."""
    config = config or {}
    tool = SageEvalTool(coordinator, config)
    await coordinator.mount("tools", tool, name=tool.name)
    logger.info("Mounted tool-sage-eval")


class SageEvalTool:
    """SAGE Evaluation Tool - binary and rubric-based evaluation."""

    name = "sage_eval"
    description = """Evaluate artifacts against criteria using AI-powered assessment.

**Modes:**
- `binary`: Pass/fail evaluation - ALL criteria must pass
- `rubric`: Scored evaluation with threshold (default: 3.0/5.0)

**Binary Example:**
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

**Rubric Example:**
```json
{
  "mode": "rubric",
  "artifact": "API design document text...",
  "criteria": [
    {"name": "Completeness", "weight": 2.0},
    {"name": "Clarity", "weight": 1.5},
    {"name": "Consistency", "weight": 1.0}
  ],
  "threshold": 3.5
}
```

**Returns:** Structured verdict with detailed criterion-level results."""

    def __init__(self, coordinator: ModuleCoordinator, config: dict[str, Any]):
        self.coordinator = coordinator
        self.config = config
        self.default_provider = config.get("default_provider", "gemini")
        self.default_model = config.get("default_model", DEFAULT_MODELS.get(self.default_provider))
        self.default_threshold = config.get("default_threshold", 3.0)

    @property
    def input_schema(self) -> dict:
        """JSON Schema for tool parameters."""
        return {
            "type": "object",
            "properties": {
                "mode": {
                    "type": "string",
                    "enum": ["binary", "rubric"],
                    "default": "binary",
                    "description": "Evaluation mode: binary (pass/fail) or rubric (scored)",
                },
                "artifact": {
                    "type": "string",
                    "description": "The artifact to evaluate (code, document, design, etc.)",
                },
                "criteria": {
                    "oneOf": [
                        {"type": "array", "items": {"type": "string"}, "description": "List of criteria strings"},
                        {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "weight": {"type": "number", "default": 1.0},
                                    "description": {"type": "string"},
                                },
                                "required": ["name"],
                            },
                            "description": "List of weighted criteria objects",
                        },
                    ],
                    "description": "Evaluation criteria (strings for binary, objects for rubric)",
                },
                "context": {
                    "type": "string",
                    "description": "Additional context about the artifact or evaluation goals",
                },
                "threshold": {
                    "type": "number",
                    "default": 3.0,
                    "description": "Minimum score for PASS verdict in rubric mode (1-5 scale)",
                },
                "provider": {
                    "type": "string",
                    "enum": ["gemini", "openai", "anthropic"],
                    "description": "AI provider for evaluation",
                },
                "model": {
                    "type": "string",
                    "description": "Specific model to use",
                },
            },
            "required": ["artifact", "criteria"],
        }

    async def execute(self, input: dict[str, Any]) -> ToolResult:
        """Execute the evaluation."""
        artifact = input.get("artifact")
        criteria = input.get("criteria", [])
        mode: EvalMode = input.get("mode", "binary")
        context = input.get("context", "")
        threshold = input.get("threshold", self.default_threshold)
        provider = input.get("provider", self.default_provider)
        model: str = input.get("model") or self.default_model or DEFAULT_MODELS.get(provider, "gemini-2.0-flash")

        if not artifact:
            return ToolResult(success=False, error={"message": "artifact is required"})
        if not criteria:
            return ToolResult(success=False, error={"message": "criteria is required"})

        # Build evaluation prompt
        if mode == "binary":
            system_prompt = BINARY_EVAL_PROMPT
            criteria_text = self._format_criteria_binary(criteria)
        else:  # rubric
            system_prompt = RUBRIC_EVAL_PROMPT
            criteria_text = self._format_criteria_rubric(criteria)

        user_prompt = f"""## Artifact to Evaluate
{artifact}

## Criteria
{criteria_text}

{f"## Additional Context{chr(10)}{context}" if context else ""}

{f"## Threshold{chr(10)}Minimum score for PASS: {threshold}/5.0" if mode == "rubric" else ""}

Evaluate now and return JSON."""

        # Execute evaluation
        try:
            response = await self._call_llm(provider, model, system_prompt, user_prompt)
            result = self._parse_response(response, mode, threshold)
            return ToolResult(success=True, output=result)

        except Exception as e:
            logger.error(f"Evaluation failed: {e}")
            return ToolResult(success=False, error={"message": f"Evaluation failed: {str(e)}"})

    def _format_criteria_binary(self, criteria: list) -> str:
        """Format criteria for binary evaluation."""
        lines = []
        for i, c in enumerate(criteria, 1):
            if isinstance(c, str):
                lines.append(f"{i}. {c}")
            elif isinstance(c, dict):
                name = c.get("name", c.get("criterion", ""))
                desc = c.get("description", "")
                lines.append(f"{i}. {name}" + (f" - {desc}" if desc else ""))
        return "\n".join(lines)

    def _format_criteria_rubric(self, criteria: list) -> str:
        """Format criteria for rubric evaluation."""
        lines = []
        for i, c in enumerate(criteria, 1):
            if isinstance(c, str):
                lines.append(f"{i}. {c} (weight: 1.0)")
            elif isinstance(c, dict):
                name = c.get("name", "")
                weight = c.get("weight", 1.0)
                desc = c.get("description", "")
                lines.append(f"{i}. {name} (weight: {weight})" + (f"\n   {desc}" if desc else ""))
        return "\n".join(lines)

    async def _call_llm(self, provider: str, model: str, system_prompt: str, user_prompt: str) -> str:
        """Call LLM for evaluation."""
        # Try native provider first
        providers = getattr(self.coordinator, "providers", {}) or {}
        if provider in providers:
            native_provider = providers[provider]
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
            response = await native_provider.complete(messages=messages, model=model)
            return response.content

        # Fall back to direct SDK call
        if provider == "gemini":
            return await self._call_gemini_direct(model, system_prompt, user_prompt)
        elif provider == "openai":
            return await self._call_openai_direct(model, system_prompt, user_prompt)
        else:
            raise ValueError(f"Provider {provider} not available")

    async def _call_gemini_direct(self, model: str, system_prompt: str, user_prompt: str) -> str:
        """Direct Gemini API call."""
        from google import genai

        api_key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GOOGLE_API_KEY or GEMINI_API_KEY required")

        client = genai.Client(api_key=api_key)
        response = await client.aio.models.generate_content(
            model=model,
            contents=user_prompt,
            config=genai.types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.1,  # Low temperature for consistent evaluation
            ),
        )
        return response.text or ""

    async def _call_openai_direct(self, model: str, system_prompt: str, user_prompt: str) -> str:
        """Direct OpenAI API call."""
        from openai import AsyncOpenAI

        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY required")

        client = AsyncOpenAI(api_key=api_key)
        response = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
        )
        return response.choices[0].message.content or ""

    def _parse_response(self, response: str, mode: EvalMode, threshold: float) -> dict:
        """Parse LLM response into structured result."""
        # Clean up response (remove markdown fences if present)
        cleaned = response.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            cleaned = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

        try:
            result = json.loads(cleaned)

            # Ensure verdict is uppercase
            if "verdict" in result:
                result["verdict"] = result["verdict"].upper()

            # Add metadata
            result["mode"] = mode
            if mode == "rubric":
                result["threshold"] = threshold

            return result

        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse JSON response: {e}")
            # Return raw response with error indication
            return {
                "verdict": "ERROR",
                "mode": mode,
                "parse_error": str(e),
                "raw_response": response[:1000],
            }
