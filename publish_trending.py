import os
import sys
import argparse
from google import genai
from google.genai import types
from dotenv import load_dotenv
from publish import publish, generate_daily_topic

load_dotenv()

CYBER_SAFETY_SETTINGS = [
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HARASSMENT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_CIVIC_INTEGRITY, threshold=types.HarmBlockThreshold.BLOCK_NONE),
]

def fetch_trending_topic() -> str:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("Error: GEMINI_API_KEY is not set.")
        sys.exit(1)
        
    client = genai.Client(
        api_key=api_key,
        http_options={'timeout': 60000.0}
    )
    
    prompt = """
    Search the web for current trending cybersecurity topics, news, or incidents from the last 24-48 hours.
    Identify one significant, specific topic or vulnerability that would be highly relevant for a professional threat intelligence blog post.
    Return ONLY a concise, high-level title of the topic (e.g., "Active Exploitation of CVE-2026-XXXX in VPN Gateways" or "New Ransomware Variant Targeting Critical Infrastructure").
    Do not add markdown formatting, quotes, or conversational preamble.
    """
    
    try:
        print("Searching for trending cybersecurity topics...")
        response = client.models.generate_content(
            model='gemini-3.8-flash',
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())],
                safety_settings=CYBER_SAFETY_SETTINGS,
                temperature=0.7,
            )
        )
        topic = response.text.strip().strip('"').strip("'")
        if topic:
            return topic
    except Exception as e:
        print(f"Warning: Search grounding topic fetch failed ({e}). Falling back to dynamic daily topic generation...")

    return generate_daily_topic(model='gemini-3.8-flash')

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Find a trending cybersecurity topic and publish content for it")
    parser.add_argument("--dry-run", action="store_true", help="Generate files but do not run Git commit/push")
    parser.add_argument("--model", default="gemini-3.8-flash", choices=["gemini-3.1-pro-preview", "gemini-3.8-flash"], help="Gemini model to use for the main article")
    parser.add_argument("--skip-image", action="store_true", help="Skip hero image generation")
    args = parser.parse_args()
    
    try:
        topic = fetch_trending_topic()
        print(f"Selected trending topic: {topic}")
        publish(topic, model=args.model, dry_run=args.dry_run, skip_image=args.skip_image)
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"Failed to fetch or publish trending topic: {e}")
        sys.exit(1)
