"""What a test sends to the database, looked at as it is sent.

- A statement that reads or changes a table with an `organisation_id` compares it.
- A statement that reads a table whose rows a person can remove says what it does with them.
- A page someone opens does not ask one question again for every row of the book.
- No request asks thousands of questions: that is work for the background.

A row looked up by its id (`Session.get`) is not held to the first two: the database is asked
only when the row is not in memory already, so what a run saw would differ from the next one.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import ORMExecuteState, Session
from sqlalchemy.sql import operators
from sqlalchemy.sql.dml import Delete, Update
from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList, Grouping
from sqlalchemy.sql.schema import Column, Table
from sqlalchemy.sql.selectable import CTE, Alias, Join, Select, Subquery

from .found import asked_by, note

SAME = 100  # times a page may ask one question: once for each row of a book is more
IN_ALL = 3000  # questions of one request; a page someone waits for asks some hundred
ORGANISATION = "organisation_id"
EQUAL = {operators.eq, operators.in_op, operators.is_not_distinct_from}

ASKED: Counter[tuple[str, int, str, str]] = Counter()  # by the request under way
SEEN: dict[str, list[tuple[str, str]]] = {}


def _tables(source: Any, joined: list[Any], ons: list[Any], loose: list[Any]) -> Iterator[Any]:
    """The tables a FROM clause names. Those joined to them go to `joined`, and what the
    joins compare to `ons`. What an outer join compares goes to `loose`: a row of the first
    table comes back whether or not it holds."""
    if isinstance(source, Join):
        (loose if source.isouter or source.full else ons).extend(_ands(source.onclause))
        joined.extend(_tables(source.right, joined, ons, loose))
        yield from _tables(source.left, joined, ons, loose)
    else:
        yield source


def _ands(clause: Any) -> Iterator[Any]:
    """The conditions that all have to hold."""
    if isinstance(clause, Grouping):
        yield from _ands(clause.element)
    elif isinstance(clause, BooleanClauseList) and clause.operator is operators.and_:
        for part in clause.clauses:
            yield from _ands(part)
    else:
        yield clause


def _parts(element: Any, outer: frozenset[Any] = frozenset()) -> Iterator[tuple[Any, Any]]:
    """A statement and each SELECT inside it, with the tables of the statements around it: a
    condition may name one of those. A subquery in a FROM clause stands alone."""
    if isinstance(element, Subquery | CTE):
        outer = frozenset()
    if isinstance(element, Select | Update | Delete):
        yield element, outer
        for source in _froms(element):
            joined: list[Any] = []
            outer |= {*_tables(source, joined, [], []), *joined}
    for child in element.get_children():
        yield from _parts(child, outer)


def _froms(part: Any) -> list[Any]:
    return list(part.get_final_froms()) if isinstance(part, Select) else [part.table]


def _limits(conditions: list[Any]) -> tuple[set[Any], list[set[Any]]]:
    """The tables that the conditions hold to an organisation, and the pairs that a key ties."""
    limited: set[Any] = set()
    ties: list[set[Any]] = []
    for c in conditions:
        if not isinstance(c, BinaryExpression) or c.operator not in EQUAL:
            continue
        sides = [side for side in (c.left, c.right) if isinstance(side, Column)]
        if len(sides) == 2:
            # A key: the row is the one the other points at, or both point at the same.
            one, other = ({key.column for key in side.foreign_keys} for side in sides)
            if any(side.primary_key for side in sides) or one & other:
                ties.append({side.table for side in sides})
        elif sides and (sides[0].name == ORGANISATION or sides[0].table.name == "organisation"):
            limited.add(sides[0].table)
    return limited, ties


def _spread(held: set[Any], ties: list[set[Any]]) -> set[Any]:
    """With the tables that a key ties to one that is held, and so on."""
    while more := {table for pair in ties if held & pair for table in pair} - held:
        held = held | more
    return held


def look(statement: Any) -> list[tuple[str, str]]:
    """(rule, table) for each table of the statement that is not limited as it must be."""
    found: list[tuple[str, str]] = []
    for part, outer in dict.fromkeys(_parts(statement)):
        joined: list[Any] = []
        ons: list[Any] = []
        loose: list[Any] = []
        named = [
            table
            for source in _froms(part)
            for table in _tables(source, joined, ons, loose)
            if table not in outer
        ]
        conditions = [c for where in part._where_criteria for c in _ands(where)]
        limited, ties = _limits([*conditions, *ons])
        loosely_limited, loose_ties = _limits(loose)
        held = _spread(limited | outer, ties)
        reached = _spread(held | loosely_limited | set(named), ties + loose_ties)
        said = " ".join(str(c) for c in conditions)
        for leaf in (*named, *joined):
            table = leaf.element if isinstance(leaf, Alias) else leaf
            if not isinstance(table, Table):
                continue
            if ORGANISATION in table.c and leaf not in (held if leaf in named else reached):
                found.append(("own-rows", table.name))
            if leaf in named and "removed_at" in table.c and f"{leaf.name}.removed_at" not in said:
                found.append(("removed-rows", table.name))
    return found


RULES = ("own-rows", "removed-rows", "asked-again", "too-much-asked")
SAY = {
    "own-rows": "This reads {table} without its organisation: add"
    " `<Model>.organisation_id == ...` to the conditions.",
    "removed-rows": "This reads {table} and does not say whether it takes the rows a person"
    " removed: add `<Model>.removed_at.is_(None)`, or name it where they are wanted.",
}


def _mark(state: ORMExecuteState) -> None:
    # What the ORM asks by itself follows a row that a statement already found.
    state.update_execution_options(
        closer_look=not (state.is_relationship_load or state.is_column_load)
    )


def _before(conn: Any, cursor: Any, sql: str, values: Any, context: Any, many: bool) -> None:
    statement = getattr(getattr(context, "compiled", None), "statement", None)
    if statement is None or not context.execution_options.get("closer_look"):
        return
    if sql not in SEEN:
        SEEN[sql] = look(statement)
    file, line, function, by_id = asked_by()
    if file:
        ASKED[(file, line, function, sql)] += 1
        for rule, table in () if by_id else SEEN[sql]:
            say = SAY[rule].format(table=table)
            note(rule, f"{file} {function} {table}", f"{file}:{line}", say)


def count_of(method: str, route: str) -> None:
    """After each request: how often it asked one question, and how many in all."""
    for (file, line, function, _), times in ASKED.items():
        if method == "GET" and times > SAME:
            say = f"`{method} {route}` asks this {times} times: read the rows it needs at once."
            note("asked-again", f"{file} {function}", f"{file}:{line}", say)
    if (total := sum(ASKED.values())) > IN_ALL:
        say = f"One request asks the database {total} questions: start it as background work."
        note("too-much-asked", f"{method} {route}", f"{method} {route}", say)
    ASKED.clear()


def start() -> None:
    event.listen(Session, "do_orm_execute", _mark)
    event.listen(Engine, "before_cursor_execute", _before)
