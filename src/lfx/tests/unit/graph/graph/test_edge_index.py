"""``Graph.get_vertex_edges`` reads an index that must always match a full scan of ``graph.edges``."""

import copy
import pickle

import pytest
from lfx.components.input_output import ChatInput, ChatOutput, TextOutputComponent
from lfx.graph import Graph
from lfx.graph.edge.base import Edge
from lfx.graph.graph.edge_list import EdgeList


def _chain(length: int = 3) -> Graph:
    """ChatInput -> TextOutput x length -> ChatOutput, with ids "in", "t0", "t1", ..., "out"."""
    start = ChatInput(_id="in").set(input_value="hi", should_store_message=False)
    previous = start.message_response
    for position in range(length):
        previous = TextOutputComponent(_id=f"t{position}").set(input_value=previous).text_response
    end = ChatOutput(_id="out").set(input_value=previous, should_store_message=False)
    return Graph(start, end)


def _full_scan(graph, vertex_id, *, is_target=None, is_source=None):
    return [
        edge
        for edge in graph.edges
        if (edge.source_id == vertex_id and is_source is not False)
        or (edge.target_id == vertex_id and is_target is not False)
    ]


def _assert_matches_full_scan(graph: Graph) -> None:
    vertex_ids = {vertex.id for vertex in graph.vertices} | {"unknown"}
    vertex_ids |= {endpoint for edge in graph.edges for endpoint in (edge.source_id, edge.target_id)}
    for vertex_id in vertex_ids:
        for is_target in (None, True, False):
            for is_source in (None, True, False):
                flags = {"is_target": is_target, "is_source": is_source}
                actual = graph.get_vertex_edges(vertex_id, **flags)
                expected = _full_scan(graph, vertex_id, **flags)
                # Edge.__eq__ ignores identity, so compare the objects themselves.
                assert [id(edge) for edge in actual] == [id(edge) for edge in expected], (vertex_id, flags)


@pytest.fixture
def graph() -> Graph:
    graph = _chain()
    _assert_matches_full_scan(graph)  # Also fills the index, so each test starts from a warm one.
    return graph


def _count_endpoint_reads(monkeypatch, graph: Graph) -> int:
    """Count edge visits while reading ``Vertex.edges`` once for every vertex."""
    reads = 0

    def counting_getattribute(edge, name):
        nonlocal reads
        if name == "source_id":
            reads += 1
        return object.__getattribute__(edge, name)

    with monkeypatch.context() as patch:
        patch.setattr(Edge, "__getattribute__", counting_getattribute, raising=False)
        for vertex in graph.vertices:
            assert vertex.edges
    return reads


def test_reads_visit_only_the_edges_of_the_vertex(monkeypatch):
    for length in (5, 20):
        graph = _chain(length)
        _assert_matches_full_scan(graph)
        # Every edge belongs to two vertices. A full scan would visit V * E of them.
        assert _count_endpoint_reads(monkeypatch, graph) == 2 * len(graph.edges)


def test_returned_lists_are_independent(graph):
    edges = graph.get_vertex("t0").edges
    edges.clear()
    graph.get_vertex("t0").edges.append(graph.edges[-1])

    assert len(graph.get_vertex("t0").edges) == 2
    _assert_matches_full_scan(graph)


def test_unknown_vertex_has_no_edges(graph):
    assert graph.get_vertex_edges("unknown") == []


def _failing_extend(edges):
    def broken():
        yield edges[0]
        raise RuntimeError

    with pytest.raises(RuntimeError):
        edges.extend(broken())


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda edges: edges.append(edges[0]), id="append"),
        pytest.param(lambda edges: edges.extend([edges[1], edges[0]]), id="extend"),
        pytest.param(_failing_extend, id="extend-that-raises"),
        pytest.param(lambda edges: edges.insert(0, edges[-1]), id="insert"),
        pytest.param(lambda edges: edges.remove(edges[1]), id="remove"),
        pytest.param(lambda edges: edges.pop(), id="pop"),
        pytest.param(lambda edges: edges.clear(), id="clear"),
        pytest.param(lambda edges: edges.reverse(), id="reverse"),
        pytest.param(lambda edges: edges.sort(key=lambda edge: edge.target_id), id="sort"),
        pytest.param(lambda edges: edges.__setitem__(0, edges[-1]), id="setitem"),
        pytest.param(lambda edges: edges.__setitem__(slice(0, 2), edges[2:4]), id="setitem-slice"),
        pytest.param(lambda edges: edges.__delitem__(0), id="delitem"),
        pytest.param(lambda edges: edges.__iadd__([edges[0]]), id="iadd"),
        pytest.param(lambda edges: edges.__imul__(2), id="imul"),
    ],
)
def test_in_place_mutation_refreshes_the_index(graph, mutate):
    before = list(map(id, graph.edges))
    mutate(graph.edges)
    assert list(map(id, graph.edges)) != before
    _assert_matches_full_scan(graph)


