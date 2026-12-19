import re
from dataclasses import dataclass

from sqlalchemy import Text, cast, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Memory
from app.services.memory_lifecycle import STATUS_ACTIVE, STATUS_FORGOTTEN


def split_terms(query: str) -> list[str]:
    return re.findall(r"[\w]+", query, flags=re.UNICODE)


def _term_matches_stored(term: str, stored: str) -> bool:
    """Whether a query term matches one stored term.

    The same overlap rule everywhere (it mirrors the substring nature
    of the trigram index and of the literal path): exact equality, the
    term inside the stored word ("香川" against "香川県"), or a stored
    word of at least three characters inside the term.
    """
    return term == stored or term in stored or (len(stored) >= 3 and stored in term)


def classify_terms(memory: Memory, terms: list[str]) -> tuple[set[str], set[str]]:
    """Split query terms by which side of a memory they hit.

    Returns ``(strong, weak)``: a term is *strong* for a memory when
    it hits the fact itself — it appears in the content, or matches
    one of the specific terms — and *weak* when it only reaches the
    memory through its abstract (concept) terms or its category. This
    match provenance is what the forgetting border runs on: only a
    strong term may carry a forgotten row back across it, and the
    backfill files every learned term under the side it hit. The
    classification is decided here, from how the database actually
    matched — never from how the caller chose to split its query
    terms (spec §7.1/§7.2).
    """
    strong: set[str] = set()
    weak: set[str] = set()
    content = memory.content or ""
    specifics = [term for term in (memory.specific_terms or []) if term]
    concepts = [term for term in (memory.keywords or []) if term]
    for term in terms:
        if not term:
            continue
        if term in content or any(_term_matches_stored(term, stored) for stored in specifics):
            strong.add(term)
        elif term == memory.category or any(
            _term_matches_stored(term, stored) for stored in concepts
        ):
            weak.add(term)
    return strong, weak


@dataclass
class SearchHit:
    """One search result with its match provenance.

    ``strong_terms`` / ``weak_terms`` are the query terms that hit
    this row's content-or-specific side / concept-or-category side,
    as classified by :func:`classify_terms`. ``rank`` is the result's
    position in the backend's fixed ordering (bm25 scaled by
    importance), kept so the handover side can rank deliveries
    without re-searching.
    """

    memory: Memory
    strong_terms: frozenset[str] = frozenset()
    weak_terms: frozenset[str] = frozenset()
    rank: int = 0


class FTS5SearchProvider:
    """Trigram FTS5 search over memory content plus the stored terms.

    The index keeps content, abstract terms, specific terms, and
    category in separate columns; ``search_detailed`` reports, per
    result, which side of the fact the query terms hit (see
    :func:`classify_terms`).

    Ranking is bm25 scaled by importance: FTS hits form the body of
    the result, ordered by ``bm25 / importance`` so relevance stays
    primary and importance only weighs it. Literal substring (LIKE)
    matching is only an auxiliary path — it covers terms shorter than
    three characters, which the trigram tokenizer cannot index, and
    acts as a fallback when the FTS body is thinner than the requested
    limit.
    """

    async def search(
        self,
        session: AsyncSession,
        query: str,
        limit: int = 5,
        *,
        status: str = STATUS_ACTIVE,
    ) -> list[Memory]:
        hits = await self.search_detailed(session, query, limit, status=status)
        return [hit.memory for hit in hits]

    async def search_detailed(
        self,
        session: AsyncSession,
        query: str,
        limit: int = 5,
        *,
        status: str = STATUS_ACTIVE,
    ) -> list[SearchHit]:
        terms = split_terms(query)
        if not terms:
            return []
        # The caller owns the cap. Stage A passes its own limit; the
        # browsing API passes the request's limit. Do not clamp here.
        fts_terms = [term for term in terms if len(term) >= 3]
        short_terms = [term for term in terms if len(term) < 3]

        ids: list[int] = []
        if fts_terms:
            ids.extend(await self._fts_ids(session, fts_terms, limit, status))
        if short_terms:
            literal = await self._literal_matches(session, short_terms, limit, status)
            short_ids = [memory.id for memory in literal if memory.id not in ids]
            # Short terms (often proper nouns like 日本) only have the literal
            # path; reserve room for them at the tail instead of letting a
            # saturated FTS body crowd them out entirely.
            ids = ids[: max(0, limit - len(short_ids))]
            ids.extend(short_ids)
        ids = list(dict.fromkeys(ids))
        if len(ids) < limit and fts_terms:
            # FTS body is thin: fall back to literal matching so wording
            # the trigram index cannot phrase-match still surfaces.
            # Short terms already ran through the literal path above;
            # repeating them here would only rescan for known ids.
            literal = await self._literal_matches(session, fts_terms, limit, status)
            ids.extend(memory.id for memory in literal)
            ids = list(dict.fromkeys(ids))
        ids = ids[:limit]
        if not ids:
            return []
        found = await session.scalars(select(Memory).where(Memory.id.in_(ids)))
        memories = {memory.id: memory for memory in found}
        hits: list[SearchHit] = []
        for rank, memory_id in enumerate(ids):
            memory = memories.get(memory_id)
            if memory is None:
                continue
            strong, weak = classify_terms(memory, terms)
            hits.append(
                SearchHit(
                    memory=memory,
                    strong_terms=frozenset(strong),
                    weak_terms=frozenset(weak),
                    rank=rank,
                )
            )
        return hits

    async def _fts_ids(
        self,
        session: AsyncSession,
        terms: list[str],
        limit: int,
        status: str,
    ) -> list[int]:
        clause, params = _status_params(status)
        fts_query = " OR ".join(
            f'{{content keywords specific_terms category}} : "{term.replace(chr(34), chr(34) * 2)}"'
            for term in terms
        )
        result = await session.execute(
            text(
                f"""
                SELECT m.id
                FROM memories_fts
                JOIN memories AS m ON m.id = memories_fts.rowid
                WHERE memories_fts MATCH :query{clause}
                ORDER BY bm25(memories_fts) / MAX(m.importance, 1), m.last_reinforced_at DESC
                LIMIT :limit
                """
            ),
            {"query": fts_query, "limit": limit, **params},
        )
        return [row.id for row in result]

    async def _literal_matches(
        self,
        session: AsyncSession,
        terms: list[str],
        limit: int,
        status: str,
    ) -> list[Memory]:
        escaped_terms = [
            term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") for term in terms
        ]
        conditions = [
            condition
            for term in escaped_terms
            for condition in (
                Memory.content.ilike(f"%{term}%", escape="\\"),
                cast(Memory.keywords, Text).ilike(f"%{term}%", escape="\\"),
                cast(Memory.specific_terms, Text).ilike(f"%{term}%", escape="\\"),
            )
        ]
        statement = select(Memory).where(or_(*conditions))
        if status == STATUS_ACTIVE:
            statement = statement.where(Memory.status == STATUS_ACTIVE)
        elif status == STATUS_FORGOTTEN:
            statement = statement.where(Memory.status == STATUS_FORGOTTEN)
        statement = statement.order_by(
            Memory.importance.desc(), Memory.last_reinforced_at.desc()
        ).limit(limit)
        return list((await session.scalars(statement)).all())


