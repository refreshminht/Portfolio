import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from models import ConnectionsCategory
from qwen import ask_qwen, label_group
from heuristics import run_all_heuristics
from reranker import score_group, find_best_combinations, check_for_conflicts

def solve(words, puzzle_id):
    print(f"Solving puzzle {puzzle_id}\n")

    uppercase_words = [w.upper() for w in words]

    # PASS 1: heuristics make a first guess
    print("PASS 1: Heuristics")
    heuristic_groups = run_all_heuristics(uppercase_words)

    # score each heuristic group with BERT
    for g in heuristic_groups:
        g["bert_score"] = score_group(g.get("words", []))
        print(f"  {g['description']}: bert_score={g['bert_score']:.3f}")

    # split into confident vs weak
    confident = [g for g in heuristic_groups if g["bert_score"] >= 0.6]
    weak      = [g for g in heuristic_groups if g["bert_score"] <  0.6]
    print(f"\n  Confident: {len(confident)} | Weak (re-examining): {len(weak)}")

    # lock in confident heuristic groups
    used_words = set()
    final_groups = []

    for g in confident:
        group_words = set(w.upper() for w in g["words"])
        if len(group_words) != 4 or group_words & used_words:
            continue
        final_groups.append(g)
        used_words.update(group_words)
        print(f"  Locked: {g['description']}")
        if len(final_groups) == 4:
            break

    # PASS 2: BERT global coherence check
    # throw weak heuristic words back into the pool for BERT to re-evaluate
    print("\n PASS 2: BERT global coherence check")

    remaining = [w for w in uppercase_words if w not in used_words]
    for g in weak:
        for w in g["words"]:
            if w.upper() not in used_words and w.upper() not in remaining:
                remaining.append(w.upper())
    remaining = list(set(remaining))
    print(f"  {len(remaining)} words in BERT pool")

    groups_needed = 4 - len(final_groups)
    bert_locked = []

    if groups_needed > 0 and len(remaining) >= 4:
        bert_combos = find_best_combinations(remaining, groups_needed, score_threshold=0.6)

        for combo in bert_combos:
            word_set = set(w.upper() for w in combo["words"])
            if word_set & used_words:
                continue

            # PASS 3: conflict check
            # makes sure BERT is not categorizing word that fits better in different group
            conflicts = check_for_conflicts(combo["words"], final_groups)

            if conflicts:
                print(f"  Conflict detected in {combo['words']} — sending to Qwen")
                for c in conflicts:
                    print(f"    '{c['word']}' may fit better in '{c['fits_better_in']}'")
                # sending words to Qwen to group
            else:
                label = label_group(combo["words"])
                print(f"  BERT locked: {label} (score={combo['bert_score']:.3f})")
                final_groups.append({
                    "description": label,
                    "connections": word_set,
                    "bert_score": combo["bert_score"],
                    "source": "bert+qwen"
                })
                used_words.update(word_set)
                bert_locked.append(combo)

    # PASS 4: Qwen handles leftovers
    remaining_after_bert = [w for w in uppercase_words if w not in used_words]
    groups_still_needed = 4 - len(final_groups)

    if groups_still_needed > 0 and len(remaining_after_bert) >= 4:
        print(f"\nPASS 4: Qwen handling {len(remaining_after_bert)} words")
        qwen_groups = ask_qwen(remaining_after_bert)
        print(f"  Qwen returned {len(qwen_groups)} groups")

        # PASS 5: BERT reviews Qwen's output
        print("\n=== PASS 5: BERT reviewing Qwen's output ===")
        for g in qwen_groups:
            g["bert_score"] = score_group(g.get("words", []))
            print(f"  '{g['description']}': bert_score={g['bert_score']:.3f}")

        # trust higher-scoring Qwen groups first
        qwen_groups.sort(key=lambda g: g["bert_score"], reverse=True)

        for group in qwen_groups:
            group_words = set(w.upper() for w in group["words"])
            if len(group_words) != 4 or group_words & used_words:
                continue
            final_groups.append({
                "description": group["description"],
                "connections": group_words,
                "bert_score": group["bert_score"],
                "source": "qwen+bert_verified"
            })
            used_words.update(group_words)
            if len(final_groups) == 4:
                break
    else:
        print("\nBERT handled everything, skipping Qwen")

    # fallback
    if len(final_groups) < 4:
        leftover = [w for w in uppercase_words if w not in used_words]
        print(f"\n  Fallback: forcing {len(leftover)} remaining words into groups...")
        while len(final_groups) < 4 and len(leftover) >= 4:
            forced_words = set(leftover[:4])
            leftover = leftover[4:]
            label = label_group(list(forced_words))
            final_groups.append({
                "description": label,
                "connections": forced_words,
                "source": "fallback"
            })
            print(f"  Forced: {forced_words} → {label}")

    # convert to ConnectionsCategory 
    results = []
    for group in final_groups[:4]:
        results.append(
            ConnectionsCategory(
                id=puzzle_id,
                connections=group.get("connections") or set(w.upper() for w in group.get("words", [])),
                description=group["description"]
            )
        )

    return results


if __name__ == "__main__":
    print("NYT Connections Solver")
    print("Enter 16 words separated by commas:")
    raw = input("> ").strip()

    words = [w.strip().upper() for w in raw.split(",")]

    if len(words) != 16:
        print(f"Error: got {len(words)} words, need exactly 16")
    else:
        results = solve(words, puzzle_id="user-input")

        print("\nRESULTS")
        for i, group in enumerate(results):
            print(f"\n[{i}] Category: {group.description}")
            print(f"    Words: {group.connections}")