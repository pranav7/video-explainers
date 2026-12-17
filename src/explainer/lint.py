"""Layout check: finds problems in the frame after each animation.

It looks for:

- objects that run past the edge of the frame,
- text on top of text,
- text that straddles the edge of a box (text wholly inside a box is a label),
- arrows that cross text, or run through a labelled box that they do not start or end at,
- text too small to read,
- code that shares the screen with labelled boxes or arrows,
- too many separate labelled boxes on screen (checked at the end of each line),
- content that fills only a small part of the frame (checked at the end of each line).

Set `m.lint_ok = True` on a mobject to leave it out of the check.
"""

from __future__ import annotations

import re

from manim import (
    DL,
    UR,
    ComplexPlane,
    DecimalNumber,
    FullScreenRectangle,
    Line,
    MarkupText,
    NumberLine,
    NumberPlane,
    Paragraph,
    SingleStringMathTex,
    SurroundingRectangle,
    Text,
    ThreeDScene,
    TipableVMobject,
    VMobject,
    config,
)
from manim.mobject.types.image_mobject import AbstractImageMobject

MIN_FONT_SIZE = 20  # font_size as seen on screen, after scaling and camera zoom
MAX_BOXES = 7  # separate labelled boxes on screen at the end of a line
MIN_SPAN = 0.4  # share of the frame's width or height that the content of a line must span

TEXT_TYPES = (Text, MarkupText, Paragraph, SingleStringMathTex, DecimalNumber)
# Drawn larger than the frame on purpose.
BACKDROP_TYPES = (NumberPlane, ComplexPlane, FullScreenRectangle)


def short(text: str, n: int = 40) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def texts_in(mobject) -> list:
    """Text-like mobjects inside `mobject`, without descending into them."""
    if isinstance(mobject, TEXT_TYPES):
        return [mobject]
    return [t for sub in mobject.submobjects for t in texts_in(sub)]


def shapes_in(mobject) -> list:
    """Closed or filled shapes inside `mobject`: boxes, circles, cells. Not text, lines or arrows."""
    # Highlights and background rectangles sit around or behind text on purpose.
    if isinstance(mobject, TEXT_TYPES + (Line, SurroundingRectangle)):
        return []
    own = isinstance(mobject, VMobject) and len(mobject.points) and (mobject.is_closed() or mobject.get_fill_opacity() > 0.05)
    return [mobject] * bool(own) + [s for sub in mobject.submobjects for s in shapes_in(sub)]


def describe(mobject) -> str:
    texts = texts_in(mobject)
    if texts:
        t = texts[0]
        words = getattr(t, "original_text", None) or getattr(t, "tex_string", None) or getattr(t, "text", "")
        words = re.sub(r"<[^>]+>", "", words)  # MarkupText
        if words:
            return f'{type(mobject).__name__} "{short(" ".join(words.split()), 30)}"'
    x, y, _ = mobject.get_center()
    return f"{type(mobject).__name__} at ({x:.1f}, {y:.1f})"


def visible(mobject) -> bool:
    for m in mobject.get_family():
        if isinstance(m, VMobject):
            if len(m.points) and (m.get_fill_opacity() > 0.05 or (m.get_stroke_opacity() > 0.05 and m.get_stroke_width() > 0)):
                return True
        elif isinstance(m, AbstractImageMobject):
            return True
        # Anything else draws nothing: a ValueTracker, or the empty Mobject that Scene.wait() adds.
    return False


def _box(mobject) -> tuple[float, float, float, float]:
    (x0, y0, _), (x1, y1, _) = mobject.get_corner(DL), mobject.get_corner(UR)
    return x0, y0, x1, y1


def _area(b) -> float:
    return max(b[2] - b[0], 0) * max(b[3] - b[1], 0)


def _intersection(a, b) -> tuple[float, float, float, float]:
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])


def _inside(a, b) -> bool:
    return _area(_intersection(a, b)) >= 0.9 * (_area(a) or 1)


def _grow(b, d: float) -> tuple[float, float, float, float]:
    return b[0] - d, b[1] - d, b[2] + d, b[3] + d


def _holds(b, point) -> bool:
    return b[0] < point[0] < b[2] and b[1] < point[1] < b[3]


def code_in(mobjects) -> list:
    """The visible parts of code() windows: each frame and each line."""
    return [p for m in mobjects for p in m.get_family() if getattr(p, "is_code", False) and visible(p)]


def labelled_boxes(mobjects) -> list[tuple]:
    """(box, text) for each visible shape that holds text, with the first text in it. Not code windows."""
    code = {id(p) for part in code_in(mobjects) for p in part.get_family()}
    texts = [(t, _box(t)) for m in mobjects for t in texts_in(m) if id(t) not in code and visible(t)]
    shapes = [_box(s) for m in mobjects for s in shapes_in(m) if id(s) not in code and visible(s)]
    held = [(box, next((t for t, b in texts if _inside(b, box)), None)) for box in shapes]
    return [(box, t) for box, t in held if t is not None]


def separate(boxes) -> list:
    """Merge boxes that touch or overlap: a card with a tag inside it is one, and so is a table."""
    merged = []
    for b in boxes:
        near = [m for m in merged if _area(_intersection(_grow(b, 0.02), m))]
        merged = [m for m in merged if m not in near]
        merged.append((min(m[0] for m in near + [b]), min(m[1] for m in near + [b]),
                       max(m[2] for m in near + [b]), max(m[3] for m in near + [b])))
    return merged


