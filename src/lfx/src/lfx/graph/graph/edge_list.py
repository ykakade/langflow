"""Edge container that lets a graph notice when its edges changed."""

from __future__ import annotations

from functools import wraps
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from lfx.graph.edge.base import CycleEdge


def _tracked(mutate: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap a ``list`` mutator so it renews the container's revision."""

    @wraps(mutate)
    def wrapper(self: EdgeList, *args: Any, **kwargs: Any) -> Any:
        try:
            return mutate(self, *args, **kwargs)
        finally:
            # Also on failure: extend() keeps what it appended before its iterable raised.
            self.revision = object()

    return wrapper


class EdgeList(list["CycleEdge"]):
    """A list whose ``revision`` is replaced by every in-place mutation.

    Revisions are compared by identity. A fresh object is used instead of a counter
    so that concurrent mutations can never bring back a revision seen earlier.
    """

    def __init__(self, edges: Iterable[CycleEdge] = ()) -> None:
        super().__init__(edges)
        self.revision = object()

    append = _tracked(list.append)
    clear = _tracked(list.clear)
    extend = _tracked(list.extend)
    insert = _tracked(list.insert)
    pop = _tracked(list.pop)
    remove = _tracked(list.remove)
    reverse = _tracked(list.reverse)
    sort = _tracked(list.sort)
    __delitem__ = _tracked(list.__delitem__)
    __iadd__ = _tracked(list.__iadd__)
    __imul__ = _tracked(list.__imul__)
    __setitem__ = _tracked(list.__setitem__)
