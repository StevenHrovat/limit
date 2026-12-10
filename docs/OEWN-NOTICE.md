# Notice: Open English WordNet (OEWN)

Run 10 uses Open English WordNet, 2025 edition (`english-wordnet-2025.xml.gz`, release tag `2025-edition`,
https://github.com/globalwordnet/english-wordnet), fetched by `code/run10_fetch_oewn.py` (SHA-256 in `results/run10-oewn-fetch.json`).
The data file is **not** committed to this repository.

> This resource is derived from Princeton WordNet under the WordNet License and further developed under the Creative Commons
> Attribution 4.0 International License. You may share and adapt this resource providing attribution is given to both
> Princeton WordNet and the Open English Wordnet team. (OEWN `LICENSE.md`)

Credit:
* **Princeton WordNet**, Princeton University (https://wordnet.princeton.edu/); WordNet License.
* **Open English WordNet**, The Open English WordNet Team (Copyright 2019-present), CC BY 4.0 (http://creativecommons.org/licenses/by/4.0/).
  Canonical citation: John P. McCrae, Alexandre Rademaker, Francis Bond, Ewa Rudnicka and Christiane Fellbaum (2019), *English WordNet 2019 - An
  Open-Source WordNet for English*, Proceedings of the 10th Global WordNet Conference (GWC 2019), https://aclanthology.org/2019.gwc-1.31/.

What this repository adds: scripts that read the OEWN file and derived measures (`results/run10-leakage*.{json,csv}`), which list only
word pairs taken from LIMIT-small-synonyms (CC BY 4.0, Weller et al.) together with a relation label computed from OEWN. Changes made: none to OEWN itself.
