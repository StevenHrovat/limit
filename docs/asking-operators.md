# The asking language: D6 operators, grounded in the D6 paper

Written 2026-12-09 (Europe/Berlin), before building anything for run 6. Steer: Steven t1218u / t1220u (relayed): asking should use the
DMP-granted attributes and the E0 root directly, and the asking language must use D6's operators `. , : ; ! ? ()`.
Sources: `gravity` @ `d0593d0` (2026-11-26), `docs/paper/D6/draft/` (the D6 paper); `d6full` (the full Draft 6 text, a copy without git
history here); `im` @ `6b37eb2`. Searched for every operator as a backticked glyph and for the words comma, semicolon, colon, full stop,
period, exclamation, question mark, parenthesis, punctuation and operator.

## What D6 says

| Op | D6's meaning (quoted) | Source (file:line) |
|---|---|---|
| `.` | "`.` contains"; "`.` (included)"; "Care: in IM `P.NP` says that P is included in NP (R.10), so 'contains' reads it from the right"; "`.` is IM's operator of inclusion (R.10a)" | gravity `docs/paper/D6/draft/00-abstract-introduction.md:199`, `:126`, `:209`; `15-appendix-e-explanation.md:53`; `01-part-I-dmp.md:50` |
| `!` | "`!` states"; "`!` (settled by a certificate anyone can check)"; table: "`!` / settled by a certificate anyone can check / I.8, R.12i" | `00-abstract-introduction.md:199`, `:126-127`, `:373` |
| `?` | "`?` asks"; "`?` (does it exist)"; table: "`?` / posed, never assumed (`OpenStep`) / R.9a"; "A step that does not follow is not discarded: it is kept as a question, `?`, still posed and so still possible (R.12m)" | `00-abstract-introduction.md:199`, `:126`, `:372`, `:115` |
| `;` | "`;` a decidability edge"; table: "`;`, a decidability edge / with a margin a run settles; on the circle it cannot be decided / II.3, R.12q" | `00-abstract-introduction.md:199-200`, `:363`; II.3 is `02-part-II-machine.md:69` |
| `:` | "`:` a commutative property"; table: "`:`, a commutative property / turns about one shared axis commute / R.12m, R.12q" | `00-abstract-introduction.md:200`, `:364` |
| `,` | **[undefined]**: no passage defines `,` as an operator. The only operator-like use is inside a literal, `"{inf,2,3}!"?"R136a1"`, where the comma separates set elements. "A mark may carry a qualifier after a comma or semicolon" is about status marks, not the language. | `00-abstract-introduction.md:196`, `:386` |
| `()` | **[undefined]**: no passage defines parentheses as an operator. "SO()" appears once as notation ("the N! + 1 of SO()") without a definition. | d6full `docs/paper/D6/draft/13-appendix-r-readings.md:658` |
| `""` | (not asked for, listed by D6 as the sixth operator) "`""` the empty set, the self-containing, DMP-complete G0"; quoted literals appear as `"R136a1"`, "the open slot a literal for the open set" | `00-abstract-introduction.md:200`, `:196` |

Status: D6 marks the six-operator statement itself **[reading]** (R.12q), and "IM basically knows only three operators" is claim R.10a,
also a reading (d6full `13-appendix-r-readings.md:406`). The meanings above are the paper's; their use in a query language is mine.

## How run 6 uses them (narrowest readings; every line is my interpretation [I])

