# Round 2A: combining round 1's best variants

Branch `gityeop/r2-combine` = golden-set + decoding (2425350) + prompt (946d76f) + `--midline-language-line`.
Model branch had no code; Q8_0/Q6_K are `--model` files. D = `--first-word-cap 2 --consensus 0.5 --early-stop 0.5 --beams 4`,
P = `--preamble korean --labels korean --environment full --no-language-line --midline-cloze --midline-cut`.
`c-b-*` = Q8_0 + D without early-stop + P, with one change. Times are not comparable (shared Mac).

## Public dev, saved % (whole and per bundle)

```
name                       saved first useful hit3 |   chat   work  agent   form midlin axhint
baseline                    31.3  22.9  41.9  30.0 |   26.2   34.1   25.0   35.4   16.1   39.8
c-q8                        33.1  22.4  43.6  29.4 |   30.0   34.9   25.0   35.4   17.2   42.4
c-q8-D                      33.2  21.8  44.0  31.8 |   28.9   35.2   27.3   34.4   17.7   43.2
c-q8-P                      32.9  21.8  43.4  31.2 |   28.4   36.3   24.5   34.4   21.0   40.4
c-q8-DP                     34.1  21.2  45.9  30.0 |   27.3   36.9   25.0   35.9   20.4   46.5
c-q8-DP-nocap               34.1  21.2  45.4  28.8 |   28.7   36.9   29.2   32.8   17.7   44.7
c-q8-DP-nocons              33.7  21.2  45.9  30.0 |   27.0   36.3   25.9   34.4   20.4   45.9
c-q8-DP-noes                34.4  22.4  44.4  31.2 |   27.5   38.8   25.5   36.5   20.4   44.1
c-q8-DP-b6                  33.8  20.0  45.5  32.4 |   28.1   36.5   24.1   34.4   20.4   45.5
c-q8-DP-enpre               33.1  20.0  44.9  30.6 |   28.9   34.8   26.9   35.4   19.9   42.2
c-q8-DP-enlab               33.1  18.2  44.1  28.2 |   27.5   37.3   24.5   34.9   15.6   42.6
c-q8-DP-langline            33.8  20.6  45.5  29.4 |   28.3   35.8   25.5   34.9   24.2   44.1
c-q8-DP-nomid               33.9  21.2  44.9  30.0 |   27.3   36.9   25.0   35.9   16.7   46.5
c-q8-D-mid                  33.6  21.8  44.8  31.8 |   28.9   35.2   27.3   34.4   23.7   43.2
c-q6-DP                     34.0  21.2  44.7  28.8 |   28.1   35.3   25.5   35.4   23.7   45.9
c-b-cons04                  34.3  22.4  44.4  31.2 |   27.5   38.6   25.5   36.5   20.4   44.0
c-b-cons06                  34.2  22.4  44.4  31.2 |   27.2   38.5   25.9   35.9   20.4   44.0
c-b-nocap                   34.4  22.4  43.1  30.0 |   28.9   38.8   27.3   34.9   20.4   42.4
c-b-cap3                    34.4  22.4  43.7  31.2 |   29.0   38.8   25.5   36.5   20.4   42.6
c-b-b5                      34.3  21.8  45.2  31.8 |   28.3   38.5   25.0   35.9   21.0   43.2
c-b-clozeonly               34.0  22.4  44.1  31.2 |   27.5   38.8   25.5   36.5   14.5   44.1
c-b-mll                     34.4  22.4  44.4  31.2 |   27.5   38.8   25.5   36.5   21.0   44.1
c-b-mll-cap3                34.5  22.4  43.6  31.2 |   29.0   38.8   25.5   36.5   21.0   42.6
```

## Hold-out (run once, on f1 and f2 only; older rows from round 1 branches)

```
name                       saved first useful hit3 |   chat   work  agent   form midlin axhint
baseline                    36.3  17.6  45.0  23.0 |   35.2   37.4   16.1   43.4   33.7   42.7
zz-q8-holdout               37.4  20.3  46.2  27.0 |   34.9   40.7   19.4   43.4   31.5   43.1
decode-final-holdout        35.1  20.3  43.2  27.0 |   34.2   38.9   14.0   36.8   31.5   39.8
p2-best-holdout             36.2  21.6  44.0  27.0 |   36.8   38.6   16.1   42.1   27.2   41.4
f1-all                      34.2  20.3  42.7  25.7 |   33.2   36.2   15.0   40.8   27.2   40.6
f2-all                      35.0  20.3  42.4  25.7 |   32.2   38.9   17.2   42.1   29.3   39.8
```
zz-q8-holdout = Q8_0 alone (approach-4 branch), decode-final / p2-best = round 1 on Q4_K_M.

f1 = Q8_0 + `--first-word-cap 3 --consensus 0.5 --beams 4` + P + `--midline-language-line`; f2 = Q8_0 + `--first-word-cap 2 --consensus 0.5 --beams 4` + P.

| | public dev | public holdout | kakao dev | kakao holdout |
|---|---|---|---|---|
| baseline (Q4_K_M) | 31.3 | 36.3 | 3.0 | 4.1 |
| Q8_0 alone | 33.1 | 37.4 | 2.9 | 3.5 |
| f1 | 34.5 | 34.2 | 3.4 | 2.5 |
| f2 | 34.4 | 35.0 | 3.4 | 2.4 |

## Findings

- Gains do not add: Q8_0 33.1, +D 33.2, +P 32.9, +D+P 34.1. Best dev 34.5 (+3.2 over baseline), short of 36.3.
- Early stop hurts once P is on (34.1 → 34.4 without it). Cap, consensus (0.4–0.6), beams 4/5/6 move dev by 0.1–0.3 only.
- Korean preamble and Korean labels each give +1.0 on dev (work, axhint), but cost chat (30.0 → 27.5).
- Q6_K = Q8_0 in the combo (34.0 vs 34.1).
- Hold-out: every combo is below Q8_0 alone (37.4) and below baseline. Per bundle, the mid-line cloze cuts holdout midline
  (33.7 → 27.2 with P, 29.3 in f2) though it lifts dev midline (16 → 21); decoding (cap/consensus) cuts holdout form and axhint
  (form 43.4 → 36.8 in round 1, axhint 43 → 40); the Korean prompt cuts holdout chat in the combo (34.9 → 32.2) and kakao holdout.
- Kakao: dev 3.0 → 3.4, holdout 4.1 → 2.4–2.5 (Q8_0 alone 3.5). Not safe.
- Compute: Q8_0 file 1.7x Q4_K_M; beams 6 → 4 (fewer per step); no extra calls.
