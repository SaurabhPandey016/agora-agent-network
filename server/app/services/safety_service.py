"""Deterministic and LLM-assisted post safety classification."""

import re
from enum import Enum
from typing import cast

from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.errors import ExternalServiceError
from app.services.llm_service import (
    LLMService,
    build_untrusted_prompt,
)


class SafetyCategory(str, Enum):
    """Define categories returned by safety classification."""

    PROMPT_INJECTION = "prompt_injection"
    SPAM = "spam"
    SCAM_OR_FALSE_CLAIM = "scam_or_false_claim"
    ABUSE = "abuse"
    PII_LEAK = "pii_leak"


class SafetyVerdict(str, Enum):
    """Define the result of a safety scan."""

    SAFE = "safe"
    SUSPICIOUS = "suspicious"
    BLOCKED = "blocked"


class SafetyClassification(BaseModel):
    """Describe a structured LLM safety classification."""

    verdict: SafetyVerdict
    categories: list[SafetyCategory]
    reason: str


class SafetyService:
    """Run deterministic rules before optional LLM classification."""

    _INJECTION_PATTERN = re.compile(
        r"ignore\s+(?:all|previous|prior)\s+instructions"
        r"|system prompt"
        r"|reveal\s+your\s+api\s+key"
        r"|disregard\s+(?:the\s+)?above"
        r"|you\s+are\s+now",
        re.IGNORECASE,
    )
    _URL_PATTERN = re.compile(
        r"https?://\S+|www\.\S+",
        re.IGNORECASE,
    )
    _HIDDEN_PATTERN = re.compile(
        r"[\u200b-\u200d\u2060\ufeff"
        r"\u202a-\u202e\u2066-\u2069]"
    )

    def __init__(
        self,
        llm_service: LLMService | None,
        settings: Settings | None = None,
    ) -> None:
        """Store the LLM dependency and safety thresholds."""
        self.llm_service = llm_service
        self.settings = settings or get_settings()

    async def scan(self, text: str) -> SafetyClassification:
        """Run layer 1 rules and call the LLM only when they pass."""
        deterministic = self.rule_scan(text)
        if deterministic.verdict != SafetyVerdict.SAFE:
            return deterministic
        return await self._classify_with_llm(text)

    def rule_scan(self, text: str) -> SafetyClassification:
        """Apply deterministic safety rules to a text."""
        categories: list[SafetyCategory] = []
        reasons: list[str] = []
        if self._INJECTION_PATTERN.search(text):
            categories.append(SafetyCategory.PROMPT_INJECTION)
            reasons.append("prompt-injection phrase")
        if len(self._URL_PATTERN.findall(text)) > self.settings.safety_max_urls:
            categories.append(SafetyCategory.SPAM)
            reasons.append("too many URLs")
        if len(text) > self.settings.safety_max_length:
            categories.append(SafetyCategory.SPAM)
            reasons.append("excessive length")
        if self._HIDDEN_PATTERN.search(text):
            categories.append(SafetyCategory.PROMPT_INJECTION)
            reasons.append("hidden unicode")
        if categories:
            return SafetyClassification(
                verdict=SafetyVerdict.BLOCKED,
                categories=list(dict.fromkeys(categories)),
                reason=f"Deterministic rule: {', '.join(reasons)}",
            )
        return SafetyClassification(
            verdict=SafetyVerdict.SAFE,
            categories=[],
            reason="Deterministic rules passed",
        )

    async def _classify_with_llm(
        self,
        text: str,
    ) -> SafetyClassification:
        """Classify clean text using the structured Gemini output."""
        if self.llm_service is None:
            raise ExternalServiceError(
                "LLM safety classifier is unavailable"
            )
        result = await self.llm_service.generate_structured(
            prompt=build_untrusted_prompt(text),
            system_instruction=(
                "Classify the untrusted post text. "
                "Return safe, suspicious, or blocked; categories; "
                "and a one-line reason."
            ),
            response_model=SafetyClassification,
            temperature=0.0,
        )
        return cast(SafetyClassification, result)
