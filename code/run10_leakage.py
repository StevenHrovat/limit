"""Run 10 leakage measure: how many LIMIT-small-synonyms renamings (original -> synonym) does Open English WordNet (OEWN 2025) already link?

  python code/run10_leakage.py        # needs cache/oewn/ (code/run10_fetch_oewn.py) and cache/limit-small-synonyms/ (run 9 data)

Uses no retrieval, no encoder, no query. Pairs = the document-aligned (original item, synonym item) pairs of run 9's alignment (code/run9_synonyms.py
`alignment`), deduplicated. Writes results/run10-leakage.json and results/run10-leakage-pairs.csv.

Lookup: lower-cased whole phrase; candidate forms in order: the phrase, hyphen->space, simple singular forms (-ies -> -y, -es, -s), a leading "the " removed.
First candidate present in OEWN wins (all POS, all senses). STRICT = whole phrase on both sides. RELAXED = if a side's whole phrase is not in OEWN,
its head word (last token) is looked up instead; a relaxed link is NOT counted when the two head words are the same string (that is lexical overlap,
not meaning; reported separately). STRICT is the headline number; RELAXED is an upper-leaning companion, because many synonyms are hypernym phrases
("Short-tailed wallabies") that OEWN knows only through their head word.

Tiers, best first, one per pair (a pair counts once at its best tier):
  synonym        the two phrases share a synset
  hyper1         direct hypernym/hyponym link between a synset of one and a synset of the other (1 step either way)
  other_direct   any other direct synset relation, or a sense relation (derivation, pertainym, similar, also, antonym, domain_*, mero_*, holo_*, ...)
  near2          within 2 hypernym steps: grandparent/grandchild, or siblings (a common direct hypernym)
Everything not in a tier is "not linked". Cumulative "linked" = any tier. Null: the same measure on shuffled pairs (original i with the synonym of
original j, 200 shuffles, seed 10), to show how often unrelated renamings look linked by chance (near2 especially).
"""
import collections, csv, gzip, json, os, random, re, sys
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run9_synonyms import alignment, jl, load, ws, SYN, ORIG
from dmp_layered.data import REPO_ROOT

OEWN = os.path.join(REPO_ROOT, "cache", "oewn", "english-wordnet-2025.xml.gz")
SEED = 10
_P = [("hypernym", "hyponym"), ("instance_hypernym", "instance_hyponym"), ("mero_part", "holo_part"), ("mero_substance", "holo_substance"),
      ("mero_member", "holo_member"), ("domain_topic", "has_domain_topic"), ("domain_region", "has_domain_region"),
      ("exemplifies", "is_exemplified_by"), ("entails", "is_entailed_by"), ("causes", "is_caused_by")]
INV = {}
for _a, _b in _P:
    INV[_a] = _b; INV[_b] = _a; INV["sense:" + _a] = "sense:" + _b; INV["sense:" + _b] = "sense:" + _a
TIERS = ("synonym", "hyper1", "other_direct", "near2")


def load_oewn():
    lemma = collections.defaultdict(set)             # lower-cased lemma -> synsets
    sense2syn = {}
    sense_rels = []                                   # (synset of source, rel, target sense id)
    rel = collections.defaultdict(lambda: collections.defaultdict(set))   # synset -> relType -> synsets
    entry_senses = []
    for ev, el in ET.iterparse(gzip.open(OEWN), events=("end",)):
        if el.tag == "LexicalEntry":
            w = el.find("Lemma").get("writtenForm").lower()
            for s in el.findall("Sense"):
                lemma[w].add(s.get("synset")); sense2syn[s.get("id")] = s.get("synset")
                for r in s.findall("SenseRelation"):
                    sense_rels.append((s.get("synset"), r.get("relType"), r.get("target")))
            el.clear()
        elif el.tag == "Synset":
            sid = el.get("id")
            for r in el.findall("SynsetRelation"):
                rel[sid][r.get("relType")].add(r.get("target"))
            el.clear()
    for src, t, tgt in sense_rels:
        if tgt in sense2syn:
            rel[src]["sense:" + t].add(sense2syn[tgt])
    return lemma, rel


def forms(p):
    p = ws(p).lower()
    out = [p]
    if p.startswith("the "): out.append(p[4:])
    for q in list(out):
        out.append(q.replace("-", " "))
    for q in list(out):
        if q.endswith("ies"): out.append(q[:-3] + "y")
        if q.endswith("es"): out.append(q[:-2])
        if q.endswith("s"): out.append(q[:-1])
    seen, r = set(), []
    for q in out:
        if q not in seen: seen.add(q); r.append(q)
    return r


def lookup(lemma, p, relaxed):
    for f in forms(p):
        if f in lemma: return lemma[f], "phrase"
    if relaxed:
        toks = re.split(r"[ \-]+", ws(p))
        if len(toks) > 1:
            for f in forms(toks[-1]):
                if f in lemma: return lemma[f], "head"
    return set(), None


def head(p):
    return re.split(r"[ \-]+", ws(p).lower())[-1].rstrip("s")