def _status_params(status: str) -> tuple[str, dict[str, str]]:
    """``all`` leaves the status open. The other two values are bound,
    never interpolated, and match the list endpoint's filter.
    """
    if status in (STATUS_ACTIVE, STATUS_FORGOTTEN):
        return " AND m.status = :status", {"status": status}
    return "", {}


_TOKEN_RE = re.compile(r"\s*(?:(\()|(\))|(-)|(#\d+)|([^\s()]+))")


def _tokenize_query(query: str) -> list[str]:
    tokens: list[str] = []
    pos = 0
    while pos < len(query):
        match = _TOKEN_RE.match(query, pos)
        if not match:
            break
        pos = match.end()
        token = next(group for group in match.groups() if group is not None)
        if token.upper() in ("AND", "OR"):
            tokens.append(token.upper())
        else:
            tokens.append(token)
    return tokens


class _QueryParser:
    """Browsing-search grammar: juxtaposition and OR, AND (tighter),
    parentheses, and -term exclusion. A #<id> term matches that id."""

    def __init__(self, tokens: list[str]) -> None:
        self.tokens = tokens
        self.pos = 0

    def parse(self):
        node = self._or()
        return node

    def _peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _next(self) -> str | None:
        token = self._peek()
        self.pos += 1
        return token

    def _or(self):
        node = self._and()
        while True:
            token = self._peek()
            if token == "OR":
                self._next()
                node = ("or", node, self._and())
            elif token == "-":
                node = ("and", node, self._unary())
            elif token is not None and token not in (")", "AND"):
                node = ("or", node, self._and())
            else:
                return node

    def _and(self):
        node = self._unary()
        while self._peek() == "AND":
            self._next()
            node = ("and", node, self._unary())
        return node

    def _unary(self):
        if self._peek() == "-":
            self._next()
            return ("not", self._unary())
        return self._atom()

    def _atom(self):
        token = self._next()
        if token == "(":
            node = self._or()
            if self._peek() == ")":
                self._next()
            return node
        return ("term", token or "")


def _term_hit(memory: Memory, term: str) -> bool:
    if term.startswith("#") and term[1:].isdigit():
        return memory.id == int(term[1:])
    needle = term.lower()
    haystacks = [memory.content or "", memory.category or ""]
    haystacks.extend(memory.keywords or [])
    haystacks.extend(memory.specific_terms or [])
    return any(needle in hay.lower() for hay in haystacks)


def _evaluate(node, memory: Memory) -> bool:
    kind = node[0]
    if kind == "term":
        return _term_hit(memory, node[1])
    if kind == "not":
        return not _evaluate(node[1], memory)
    if kind == "and":
        return _evaluate(node[1], memory) and _evaluate(node[2], memory)
    return _evaluate(node[1], memory) or _evaluate(node[2], memory)


def _positive_terms(node, negated: bool = False) -> list[str]:
    if node[0] == "term":
        return [] if negated else [node[1]]
    if node[0] == "not":
        return _positive_terms(node[1], True)
    return _positive_terms(node[1], negated) + _positive_terms(node[2], negated)


def has_query_operators(query: str) -> bool:
    tokens = _tokenize_query(query)
    return any(
        token in ("AND", "OR", "(", ")", "-") or re.fullmatch(r"#\d+", token) for token in tokens
    )


async def search_with_operators(
    session: AsyncSession, query: str, limit: int, *, status: str
) -> list[Memory]:
    node = _QueryParser(_tokenize_query(query)).parse()
    statement = select(Memory)
    if status in (STATUS_ACTIVE, STATUS_FORGOTTEN):
        statement = statement.where(Memory.status == status)
    rows = list((await session.scalars(statement)).all())
    matched = [row for row in rows if _evaluate(node, row)]
    terms = _positive_terms(node)

    def score(row: Memory) -> tuple:
        hits = sum(1 for term in terms if _term_hit(row, term))
        reinforced = row.last_reinforced_at
        return (hits, row.importance or 0, reinforced.timestamp() if reinforced else 0.0)

    matched.sort(key=score, reverse=True)
    return matched[:limit]
