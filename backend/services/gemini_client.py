"""
Gemini API Client Service
Initializes the Google GenAI client and provides functions
for generating text responses.
"""

from google import genai
from backend.config import get_settings

# Initialize the Gemini client on module load
settings = get_settings()

if not settings.GEMINI_API_KEY:
    print("WARNING: GEMINI_API_KEY is not set in the environment variables.")
    client = None
else:
    # Use the new SDK
    client = genai.Client(api_key=settings.GEMINI_API_KEY)


def generate_response(prompt: str) -> str:
    """
    Generate a basic text response from Gemini.
    (This simple version will be upgraded to a LangChain Agent in Chunk 4)

    Args:
        prompt: The user's input text.

    Returns:
        The generated response string.
    """
    if not settings.GEMINI_API_KEY or not client:
        return "Error: GEMINI_API_KEY is missing. Please configure it in your .env file."

    try:
        # Use a model available to the current API key
        response = client.models.generate_content(
            model='gemini-2.0-flash',
            contents=prompt,
        )
        return response.text
    except Exception as exc:
        return f"Error communicating with Gemini API: {str(exc)}"
