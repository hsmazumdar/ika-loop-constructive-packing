# Fresh-split disjointness (A11-F0)

Indices 1000-1049 vs old 0-49, dev 0-149, train 0-19999 (capped_nat).

## std
train unique=20000 (of 20000); dev unique=150
test_iid: fresh unique=50; overlap old=0 train=0 dev=0; cross-fresh={'test_size': 0, 'test_piece': 0, 'test_both': 0}
test_size: fresh unique=50; overlap old=0 train=0 dev=0; cross-fresh={'test_iid': 0, 'test_piece': 0, 'test_both': 0}
test_piece: fresh unique=50; overlap old=0 train=0 dev=0; cross-fresh={'test_iid': 0, 'test_size': 0, 'test_both': 0}
test_both: fresh unique=50; overlap old=0 train=0 dev=0; cross-fresh={'test_iid': 0, 'test_size': 0, 'test_piece': 0}
  (sanity) old test_iid vs train overlap=0
  (sanity) old test_size vs train overlap=0
  (sanity) old test_piece vs train overlap=0
  (sanity) old test_both vs train overlap=0
## hard
train unique=20000 (of 20000); dev unique=150
test_iid: fresh unique=50; overlap old=0 train=0 dev=0; cross-fresh={'test_size': 0, 'test_piece': 0, 'test_both': 0}
test_size: fresh unique=50; overlap old=0 train=0 dev=0; cross-fresh={'test_iid': 0, 'test_piece': 0, 'test_both': 0}
test_piece: fresh unique=50; overlap old=0 train=0 dev=0; cross-fresh={'test_iid': 0, 'test_size': 0, 'test_both': 0}
test_both: fresh unique=50; overlap old=0 train=0 dev=0; cross-fresh={'test_iid': 0, 'test_size': 0, 'test_piece': 0}
  (sanity) old test_iid vs train overlap=0
  (sanity) old test_size vs train overlap=0
  (sanity) old test_piece vs train overlap=0
  (sanity) old test_both vs train overlap=0

**Verdict: PASS**
