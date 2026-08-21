from backend.app.adapters.llm.base import LlmAdapter


class OpenAiLlmAdapter(LlmAdapter):
    def extract_json(self, prompt: str) -> dict:
        raise NotImplementedError("LLM extraction is stubbed for the scaffold.")
