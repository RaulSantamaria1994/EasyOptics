from pdfminer.layout import LAParams, LTComponent, LTTextBoxHorizontal, LTTextGroup

from easyoptics.infrastructure.pdf_layout import DeterministicPage

# Three equal boxes in an L-shape: top-left, top-right and bottom-left.
# The top-left box is equally distant from the other two, so grouping ties.
POSITIONS = [(0, 20), (20, 20), (0, 0)]


def _leaves(obj: LTComponent) -> list[LTComponent]:
    if isinstance(obj, LTTextGroup):
        return [leaf for child in obj for leaf in _leaves(child)]
    return [obj]


def _reading_order(address_order: list[int]) -> list[tuple[float, float]]:
    """Lay out the same boxes; `address_order` permutes only their id() values."""
    laparams = LAParams()
    boxes = sorted((LTTextBoxHorizontal() for _ in POSITIONS), key=id)
    placed = [boxes[k] for k in address_order]
    for (x, y), box in zip(POSITIONS, placed, strict=True):
        box.set_bbox((x, y, x + 10, y + 10))
    [group] = DeterministicPage(1, (0, 0, 100, 100)).group_textboxes(laparams, placed)
    group.analyze(laparams)
    return [(leaf.x0, leaf.y0) for leaf in _leaves(group)]


def test_tied_boxes_are_grouped_the_same_whatever_their_addresses() -> None:
    orders = {
        tuple(_reading_order(order))
        for order in ([0, 1, 2], [0, 2, 1], [1, 0, 2], [2, 1, 0])
    }

    assert orders == {((0, 20), (20, 20), (0, 0))}