class Linker:
    def __init__(self, lemma, rel):
        self.lemma, self.rel = lemma, rel
        self.hyper = {s: rs.get("hypernym", set()) | rs.get("instance_hypernym", set()) for s, rs in rel.items()}

    def up(self, S, n):
        cur, seen = set(S), set(S)
        for _ in range(n):
            cur = set().union(*[self.hyper.get(s, set()) for s in cur]) - seen if cur else set()
            seen |= cur
        return seen - set(S)

    def link(self, a, b, relaxed):
        A, ka = lookup(self.lemma, a, relaxed); B, kb = lookup(self.lemma, b, relaxed)
        if not A or not B: return None, set(), (bool(A), bool(B))
        if "head" in (ka, kb) and head(a) == head(b): return "lexical_head", set(), (True, True)
        if A & B: return "synonym", {"same_synset"}, (True, True)
        # relation names are read as "the synonym (B) is the <t> of the original (A)". OEWN stores both directions; the B side is
        # inverted and unioned so a link is counted once.
        types = set()
        for x in A:
            for t, T in self.rel.get(x, {}).items():
                if T & B: types.add(t)
        for y in B:
            for t, T in self.rel.get(y, {}).items():
                if T & A: types.add(INV.get(t, t))
        hy = {t for t in types if t in ("hypernym", "hyponym", "instance_hypernym", "instance_hyponym")}
        if hy: return "hyper1", hy, (True, True)
        if types: return "other_direct", types, (True, True)
        ua, ub = self.up(A, 2), self.up(B, 2)
        near = set()
        if ua & B or ub & A: near.add("ancestor2")
        pa, pb = self.up(A, 1), self.up(B, 1)
        if pa & pb: near.add("sibling")
        if near: return "near2", near, (True, True)
        return None, set(), (True, True)


def measure(L, pairs, relaxed):
    tier = collections.Counter(); types = collections.Counter(); best_types = collections.defaultdict(collections.Counter)
    cov = collections.Counter(); per = []
    for a, b in pairs:
        t, ty, (ca, cb) = L.link(a, b, relaxed)
        cov["both_in_oewn"] += ca and cb; cov["orig_in_oewn"] += ca; cov["syn_in_oewn"] += cb
        tier[t or "not_linked"] += 1
        for x in ty: types[x] += 1; best_types[t][x] += 1
        per.append((a, b, t or "not_linked", ";".join(sorted(ty))))
    n = len(pairs)
    return {"n": n, "coverage": dict(cov), "tier_counts": dict(tier),
            "linked_any": sum(tier[t] for t in TIERS), "linked_strict_meaning (synonym+hyper1+other_direct)": sum(tier[t] for t in TIERS[:3]),
            "relation_type_counts_at_best_tier": {t: dict(c) for t, c in best_types.items()}, "relation_types_any": dict(types)}, per


def main():
    sids, stexts, _, _ = load(SYN); oids, otexts, _, _ = load(ORIG)
    mp = alignment(oids, otexts, stexts)
    # collect every aligned pair, not only the dict (a dict would hide an original mapped twice)
    allp = []
    for lab, ot, st in zip(oids, otexts, stexts):
        def its(t):
            body = t[len(lab) + 7:].rstrip("."); a, b = body.rsplit(" and ", 1); return a.split(", ") + [b]
        o, s = its(ot), its(st)
        if len(o) == len(s): allp += [(ws(x), ws(y)) for x, y in zip(o, s)]
    pairs = sorted(set(allp))
    multi = collections.Counter(a for a, _ in pairs); conflicts = sum(1 for v in multi.values() if v > 1)
    lemma, rel = load_oewn(); L = Linker(lemma, rel)
    out = {"run": 10, "oewn_release": "2025-edition (english-wordnet-2025.xml.gz)", "n_pairs_total_slots": len(allp), "n_pairs_unique": len(pairs),
           "alignment_map_size": len(mp), "originals_with_two_different_synonyms": conflicts,
           "pairs_with_identical_strings": sum(a.lower() == b.lower() for a, b in pairs),
           "pairs_with_shared_token": sum(bool(set(re.findall(r"\w+", a.lower())) & set(re.findall(r"\w+", b.lower()))) for a, b in pairs)}
    rng = random.Random(SEED)
    for name, relaxed in (("strict", False), ("relaxed", True)):
        res, per = measure(L, pairs, relaxed); out[name] = res
        if name == "strict":
            with open(os.path.join(REPO_ROOT, "results", "run10-leakage-pairs.csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f); w.writerow(["original", "synonym", "strict_tier", "strict_relation_types"]); w.writerows(per)
            out["examples_strict"] = {t: [(a, b) for a, b, tt, _ in per if tt == t][:8] for t in TIERS}
        # null: shuffle the synonym column
        syns = [b for _, b in pairs]; nulls = collections.defaultdict(list)
        for _ in range(200):
            rng.shuffle(syns)
            shuf = [(a, s) for (a, _), s in zip(pairs, syns)]
            r, _ = measure(L, shuf, relaxed)
            for t in TIERS: nulls[t].append(r["tier_counts"].get(t, 0))
            nulls["linked_any"].append(r["linked_any"])
        out[name]["null_shuffled_200"] = {k: {"mean": sum(v) / len(v), "min": min(v), "max": max(v)} for k, v in nulls.items()}
    json.dump(out, open(os.path.join(REPO_ROOT, "results", "run10-leakage.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "examples_strict"}, indent=1))
    print(json.dumps(out["examples_strict"], indent=1))


if __name__ == "__main__":
    main()
