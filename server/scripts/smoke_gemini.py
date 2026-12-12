"""Smoke-test Gemini embeddings and structured structured output."""

import asyncio

from pydantic import BaseModel

from app.core.config import get_settings
from app.services.embedding_service import GeminiEmbeddingService
from app.services.llm_service import LLMService


class SmokeResponse(BaseModel):
    """Define the structured response expected from the smoke call."""

    answer: str


def cosine_similarity(
    left: list[float],
    right: list[float],
) -> float:
    """Calculate cosine similarity for two vectors."""
    import numpy as np

    left_array = np.asarray(left)
    right_array = np.asarray(right)
    return float(np.dot(left_array, right_array))


async def main() -> None:
    """Run the embedding similarity and structured LLM checks."""
    settings = get_settings()
    embedding_service = GeminiEmbeddingService(settings=settings)
    llm_service = LLMService(settings=settings)
    try:
        vectors = await embedding_service.embed_texts(
            [
                "A robotics company builds warehouse automation.",
                "A robot manufacturer develops warehouse systems.",
                "A bakery produces artisan bread.",
            ]
        )
        print(
            "related_1:",
            cosine_similarity(vectors[0], vectors[1]),
        )
        print(
            "related_2:",
            cosine_similarity(vectors[0], vectors[2]),
        )
        print(
            "unrelated:",
            cosine_similarity(vectors[1], vectors[2]),
        )

        result = await llm_service.generate_structured(
            prompt='{"task":"Reply with one short answer."}',
            system_instruction="Return a JSON object with an answer field.",
            response_model=SmokeResponse,
            temperature=0.0,
        )
        print("llm_answer:", result.answer)
    finally:
        await embedding_service.aclose()
        await llm_service.aclose()


if __name__ == "__main__":
    asyncio.run(main())
