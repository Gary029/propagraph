# Local AI in Propagraph: what it computes and how well

Everything here runs on the user's machine: a multilingual sentence model (paraphrase-multilingual-MiniLM-L12-v2,
via fastembed) and a small language model (Qwen2.5-Coder 3B, via Ollama on an RTX 5060 laptop GPU).
No text is sent to a cloud AI.

## 1. Propaganda-technique detection

**Method.** Each SemEval-2020 technique has four example sentences (English and Indonesian), written separately
from the demo generator. A text is split into sentences of six words or more; a technique is flagged when its best
sentence is close enough to the technique's prototype. Cut-offs are chosen on the even-numbered demo posts
(58) and scored only on the odd-numbered ones (59), which the cut-offs never saw.

| Mode | Precision | Recall | F1 | Use |
| --- | ---: | ---: | ---: | --- |
| Balanced cut-offs (best F1 on calibration) | 0.70 | 0.87 | 0.77 | screening |
| Strict cut-offs (90% calibration precision, at least 5 examples) | **0.92** | **0.88** | | demo-style text |
| Strict candidates + local LLM judge | 0.82 | 0.69 | 0.75 | real articles |

Strict mode keeps 5 of the 8 techniques; Doubt, Exaggeration and Causal Oversimplification are switched off
where they could not reach 90% precision on calibration or had too few examples.

**Real articles are different.** Taking the best of up to 60 sentences inflates scores, and mainstream reporting
is full of sentences that resemble a technique without using one ("the outbreak is spreading", "62% of
Americans say"). On the live "vaccine autism" sample, strict mode proposed 238 sentences; the local language model,
asked whether each sentence *uses* the technique to persuade (as opposed to reporting facts, polls or official
warnings), confirmed 78, which are 13 distinct sentences repeated across syndicated copies. In a hand check of 17
candidates from 12 articles, about 1 was a genuine technique; the judge dropped 12 of the 16 false ones, including page
footers. So live mode shows these as *sentences flagged for review*, never as findings.

Reproduce: `python -m propagraph techniques --eval`. Results: [technique-eval.json](technique-eval.json).

## 2. Plain-language questions to Cypher

**Method.** The local model receives the schema read from the store itself, one-line meanings of computed fields
and three example queries, and writes one Cypher query. Relate plans it with `classify()` before anything runs
(writes are refused) and runs it with a 5-second timeout. In **self-repair** mode, two kinds of feedback go back
to the model, up to three tries:

- Relate's own error text, which names the problem and often the fix;
- result checks: no rows (with the schema direction of every relationship the query used) or only nulls
  (nulls sort first in descending order).

| 10 questions with known answers | Correct |
| --- | ---: |
| One shot | 6 / 10 |
| With self-repair | **7 / 10** |

Example of a repair (from `python -m propagraph ask "Which source has the highest influence score?"`):
the first query returned only a null; the result check explained why; the second query returned
Daily Sentinel Online, the right answer.

The remaining misses are questions the 3B model misreads (counting clusters instead of reading `Cluster.size`).
A larger local model (Qwen2.5-Coder 7B) would likely do better; the loop and the checks stay the same.
Reproduce: `python -m propagraph ask --eval`. Results: [ask-eval.json](ask-eval.json).
