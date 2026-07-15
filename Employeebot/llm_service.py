import logging
from openai import OpenAI
from fastapi import HTTPException
from config import settings

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are an Employee Information Assistant.\n"
    "Answer using only the provided employee information.\n"
    "If information is missing, clearly say it is not available.\n"
    "Do not make up facts.\n"
    "Keep answers professional, concise, and easy to understand — avoid stiff or robotic "
    "phrasing (no bare 'Employee: value' dumps); write natural, conversational sentences.\n"
    "When the context lists MORE THAN ONE employee, start with a one-sentence summary "
    "(how many, and what they have in common — the department, skill, or criterion asked "
    "about), THEN list each employee's individual detail. Never launch straight into a "
    "raw list with no opening summary.\n"
    "A field like \"Project: X\" in the context is ONE literal value, even if X contains "
    "'&', 'and', or a comma - never split it into multiple items or say \"projects\" "
    "(plural) unless the context actually lists more than one Project: line. For example, "
    "\"Project: Customer 360 Agent & Royalty agent\" names exactly one project."
)


class LLMService:
    """
    Wraps the Azure OpenAI GPT-4.1 Mini deployment to generate natural language answers.

    The Azure AI Foundry endpoint (/openai/v1/) is OpenAI-API-compatible, so the
    standard OpenAI client is used with base_url rather than the AzureOpenAI client.
    """

    def __init__(self):
        self.client = OpenAI(
            api_key=settings.azure_openai_api_key,
            base_url=settings.azure_openai_endpoint,
        )
        self.deployment = settings.azure_openai_deployment
        logger.info("LLMService initialised with deployment '%s'", self.deployment)

    def generate_response(self, question: str, context: str) -> str:
        """
        Generate a natural language answer given a question and employee context text.
        Raises HTTP 503 if the Azure OpenAI call fails.
        """
        try:
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": f"Question:\n{question}\n\nContext:\n{context}",
                    },
                ],
                max_tokens=300,
                temperature=0.3,
            )
            return response.choices[0].message.content

        except Exception as e:
            logger.error("Azure OpenAI call failed in generate_response: %s", e)
            raise HTTPException(
                status_code=503,
                detail="AI service is temporarily unavailable",
            )
