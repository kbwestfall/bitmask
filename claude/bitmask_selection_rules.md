# Selection strings: rules and examples (option B)

**Status.** Revision 2, 2026-12-17. The syntax is decided (§7 records the decisions), and is
implemented in this repository (implementation log, D52); the two questions deferred to the
implementation are answered at the end of §7. The results in §4 and §5 come from a throwaway
prototype (kept outside the repository), which parses each string into the method calls of §3
and was checked against pixel logic: for 5,000 random strings, every accepted one selects
exactly what Python's `|`, `&`, `^` and `& ~` on the bit planes select, for every combination of
the eight bits, and its canonical form (R10) parses back to an equal selector. The package's
implementation gives the same results; its error messages are worded differently from §5's.
Revision 1 explored a set-based reading of the operators, which §7 explains was dropped.

**The example class** is the comparison's `ImageBitMask`, plus one retired bit, called `B`
below:

| Bit | Name | Bit | Name |
|---|---|---|---|
| 0 | `NODATA` | 4 | `COSMICRAY` |
| 1 | `BPM` | 5 | `NOTFINITE` |
| 2 | `MINCOUNTS` | 6 | `USER` |
| 3 | `SATURATED` | 7 | `OLDFLAG` (retired) |

---

## 1. What a string means

A string is a logical expression over the **pixels** (the elements of a mask). A bit name is
true for a pixel when that bit is set in it, and the operators combine those truths. The
result is a `BitSelector`, and `flagged` selects the pixels for which the expression is true.

`-` is the one operator that is not pixel logic: it removes bits from a set of bit names
before any pixel is tested (`without`). So `* - USER` ("any bit except USER") and `* &! USER`
("any bit, and not USER") differ: a pixel with `SATURATED` and `USER` set is selected by the
first and not by the second. This is the distinction between `without` and `none_of` that the
README's "Interface choices" already explains.

## 2. Rules

**Tokens**

- **R1. Names** are bit names, case-sensitive, exactly as declared. Retired bits may be named,
  since selections are for reading. An unknown name raises `BitMaskError`.
- **R2. Symbols:** `*`, `(`, `)`, and the operators `|`, `&`, `^`, `&!` and `-`. `&!` is one
  token, with no space inside it. Spaces between tokens are ignored.
- **R3. Nothing else is accepted:** no integers (bits are always named), no `~`, no `!` on its
  own, no `,` or `+`, and no keywords. Two names in a row, with no operator between them, are
  an error.

**Terms and operators**

- **R4. Terms.** A name; `*`, meaning any declared bit, retired ones included; or an expression
  in parentheses.

| Operator | Selects pixels where | Method (§3) |
|---|---|---|
| `X \| Y \| ...` | at least one term is true | `B.any_of(X, Y, ...)` |
| `X & Y & ...` | every term is true | `B.all_of(X, Y, ...)` |
| `X ^ Y ^ ...` | an odd number of terms is true (for two: exactly one) | `B.odd_of(X, Y, ...)` |
| `X &! Y &! ...` | `X` is true and no other term is | `X.none_of(Y, ...)` |
| `S - T - ...` | `S`, with the bits of `T`, ... removed from it | `S.without(T, ...)` |

- **R5. No precedence.** Within one level of parentheses, only one operator may be used; it may
  repeat (`A | B | C`, `A &! B &! C`, `* - A - B`). Mixing two, as in `A | B & C`, is an error
  that asks for parentheses. Every accepted string therefore reads the same to every reader.
- **R6. `-` works on sets of names.** Its left operand must be `*`, a name, or names joined by
  `|` (optionally followed by `&!`); its right operands must be names or names joined by `|`.
  `(A & B) - B` is an error.
- **R7. `&` and `^` need two different terms.** `SATURATED & SATURATED` and
  `SATURATED ^ SATURATED` are errors: the first is just `SATURATED`, and in the second the
  term cancels. Repeating a term in `|` is harmless and allowed.
- **R8. Every part must be able to select something.** A string, or any parenthesized part of
  it, that can be shown to select no pixel raises `BitMaskError`: `SATURATED &! SATURATED`,
  `SATURATED &! *`, `SATURATED - SATURATED`, `(SATURATED & BPM) &! BPM`. The same rule applies
  to the methods (§3), since each method call builds one part. It is documented.
- **R9. Quoting.** Selection strings contain characters that are special in YAML and shells,
  so they are always quoted where they are written (§6, C11). Every example in the
  documentation is quoted.

