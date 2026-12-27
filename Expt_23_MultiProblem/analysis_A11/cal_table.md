# A11 Experiment C - calibration table

Score = S1/ref @ 20k, mean over 4 splits. n=8 seeds (2600-2607). delta=0.01. Confirmatory = FRESH (1000-1049). F_cal=theta idx05; F_off_tuned=incumbent F_off.


## FRESH (confirmatory)


### std

| arm | mean | vs F_on | vs F_off_tuned |
|---|---|---|---|
| F_cal | 0.8730 | +0.0365 | -0.0205 |
| F_off_tuned | 0.8935 | +0.0570 | +0.0000 |
| F_on | 0.8364 | +0.0000 | -0.0570 |
| F_off | 0.8935 | +0.0570 | +0.0000 |
| N | 0.8698 | +0.0334 | -0.0237 |

Outcome: **O-0** (D1=opposite direction; D2=supported; D3=opposite direction)


### hard

| arm | mean | vs F_on | vs F_off_tuned |
|---|---|---|---|
| F_cal | 0.8428 | +0.0568 | -0.0231 |
| F_off_tuned | 0.8659 | +0.0800 | +0.0000 |
| F_on | 0.7860 | +0.0000 | -0.0800 |
| F_off | 0.8659 | +0.0800 | +0.0000 |
| N | 0.8596 | +0.0736 | -0.0063 |

Outcome: **O-0** (D1=opposite direction; D2=supported; D3=opposite direction)


**Overall: O-0.**


## OLD (sensitivity)


### std

| arm | mean | vs F_on | vs F_off_tuned |
|---|---|---|---|
| F_cal | 0.8768 | +0.0357 | -0.0215 |
| F_off_tuned | 0.8984 | +0.0572 | +0.0000 |
| F_on | 0.8411 | +0.0000 | -0.0572 |
| F_off | 0.8984 | +0.0572 | +0.0000 |
| N | 0.8739 | +0.0327 | -0.0245 |

Outcome: **O-0** (D1=opposite direction; D2=supported; D3=opposite direction)


### hard

| arm | mean | vs F_on | vs F_off_tuned |
|---|---|---|---|
| F_cal | 0.8466 | +0.0515 | -0.0241 |
| F_off_tuned | 0.8708 | +0.0756 | +0.0000 |
| F_on | 0.7951 | +0.0000 | -0.0756 |
| F_off | 0.8708 | +0.0756 | +0.0000 |
| N | 0.8642 | +0.0690 | -0.0066 |

Outcome: **O-0** (D1=opposite direction; D2=supported; D3=opposite direction)


**Overall: O-0.**


## Claims (fresh)

* Recalibrating recovers the loss: **NOT confirmed**

* Controller > tuned schedule (O-1): **NOT confirmed**

* Design-not-thresholds (O-3): **NOT supported**


**Experiment C verdict: O-0**

