
#### limit (50000 documents, 1000 queries)

| Arm | GG off R@2 / R@10 / R@100 | GG on R@2 / R@10 / R@100 |
|---|---|---|
| BM25 (first report) | 0.928 / 0.946 / 0.965 | not applicable |
| Clause vectors r=64 (first report) | 0.961 / 0.967 / 0.970 | not applicable |
| ColBERT-96 (first report) | 0.750 / 0.901 / 0.950 | not applicable |
| Chained DMP-ETM with single-vector door (first report) | 0.828 / 0.840 / 0.840 | not applicable |
| Chained, GG content channels (first report) | 0.708 / 0.720 / 0.720 | not applicable |
| A1 E0-constructive (grammar + vii_proposer) | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A1 drop grammar (vii_proposer units only) | 0.954 / 0.954 / 0.954 | 0.954 / 0.954 / 0.954 |
| A1 drop vii_proposer (grammar units only) | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A2 numeric hub (phase + vii_scorer + identity) | 0.996 / 0.998 / 0.998 | 0.996 / 0.998 / 0.998 |
| A2 drop phase | 0.999 / 0.999 / 0.999 | 0.998 / 0.999 / 0.999 |
| A2 drop vii_scorer | 0.971 / 0.991 / 0.992 | 0.971 / 0.991 / 0.992 |
| A2 drop identity | 0.958 / 0.967 / 0.972 | 0.956 / 0.964 / 0.967 |
| A3 full vETM (phase + vii_scorer + claims) | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A3 drop phase | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A3 drop vii_scorer | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A3 drop claims | 0.958 / 0.967 / 0.972 | 0.956 / 0.964 / 0.967 |
| Re-run baseline: clause vectors r=64 alone (vii_scorer only) | 0.961 / 0.967 / 0.970 | 0.959 / 0.965 / 0.967 |

| Storage (numbers per document, registry share included) | value |
|---|---|
| units_per_doc_A1 | 45.0 |
| registry_numbers_per_doc | 24.4 |
| A1_numbers_ids_only | 69.4 |
| A1_numbers_with_spans | 159.4 |
| A2_numbers_raw | 3431.9 |
| A2_numbers_gg | 3386.9 |
| A3_numbers_raw | 3490.9 |
| A3_numbers_gg | 3445.9 |
| registry bytes | 4888492 |

Build, GG off: 35.6 s; E0 units full / drop grammar / drop vii_proposer = 2250000 / 2146074 / 2250000; grammar OPEN regions 0

| Proposer | proposed | PASS new | PASS duplicate | FAIL | OPEN |
|---|---|---|---|---|---|
| grammar | 2250000 | 2250000 | 0 | 0 | 0 |
| vii_proposer | 2202715 | 0 | 2146074 | 56641 | 0 |
* vii_proposer: FAIL | item | span is not an item of the document grammar: 55430
* vii_proposer: FAIL | support | the quoted item is neither the label nor an alias of the attribute: 1211

Build, GG on: 50.3 s; E0 units full / drop grammar / drop vii_proposer = 2250000 / 2146074 / 2250000; grammar OPEN regions 0

| Proposer | proposed | PASS new | PASS duplicate | FAIL | OPEN |
|---|---|---|---|---|---|
| grammar | 2250000 | 2250000 | 0 | 0 | 0 |
| vii_proposer | 2202715 | 0 | 2146074 | 56641 | 0 |

#### limit-small (46 documents, 1000 queries)

| Arm | GG off R@2 / R@10 / R@100 | GG on R@2 / R@10 / R@100 |
|---|---|---|
| BM25 (first report) | 0.992 / 1.000 / 1.000 | not applicable |
| Clause vectors r=64 (first report) | 0.983 / 0.997 / 1.000 | not applicable |
| ColBERT-96 (first report) | 0.987 / 1.000 / 1.000 | not applicable |
| A1 E0-constructive (grammar + vii_proposer) | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A1 drop grammar (vii_proposer units only) | 0.955 / 0.955 / 0.955 | 0.955 / 0.955 / 0.955 |
| A1 drop vii_proposer (grammar units only) | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A2 numeric hub (phase + vii_scorer + identity) | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A2 drop phase | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A2 drop vii_scorer | 0.996 / 1.000 / 1.000 | 0.996 / 1.000 / 1.000 |
| A2 drop identity | 0.985 / 0.999 / 1.000 | 0.984 / 0.997 / 1.000 |
| A3 full vETM (phase + vii_scorer + claims) | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A3 drop phase | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A3 drop vii_scorer | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| A3 drop claims | 0.985 / 0.999 / 1.000 | 0.984 / 0.997 / 1.000 |
| Re-run baseline: clause vectors r=64 alone (vii_scorer only) | 0.983 / 0.997 / 1.000 | 0.983 / 0.995 / 1.000 |

| Storage (numbers per document, registry share included) | value |
|---|---|
| units_per_doc_A1 | 45.0 |
| registry_numbers_per_doc | 664.6 |
| A1_numbers_ids_only | 709.6 |
| A1_numbers_with_spans | 799.6 |
| A2_numbers_raw | 4068.6 |
| A2_numbers_gg | 4023.6 |
| A3_numbers_raw | 4127.6 |
| A3_numbers_gg | 4082.6 |
| registry bytes | 122280 |

Build, GG off: 0.0 s; E0 units full / drop grammar / drop vii_proposer = 2070 / 1977 / 2070; grammar OPEN regions 0

| Proposer | proposed | PASS new | PASS duplicate | FAIL | OPEN |
|---|---|---|---|---|---|
| grammar | 2070 | 2070 | 0 | 0 | 0 |
| vii_proposer | 2024 | 0 | 1977 | 47 | 0 |
* vii_proposer: FAIL | item | span is not an item of the document grammar: 46
* vii_proposer: FAIL | support | the quoted item is neither the label nor an alias of the attribute: 1

Build, GG on: 0.0 s; E0 units full / drop grammar / drop vii_proposer = 2070 / 1977 / 2070; grammar OPEN regions 0

| Proposer | proposed | PASS new | PASS duplicate | FAIL | OPEN |
|---|---|---|---|---|---|
| grammar | 2070 | 2070 | 0 | 0 | 0 |
| vii_proposer | 2024 | 0 | 1977 | 47 | 0 |