| Op | Use in an asking sentence | Why this is the narrowest reading |
|---|---|---|
| `?` | ends every asking sentence: the sentence is posed, never assumed; its answer is a set that may be empty (OPEN) | "asks", "posed, never assumed" |
| `.` | `."label"` = the answer is **included in** the set of E0 documents that hold a verified unit for that label | inclusion, read from the right like `P.NP` |
| `!` | `."label"!` = a **hard** constraint: settled only by E0's judge-verified units (exact label lookup, no alias, no fuzziness); without `!` the constraint is **posed** (soft: it ranks, it never removes a candidate) | "settled by a certificate anyone can check" vs "posed" |
| `:` | joins constraints; the hard ones are intersected, the soft ones counted; order never matters | "a commutative property"; using it as a conjunction is my reading (D6 does not say conjunction) |
| `;` | splits the sentence at the decidability edge: left of `;` what E0 decides exactly; right of `;` the **residue**, words E0 cannot name, which only the fuzzy fallback may use | "with a margin a run settles; ... it cannot be decided" |
| `()` | **[undefined]**: grouping only, with no meaning of its own; since `:` is the only combinator, a group means what its contents mean | narrowest possible: no semantics added |
| `,` | **[undefined]**: not given a meaning; a sentence that uses `,` as an operator is outside the grammar (the parser answers OPEN) | D6 defines no meaning, so none is invented |
| `""` | quotes a label literal (so labels may contain spaces or `.`, as in "St. Louis"); `""` alone is the empty set and is rejected as a label | D6 writes literals as `"R136a1"` |

**Alternatives (OR) are not supported**: no D6 operator is defined as an alternative, so none is built. This is flagged as a gap, not filled.

Grammar (E0-ASK-1):
```
ask     := body "?"
body    := conj [ " ; " residue ]
conj    := item { " : " item }
item    := "(" conj ")" | "." literal [ "!" ]
literal := '"' label '"'          label: one or more characters, '"' and '\' escaped with '\'
residue := words of [a-z0-9]+ separated by single spaces
```

## Run 7: the meanings Steven gave (2026-12-09, t1226u / t1227u, relayed by Moin) — grammar E0-ASK-2

Steven's words (relayed): "The comma is a commutative operator, so both sides can be added to make a bigger statement, but the order can
pivot around the comma like with + in math" (t1226u); "In my head ":" relates full sentences, like A from there follows B, while ","
let's you build up the structure in a sentence" (t1227u). This **replaces** run 6's reading of `:` ("a commutative property", D6
R.12q) for run 7 onward; D6's own text still says what the table above quotes. E0-ASK-1 (`code/dmp_layered/ask.py`) is kept unchanged
so run 6 stays reproducible; run 7 uses `code/dmp_layered/ask2.py`.

| Op | Meaning from run 7 on | Use in E0-ASK-2 [I] |
|---|---|---|
| `.` | contains / inclusion (unchanged, D6) | `."label"`: the answer contains this label |
| `!` | states / certified (unchanged, D6) | ends a **stated** sentence: every label in it is checked against E0's judge-verified units (or an exact code match) |
| `?` | asks / posed (unchanged, D6) | ends a **posed** sentence: nothing in it is assumed |
| `;` | decidability edge (unchanged, D6) | inside a sentence: left what E0 can decide (E0 labels), right the residue (words with no E0 unit anywhere) |
| `:` | **relates full sentences: A, from there follows B** (Steven) | joins sentences, in order; `Q? : A?` = from the question follows the constructed answer. Order matters |
| `,` | **commutative, builds structure inside one sentence; sides swap like + in math** (Steven) | joins terms inside one sentence; swapping sides never changes the meaning (tested) |
| `()` | **still undefined** | grouping only, no meaning of its own: `(."a" , ."b") , ."c"` means the same as `."a" , ."b" , ."c"` |
| `""` | the empty set (D6) | a sentence with no labels is written `""`, e.g. a candidate with no verified overlap is `""!`; `""` is never a label |

Grammar E0-ASK-2:
```
text     := sentence { " : " sentence }
sentence := group [ " ; " residue ] mark          mark := "?" | "!"
group    := '""' | term { " , " term }
term     := "(" group ")" | "." literal
literal  := '"' label '"'                         label: one or more characters, '"' and '\' escaped with '\'
residue  := [a-z0-9]+ words separated by single spaces
```
Meaning of a sentence = (mark, set of labels, residue words); of a text = the ordered tuple of its sentences' meanings.
Still not defined, so not built: alternatives (OR), negation, and any meaning for `()` beyond grouping.
