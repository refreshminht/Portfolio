import requests
import json

def validate_groups(groups, allowed_words):
    """Remove any words Qwen invented that weren't in the original list."""
    allowed = set(w.upper() for w in allowed_words)
    cleaned = []
    for group in groups:
        valid_words = [w for w in group["words"] if w.upper() in allowed]
        if len(valid_words) != 4:
            print(f"  ⚠ '{group['description']}' had hallucinated words — original: {group['words']}, valid: {valid_words}")
            continue
        group["words"] = valid_words
        cleaned.append(group)
    return cleaned


def label_group(words):
    """Ask Qwen to name a group of 4 words that BERT already found."""
    word_list = ", ".join(words)

    prompt = f"""These 4 words belong together in a NYT Connections puzzle: {word_list}

You can only respond in English. Do not use any other language.
What is the short specific category name that connects them?
Be specific — not just 'animals' but 'jungle animals', not just 'words' but 'palindromes'.
Return ONLY this JSON, nothing else:

{{"description": "short category name"}}
"""

    response = requests.post(
        "http://localhost:11434/api/generate",
        json={"model": "qwen2.5:7b", "prompt": prompt, "stream": False}
    )

    full = response.json()
    if "error" in full:
        print(f"Qwen error: {full['error']}")
        return "Unknown group"

    raw_text = full.get("response", "")

    try:
        start = raw_text.find("{")
        end = raw_text.rfind("}") + 1
        result = json.loads(raw_text[start:end])
        return result["description"]
    except Exception as e:
        print(f"Could not parse label: {e}")
        return "Unknown group"


def ask_qwen(words):
    word_list = ", ".join(words)

    prompt = f"""
You are solving a Connections puzzle. Below are some VERY IMPORTANT rules. If you don't follow these rules exactly that would be extremely embarrassing.
Group these {len(words)} words into exactly {len(words)//4} groups of 4 words each.
Each group shares a hidden connection.
You can only respond in English. Do not use any other language.
ONLY use the words that are given to you. DO NOT add, change, or invent any words.
Every group MUST have a different description. Do not repeat descriptions.

Words: {word_list}

Think through what each word could mean before grouping.
Then return ONLY this JSON, nothing else:

{{
  "groups": [
    {{"description": "what they share", "words": ["w1", "w2", "w3", "w4"]}}
  ]
}}

Here are some example puzzles and their solutions:

Category: REMOVE, AS BODY HAIR
Words: ['LASER', 'PLUCK', 'THREAD', 'WAX']

Category: TWIST AROUND
Words: ['COIL', 'SPOOL', 'WIND', 'WRAP']

Category: THINGS MADE OF CELLS
Words: ['HONEYCOMB', 'ORGANISM', 'SOLAR PANEL', 'SPREADSHEET']

Category: B-___
Words: ['BALL', 'MOVIE', 'SCHOOL', 'VITAMIN']

Category: AMENABLE
Words: ['EASY', 'FLEXIBLE', 'OPEN', 'RECEPTIVE']

Category: ANAGRAMS
Words: ['EVIL', 'LIVE', 'VEIL', 'VILE']

Category: SPELLING BEE RANKS
Words: ['AMAZING', 'BEGINNER', 'GENIUS', 'SOLID']

Category: ADJECTIVES FOR A CANDLE
Words: ['LIT', 'SCENTED', 'WAXY', 'WICKED']
"""

    response = requests.post(
        "http://localhost:11434/api/generate",
        json={"model": "qwen2.5:7b", "prompt": prompt, "stream": False}
    )

    full = response.json()
    if "error" in full:
        print("Ollama error:", full["error"])
        return []

    raw_text = full.get("response") or full.get("message", {}).get("content", "")

    if not raw_text:
        print("Could not find response text in:", full)
        return []

    try:
        start = raw_text.find("{")
        end = raw_text.rfind("}") + 1
        clean_json = raw_text[start:end]
        result = json.loads(clean_json)
        groups = validate_groups(result["groups"], words)
        return groups
    except Exception as e:
        print(f"Could not parse Qwen response: {e}")
        print(f"Raw text: {raw_text}")
        return []