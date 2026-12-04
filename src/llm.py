import os
import json
import time
import hashlib

from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai import errors

from src.contract import ROOT


# Configuration
MODEL_NAME = "gemini-3.5-flash-lite"

CACHE_DIR = ROOT / "reports" / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

INPUT_PRICE = 0.30
OUTPUT_PRICE = 2.50

MAX_RETRIES = 3

load_dotenv(ROOT / ".env", override=True)


def get_client():
    """Initialize the Gemini API client."""

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError(
            "Add GEMINI_API_KEY to the .env file."
        )

    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=120000,
            retry_options=types.HttpRetryOptions(
                attempts=1
            ),
        ),
    )

def estimate_cost(tokens_in, tokens_out):
    """Estimate the API cost using course reference prices."""

    if tokens_in is None or tokens_out is None:
        return None

    return (
        tokens_in * INPUT_PRICE
        + tokens_out * OUTPUT_PRICE
    ) / 1_000_000

def cache_key(prompt, system="", schema=None):
    """Create a unique cache key for a model request."""

    payload = {
        "model": MODEL_NAME,
        "system": system,
        "prompt": prompt,
        "schema": schema,
        "max_output_tokens": 2048,
        "temperature": 0.0,
    }

    serialized = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()

def call_model(prompt, system="", schema=None, use_cache=True):
    """Call Gemini with optional JSON output, cache and retries."""

    start = time.perf_counter()

    key = cache_key(prompt, system, schema)
    cache_file = CACHE_DIR / f"{key}.json"

    # 1. Check the disk cache
    if use_cache and cache_file.exists():

        cached = json.loads(
            cache_file.read_text(encoding="utf-8")
        )

        cached["cached"] = True
        cached["seconds"] = time.perf_counter() - start
        cached["api_cost_usd"] = 0.0

        return cached["output"], cached

    # 2. Configure Gemini
    config = {
        "max_output_tokens": 2048,
        "temperature": 0.0,
    }

    if system:
        config["system_instruction"] = system

    if schema is not None:
        config["response_mime_type"] = "application/json"
        config["response_json_schema"] = schema

    client = get_client()

    # 3. API call with exponential back-off
    for attempt in range(MAX_RETRIES + 1):

        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(**config),
            )

            break

        except errors.APIError as exc:

            if (
                exc.code not in (429, 503)
                or attempt == MAX_RETRIES
            ):
                raise

            delay = 2 ** attempt

            print(
                f"API error {exc.code}. "
                f"Retrying in {delay}s..."
            )

            time.sleep(delay)

    # 4. Extract model output
    raw_output = response.text

    if not raw_output:
        raise ValueError("Empty response from Gemini.")

    output = (
        json.loads(raw_output)
        if schema is not None
        else raw_output
    )

    # 5. Extract token usage
    usage = response.usage_metadata

    tokens_in = getattr(
        usage, "prompt_token_count", None
    )

    tokens_out = getattr(
        usage, "candidates_token_count", None
    )

    cost = estimate_cost(tokens_in, tokens_out)

    # 6. Build the trace
    metadata = {
        "model": MODEL_NAME,
        "system": system,
        "input": prompt,
        "schema": schema,
        "output": output,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "seconds": time.perf_counter() - start,
        "cost_usd": cost,
        "api_cost_usd": cost,
        "cached": False,
        "retries": attempt,
    }

    # 7. Save the response
    if use_cache:
        cache_file.write_text(
            json.dumps(
                metadata,
                ensure_ascii=False,
                indent=2
            ),
            encoding="utf-8"
        )

    return output, metadata

if __name__ == "__main__":

    from src.prompts import (
        SYSTEM_PROMPT,
        CONSTRAINTS_SCHEMA,
        build_parse_prompt
    )

    request = (
        "Je suis en fauteuil roulant. "
        "Je cherche un café et un musée près du Vieux-Port "
        "avec une entrée sans marche et des toilettes "
        "adaptées, à moins de 1 km."
    )

    output, metadata = call_model(
        prompt=build_parse_prompt(request),
        system=SYSTEM_PROMPT,
        schema=CONSTRAINTS_SCHEMA
    )

    print("\n--- PARSED CONSTRAINTS ---")

    print(json.dumps(
        output,
        indent=2,
        ensure_ascii=False
    ))

    print("\nOutput type:", type(output))

    print("\n--- METADATA ---")

    print(json.dumps(
        metadata,
        indent=2,
        ensure_ascii=False
    ))