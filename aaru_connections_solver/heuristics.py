from collections import defaultdict

COLORS = {"red", "blue", "green", "yellow", "orange", "purple", "black", "white", "pink", "brown"}
ANIMALS = {"cat", "dog", "bear", "fox", "wolf", "lion", "tiger", "deer", "hawk", "crow"}
COUNTRIES = {"france", "japan", "brazil", "egypt", "india", "china", "spain", "italy", "peru", "cuba"}
NFL_TEAMS = {
    "bear", "bronco", "brown", "buck", "cardinal", "charger", "chief",
    "colt", "commander", "cowboy", "dolphin", "eagle", "falcon", "giant",
    "jaguar", "jet", "lion", "packer", "panther", "patriot", "raider",
    "ram", "raven", "saint", "seahawk", "steeler", "texan", "titan", "viking"
}
PASTA_SHAPES = {
    "bowtie", "elbow", "shell", "spiral", "penne", "rigatoni", "fusilli",
    "farfalle", "linguine", "fettuccine", "spaghetti", "ziti", "orzo",
    "rotini", "cavatappi", "gemelli", "orecchiette", "pappardelle"
}
BODY_JOINTS = {
    "hip", "knee", "shoulder", "wrist", "ankle", "elbow", "knuckle"
}


def check_wordlist(words, wordlist, description):
    matches = [w for w in words if w.lower() in wordlist]
    if len(matches) == 4:
        return {"description": description, "words": matches, "confidence": 0.9}
    return None


def check_same_length(words):
    by_length = defaultdict(list)
    for w in words:
        by_length[len(w)].append(w)
    for length, group in by_length.items():
        if len(group) == 4:
            return {"description": f"All {length}-letter words", "words": group, "confidence": 0.6}
    return None


def check_prefix(words):
    by_prefix = defaultdict(list)
    for w in words:
        prefix = w[:2].lower()
        by_prefix[prefix].append(w)
    for prefix, group in by_prefix.items():
        if len(group) == 4:
            return {"description": f"Words starting with '{prefix}'", "words": group, "confidence": 0.7}
    return None


def run_all_heuristics(words):
    results = []

    for wordlist, description in [
        (COLORS,       "Colors"),
        (ANIMALS,      "Animals"),
        (COUNTRIES,    "Countries"),
        (NFL_TEAMS,    "NFL teams"),
        (PASTA_SHAPES, "Pasta shapes"),
        (BODY_JOINTS,  "Body joints"),
    ]:
        result = check_wordlist(words, wordlist, description)
        if result:
            results.append(result)

    for check_fn in [check_same_length, check_prefix]:
        result = check_fn(words)
        if result:
            results.append(result)

    return results