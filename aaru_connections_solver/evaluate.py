import json
import sys
import os
import random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from solver import solve

def score_puzzle(predicted, actual_groups):
    """
    Returns:
    - group_accuracy: how many groups were exactly right (0-4)
    - word_accuracy:  how many words were in the right group (0-16)
    """
    actual_sets = [set(w.upper() for w in g["words"]) for g in actual_groups]
    predicted_sets = [p.connections for p in predicted]

    # exact group matches
    exact_matches = sum(1 for p in predicted_sets if p in actual_sets)

    # word accuracy — partial credit
    word_correct = 0
    for p in predicted_sets:
        best_overlap = max((len(p & a) for a in actual_sets), default=0)
        word_correct += best_overlap

    return exact_matches, word_correct

def evaluate(puzzles_path="puzzles_formatted.json", num_puzzles=5, num_runs=1):
    with open(puzzles_path) as f:
        puzzles = json.load(f)

    all_group_accs = []
    all_word_accs = []

    for run in range(num_runs):
        print(f"\n{'='*60}")
        print(f"RUN {run+1} of {num_runs}")
        print(f"{'='*60}")

        # fresh random sample each run
        sample = random.sample(puzzles[:100], num_puzzles)

        run_group_acc = 0
        run_word_acc = 0

        for i, puzzle in enumerate(sample):
            words = puzzle["words"]
            actual = puzzle["groups"]
            puzzle_id = puzzle["id"]

            print(f"\nPuzzle {i+1} (id={puzzle_id})")
            predicted = solve(words, puzzle_id)

            exact, word_correct = score_puzzle(predicted, actual)
            run_group_acc += exact
            run_word_acc += word_correct

            # print actual vs predicted so you can see where it went wrong
            print(f"\nActual:")
            for g in actual:
                print(f"  {g['description']}: {g['words']}")
            print(f"Predicted:")
            for g in predicted:
                print(f"  {g.description}: {g.connections}")

            print(f"Score: {exact}/4 groups | {word_correct}/16 words")

        avg_group = run_group_acc / num_puzzles
        avg_word = run_word_acc / num_puzzles

        all_group_accs.append(avg_group)
        all_word_accs.append(avg_word)

        print(f"\nRun {run+1} summary: group={avg_group/4*100:.1f}% | word={avg_word/16*100:.1f}%")

    # final summary across all runs
    print(f"\n{'='*60}")
    print(f"FINAL RESULTS ACROSS {num_runs} RUNS OF {num_puzzles} PUZZLES")
    print(f"{'='*60}")
    print(f"Avg group accuracy: {sum(all_group_accs)/num_runs/4*100:.1f}%")
    print(f"Avg word accuracy:  {sum(all_word_accs)/num_runs/16*100:.1f}%")
    print(f"Best run:  {max(all_group_accs)/4*100:.1f}% group accuracy")
    print(f"Worst run: {min(all_group_accs)/4*100:.1f}% group accuracy")


if __name__ == "__main__":
    evaluate()