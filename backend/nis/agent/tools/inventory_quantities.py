"""Shared browser/chat hardware vocabulary; quantities do not establish ports."""
import json
from pathlib import Path
import re

VOCABULARY = json.loads((Path(__file__).resolve().parents[2] /
    'domain/inventory-vocabulary.json').read_text(encoding='utf8'))
WORDS = {'ein': 1, 'eine': 1, 'einen': 1, 'einem': 1, 'einer': 1, 'eins': 1,
         'zwei': 2, 'drei': 3, 'vier': 4, 'fuenf': 5, 'funf': 5, 'sechs': 6,
         'sieben': 7, 'acht': 8, 'neun': 9, 'zehn': 10,
         'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
         'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10}
NUMBER = r'(\d+|' + '|'.join(WORDS) + ')'
INSTALLATION_ASSERTION = r'\b(?:installiert|verbaut|vorhanden|installed|fitted|mounted|present)\b'


def canonical_quantity_line(raw):
    """Normalize notation only; the original citation is never changed."""
    line = re.sub(r'^\s*\d+[.)]\s+', '', raw.lower())
    line = re.sub(r'([a-zäöü]+)-/([a-zäöü]+)', r'\1\2', line)
    for a, b in [('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue'), ('ß', 'ss')]:
        line = line.replace(a, b)
    line = re.sub(r'[*_`]', '', line).strip()
    line = re.sub(r'^[-+]\s+', '', line)
    labels = '|'.join('(?:' + rule['nouns'] + ')' for rule in VOCABULARY['roles'].values())
    labels += '|' + VOCABULARY['roles']['ecus']['additional_compute']
    after = re.fullmatch(r'\s*((?:(?:' + VOCABULARY['modifiers'] + r')\s+){0,3}(?:' + labels
                         + r'))\s*[:=]\s*' + NUMBER + r'\s*', line)
    if after:
        line = after[2] + ' ' + after[1]
    return re.sub(r'[^a-z0-9]+', ' ', line).strip()



def uncommitted_inventory_member(text):
    """List intent is independent of hardware qualification or industry."""
    value = canonical_quantity_line(text)
    return bool(re.search(
        r'\b(?:optional(?:e[rsnm]?)?|optionally|beispiel\w*|examples?|alternativ\w*|oder|or|'
        r'\w*typ(?:en)?|\w*types?|muss|muessen|must|shall|soll|sollen|should)\b|\b(?:z b|e g)\b',
        value, re.I))


def explicit_zero_quantity(text):
    """An exact zero declaration is absence, not an unknown device category."""
    line = canonical_quantity_line(text)
    return any(re.fullmatch(r'0\s+(?:(?:' + VOCABULARY['modifiers'] + r')\s+){0,3}(?:'
                           + rule['nouns'] + ('|' + rule['additional_compute'] if rule.get('additional_compute') else '')
                           + r')', line)
               for rule in VOCABULARY['roles'].values())


def quantities(text):
    """Legacy numeric presentation only; never authorizes a source decision."""
    return quantity_analysis(text)['_legacy_numeric']


def quantity_analysis(text, *, contexts=None):
    """Return source-bound quantity evidence and conservative role states.

    contexts is (offsets, system_scopes), already projected by the canonical
    caller. Without it, differing claims cannot be presumed in the same scope.
    """
    candidates = quantity_evidence_candidates(text, contexts=contexts)
    return resolve_quantity_evidence(candidates)


def resolve_quantity_evidence(candidates):
    """One aggregation path for lexical, policy-admitted and reviewed evidence.

    Callers retain source policy and current project authority. This pure
    projection does not instantiate hardware or approve a source decision.
    """
    candidates = [row for row in candidates if not row.get('quantity_constraint')]
    results = {}
    conflicts = []
    legacy = {}
    for role, rule in VOCABULARY['roles'].items():
        rows = [item for item in candidates if item['role'] == role]
        # Preserve the old numeric map as a non-authoritative compatibility view.
        generic_counts, groups, additional = [], {}, {}
        for row in rows:
            label, count = row['family'], row['quantity']
            if rule.get('additional_compute') and re.fullmatch(rule['additional_compute'], label):
                additional[label] = max(additional.get(label, 0), count)
            elif re.search(rule['generic'], label):
                generic_counts.append(count)
            else:
                groups[label] = max(groups.get(label, 0), count)
        legacy[role] = max([sum(groups.values()), *generic_counts], default=0) + sum(additional.values())
        if not rows:
            results[role] = {'state': 'UNKNOWN', 'quantity': None, 'evidence_ids': []}
            continue
        # When source context is absent, different totals cannot safely be
        # called either a conflict or a single scope-wide known quantity.
        scopes = {}
        for row in rows:
            key = tuple(row['source_context']) if row['source_context'] is not None else None
            scopes.setdefault(key, []).append(row)
        scope_values = []
        bound_scopes = [key for key in scopes if key is not None]
        unknown = any(len(a) < len(b) and b[:len(a)] == a for a in bound_scopes for b in bound_scopes)
        role_conflicts = []
        for scope, scoped in scopes.items():
            totals, families, additional_families = [], {}, {}
            for row in scoped:
                label = row['family']
                is_total = bool(re.fullmatch(rule['generic'], label))
                if role == 'ecus' and re.search(r'\becus?\b', label):
                    is_total = False
                is_additional = bool(rule.get('additional_compute') and
                                     re.fullmatch(rule['additional_compute'], label))
                target = additional_families if is_additional else families
                (totals if is_total else target.setdefault(label, [])).append(row)
            # Dedicated compute families are additional to the generic control
            # population, as registered centrally. Explicit subset wording does
            # not prove disjointness and must stay open for source review.
            if additional_families and (totals or families) and any(
                    re.search(r'\b(?:davon|darunter|inklusive|einschliesslich|eingeschlossen|includes?|including|included|subset|enthalten|inbegriffen)\b|\bof which\b',
                              row['source_quote'], re.I)
                    for members in additional_families.values() for row in members):
                unknown = True
                continue
            additional_sum = sum(members[0]['quantity'] for members in additional_families.values()
                                 if len({item['quantity'] for item in members}) == 1)
            distinct_totals = {item['quantity'] for item in totals}
            family_conflicts = [(family, members) for family, members in {**families, **additional_families}.items()
                                if len({item['quantity'] for item in members}) > 1]
            family_labels = list(families)
            if any(a != b and re.sub(r'\s+', '', a) == re.sub(r'\s+', '', b)
                   for a in family_labels for b in family_labels):
                unknown = True
            family_sum = sum(next(iter({item['quantity'] for item in members}))
                             for members in families.values()
                             if len({item['quantity'] for item in members}) == 1)
            # Overlapping conflicts cannot be independently selected safely.
            if family_conflicts and totals:
                unknown = True
                continue
            if len(distinct_totals) > 1 and families and min(distinct_totals) < family_sum:
                unknown = True
                continue
            if len(distinct_totals) == 1 and family_sum > next(iter(distinct_totals)):
                all_families = [item for members in families.values() for item in members]
                # A total versus several independently named families cannot be
                # decided by silently discarding an unrelated family. Only a
                # complete, explicitly selectable member set can be offered.
                if len(families) > 1 and not all(item.get('basis') == 'REVIEWABLE_INVENTORY_MEMBER' for item in all_families):
                    unknown = True
                    continue
            groups = []
            if len(distinct_totals) > 1:
                groups.append(('scope_total', totals))
            groups.extend(('family:' + family, members) for family, members in family_conflicts)
            if len(distinct_totals) == 1 and not family_conflicts and family_sum > next(iter(distinct_totals)):
                groups.append(('scope_total_vs_families', totals + [item for members in families.values() for item in members]))
            if groups:
                if scope is None:
                    unknown = True
                else:
                    for family, involved in groups:
                        ids = list(dict.fromkeys(item['id'] for item in involved))
                        role_conflicts.append({'role': role, 'scope': list(scope), 'family': family, 'evidence_ids': ids})
                continue
            scope_values.append((next(iter(distinct_totals)) if distinct_totals else family_sum) + additional_sum)
        # An unresolved containment or overlapping group must not become an
        # actionable conflict merely because another disjoint group exists.
        if unknown:
            role_conflicts = []
        conflicts.extend(role_conflicts)
        state = 'UNKNOWN' if unknown else 'CONFLICT' if role_conflicts else 'KNOWN'
        results[role] = {'state': state, 'quantity': sum(scope_values) if state == 'KNOWN' else None,
                         'evidence_ids': [item['id'] for item in rows]}
    return {'roles': results, 'evidence': candidates, 'conflicts': conflicts, '_legacy_numeric': legacy}


def mask_invalid_quantity_tokens(text):
    """Mask invalid numeric tokens without moving original source positions."""
    def blank(match):
        return ' ' * len(match.group())
    masked = re.sub(r'(?<!\d)\d+(?:[ \t]*[.,/][ \t]*\d+)+', blank, text)
    return re.sub(r'(?<![\w])[-−]\d+', blank, masked)


def quantity_evidence_candidates(text, *, contexts=None):
    """PARTIAL: extract literal line evidence, with caller-owned source contexts.

    A caller must supply the canonical document scope projection and decide
    whether surrounding text asserts installed inventory before admission.
    """
    import hashlib
    from bisect import bisect_right

    if contexts is not None:
        offsets, scopes = contexts
        if len(offsets) != len(scopes) or any(a > b for a, b in zip(offsets, offsets[1:])):
            raise ValueError('Ungültige kanonische Quellenkontexte.')
    candidates = []
    position = 0
    for raw in text.splitlines(keepends=True):
        quote = raw.rstrip('\r\n')
        start = position
        position += len(raw)
        # Mask only the invalid numeric token, preserving other declarations.
        # A list bullet '- 1 Sensor' remains valid, while '-1 Sensor' is not 1.
        safe = mask_invalid_quantity_tokens(quote)
        scope = None
        if contexts is not None:
            index = bisect_right(offsets, start) - 1
            if index < 0:
                raise ValueError('Quellenkontext für Mengenbeleg fehlt.')
            scope = list(scopes[index])
        separators = list(re.finditer(r'[,;.!?]|\b(?:und|and|sondern|but|instead|aber)\b', safe, re.I))
        boundaries = [(0 if index == 0 else separators[index-1].end(),
                       separators[index].start() if index < len(separators) else len(safe))
                      for index in range(len(separators)+1)]
        inherited_constraint = False
        qualifier = r'\b(?:optional(?:e[rsnm]?)?|optionally|maximal|maximum|mindestens|minimum|hoechstens|at most|at least|bis zu|up to|unterstuetzt|unterstuetzen|supports?|capacity|kapazitaet|beispielsweise|for example)\b'
        for clause_index, (clause_start, clause_end) in enumerate(boundaries):
            if clause_index and re.fullmatch(r'[;.!?]|sondern|but|instead|aber', separators[clause_index-1].group(), re.I):
                inherited_constraint = False
            clause = safe[clause_start:clause_end]
            normalized = canonical_quantity_line(clause)
            if re.search(INSTALLATION_ASSERTION, normalized):
                inherited_constraint = False
            first_number = re.search(r'\b' + NUMBER + r'\b', normalized)
            leading_constraint = bool(first_number and re.search(qualifier, normalized[:first_number.start()]))
            for role, rule in VOCABULARY['roles'].items():
                nouns = rule['nouns']
                if rule.get('additional_compute'):
                    nouns += '|' + rule['additional_compute']
                pattern = re.compile(r'\b' + NUMBER + r'\s+((?:(?:' + VOCABULARY['modifiers'] + r')\s+){0,3}(?:' + nouns + r'))\b')
                for match in pattern.finditer(normalized):
                    prefix = normalized[:match.start()].split()[-3:]
                    if any(word in {'kein', 'keine', 'nicht', 'ohne', 'no', 'not'} for word in prefix):
                        continue
                    constraint = (inherited_constraint or bool(re.search(qualifier, normalized[:match.start()]))
                                  or bool(re.match(r'\s+(?:optional(?:e[rsnm]?)?|optionally)\b', normalized[match.end():]))
                                  or bool(re.fullmatch(r'\s+(?:maximal|maximum|mindestens|minimum|at most|at least)', normalized[match.end():])))
                    count = int(match[1]) if match[1].isdigit() else WORDS[match[1]]
                    if count > 1000 and not constraint:
                        raise ValueError('Maximal 1000 Geräte pro Geräteart.')
                    label = match[2]
                    identity = hashlib.sha256(f'{start}:{position}:{clause_index}:{role}:{match.start()}:{match.end()}:{quote}'.encode()).hexdigest()
                    candidates.append({'id': identity, 'role': role, 'family': label,
                        'quantity': count, 'source_quote': quote, 'source_span': [start, start + len(quote)],
                        'source_context': scope,
                        'source_clause_quote': quote[clause_start:clause_end],
                        'source_clause_span': [start+clause_start, start+clause_end],
                        'quantity_constraint': bool(constraint)})
            inherited_constraint = inherited_constraint or leading_constraint
    return candidates
