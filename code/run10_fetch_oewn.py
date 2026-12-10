"""Run 10: fetch Open English WordNet (OEWN) 2025 release into cache/oewn/ (not committed; the data is CC BY 4.0, see the notice below).

  python code/run10_fetch_oewn.py

Source: https://github.com/globalwordnet/english-wordnet, release tag 2025-edition, asset english-wordnet-2025.xml.gz (the plain edition, not "plus").
Credit: Open English WordNet (the OEWN team, John P. McCrae et al.), CC BY 4.0, derived from Princeton WordNet, WordNet licence.
Writes cache/oewn/english-wordnet-2025.xml.gz and cache/oewn/FETCH.json (URL, size, SHA-256, retrieval time). No network use other than this download.
"""
import hashlib, json, os, sys, time, urllib.request
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, "cache", "oewn")
URL = "https://github.com/globalwordnet/english-wordnet/releases/download/2025-edition/english-wordnet-2025.xml.gz"
NAME = "english-wordnet-2025.xml.gz"


def main():
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, NAME)
    if not os.path.exists(p):
        urllib.request.urlretrieve(URL, p)
    h = hashlib.sha256(open(p, "rb").read()).hexdigest()
    meta = {"url": URL, "file": NAME, "bytes": os.path.getsize(p), "sha256": h,
            "retrieved": time.strftime("%Y-%m-%d %H:%M:%S %z"),
            "licence": "CC BY 4.0 (OEWN team; derived from Princeton WordNet, WordNet licence)"}
    json.dump(meta, open(os.path.join(OUT, "FETCH.json"), "w"), indent=1)
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    sys.exit(main())
