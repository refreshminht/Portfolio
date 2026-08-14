## Setup
### Requirements
Python 3.9 or higher.

**Install dependencies**
pip install requests pydantic sentence-transformers numpy or just pip install -r requirements.txt

IN ORDER TO RUN SOLVER: 
Install Ollama from https://ollama.com then pull the model: 
ollama pull qwen2.5:7b

Make sure Ollama is running before using the solver.

## Running the Solver
python solver.py

When prompted, enter 16 comma-separated words in the terminal: 

example: HAIL, RAIN, SLEET, SNOW, BUCKS, HEAT, JAZZ, NETS, OPTION, RETURN, SHIFT, TAB, KAYAK, LEVEL, MOM, RACECAR

Note: the first run will automatically download the BERT model 
(all-MiniLM-L6-v2, ~80MB). Internet connection required for first run only.

## Overview
This is a solver that takes 16 words and categorizes them into 4 groups. It uses a hybrid approach that combines
rule-based heuristics, BERT semantic embeddings, and the Qwen2.57-B LLM. 

**Pass 1: Heuristics:** 
I first started with a heuristics to try to capture nuances an LLM may not be able to solve like word similar pre-fixes, word count as well as using the fast, determinisitc obvious categories like colors/animals/NFL teams so that we can capture these easy groups first in the chance the LLM does not capture it (sometimes it can be unreliable). If a group is found with high confidence it gets locked in immediately and those words are removed from the pool. This prevents the model from wasting time on easy categories, as well as prevents the future risk for the BERT/Qwen from misclassifying these easier categories. 

**Pass 2: BERT (all-MiniLM-L6-v2)**
I use semantic embeddings to score how coherent a proposed group is. BERT tries every combination of 4 words from the remaining pool and locks in groups above a confidence threshold (.6).

A finding during development is that BERT can actually hurt performance if the threshold is too low. It gets tripped up on words with multiple meanings. For example, 'CALF' could be an animal or body part. I increased the threshold to make BERT more conservative, which overall improved the accuracy. If BERT finds a group, the group is handed to Qwen for the LLM to label. 

**Pass 3: Conflict Check**
Before BERT locks in a group, it checks whether any words in that group fits better semantically in a already-locked in group. If a conflict is detected the group is not locked and those words get passed to Qwen instead. This prevents BERT from stealing words that belong elsewhere.

**Pass 4: Qwen2.5-7B**
Handles the hard semantic connections that heuristics and BERT cannot catch. 
Receives only the words that survived passes 1-3 — the genuinely difficult 
subset. Runs locally via Ollama. This model is trained to have higher quality instruction dataset designed to improve instruction following, structured output generation.

**Pass 5: BERT reviews Qwen**
BERT scores Qwen's proposed groups for semantic coherence and ranks them. Higher groups get locked in first. This catches cases where Qwen hallucinates a grouping that isn't actually coherent.

## Findings Influencing Design Decisions
BERT thresholds matter. Setting the threshold too low caused BERT to lock in wrong groups confidently, which Qwen never got a chance to fix. Raising it to 0.6 made BERT made conservitive and improved accuracy to around ~40% to ~60%.

I originally built a system to detect words appearing in multiple wordlists (e.g. ELBOW is both pasta and a body joint) and pass that context to prompt Qwen. Testing showing this actually seemed to confuse Qwen and decreased accuracy. I removed it. It seems to be that smaller models perform better with cleaner and simpler prompts.

Qwen occasionally invented words not in the original 16 fed to the solver. I added a validation step that strips any hallucinated words from Qwen's output before they reach the final results.

**Future Refinement**
The solver sometimes commits to a grouping too early without reconsidering — 
similar to how humans lock in a wrong answer. A future improvement would be 
to simulate the human re-evaluation process: propose groups, score the full 
picture globally with BERT, then revise weak groups before committing rather 
than locking in greedily.

## Running the Evaluator
python evaluate.py

This runs 10 random samples of 10 puzzles each from `puzzles_formatted.json` and prints accuracy scores per run and a final summary. It takes a while to run. 

puzzles_formatted.json is a reformatted json taken from https://github.com/Eyefyre/NYT-Connections-Answers/blob/main/connections.json  

**Results**
Evaluated across 10 runs of 10 randomly sampled puzzles from the first 
100 NYT Connections puzzles.

FINAL RESULTS ACROSS 10 RUNS OF 10 PUZZLES:
Avg group accuracy: 61.3%
Avg word accuracy:  86.1%
Best run:  70.0% group accuracy
Worst run: 45.0% group accuracy

**Group accuracy** — percentage of predicted groups that exactly matched 
a correct group (0-4 per puzzle).

**Word accuracy** — partial credit measuring what percentage of words were 
placed in the correct group regardless of whether the full group matched.

The gap between group accuracy (61.3%) and word accuracy (86.1%) suggests 
the solver frequently achieves "one away" — correctly placing 3 of 4 words 
in a group but misplacing one ambiguous word between two similar categories. 
This mirrors how humans experience difficulty 3-4 puzzles.

## Limitations

**Where it performs well:**
Semantic categories (body parts, colors, animals, food)
Named categories covered by heuristic wordlists (NFL teams, pasta shapes)
Structural patterns (palindromes, same-length words)

**Where it struggles:**
Meta-connections requiring external knowledge
Words with multiple meanings — BASS (fish or music), ELBOW (joint or pasta)
The solver sometimes commits the wrong meaning early
Hidden word frames — words that all precede "MAN" or follow "HOT" are invisible to semantic models
Difficulty 3-4 puzzles where NYT deliberately uses misleading surface meanings

## What I Would Do Next

**Expand heuristic wordlists**
More coverage means more easy groups get locked in before the models see them
**Word frame detection**
Build lookups for common hidden frames (___MAN, HOT___, ___BERRY) and check if 4 words all fit the same frame
**Iterative refinement loop** 
Simulate the human re-evaluation process: propose groups, score globally, revise weak groups before committing
**Larger model**
Qwen 7B is the constraint here. A 70B model would handle cultural references and wordplay significantly better

## File Structure
connections-solver/
solver.py          # main entry point — run this
qwen.py            # Ollama API calls and prompt logic
heuristics.py      # pattern-based wordlist matching
reranker.py        # BERT semantic scoring
models.py          # ConnectionsCategory data model
evaluate.py        # evaluation script
puzzles_formatted.json   # test puzzles
requirements.txt
README.md