**Output**

- **R10. A canonical form.** `str(selector)` gives a string that parses back to an equal
  selector. Terms are written in bit order, names before parenthesized parts; nested `|`, `&`
  and `^` of the same kind are flattened; all rejected terms become one `&!` followed by a
  term (a union in parentheses if there are several). It spells names rather than writing `*`
  (C7), so a recorded selection doesn't change meaning when bits are added to the class.

## 3. The methods

Every string corresponds to a series of method calls, and `parse` returns the selector those
calls build. There are no new Python operators on selectors (C12); `|` between selectors stays,
as today, and means `any_of`.

| Method | Builds | Status |
|---|---|---|
| `B.any_of(*terms)` | `X \| Y \| ...`; with no terms, `*` | exists; selectors as terms are new |
| `B.all_of(*terms)` | `X & Y & ...`, at least two terms | **new** |
| `B.odd_of(*terms)` | `X ^ Y ^ ...`, at least two different terms | **new** |
| `selector.none_of(*terms)` | `selector &! X &! ...` | exists; selectors as terms are new |
| `selector.without(*bits)` | `selector - X - ...`, on a set of names (R6) | exists, unchanged |
| `B.parse(string)` | any string in this syntax | exists; **replaced** (Q6) |

**Arguments.** A term is a bit name, a `BitSelector`, or a list of terms.
- A **list is flattened** into separate terms: `B.all_of(["SATURATED", "COSMICRAY"])` is
  `SATURATED & COSMICRAY`.
- A **selector is one term**, a sub-expression: `B.all_of(B.SATURATED | B.COSMICRAY, B.BPM)` is
  `(SATURATED | COSMICRAY) & BPM`. Inside `any_of` and `none_of` the two readings agree, so
  existing calls keep their meaning. Today a selector with a `none_of` part is refused as an
  argument; it becomes a sub-expression, which adds behavior without changing any.
- Because of R7, `B.all_of(B.SATURATED | B.COSMICRAY)`, which would otherwise quietly mean
  "either", is an error: it has one term.

**Operations that set bits.** `turn_on`, `turn_off`, `toggle`, `consolidate` and `int()` accept
only a plain set of names, as today, and refuse any other selector. `flagged`, `unpack` and the
instance forms accept any selector.

**Equality** is structural, after the normalization of R10: `A & (B | C)` and
`(A & B) | (A & C)` select the same pixels but compare unequal.

## 4. Examples

The canonical column is `str()` of the result, as R10 defines it. "All" stands for
`NODATA | BPM | MINCOUNTS | SATURATED | COSMICRAY | NOTFINITE | USER | OLDFLAG`.

**Single operators**

| String | Methods | Canonical |
|---|---|---|
| `"SATURATED"` | `B.SATURATED` | `SATURATED` |
| `"SATURATED \| COSMICRAY"` | `B.any_of("SATURATED", "COSMICRAY")` | `SATURATED \| COSMICRAY` |
| `"*"` | `B.any_of()` | all |
| `"SATURATED & COSMICRAY"` | `B.all_of("SATURATED", "COSMICRAY")` | `SATURATED & COSMICRAY` |
| `"SATURATED & COSMICRAY & BPM"` | `B.all_of("SATURATED", "COSMICRAY", "BPM")` | `BPM & SATURATED & COSMICRAY` |
| `"SATURATED ^ COSMICRAY"` | `B.odd_of("SATURATED", "COSMICRAY")` | `SATURATED ^ COSMICRAY` |
| `"SATURATED ^ COSMICRAY ^ BPM"` | `B.odd_of("SATURATED", "COSMICRAY", "BPM")` | `BPM ^ SATURATED ^ COSMICRAY` |
| `"SATURATED &! COSMICRAY"` | `B.SATURATED.none_of("COSMICRAY")` | `SATURATED &! COSMICRAY` |
| `"SATURATED &! COSMICRAY &! USER"` | `B.SATURATED.none_of("COSMICRAY").none_of("USER")` | `SATURATED &! (COSMICRAY \| USER)` |
| `"* - USER"` | `B.any_of().without("USER")` | all but `USER` |
| `"* - USER - OLDFLAG"` | `B.any_of().without("USER", "OLDFLAG")` | all but `USER` and `OLDFLAG` |
| `"* - (USER \| OLDFLAG)"` | `B.any_of().without(["USER", "OLDFLAG"])` | the same |