def test_every_list_mutator_is_tracked():
    read_only = {
        "__add__", "__class_getitem__", "__contains__", "__doc__", "__eq__", "__ge__", "__getattribute__",
        "__getitem__", "__gt__", "__hash__", "__iter__", "__le__", "__len__", "__lt__", "__mul__", "__ne__",
        "__new__", "__repr__", "__reversed__", "__rmul__", "__sizeof__", "copy", "count", "index",
    }  # fmt: skip
    assert set(vars(list)) - read_only <= set(vars(EdgeList))


def test_augmented_assignment_keeps_the_same_container(graph):
    edges = graph.edges
    graph.edges += [graph.edges[0]]
    assert graph.edges is edges
    _assert_matches_full_scan(graph)


def test_assigning_edges_refreshes_the_index(graph):
    graph.edges = list(reversed(graph.edges))[1:]
    _assert_matches_full_scan(graph)
    graph.edges = []
    _assert_matches_full_scan(graph)


@pytest.mark.parametrize("endpoint", ["source_id", "target_id"])
def test_rebinding_an_endpoint_refreshes_the_index(graph, endpoint):
    edge = next(edge for edge in graph.edges if edge.source_id == "t0")  # t0 -> t1
    previous = getattr(edge, endpoint)
    setattr(edge, endpoint, "out")
    assert any(found is edge for found in graph.get_vertex_edges("out"))
    assert not any(found is edge for found in graph.get_vertex_edges(previous))
    _assert_matches_full_scan(graph)


def test_self_loop_is_returned_once(graph):
    edge = graph.edges[0]
    edge.source_id = edge.target_id
    assert sum(found is edge for found in graph.get_vertex_edges(edge.target_id)) == 1
    _assert_matches_full_scan(graph)


def test_building_or_changing_other_attributes_keeps_the_index(graph):
    revision = Edge.endpoint_revision
    edge = graph.edges[0]
    edge.target_id = edge.target_id + ""
    edge.is_fulfilled = True
    copy.copy(edge)
    _chain()
    assert Edge.endpoint_revision is revision


def test_rebuilding_the_graph_refreshes_the_index(graph):
    before = graph.edges[0]
    graph.initialize()
    assert graph.edges[0] is not before
    _assert_matches_full_scan(graph)
    graph.prepare()
    _assert_matches_full_scan(graph)


def test_vertex_changes_refresh_the_index(graph):
    vertex = graph.get_vertex("t1")
    graph.remove_vertex("t1")
    assert graph.get_vertex_edges("t1") == []
    _assert_matches_full_scan(graph)

    vertex.graph = _chain()  # add_vertex copies the edges the vertex has in its own graph.
    graph.add_vertex(vertex)
    assert len(graph.get_vertex_edges("t1")) == 2
    _assert_matches_full_scan(graph)

    graph.update_edges_from_vertex(_chain().get_vertex("t0"))
    _assert_matches_full_scan(graph)


def test_update_from_another_graph_refreshes_the_index(graph):
    graph.update(_chain(2))
    assert graph.get_vertex_edges("t2") == []
    _assert_matches_full_scan(graph)


def test_pickle_round_trip(graph):
    state = graph.__getstate__()
    assert type(state["edges"]) is list
    assert "_edge_index" not in state

    restored = pickle.loads(pickle.dumps(graph))  # noqa: S301
    assert len(restored.edges) == len(graph.edges)
    assert not {id(edge) for edge in restored.edges} & {id(edge) for edge in graph.edges}
    _assert_matches_full_scan(restored)
    restored.edges.pop()
    _assert_matches_full_scan(restored)
    _assert_matches_full_scan(graph)


@pytest.mark.parametrize("make_copy", [copy.deepcopy, lambda graph: graph.copy_for_run(user_id=None)])
def test_copies_do_not_share_the_index(graph, make_copy):
    copied = make_copy(graph)
    _assert_matches_full_scan(copied)
    copied.edges.pop()
    _assert_matches_full_scan(copied)
    _assert_matches_full_scan(graph)
    assert len(graph.edges) == len(copied.edges) + 1


async def test_subgraph_has_its_own_index(graph):
    async with graph.create_subgraph({"t0", "t1"}) as subgraph:
        subgraph.prepare()
        assert len(subgraph.edges) == 1
        _assert_matches_full_scan(subgraph)
    _assert_matches_full_scan(graph)
