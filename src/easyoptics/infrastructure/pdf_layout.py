"""Deterministic page layout for `pdfminer.six` (#206).

`LTLayoutContainer.group_textboxes` in pdfminer.six 20260107 breaks ties
between equally distant text boxes by `id(obj)`, a memory address. The same
PDF can then give a different reading order, and so a different text, on
each run (pdfminer/pdfminer.six#1308).

`DeterministicPage` keeps pdfminer's algorithm and only changes the tie
breaker: each box gets its position in the input list and each new group the
next number, as proposed upstream in pdfminer/pdfminer.six#1309. Remove this
module once a released pdfminer.six includes that fix.

`group_textboxes` below is adapted from pdfminer.six
(https://github.com/pdfminer/pdfminer.six), MIT License,
Copyright (c) 2004-2016 Yusuke Shinyama <yusuke at shinyama dot jp>.
"""

import heapq
import itertools
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import cast

from pdfminer.converter import PDFPageAggregator
from pdfminer.layout import (
    LAParams,
    LTComponent,
    LTPage,
    LTTextBox,
    LTTextBoxVertical,
    LTTextGroup,
    LTTextGroupLRTB,
    LTTextGroupTBRL,
)
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage
from pdfminer.utils import Matrix, Plane

_Element = LTTextBox | LTTextGroup


def _distance(obj1: LTComponent, obj2: LTComponent) -> float:
    """Area of the bounding rectangle of both objects, less their own areas."""
    x0 = min(obj1.x0, obj2.x0)
    y0 = min(obj1.y0, obj2.y0)
    x1 = max(obj1.x1, obj2.x1)
    y1 = max(obj1.y1, obj2.y1)
    return (x1 - x0) * (y1 - y0) - obj1.width * obj1.height - obj2.width * obj2.height


class DeterministicPage(LTPage):
    """An `LTPage` whose text boxes are grouped in the same order on every run."""

    def group_textboxes(
        self,
        laparams: LAParams,
        boxes: Sequence[LTTextBox],
    ) -> list[LTTextGroup]:
        """Group text boxes as pdfminer does, breaking ties by creation order."""
        plane: Plane[_Element] = Plane(self.bbox)
        numbers = itertools.count()
        box_numbers = [next(numbers) for _ in boxes]

        def others_between(obj1: _Element, obj2: _Element) -> bool:
            x0 = min(obj1.x0, obj2.x0)
            y0 = min(obj1.y0, obj2.y0)
            x1 = max(obj1.x1, obj2.x1)
            y1 = max(obj1.y1, obj2.y1)
            found = set(plane.find((x0, y0, x1, y1)))
            return bool(found.difference((obj1, obj2)))

        dists: list[tuple[bool, float, int, int, _Element, _Element]] = []
        for i, box1 in enumerate(boxes):
            for j in range(i + 1, len(boxes)):
                box2 = boxes[j]
                dists.append(
                    (
                        False,
                        _distance(box1, box2),
                        box_numbers[i],
                        box_numbers[j],
                        box1,
                        box2,
                    )
                )
        heapq.heapify(dists)

        plane.extend(boxes)
        number_of: dict[_Element, int] = dict(zip(boxes, box_numbers, strict=True))
        done: set[int] = set()
        while dists:
            skip_check, dist, n1, n2, obj1, obj2 = heapq.heappop(dists)
            if n1 in done or n2 in done:
                continue
            if not skip_check and others_between(obj1, obj2):
                heapq.heappush(dists, (True, dist, n1, n2, obj1, obj2))
                continue
            group: LTTextGroup
            if isinstance(obj1, (LTTextBoxVertical, LTTextGroupTBRL)) or isinstance(
                obj2, (LTTextBoxVertical, LTTextGroupTBRL)
            ):
                group = LTTextGroupTBRL([obj1, obj2])
            else:
                group = LTTextGroupLRTB([obj1, obj2])
            plane.remove(obj1)
            plane.remove(obj2)
            done.update((n1, n2))
            group_number = next(numbers)
            number_of[group] = group_number
            for other in plane:
                heapq.heappush(
                    dists,
                    (
                        False,
                        _distance(group, other),
                        group_number,
                        number_of[other],
                        group,
                        other,
                    ),
                )
            plane.add(group)
        return [cast(LTTextGroup, group) for group in plane]


class _DeterministicAggregator(PDFPageAggregator):
    """A page aggregator that lays out each page as a `DeterministicPage`."""

    def begin_page(self, page: PDFPage, ctm: Matrix) -> None:
        super().begin_page(page, ctm)
        self.cur_item = DeterministicPage(self.pageno, self.cur_item.bbox)


def extract_pages(path: Path, laparams: LAParams) -> Iterator[LTPage]:
    """Yield the laid-out pages of `path`, like `pdfminer.high_level.extract_pages`."""
    with path.open("rb") as file:
        resources = PDFResourceManager(caching=True)
        device = _DeterministicAggregator(resources, laparams=laparams)
        interpreter = PDFPageInterpreter(resources, device)
        for page in PDFPage.get_pages(file, caching=True):
            interpreter.process_page(page)
            yield device.get_result()
