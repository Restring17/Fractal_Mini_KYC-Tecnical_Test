"""`Embedder` with a Gemini text embedding model (ADR-09)."""

from collections.abc import Sequence

from google import genai
from google.genai import types

from app.faq_chat.errors import AssistantUnavailableError
from app.faq_chat.models import FaqEntry
from app.shared.gemini import GeminiUnavailableError, translate_errors


class GeminiEmbedder:
    """Made for `gemini-embedding-001`, which returns one embedding per text.

    `gemini-embedding-2` joins the texts of a list into one embedding and takes the task as part
    of the text. It is rejected here: using it means changing this adapter.
    """

    def __init__(self, client: genai.Client, model: str) -> None:
        self._client = client
        self._model = model

    async def embed_entries(self, entries: Sequence[FaqEntry]) -> list[list[float]]:
        texts = [f"{entry.question}\n{entry.answer}" for entry in entries]
        return await self._embed(texts, "RETRIEVAL_DOCUMENT")

    async def embed_question(self, question: str) -> list[float]:
        [vector] = await self._embed([question], "QUESTION_ANSWERING")
        return vector

    async def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        contents: types.ContentListUnion = [*texts]
        try:
            with translate_errors():
                response = await self._client.aio.models.embed_content(
                    model=self._model,
                    contents=contents,
                    config=types.EmbedContentConfig(task_type=task_type),
                )
        except GeminiUnavailableError as error:
            # Not chained: the error of the API could quote the question.
            raise AssistantUnavailableError(str(error)) from None
        vectors = [embedding.values for embedding in response.embeddings or [] if embedding.values]
        if len(vectors) != len(texts):
            raise AssistantUnavailableError(
                f"Gemini returned {len(vectors)} embeddings for {len(texts)} texts"
            )
        return vectors
