"""Inventory every production in the pinned brief and long ECL grammars."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
IMPLEMENTED = set("conjunctionExpressionConstraint disjunctionExpressionConstraint exclusionExpressionConstraint eclConceptReference conceptId wildCard descendantOf descendantOrSelfOf childOf childOrSelfOf ancestorOf ancestorOrSelfOf parentOf parentOrSelfOf conjunction disjunction exclusion sctId".split())
PARTIAL = set("expressionConstraint compoundExpressionConstraint subExpressionConstraint eclFocusConcept constraintOperator term ws mws comment".split())
REFINEMENTS = set("refinedExpressionConstraint dottedExpressionConstraint dottedExpressionAttribute dot top bottom eclRefinement conjunctionRefinementSet disjunctionRefinementSet subRefinement eclAttributeSet conjunctionAttributeSet disjunctionAttributeSet subAttributeSet eclAttributeGroup eclAttribute cardinality minValue to maxValue many reverseFlag eclAttributeName expressionComparisonOperator numericComparisonOperator stringComparisonOperator booleanComparisonOperator concreteString concreteStringSet concreteStringCharacters numericValue integerValue decimalValue nonNegativeIntegerValue booleanValue".split())
# These rules have implementation evidence, but remaining alternatives and semantics need review.
PARTIAL |= REFINEMENTS
MEMBERSHIP = {"refsetOperator", "memberOf", "refsetContainingAny"}
PARTIAL |= MEMBERSHIP
CONCEPT_FILTERS = set("conceptFilterConstraint conceptFilter definitionStatusFilter definitionStatusIdFilter definitionStatusIdKeyword definitionStatusTokenFilter definitionStatusKeyword definitionStatusToken definitionStatusTokenSet primitiveToken definedToken moduleFilter moduleIdKeyword effectiveTimeFilter effectiveTimeKeyword timeValue timeValueSet year month day activeFilter activeKeyword activeValue activeTrueValue activeFalseValue".split())
PARTIAL |= CONCEPT_FILTERS
DESCRIPTION_FILTERS = set("descriptionFilterConstraint descriptionFilter descriptionIdFilter descriptionIdKeyword descriptionId descriptionIdSet languageFilter language languageCode languageCodeSet typeFilter typeIdFilter typeId typeTokenFilter type typeToken typeTokenSet synonym fullySpecifiedName definition dialectFilter dialectIdFilter dialectId dialectAliasFilter dialect dialectAlias dialectAliasSet dialectIdSet acceptabilitySet acceptabilityConceptReferenceSet acceptabilityTokenSet acceptabilityToken acceptable preferred".split())
PARTIAL |= DESCRIPTION_FILTERS
TERM_FILTERS = set("termFilter termKeyword typedSearchTerm typedSearchTermSet wild matchKeyword matchSearchTerm matchSearchTermSet wildSearchTerm wildSearchTermSet escapedWildChar".split())
PARTIAL |= TERM_FILTERS
MEMBER_FILTERS = set("refsetFieldNameSet refsetFieldName memberFilterConstraint memberFilter memberFieldFilter timeComparisonOperator".split())
PARTIAL |= MEMBER_FILTERS
HISTORY = set("historySupplement historyKeyword historyProfileSuffix historyMinimumSuffix historyModerateSuffix historyMaximumSuffix historySubset".split())
IDENTIFIERS = set("altIdentifier altIdentifierSchemeAlias altIdentifierCodeWithinQuotes altIdentifierCodeWithoutQuotes".split())
PARTIAL |= HISTORY | IDENTIFIERS
# Lexical rules and shared value tokens exercised by tests/lexical.rs. stringValue is unreferenced by the grammars.
LEXICAL = set("eclConceptReferenceSet idComparisonOperator true false nonStarChar starWithNonFSlash nonFSlash SP HTAB CR LF QM BS star digit zero digitNonZero nonwsNonPipe anyNonEscapedChar escapedChar nonwsNonEscapedChar alpha dash UTF8-2 UTF8-3 UTF8-4 UTF8-tail".split())
PARTIAL |= LEXICAL
# Grammar-valid forms the engine refuses. "open" means the language itself has not settled the
# form; the error category is a diagnostic label, not a resolution, and the item stays required.
SEMANTIC_RULINGS = [
    {"form": "reverse flag inside an attribute group", "example": "* : { R 363698007 = X }",
     "normative_status": "open", "error": "ParseErrorKind::Semantic",
     "evidence": "docs/ecl-support.md#open-questions; tests/refinements.rs"},
    {"form": "member filter without a refset operator", "example": "900000000000527005 {{M active=1}}",
     "normative_status": "open: upstream guidance requires explicit memberOf", "error": "ParseErrorKind::Semantic",
     "evidence": "docs/ecl-support.md#open-questions; tests/lexical.rs; logical model 4; https://github.com/IHTSDO/snomed-expression-constraint-language/issues/10#issuecomment-2663787900"},
    {"form": "reverse flag with a concrete value", "example": "* : R 1142135004 = #10",
     "normative_status": "open: upstream guidance limits reversal to concept-valued attributes", "error": "ParseErrorKind::Semantic",
     "evidence": "docs/ecl-support.md#open-questions; tests/refinements.rs; https://github.com/IHTSDO/snomed-expression-constraint-language/issues/11#issuecomment-2668232979"},
    {"form": "memberOf over reference sets outside the concept domain only", "example": "^ 900000000000508004",
     "normative_status": "specified: 6.1 limits memberOf to concept-referencing reference sets and defines ^ *", "error": "EvalError::Semantic",
     "evidence": "docs/ecl-support.md#open-questions; tests/membership.rs; tests/member_filters.rs; tests/compact_store.rs; scripts/check_membership_rf2.py"},
    {"form": "tuple projection inside a subquery", "example": "<< (^[referencedComponentId,mapTarget] X)",
     "normative_status": "specified: 6.1 final-operation rule", "error": "EvalError::TypeMismatch",
     "evidence": "docs/ecl-support.md#open-questions; tests/member_filters.rs"},
]
BOUNDARIES = {
    "expressionConstraint": "expressions", "eclRefinement": "refinements",
    "descriptionFilterConstraint": "description_filters", "conceptFilterConstraint": "concept_filters",
    "memberFilterConstraint": "member_filters", "historySupplement": "history",
    "numericValue": "value_syntax", "sctId": "lexical",
}


DIFFERENTIAL = ROOT / "validation/grammar-differential.json"


def differential(name):
    """Per-production coverage from the grammar differential, and the
    productions it exercised completely. Those count as implemented only if
    the run left no unexplained disagreement for this grammar."""
    if not DIFFERENTIAL.exists():
        return {}, set()
    run = json.loads(DIFFERENTIAL.read_text(encoding="utf-8"))["grammars"].get(name)
    if not run:
        return {}, set()
    complete = {production for production, seen in run["productions"].items()
                if seen["generated"] > 0 and seen["covered"] == seen["choices"]}
    return run["productions"], complete if run.get("unexplained", 1) == 0 else set()


def inventory():
    grammars = []
    for name in ("abnf-brief.txt", "abnf-long.txt"):
        coverage, exhaustive = differential(name)
        path = ROOT / "references/snomed-expression-constraint-language/syntax" / name
        raw = path.read_text(encoding="utf-8-sig").encode("utf-8")
        group = "expressions"
        rules = []
        for rule in re.findall(r"^([A-Za-z][A-Za-z0-9-]*)\s*=", raw.decode("utf-8-sig"), re.M):
            group = BOUNDARIES.get(rule, group)
            status = "implemented" if rule in IMPLEMENTED or rule in exhaustive else "partial" if rule in PARTIAL else "pending"
            rules.append({"production": rule, "area": group, "status": status,
                          "evidence": "scripts/grammar_differential.py" if rule in exhaustive else "tests/lexical.rs" if rule in LEXICAL else "tests/history.rs" if rule in HISTORY else "tests/identifiers.rs" if rule in IDENTIFIERS else "tests/member_filters.rs" if rule in MEMBER_FILTERS else "tests/term_filters.rs" if rule in TERM_FILTERS else "tests/description_filters.rs" if rule in DESCRIPTION_FILTERS else "tests/concept_filters.rs" if rule in CONCEPT_FILTERS else "tests/membership.rs" if rule in MEMBERSHIP else "tests/refinements.rs" if rule in REFINEMENTS else "tests/basic_ecl.rs" if status != "pending" else None})
        for r in rules:
            if r["production"] in coverage:
                r["differential"] = coverage[r["production"]]
        assert len({r["production"] for r in rules}) == len(rules)
        grammars.append({"file": name, "sha256_utf8_lf": hashlib.sha256(raw).hexdigest(), "productions": rules})
    return {"version": "2.3", "reference_commit": "b0e07105ae395821bcc953f3d6084b57dc7bef2c",
            "complete": False,
            "status_meaning": "Development coverage only. Production coverage does not prove semantic conformance. Partial includes untested lexical edges and alternatives. Every pending rule remains required.",
            "semantic_rulings": SEMANTIC_RULINGS,
            "grammars": grammars}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "validation/ecl-conformance.json"
    result = inventory()
    if args.check:
        if json.loads(path.read_text(encoding="utf-8-sig")) != result:
            raise SystemExit("Conformance inventory differs from pinned grammar or coverage declarations")
    else:
        path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"grammars": len(result["grammars"]), "productions": [len(g["productions"]) for g in result["grammars"]], "complete": False}))
