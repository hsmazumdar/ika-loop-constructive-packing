# A10 mechanism table

Score = S1/ref at 20k, mean over 4 test splits. n = 8 seeds (2500-2507). G = F_off - F_on; C1 = F_expl - midpoint; C2 = F_rest - quarter-point. Verdict rule = A9 paired Holm/Wilcoxon/permutation with the sign predicted by H_M.


## std

| arm | mean score | vs F_on | recovery of gap |
|---|---|---|---|
| F_off | 0.9015 | +0.0623 | 1.000 (by definition) |
| F_on  | 0.8392 | 0 | 0 |
| F_expl | 0.8428 | +0.0037 | +0.059 |
| F_rest | 0.8894 | +0.0503 | +0.807 |

Contrasts: G=supported; C1=opposite direction; C2=opposite direction. Variant verdict: REFUTED.


## hard

| arm | mean score | vs F_on | recovery of gap |
|---|---|---|---|
| F_off | 0.8726 | +0.0810 | 1.000 (by definition) |
| F_on  | 0.7915 | 0 | 0 |
| F_expl | 0.7917 | +0.0001 | +0.002 |
| F_rest | 0.8689 | +0.0773 | +0.954 |

Contrasts: G=supported; C1=opposite direction; C2=opposite direction. Variant verdict: REFUTED.


**Overall H_M: REFUTED.**

