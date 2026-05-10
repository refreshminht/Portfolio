import numpy as np
from sentence_transformers import SentenceTransformer
from itertools import combinations

# Note: first run will download all-MiniLM-L6-v2 (~80MB) automatically
model = SentenceTransformer('all-MiniLM-L6-v2')

def score_group(words):
    """
    Score how semantically similar a group of words is.
    Higher score = words are more related = better group.
    """
    embeddings = model.encode(words)
    
    scores = []
    for i in range(len(embeddings)):
        for j in range(i+1, len(embeddings)):
            # dot product measures similarity between two word vectors
            similarity = np.dot(embeddings[i], embeddings[j])
            scores.append(similarity)
    
    return float(np.mean(scores))

def find_best_combinations(words, num_groups, score_threshold=0.4):
    """
    Try every combination of 4 words, lock in ones above threshold,
    return the rest for Qwen to handle.
    """
    all_combos = []

    for combo in combinations(words, 4):
        bert_score = score_group(list(combo))
        all_combos.append({
            "words": list(combo),
            "bert_score": bert_score,
            "description": "BERT-derived group"
        })

    all_combos.sort(key=lambda x: x["bert_score"], reverse=True)

    used = set()
    picked = []

    for combo in all_combos:
        word_set = set(w.upper() for w in combo["words"])
        if word_set & used:
            continue

        # only lock in if confident enough
        if combo["bert_score"] < score_threshold:
            print(f"  BERT not confident enough ({combo['bert_score']:.3f} < {score_threshold}) — passing to Qwen")
            break

        picked.append(combo)
        used.update(word_set)

        if len(picked) == num_groups:
            break

    return picked

def check_for_conflicts(new_words, locked_groups):
    """
    Check if any word in a proposed new group semantically 
    fits better in an already-locked group than where it currently is.
    If so, the heuristic might have grabbed the wrong word.
    """
    conflicts = []
    new_embeddings = {w: model.encode([w])[0] for w in new_words}
    
    for locked in locked_groups:
        locked_words = list(locked.get("connections") or locked.get("words", []))
        locked_center = np.mean(model.encode(locked_words), axis=0)
        
        for w, emb in new_embeddings.items():
            similarity = np.dot(emb, locked_center)
            if similarity > 0.6:  # word fits better in a locked group
                conflicts.append({
                    "word": w,
                    "fits_better_in": locked["description"],
                    "similarity": similarity
                })
    
    return conflicts