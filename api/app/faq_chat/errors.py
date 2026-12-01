"""Errors of the FAQ assistant."""


class AssistantUnavailableError(Exception):
    """The AI service failed or timed out.

    The message names the cause and never quotes the question, the answer or the embeddings.
    """