class Lint:
    """Collects layout warnings for one scene. Each problem is reported once."""

    def __init__(self, scene):
        self.scene = scene
        self.seen: set[tuple] = set()
        self.lines: list[str] = []

    def warn(self, key: tuple, message: str) -> None:
        if key in self.seen:
            return
        self.seen.add(key)
        where = f"{type(self.scene).__name__} {self.scene.renderer.time:5.1f}s"
        line = getattr(self.scene, "_line", None)
        if line is not None:
            where += f' "{short(line.text)}"'
        self.lines.append(f"{where}: {message}")

    def frame(self):
        """The visible area as (x0, y0, x1, y1), and the camera zoom (2 = twice as close)."""
        camera = self.scene.camera
        if hasattr(camera, "frame"):
            f = camera.frame
            (cx, cy, _), w, h = f.get_center(), f.width, f.height
        else:
            cx = cy = 0.0
            w, h = config.frame_width, config.frame_height
        return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), config.frame_width / w

    def check(self) -> None:
        if isinstance(self.scene, ThreeDScene):
            return
        frame, zoom = self.frame()
        shown = [m for m in self.scene.mobjects if visible(m) and not getattr(m, "lint_ok", False)]
        layout = [m for m in shown if not isinstance(m, BACKDROP_TYPES)]

        # Zoomed in, the parts left outside the frame are outside on purpose.
        if zoom <= 1.05:
            for m in layout:
                b = _box(m)
                over = max(frame[0] - b[0], frame[1] - b[1], b[2] - frame[2], b[3] - frame[3])
                if over > 0.05:
                    self.warn(("frame", id(m)), f"{describe(m)} runs {over:.2f} units past the frame edge")

        texts = [t for m in shown for t in texts_in(m) if visible(t) and not getattr(t, "lint_ok", False)]
        for t in texts:
            size = getattr(t, "font_size", None)
            if size and size * zoom < MIN_FONT_SIZE:
                self.warn(("small", id(t)), f"{describe(t)} is font size {size * zoom:.1f} on screen; use {MIN_FONT_SIZE} or more")

        boxes = [(t, _box(t)) for t in texts]
        for i, (a, ba) in enumerate(boxes):
            for b, bb in boxes[i + 1 :]:
                smaller = min(_area(ba), _area(bb))
                if smaller and _area(_intersection(ba, bb)) > 0.2 * smaller:
                    self.warn(("overlap", id(a), id(b)), f"{describe(a)} overlaps {describe(b)}")

        for m in layout:
            for shape in shapes_in(m):
                if not visible(shape):
                    continue
                bs = _box(shape)
                for t, bt in boxes:
                    share = _area(_intersection(bs, bt)) / (_area(bt) or 1)
                    if 0.1 < share < 0.9:
                        self.warn(("covered", id(t), id(m)), f"{describe(t)} is partly covered by {describe(m)}")

        labelled = labelled_boxes(layout)
        # Every connector with a tip: arrows, curved and dashed arrows, elbows.
        arrows = [a for m in shown for a in m.get_family()
                  if isinstance(a, TipableVMobject) and a.has_tip() and visible(a)]
        for arrow in arrows:
            if len(arrow.points):
                samples = [arrow.point_from_proportion(k / 50) for k in range(1, 50)]
            else:  # a dashed line keeps its points in its dashes
                start, end = arrow.get_start(), arrow.get_end()
                samples = [start + (end - start) * k / 50 for k in range(1, 50)]
            for t, (x0, y0, x1, y1) in boxes:
                # Shrink the box so an arrow that only touches a label's edge passes.
                dx, dy = (x1 - x0) * 0.15, (y1 - y0) * 0.15
                if any(x0 + dx < x < x1 - dx and y0 + dy < y < y1 - dy for x, y, _ in samples):
                    self.warn(("arrow", id(arrow), id(t)), f"an arrow crosses {describe(t)}")
            if isinstance(arrow, NumberLine):
                continue  # a chart axis
            ends = arrow.get_start(), arrow.get_end()
            for b, t in labelled:
                # An arrow stops a short gap away from the box it points at.
                if any(_holds(_grow(b, 0.3), p) for p in ends):
                    continue
                if any(_holds(_grow(b, -0.05), p) for p in samples):
                    self.warn(("arrow", id(arrow), id(t)),
                              f"an arrow runs through the box of {describe(t)}; move the box or route the arrow around it")

        if code := code_in(layout):
            # A card or a backdrop that holds the code too is not a diagram.
            others = [f"the box of {describe(t)}" for b, t in labelled if not _inside(_box(code[0]), b)]
            others += ["an arrow"] * bool(arrows)
            if others:
                self.warn(("code", id(code[0])),
                          f"code shares the screen with {others[0]}; fade out the diagram and show the code alone")

    def check_line(self) -> None:
        """Check the picture that a line ends on: too many separate boxes, or content that spans
        less than MIN_SPAN of the frame's width and height."""
        if isinstance(self.scene, ThreeDScene):
            return
        frame, _ = self.frame()
        layout = [m for m in self.scene.mobjects
                  if visible(m) and not getattr(m, "lint_ok", False) and not isinstance(m, BACKDROP_TYPES)]
        count = len(separate([b for b, _ in labelled_boxes(layout)]))
        if count > MAX_BOXES:
            self.warn(("crowded", self.scene.renderer.time),
                      f"{count} separate labelled boxes on screen; keep {MAX_BOXES} or fewer, and remove what this line does not need")
        if len(layout) < 2:
            return  # one object alone (a title, a headline number) is a deliberate composition
        boxes = [_box(m) for m in layout]
        w = max(b[2] for b in boxes) - min(b[0] for b in boxes)
        h = max(b[3] for b in boxes) - min(b[1] for b in boxes)
        fw, fh = frame[2] - frame[0], frame[3] - frame[1]
        if w < MIN_SPAN * fw and h < MIN_SPAN * fh:
            self.warn(("span", self.scene.renderer.time),
                      f"content spans only {w / fw:.0%} of the frame width and {h / fh:.0%} of its height; scale it up")