`"SATURATED ^ COSMICRAY ^ BPM"` selects pixels with one *or all three* of the bits set, as
bitwise `^` does; hence the name `odd_of`.

**Combinations**

| String | Methods | Canonical |
|---|---|---|
| `"(SATURATED \| BPM) &! (COSMICRAY \| USER)"` | `B.any_of("SATURATED", "BPM").none_of(["COSMICRAY", "USER"])` | `(BPM \| SATURATED) &! (COSMICRAY \| USER)` |
| `"(* - USER) &! COSMICRAY"` | `B.any_of().without("USER").none_of("COSMICRAY")` | (all but `USER`) `&! COSMICRAY` |
| `"* &! USER"` | `B.any_of().none_of("USER")` | (all) `&! USER` |
| `"(SATURATED & COSMICRAY) \| BPM"` | `B.any_of(B.all_of("SATURATED", "COSMICRAY"), "BPM")` | `BPM \| (SATURATED & COSMICRAY)` |
| `"(SATURATED \| BPM) & COSMICRAY"` | `B.all_of(B.SATURATED \| B.BPM, "COSMICRAY")` | `COSMICRAY & (BPM \| SATURATED)` |
| `"(SATURATED ^ COSMICRAY) &! USER"` | `B.odd_of("SATURATED", "COSMICRAY").none_of("USER")` | `(SATURATED ^ COSMICRAY) &! USER` |
| `"SATURATED &! (COSMICRAY & BPM)"` | `B.SATURATED.none_of(B.all_of("COSMICRAY", "BPM"))` | `SATURATED &! (BPM & COSMICRAY)` |
| `"(SATURATED &! COSMICRAY) \| BPM"` | `B.any_of(B.SATURATED.none_of("COSMICRAY"), "BPM")` | `BPM \| (SATURATED &! COSMICRAY)` |

`"(* - USER) &! COSMICRAY"` tests `COSMICRAY` and rejects it too. That is useful, not an error
("any flag but USER, and never a cosmic ray"), so an overlap between tested and rejected bits
is refused only when nothing is left to select (R8).

## 5. Errors

The messages are the prototype's; the wording is settled during implementation.

| String | Error |
|---|---|
| `"SATURATED \| BPM & USER"` | mixed `\|` and `&`: add parentheses (R5) |
| `"SATURATED &! COSMICRAY \| BPM"` | mixed `&!` and `\|`: add parentheses (R5) |
| `"* - USER \| BPM"` | mixed `-` and `\|`: add parentheses (R5) |
| `"(SATURATED & BPM) - BPM"` | `-` applies only to a set of names (R6) |
| `"SATURATED - (BPM &! USER)"` | `-` takes names or sets of names (R6) |
| `"SATURATED & SATURATED"`, `"SATURATED ^ SATURATED"` | a term appears twice (R7) |
| `"SATURATED &! SATURATED"`, `"SATURATED &! *"` | selects nothing (R8) |
| `"SATURATED - SATURATED"`, `"(SATURATED & BPM) &! BPM"` | selects nothing (R8) |
| `"SATURATED & ! COSMICRAY"`, `"SATURATED ! COSMICRAY"` | `!` is not a valid operator. Did you mean `&!` (no space)? |
| `"~SATURATED"` | `~` is not accepted (C5) |
| `"SATURATED, COSMICRAY"`, `"SATURATED + COSMICRAY"` | not an operator: use `\|` (C10) |
| `"SATURATED \| 16"` | refer to bits by name (C9) |
| `"saturated"` | unknown bit name; the valid names are listed (R1) |
| `"SATURATED COSMICRAY"` | expected an operator (R3) |
| `"SATURATED \|"`, `"(SATURATED"` | incomplete expression |

Two messages need work: `"SATURATED & SATURATED"` currently reports that `all_of` needs two
terms, where naming the repeated bit is clearer; and `"SATURATED ! COSMICRAY"` should give the
same `&!` hint as `"SATURATED & ! COSMICRAY"`. For translations of astropy strings, the `~`
and `,` messages point to the migration guide: astropy's `"~(SATURATED,COSMICRAY)"` (ignore
those bits) becomes `"* - (SATURATED | COSMICRAY)"`.

## 6. Complications that remain

