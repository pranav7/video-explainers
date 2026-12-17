from explainer.kit import *


def check(*mobjects, zoom=1.0, line=False):
    scene = ExplainerScene()
    scene.setup()
    scene.camera.frame.scale(1 / zoom)
    scene.add(*mobjects)
    scene._lint.check_line() if line else scene._lint.check()
    return "\n".join(scene._lint.lines)


def test_clean_layout_has_no_warnings():
    a, b = box("Planner", ORANGE).shift(LEFT * 3), box("Index", BLUE_C).shift(RIGHT * 3)
    arrow = connect(a, b)
    assert check(a, b, arrow, arrow_label(arrow, "searches"), table([["A", "B"], ["1", "2"]], BLUE_C).shift(DOWN * 2)) == ""


def test_off_frame():
    assert "past the frame edge" in check(label("far away").move_to(RIGHT * 8))


def test_zoomed_in_allows_off_frame():
    assert check(label("far away").move_to(RIGHT * 5), zoom=2) == ""


def test_text_on_text():
    a = label("overlap one")
    assert "overlaps" in check(a, label("overlap two").move_to(a).shift(RIGHT * 0.3))


def test_small_text():
    assert "font size 12" in check(label("tiny", 12))


def test_small_after_zoom_out():
    assert "font size" in check(label("fine at normal zoom", 24), zoom=0.5)


def test_arrow_through_text():
    assert "an arrow crosses" in check(Arrow(LEFT * 3, RIGHT * 3), label("in the way"))


def test_text_straddling_a_box():
    frame = Rectangle(width=2, height=1)
    assert "partly covered" in check(frame, label("half in").move_to(frame.get_right()))


def test_lint_ok_skips():
    far = label("far away").move_to(RIGHT * 8)
    far.lint_ok = True
    assert check(far) == ""


def test_highlight_around_part_of_an_equation_is_fine():
    eq = MathTex("a^2", "+", "b^2")
    assert check(eq, highlight(eq[0])) == ""


def test_small_content():
    assert "spans only" in check(box("a", SKY), box("b", MINT).shift(RIGHT), line=True)


def test_large_content_and_a_lone_object_pass():
    assert check(box("a", SKY).shift(LEFT * 4), box("b", MINT).shift(RIGHT * 4), line=True) == ""
    assert check(label("?", 96), line=True) == ""


def test_wait_placeholder_is_not_visible():
    from explainer.lint import visible

    assert not visible(Mobject())


def test_value_tracker_is_not_visible():
    from explainer.lint import visible

    assert not visible(ValueTracker(250))


def test_dashed_curved_and_elbow_arrows_through_text():
    words = label("in the way")
    assert "an arrow crosses" in check(connect(LEFT * 3, RIGHT * 3, dashed=True), words)
    a, b = Square(0.5).shift(LEFT * 3 + UP * 0.4), Square(0.5).shift(RIGHT * 3 + DOWN * 0.4)
    assert "an arrow crosses" in check(a, b, elbow(a, b), label("x" * 12).move_to(ORIGIN))


def test_one_headline_object_passes_span():
    assert check(stat(42, "agreed"), line=True) == ""


def test_arrow_through_the_corner_of_a_box():
    a, b = box("Sync", MINT).move_to([-3, -3, 0]), box("Reader", SKY).move_to([3, 3, 0])
    between = box("Database", VIOLET, width=3).move_to([1.2, -0.3, 0])
    assert 'runs through the box of Text "Database"' in check(a, b, between, connect(a, b))


def test_arrow_past_or_between_boxes_is_fine():
    a, b = box("Sync", MINT).shift(LEFT * 4), box("Reader", SKY).shift(RIGHT * 4)
    above = box("Database", VIOLET).shift(UP * 1.5)
    assert check(a, b, above, connect(a, b), connect(a, above), elbow(b, above)) == ""


def test_arrow_inside_a_frame_or_through_an_unlabelled_shape_is_fine():
    frame = Rectangle(width=12, height=5)
    name = label("One machine").move_to(UP * 2)
    a, b = box("App", SKY).shift(LEFT * 4), box("Disk", MINT).shift(RIGHT * 4)
    assert check(frame, name, a, b, Square(1), connect(a, b)) == ""


def test_number_line_and_axes_through_a_box_are_fine():
    card = Rectangle(width=3, height=2)
    words = label("peak").move_to(UP * 0.7)
    assert "runs through" in check(Arrow(LEFT * 5, RIGHT * 5), card, words)
    assert "runs through" not in check(NumberLine([0, 10, 1], length=10, include_tip=True), card, words)
    assert "runs through" not in check(Axes([0, 10], [-3, 3], x_length=10, y_length=6, tips=True), card, words)


SOURCE = "lo = mid + 1\nhi = mid - 1"


def test_code_beside_a_diagram():
    c = code(SOURCE).shift(RIGHT * 3)
    assert "code shares the screen with the box" in check(c, box("Database", SKY).shift(LEFT * 4))
    assert "code shares the screen with an arrow" in check(c, Arrow(LEFT * 6, LEFT * 2))


def test_edited_code_beside_a_diagram():
    new, _ = code_edit(code(SOURCE), "lo = mid + 2")
    assert "code shares the screen" in check(new[0], *new[1], box("Database", SKY).shift(LEFT * 5))


def test_code_with_heading_caption_and_highlight_is_fine():
    c = code(SOURCE, heading="search.py")
    caption = label("simplified").next_to(c, DOWN)
    assert check(c, title("The loop"), caption, code_line(c, 1), highlight(c[1][0])) == ""
    assert check(Rectangle(width=12, height=5), c, caption) == ""


def grid_of_boxes(n):
    return VGroup(*[box(f"Step {i}", SKY) for i in range(n)]).arrange_in_grid(cols=4, buff=0.6)


def test_too_many_boxes():
    assert "8 separate labelled boxes" in check(grid_of_boxes(8), line=True)


def test_seven_boxes_a_table_or_tags_in_a_card_pass():
    assert check(grid_of_boxes(7), line=True) == ""
    assert "labelled boxes" not in check(table([[f"r{r}c{c}" for c in range(5)] for r in range(5)], SKY), line=True)
    assert check(Rectangle(width=12, height=5), grid_of_boxes(8), line=True) == ""
