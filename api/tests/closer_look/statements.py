"""What a test sends to the database, looked at as it is sent.

- A statement that reads or changes a table with an `organisation_id` compares it.
- A statement that reads a table whose rows a person can remove says what it does with them.
- A page someone opens does not ask one question again for every row of the book.
- No request asks thousands of questions: that is work for the background.

A row looked up by its id (`Session.get`) is not held to the first two: the database is asked
only when the row is not in memory already, so what a run saw would differ from the next one.
Nor is what rows load by themselves: it follows a row that a statement found. Both are counted.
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
Tables = frozenset[Any]
NONE: Tables = frozenset()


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


def _parts(element: Any, around: Tables = NONE, near: Tables = NONE) -> Iterator[Any]:
    """A statement and each SELECT inside it, each with its own FROM clauses and with the tables
    of all the statements around it; `near` are those of the next one. SQLAlchemy says which of
    these a SELECT only refers to. A subquery in a FROM clause stands alone."""
    if isinstance(element, Subquery | CTE):
        around = near = NONE
    if isinstance(element, Select | Update | Delete):
        froms = [element.table] if isinstance(element, Update | Delete) else []
        if isinstance(element, Select):
            state: Any = element._compile_state_factory(element, element._default_compiler())
            froms = state._get_display_froms(around, near)
        yield element, tuple(froms), around
        near = frozenset(table for source in froms for table in source._from_objects)
        around |= near
    for child in element.get_children():
        yield from _parts(child, around, near)


def _removal(clause: Any) -> Iterator[Any]:
    """The tables whose `removed_at` a condition names. What a SELECT inside it says is its own."""
    if isinstance(clause, Column) and clause.name == "removed_at":
        yield clause.table
    elif not isinstance(clause, Select):
        for child in clause.get_children():
            yield from _removal(child)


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
    for part, froms, around in dict.fromkeys(_parts(statement)):
        joined: list[Any] = []
        ons: list[Any] = []
        loose: list[Any] = []
        named = [table for source in froms for table in _tables(source, joined, ons, loose)]
        conditions = [c for where in part._where_criteria for c in _ands(where)] + ons
        limited, ties = _limits(conditions)
        loosely_limited, loose_ties = _limits(loose)
        held = _spread(limited | around - {*named, *joined}, ties)
        reached = _spread(held | loosely_limited | set(named), ties + loose_ties)
        said = {table for c in conditions for table in _removal(c)}
        loosely_said = said | {table for c in loose for table in _removal(c)}
        for leaves, own, says in ((named, held, said), (joined, reached, loosely_said)):
            for leaf in leaves:
                table = leaf.element if isinstance(leaf, Alias) else leaf
                if not isinstance(table, Table):
                    continue
                if ORGANISATION in table.c and leaf not in own:
                    found.append(("own-rows", table.name))
                if "removed_at" in table.c and leaf not in says:
                    found.append(("removed-rows", table.name))
    return found


RULES = ("own-rows", "removed-rows", "asked-again", "too-much-asked")
SAY = {
    "own-rows": "This reads {table} without its organisation: add"
    " `<Model>.organisation_id == ...` to the conditions, to those of an inner SELECT too.",
    "removed-rows": "This reads {table} and does not say whether it takes the rows a person"
    " removed: add `<Model>.removed_at.is_(None)`, or name it where they are wanted.",
}


def _mark(state: ORMExecuteState) -> None:
    # True for what the application asks, False for what its rows load by themselves.
    state.update_execution_options(
        closer_look=not (state.is_relationship_load or state.is_column_load)
    )


def _before(conn: Any, cursor: Any, sql: str, values: Any, context: Any, many: bool) -> None:
    statement = getattr(getattr(context, "compiled", None), "statement", None)
    ours = context.execution_options.get("closer_look")
    if statement is None or ours is None:
        return
    file, line, function, by_id = asked_by()
    ASKED[(file, line, function, sql)] += 1
    if not ours or by_id or not file:
        return
    if sql not in SEEN:
        SEEN[sql] = look(statement)
    for (rule, table), times in Counter(SEEN[sql]).items():
        say = SAY[rule].format(table=table)
        for n in range(times):  # each SELECT of a statement that reads it so is a place
            at = f"{file}:{line}" + f" ({n + 1})" * (n > 0)
            note(rule, f"{file} {function} {table}", at, say)


def count_of(method: str, route: str) -> None:
    """After each request: how often it asked one question, and how many in all."""
    page = f"{method} {route}"
    for (file, line, function, _), times in ASKED.items():
        if method == "GET" and times > SAME:
            say = f"`{page}` asks this {times} times: read the rows and fields it needs at once."
            # Without a file, the answer asked for it as it was written out.
            where, at = (f"{file} {function}", f"{file}:{line}") if file else (page, page)
            note("asked-again", where, at, say)
    if (total := sum(ASKED.values())) > IN_ALL:
        say = f"One request asks the database {total} questions: start it as background work."
        note("too-much-asked", page, page, say)
    ASKED.clear()


def start() -> None:
    event.listen(Session, "do_orm_execute", _mark)
    event.listen(Engine, "before_cursor_execute", _before)