- **C7. `*` depends on the class.** `*` is every bit the class declares when the string is
  parsed, retired ones included, so a configuration string selects more after bits are added.
  That is usually what a configuration means; a record of a past selection should use the
  canonical form, which spells names (R10).
- **C11. Quoting.** In YAML, an unquoted value starting with `*` is an alias, `&` an anchor,
  `|` a block scalar and `!` a tag; in shells, `*` is a glob, `|` a pipe, `&` puts a command in
  the background, and `!` triggers history expansion. TOML requires quotes anyway. The
  documentation states the requirement (R9), and an error for an empty or truncated string
  suggests quoting.
- **Parts that select nothing.** R8 refuses a part that selects nothing even when the whole
  would select something (`BPM | (COSMICRAY &! COSMICRAY)`). Such a part is almost certainly a
  mistake, and refusing it keeps strings and method calls consistent, since each call is
  checked when it is made.
- **Proving that a part selects nothing.** For today's selectors this is a simple check (no
  bit tested, or every tested bit rejected). For a general expression it means evaluating it
  over the combinations of the bits it names; how a `*` (up to 64 bits) is handled was settled
  during implementation (§7). Only a part that can be proven to select nothing is refused.
- **Long canonical forms.** Spelling out `*` makes `str()` of `"* &! USER"` list every bit.
  This is the price of R10; `repr` can stay short.

## 7. Decisions

Recorded 2026-12-17 from the discussion of revision 1. Revision 1's complications C1–C13 and
questions 1–7 are answered here, followed by the questions raised in the discussion.

| # | Decision |
|---|---|
| C1, Q1 | Operators are **pixel logic**, not operations on the sets of tested bits (revision 1's reading, under which `SATURATED & COSMICRAY` selected nothing). `&` and `^` stay, and the new methods `all_of` and `odd_of` express them. |
| C2, Q2 | No precedence: one operator per level of parentheses (R5). |
| C3, Q3 | Revision 1 proposed a single top-level `tested [&! rejected]` clause, and it was agreed; under pixel logic `&!` means the same anywhere, so R5 makes the restriction unnecessary. |
| C4 | `&!` is one token, and there are no unary operators. |
| C5 | `~` is an error. |
| C6, Q4 | A selection that selects nothing is an error, in strings and in the Python API alike (R8), and this is documented. It changes current behavior: `without` and `none_of` calls that leave nothing to select now raise. |
| C7 | `*` follows the class; the canonical form spells names (R10). |
| C8 | Names are case-sensitive; no bit name is reserved. |
| C9 | No integers: bits are always referred to by name. |
| C10, Q5 | Neither `,` nor `+` is kept. |
| C11 | Quotes are required, shown in every example and stated in the documentation (R9). |
| C12, Q7 | This is a string parser. `BitSelector` gains no Python operators that mimic the strings (no `__sub__`); it gains methods (`all_of`, `odd_of`). |
| C13 | Errors needn't give positions; they explain the likely mistake instead (§5). |
| Q6 | `parse` takes this syntax, a clean break from astropy's `~`, `+` and `,`, which remain only in the deprecated astropy interface copied in Phase 3. |
| `^` method | `odd_of` (an odd number of terms, as bitwise `^`), not `one_of` ("exactly one"), which would differ from `^` for three or more terms. |
| `parse` result | A `BitSelector` (option (a)), which the methods of §3 can build. |
| One-term `all_of`, `odd_of` | Refused: they need more than one term (R7). |
| Selects nothing | Only what can be proven to select nothing is refused; how is settled during implementation. |
| Existing interface | `\|` between selectors stays, and now nests like `any_of`. `select(any_of=, without=, none_of=)` was to stay, but was removed during implementation (below). |
| When | Implemented in this repository before Phase 5, so that the migration to the astropy branch stays minimal. |

**Decided during implementation: `to_dict` and `select` are removed.** Configuration files use
the string syntax, since nested dictionaries are hard to read, and `parse` and `str()` cover
every selector, where `to_dict` could have written only today's flat form. `select` repeated
what the chained methods already do.

**Decided during implementation: proving "selects nothing".** A selector whose terms and
"none of" part are all names is decided directly. Any other is evaluated for every combination
of the bits it refers to, apart from bits its "none of" part names directly, which are held at
zero, since an element with one of them set is never selected. This decides it when at most 16
bits are left, so `"(B0 & B1) &! *"` is refused even in a 64-bit class; a larger nested selector
is accepted unchecked.
