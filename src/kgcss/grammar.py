# License: BSD-3-Clause Copyright: 2026, Kovid Goyal <kovid at kovidgoyal.net>

"""Value grammar: whether a value is valid for a property.

This is not a validator for all of CSS. It knows the value types and the properties that e-books
use, and every property that css_parser's profiles knew: CSS 2.1, and the properties of CSS3
Backgrounds and Borders, Basic UI, Color, Fonts, Paged Media and Text. Values follow the current
specifications, such as CSS Values 4 units and math functions and CSS Color 4 colors. matches()
says whether a value is valid for one of them, and None for a property it does not know. The
shorthands that kgcss.shorthands expands are valid when they can be expanded.

>>> matches('border-top-style', 'solid'), matches('border-top-width', 'solid')
(True, False)
>>> matches('list-style-type', 'upper-roman'), matches('list-style-position', 'upper-roman')
(True, False)
>>> matches('margin-left', '-2.5em'), matches('padding-left', '-2.5em')
(True, False)
>>> matches('color', 'red'), matches('display', 'flex'), matches('text-align', 'middle')
(True, True, False)
>>> matches('margin', '1px 2px'), matches('margin', '1px 2px 3px 4px 5px')
(True, False)
>>> matches('transform', 'none') is None
True
>>> is_color('#abcd'), is_color('inherit')
(True, False)
"""

import math
from collections.abc import Callable, Iterable, Iterator, Sequence
from functools import lru_cache
from typing import Final

from kgcss.colors import parse_rgba
from kgcss.cssom.values import (
    Component,
    Dimension,
    Function,
    Hash,
    Ident,
    Number,
    Operator,
    Percentage,
    PropertyValue,
    Separator,
    SimpleBlock,
    String,
    UnicodeRange,
    Url,
    parse_value,
)

__all__ = ['CSS_WIDE_KEYWORDS', 'PROPERTIES', 'is_color', 'matches']

type Check = Callable[[Component], bool]

CSS_WIDE_KEYWORDS: Final = frozenset(('inherit', 'initial', 'unset', 'revert', 'revert-layer'))
"""The CSS-wide keywords, in lower case. Any property can have one of them as its whole value."""
LENGTH_UNITS: Final = frozenset(
    (
        'em', 'rem', 'ex', 'rex', 'cap', 'rcap', 'ch', 'rch', 'ic', 'ric', 'lh', 'rlh',
        'vw', 'vh', 'vi', 'vb', 'vmin', 'vmax', 'svw', 'svh', 'svi', 'svb', 'svmin', 'svmax',
        'lvw', 'lvh', 'lvi', 'lvb', 'lvmin', 'lvmax', 'dvw', 'dvh', 'dvi', 'dvb', 'dvmin', 'dvmax',
        'cqw', 'cqh', 'cqi', 'cqb', 'cqmin', 'cqmax', 'cm', 'mm', 'q', 'in', 'pt', 'pc', 'px',
    )
)  # fmt: skip
ANGLE_UNITS: Final = frozenset(('deg', 'grad', 'rad', 'turn'))
TIME_UNITS: Final = frozenset(('s', 'ms'))
FREQUENCY_UNITS: Final = frozenset(('hz', 'khz'))
# Math functions give a number, length, percentage or angle, depending on what is inside: see math_type()
MATH_FUNCTIONS: Final = frozenset(
    (
        'calc', '-webkit-calc', '-moz-calc', 'min', 'max', 'clamp', 'round', 'mod', 'rem', 'abs', 'sign',
        'sin', 'cos', 'tan', 'asin', 'acos', 'atan', 'atan2', 'pow', 'sqrt', 'hypot', 'log', 'exp',
    )
)  # fmt: skip
IMAGE_FUNCTIONS: Final = frozenset(
    (
        'linear-gradient', 'radial-gradient', 'conic-gradient', 'repeating-linear-gradient',
        'repeating-radial-gradient', 'repeating-conic-gradient', '-webkit-linear-gradient',
        '-webkit-radial-gradient', '-webkit-repeating-linear-gradient', '-webkit-repeating-radial-gradient',
        '-webkit-gradient', 'image-set', '-webkit-image-set', 'image', 'cross-fade', '-webkit-cross-fade',
        'element', '-moz-element', 'paint',
    )
)  # fmt: skip
# <system-color>, which are colors though parse_rgba() cannot give their RGB: they depend on the system
SYSTEM_COLORS: Final = frozenset(
    (
        'accentcolor', 'accentcolortext', 'activetext', 'buttonborder', 'buttonface', 'buttontext', 'canvas',
        'canvastext', 'field', 'fieldtext', 'graytext', 'highlight', 'highlighttext', 'linktext', 'mark',
        'marktext', 'selecteditem', 'selecteditemtext', 'visitedtext',
        # Deprecated, but still valid
        'activeborder', 'activecaption', 'appworkspace', 'background', 'buttonhighlight', 'buttonshadow',
        'captiontext', 'inactiveborder', 'inactivecaption', 'inactivecaptiontext', 'infobackground', 'infotext',
        'menu', 'menutext', 'scrollbar', 'threeddarkshadow', 'threedface', 'threedhighlight',
        'threedlightshadow', 'threedshadow', 'window', 'windowframe', 'windowtext',
    )
)  # fmt: skip
LINE_STYLES: Final = frozenset(
    ('none', 'hidden', 'dotted', 'dashed', 'solid', 'double', 'groove', 'ridge', 'inset', 'outset')
)
LINE_WIDTHS: Final = frozenset(('thin', 'medium', 'thick'))
# Words that cannot be a counter style name in list-style-type: they would make list-style ambiguous
NOT_COUNTER_STYLES: Final = CSS_WIDE_KEYWORDS | {'none', 'inside', 'outside', 'default'}
FONT_STYLES: Final = frozenset(('normal', 'italic', 'left', 'right', 'oblique'))
FONT_VARIANTS: Final = frozenset(('normal', 'none', 'small-caps', 'all-small-caps', 'petite-caps',
                                  'all-petite-caps', 'unicase', 'titling-caps'))  # fmt: skip
FONT_WEIGHTS: Final = frozenset(('normal', 'bold', 'bolder', 'lighter'))
FONT_STRETCHES: Final = frozenset(
    (
        'normal', 'ultra-condensed', 'extra-condensed', 'condensed', 'semi-condensed', 'semi-expanded', 'expanded',
        'extra-expanded', 'ultra-expanded',
    )
)  # fmt: skip
FONT_SIZES: Final = frozenset(
    ('xx-small', 'x-small', 'small', 'medium', 'large', 'x-large', 'xx-large', 'xxx-large', 'larger', 'smaller')
)


def keyword(c: Component) -> str | None:
    return c.value.lower() if isinstance(c, Ident) and c.value.isascii() else None


def is_math(c: Component) -> bool:
    return isinstance(c, Function) and c.name.lower() in MATH_FUNCTIONS


# Math functions whose result is a number or an angle whatever their arguments are
NUMBER_RESULT_FUNCTIONS: Final = frozenset(('sign', 'sin', 'cos', 'tan', 'pow', 'sqrt', 'log', 'exp'))
ANGLE_RESULT_FUNCTIONS: Final = frozenset(('asin', 'acos', 'atan', 'atan2'))
# The constants that a math function can use, which are numbers, and the rounding strategies of round()
MATH_IDENTS: Final = frozenset(('e', 'pi', 'infinity', '-infinity', 'nan', 'nearest', 'up', 'down', 'to-zero'))


def math_type(c: Component) -> str | None:
    """The type of the result of a math function: 'number', 'length', 'percentage', 'length-percentage',
    'angle', 'time' or 'frequency'. None if c is not a math function, or its arguments mix types that
    cannot be combined or use something else, such as var(), whose type is not known before computing.
    Products and quotients are taken to have the type of their dimensioned operand: calc(2px / 1px) gives
    'length', not 'number'."""
    if not isinstance(c, Function):
        return None
    name = c.name.lower()
    if name not in MATH_FUNCTIONS:
        return None
    kinds: set[str] = set()
    if not collect_math_kinds(c.arguments, kinds):
        return None
    if name in NUMBER_RESULT_FUNCTIONS:
        return 'number'
    if name in ANGLE_RESULT_FUNCTIONS:
        return 'angle'
    if not kinds:
        return 'number'
    if kinds == {'length', 'percentage'}:
        return 'length-percentage'
    return next(iter(kinds)) if len(kinds) == 1 else None


def collect_math_kinds(items: Sequence[Component], kinds: set[str]) -> bool:
    for c in items:
        match c:
            case Number() | Operator() | Separator():
                pass
            case Percentage():
                kinds.add('percentage')
            case Dimension():
                unit = c.unit.lower()
                if unit in LENGTH_UNITS:
                    kinds.add('length')
                elif unit in ANGLE_UNITS:
                    kinds.add('angle')
                elif unit in TIME_UNITS:
                    kinds.add('time')
                elif unit in FREQUENCY_UNITS:
                    kinds.add('frequency')
                else:
                    return False
            case Ident() if keyword(c) in MATH_IDENTS:
                pass
            case Function():
                if (t := math_type(c)) is None:
                    return False
                if t == 'length-percentage':
                    kinds.update(('length', 'percentage'))
                elif t != 'number':
                    kinds.add(t)
            case SimpleBlock() if c.opener == '(':
                if not collect_math_kinds(c.content, kinds):
                    return False
            case _:
                return False
    return True


def is_length(c: Component, non_negative: bool = False) -> bool:
    if isinstance(c, Dimension):
        return c.unit.lower() in LENGTH_UNITS and not (non_negative and c.value < 0)
    if isinstance(c, Number):
        return c.value == 0  # a unitless zero is a length
    return math_type(c) == 'length'


def is_length_percentage(c: Component, non_negative: bool = False) -> bool:
    if isinstance(c, Percentage):
        return not (non_negative and c.value < 0)
    if isinstance(c, Function):
        return math_type(c) in ('length', 'percentage', 'length-percentage')
    return is_length(c, non_negative)


def is_number(c: Component, non_negative: bool = False) -> bool:
    if isinstance(c, Number):
        return not (non_negative and c.value < 0)
    return math_type(c) == 'number'


ANGLE_DEGREES: Final = {'deg': 1.0, 'grad': 0.9, 'rad': 180 / math.pi, 'turn': 360.0}


def is_angle(c: Component, max_degrees: float = math.inf) -> bool:
    """An <angle>, or with max_degrees, an <angle [-max_degrees deg, max_degrees deg]>. A math function is
    not checked against the range: out of range values are clamped when computed."""
    if isinstance(c, Dimension):
        factor = ANGLE_DEGREES.get(c.unit.lower())
        return factor is not None and abs(c.value * factor) <= max_degrees
    return math_type(c) == 'angle'


def is_color_component(c: Component) -> bool:
    if (k := keyword(c)) is not None and k in SYSTEM_COLORS:
        return True
    return isinstance(c, Ident | Hash | Function) and parse_rgba(c.css_text) is not None


def is_image(c: Component) -> bool:
    return isinstance(c, Url) or (isinstance(c, Function) and c.name.lower() in IMAGE_FUNCTIONS)


def one_of(words: frozenset[str]) -> Check:
    def check(c: Component) -> bool:
        return keyword(c) in words

    return check


def either(*checks: Check) -> Check:
    def check(c: Component) -> bool:
        return any(f(c) for f in checks)

    return check


def line_width(c: Component) -> bool:
    return keyword(c) in LINE_WIDTHS or is_length(c, non_negative=True)


def counter_style(c: Component) -> bool:
    """<counter-style> or <string> or none, as list-style-type allows (CSS Lists 3)"""
    if isinstance(c, String) or (isinstance(c, Function) and c.name.lower() == 'symbols'):
        return True
    k = keyword(c)
    if k == 'none':
        return True
    return isinstance(c, Ident) and k not in NOT_COUNTER_STYLES and not c.value.startswith('--')


def font_weight(c: Component) -> bool:
    if keyword(c) in FONT_WEIGHTS:
        return True
    return math_type(c) == 'number' or (isinstance(c, Number) and 1 <= c.value <= 1000)


def font_size(c: Component) -> bool:
    return keyword(c) in FONT_SIZES or keyword(c) == 'math' or is_length_percentage(c, non_negative=True)


def line_height(c: Component) -> bool:
    return keyword(c) == 'normal' or is_number(c, non_negative=True) or is_length_percentage(c, non_negative=True)


def font_stretch(c: Component) -> bool:
    return keyword(c) in FONT_STRETCHES or (isinstance(c, Percentage) and c.value >= 0) or math_type(c) == 'percentage'


def single(check: Check) -> Callable[[Sequence[Component]], bool]:
    def match(items: Sequence[Component]) -> bool:
        return len(items) == 1 and check(items[0])

    return match


def font_style(items: Sequence[Component]) -> bool:
    """normal | italic | left | right | oblique <angle [-90deg,90deg]>? (CSS Fonts 4)"""
    if len(items) == 1:
        return keyword(items[0]) in FONT_STYLES
    return len(items) == 2 and keyword(items[0]) == 'oblique' and is_angle(items[1], 90)


def font_family(items: Sequence[Component]) -> bool:
    """[ <family-name> | <generic-family> ]#: each name is a string, or one or more idents other than the
    CSS-wide keywords and default"""
    names: list[list[Component]] = [[]]
    for c in items:
        if isinstance(c, Separator):
            if c.value != ',':
                return False
            names.append([])
        else:
            names[-1].append(c)
    for name in names:
        if len(name) == 1 and isinstance(name[0], String):
            continue
        if not name or not all(isinstance(c, Ident) and keyword(c) not in NOT_FAMILY_WORDS for c in name):
            return False
    return True


NOT_FAMILY_WORDS: Final = CSS_WIDE_KEYWORDS | {'default'}
EDGES: Final = ('top', 'right', 'bottom', 'left')
# The longhands, and how their whole value is matched. A value is the components of the value, with
# the comma separators kept, for font-family.
LONGHANDS: dict[str, Callable[[Sequence[Component]], bool]] = {
    **{f'margin-{e}': single(either(one_of(frozenset(('auto',))), is_length_percentage)) for e in EDGES},
    **{f'padding-{e}': single(lambda c: is_length_percentage(c, non_negative=True)) for e in EDGES},
    **{f'border-{e}-style': single(one_of(LINE_STYLES)) for e in EDGES},
    **{f'border-{e}-width': single(line_width) for e in EDGES},
    **{f'border-{e}-color': single(is_color_component) for e in EDGES},
    'list-style-type': single(counter_style),
    'list-style-position': single(one_of(frozenset(('inside', 'outside')))),
    'list-style-image': single(either(one_of(frozenset(('none',))), is_image)),
    'font-style': font_style,
    'font-variant': single(one_of(FONT_VARIANTS)),
    'font-weight': single(font_weight),
    'font-stretch': single(font_stretch),
    'font-size': single(font_size),
    'line-height': single(line_height),
    'font-family': font_family,
}
# ---------------------------------------------------------------------------
# The grammars of other properties
# ---------------------------------------------------------------------------
# A Matcher matches part of a value, from position pos of its items, and gives every position where
# that part can end. Alternatives and repetitions keep all of them, so that what follows can backtrack.
# Values are short, and the sets of positions stay small, so this is fast enough, and results are cached.
type Matcher = Callable[[Sequence[Component], int], Iterator[int]]
type WholeMatch = Callable[[Sequence[Component]], bool]


def term(check: Check) -> Matcher:
    """One component that passes check"""

    def match(items: Sequence[Component], pos: int) -> Iterator[int]:
        if pos < len(items) and check(items[pos]):
            yield pos + 1

    return match


def kw(words: str) -> Matcher:
    """One of the space separated keywords in words"""
    return term(one_of(frozenset(words.split())))


def seq(*parts: Matcher) -> Matcher:
    """The parts, one after the other"""

    def match(items: Sequence[Component], pos: int) -> Iterator[int]:
        ends: Iterable[int] = (pos,)
        for part in parts:
            ends = dict.fromkeys(e for start in ends for e in part(items, start))
            if not ends:
                return
        yield from ends

    return match


def alt(*parts: Matcher) -> Matcher:
    """One of the parts (CSS's a | b)"""

    def match(items: Sequence[Component], pos: int) -> Iterator[int]:
        yield from dict.fromkeys(e for part in parts for e in part(items, pos))

    return match


def opt(part: Matcher) -> Matcher:
    """part or nothing (CSS's a?)"""

    def match(items: Sequence[Component], pos: int) -> Iterator[int]:
        yield pos
        yield from part(items, pos)

    return match


def rep(part: Matcher, minimum: int = 1, maximum: float = math.inf, separator: Matcher | None = None) -> Matcher:
    """part repeated, with separator between the repetitions if given (CSS's a{m,n}, a+ and a#)"""

    def match(items: Sequence[Component], pos: int) -> Iterator[int]:
        found: dict[int, None] = {pos: None} if minimum == 0 else {}
        frontier: Iterable[int] = (pos,)
        count = 0
        while frontier and count < maximum:
            count += 1
            ends: dict[int, None] = {}
            for start in frontier:
                starts = separator(items, start) if separator is not None and count > 1 else (start,)
                for s in starts:
                    # Each repetition must use a component, so this ends
                    ends.update((e, None) for e in part(items, s) if e > start)
            if count >= minimum:
                found.update(ends)
            frontier = ends
        yield from found

    return match


def unordered(parts: Sequence[Matcher], required: Sequence[bool]) -> Matcher:
    """The parts in any order, each at most once, at least one of them, and every required one"""
    need = sum(1 << i for i, r in enumerate(required) if r)

    def match(items: Sequence[Component], pos: int) -> Iterator[int]:
        seen: set[tuple[int, int]] = set()
        found: dict[int, None] = {}
        stack = [(pos, 0)]
        while stack:
            state = stack.pop()
            if state in seen:
                continue
            seen.add(state)
            p, used = state
            if used and used & need == need:
                found[p] = None
            for i, part in enumerate(parts):
                if not used & (1 << i):
                    stack.extend((e, used | (1 << i)) for e in part(items, p) if e > p)
        yield from found

    return match


def any_order(*parts: Matcher) -> Matcher:
    """CSS's a || b: one or more of the parts, in any order"""
    return unordered(parts, [False] * len(parts))


def all_order(*parts: Matcher) -> Matcher:
    """CSS's a && b: all the parts, in any order"""
    return unordered(parts, [True] * len(parts))


def whole(m: Matcher) -> WholeMatch:
    """Whether m matches all the items"""

    def check(items: Sequence[Component]) -> bool:
        return any(e == len(items) for e in m(items, 0))

    return check


def separator(value: str) -> Matcher:
    return term(lambda c: isinstance(c, Separator) and c.value == value)


def function(*names: str) -> Check:
    lower = frozenset(names)

    def check(c: Component) -> bool:
        return isinstance(c, Function) and c.name.lower() in lower

    return check


def is_integer(c: Component, minimum: float = -math.inf) -> bool:
    if isinstance(c, Number):
        return isinstance(c.value, int) and c.value >= minimum
    return math_type(c) == 'number'


def is_percentage(c: Component, non_negative: bool = False) -> bool:
    if isinstance(c, Percentage):
        return not (non_negative and c.value < 0)
    return math_type(c) == 'percentage'


def dimension_of(units: frozenset[str], kind: str, non_negative: bool = False) -> Check:
    """A dimension in one of units, or a math function whose result is of kind. As for other types, a math
    function is not checked against the range: out of range values are clamped when computed."""

    def check(c: Component) -> bool:
        if isinstance(c, Dimension):
            return c.unit.lower() in units and not (non_negative and c.value < 0)
        return math_type(c) == kind

    return check


def custom_ident(c: Component, excluded: frozenset[str] = frozenset()) -> bool:
    """A <custom-ident>: an identifier other than a CSS-wide keyword, default, or one of excluded"""
    k = keyword(c)
    return isinstance(c, Ident) and k not in NOT_FAMILY_WORDS and k not in excluded


def counter_function(c: Component) -> bool:
    """counter(<name>, <counter-style>?) or counters(<name>, <string>, <counter-style>?)"""
    if not isinstance(c, Function):
        return False
    args = list(c.arguments.items)
    match c.name.lower():
        case 'counter':
            return whole(seq(term(counter_name), opt(seq(COMMA, term(counter_style)))))(args)
        case 'counters':
            return whole(seq(term(counter_name), COMMA, STRING, opt(seq(COMMA, term(counter_style)))))(args)
    return False


def counter_name(c: Component) -> bool:
    return custom_ident(c, frozenset(('none',)))


def reversed_counter(c: Component) -> bool:
    """reversed(<counter-name>), in counter-reset"""
    if not (isinstance(c, Function) and c.name.lower() == 'reversed'):
        return False
    args = c.arguments.items
    return len(args) == 1 and counter_name(args[0])


def clip_rect(c: Component) -> bool:
    """rect(<top>, <right>, <bottom>, <left>), each a length or auto, with commas or, as CSS 2.1 also
    allows, spaces between them"""
    if not (isinstance(c, Function) and c.name.lower() == 'rect'):
        return False
    edge = alt(LENGTH, kw('auto'))
    args = list(c.arguments.items)
    return whole(seq(edge, COMMA, edge, COMMA, edge, COMMA, edge))(args) or whole(rep(edge, 4, 4))(args)


def is_string(c: Component) -> bool:
    return isinstance(c, String)


COMMA: Final = separator(',')
SLASH: Final = separator('/')
STRING: Final = term(is_string)
URL: Final = term(lambda c: isinstance(c, Url))
COLOR: Final = term(is_color_component)
IMAGE: Final = term(is_image)
LENGTH: Final = term(is_length)
LENGTH_NN: Final = term(lambda c: is_length(c, non_negative=True))
LP: Final = term(is_length_percentage)
LP_NN: Final = term(lambda c: is_length_percentage(c, non_negative=True))
NUMBER: Final = term(is_number)
NUMBER_NN: Final = term(lambda c: is_number(c, non_negative=True))
INTEGER: Final = term(is_integer)
PERCENTAGE: Final = term(is_percentage)
PERCENTAGE_NN: Final = term(lambda c: is_percentage(c, non_negative=True))
ANGLE: Final = term(is_angle)
TIME_NN: Final = term(dimension_of(TIME_UNITS, 'time', non_negative=True))
FREQUENCY: Final = term(dimension_of(FREQUENCY_UNITS, 'frequency', non_negative=True))
COUNTER: Final = term(counter_function)
ATTR: Final = term(function('attr'))
LINE_WIDTH: Final = term(line_width)
CUSTOM_IDENT: Final = term(custom_ident)


def edges_of(m: Matcher) -> Matcher:
    """One to four values, for the edges, as in margin"""
    return rep(m, 1, 4)


# CSS Sizing 3 and 4
def fit_content(c: Component) -> bool:
    """fit-content(<length-percentage [0,inf]>)"""
    if not (isinstance(c, Function) and c.name.lower() == 'fit-content'):
        return False
    args = c.arguments.items
    return len(args) == 1 and is_length_percentage(args[0], non_negative=True)


SIZE_KEYWORDS: Final = alt(kw('min-content max-content fit-content stretch'), term(fit_content))
SIZE: Final = alt(kw('auto'), LP_NN, SIZE_KEYWORDS)
MAX_SIZE: Final = alt(kw('none'), LP_NN, SIZE_KEYWORDS)
# CSS Display 3. The -webkit- values are legacy aliases that the WHATWG Compatibility standard requires
DISPLAY_OUTSIDE: Final = kw('block inline run-in')
DISPLAY: Final = alt(
    any_order(DISPLAY_OUTSIDE, kw('flow flow-root table flex grid ruby math')),
    unordered([DISPLAY_OUTSIDE, kw('flow flow-root'), kw('list-item')], [False, False, True]),
    kw(
        'table-row-group table-header-group table-footer-group table-row table-cell table-column-group table-column'
        ' table-caption ruby-base ruby-text ruby-base-container ruby-text-container contents none inline-block'
        ' inline-table inline-flex inline-grid -webkit-box -webkit-inline-box -webkit-flex -webkit-inline-flex'
    ),
)
OVERFLOW_KEYWORDS: Final = 'visible hidden clip scroll auto overlay'
# CSS Backgrounds 3
BG_IMAGE: Final = alt(kw('none'), IMAGE)
BG_POSITION: Final = alt(
    alt(kw('left center right top bottom'), LP),
    seq(alt(kw('left center right'), LP), alt(kw('top center bottom'), LP)),
    all_order(
        alt(kw('center'), seq(kw('left right'), opt(LP))),
        alt(kw('center'), seq(kw('top bottom'), opt(LP))),
    ),
)
REPEAT_STYLE: Final = alt(kw('repeat-x repeat-y'), rep(kw('repeat space round no-repeat'), 1, 2))
ATTACHMENT: Final = kw('scroll fixed local')
VISUAL_BOX: Final = kw('border-box padding-box content-box')
BG_SIZE: Final = alt(rep(alt(LP_NN, kw('auto')), 1, 2), kw('cover contain'))


def bg_layer(final: bool) -> Matcher:
    parts = [BG_IMAGE, seq(BG_POSITION, opt(seq(SLASH, BG_SIZE))), REPEAT_STYLE, ATTACHMENT, VISUAL_BOX, VISUAL_BOX]
    return unordered(parts + [COLOR] * final, [False] * (len(parts) + final))


SHADOW: Final = unordered(
    [seq(LENGTH, LENGTH, opt(seq(LENGTH_NN, opt(LENGTH)))), COLOR, kw('inset')], [True, False, False]
)
TEXT_SHADOW: Final = unordered([seq(LENGTH, LENGTH, opt(LENGTH_NN)), COLOR], [True, False])
OUTLINE_STYLE: Final = kw('auto none dotted dashed solid double groove ridge inset outset')
OUTLINE_COLOR: Final = alt(kw('auto invert'), COLOR)
CURSOR_KEYWORDS: Final = kw(
    'auto default none context-menu help pointer progress wait cell crosshair text vertical-text alias copy move'
    ' no-drop not-allowed grab grabbing e-resize n-resize ne-resize nw-resize s-resize se-resize sw-resize w-resize'
    ' ew-resize ns-resize nesw-resize nwse-resize col-resize row-resize all-scroll zoom-in zoom-out'
)
CURSOR_IMAGE: Final = alt(URL, term(function('image-set', '-webkit-image-set')))
# CSS Text Decoration 3 and 4
DECORATION_LINE: Final = alt(kw('none'), any_order(*map(kw, ('underline', 'overline', 'line-through', 'blink'))))
DECORATION_STYLE: Final = kw('solid double dotted dashed wavy')
DECORATION_THICKNESS: Final = alt(kw('auto from-font'), LP)
# CSS Lists 3 and CSS Content 3
CONTENT_ITEM: Final = alt(
    STRING, COUNTER, IMAGE, ATTR, kw('open-quote close-quote no-open-quote no-close-quote contents'),
    term(function('leader')),
)  # fmt: skip
CONTENT: Final = alt(kw('normal none'), seq(rep(CONTENT_ITEM), opt(seq(SLASH, rep(alt(STRING, COUNTER, ATTR))))))
COUNTERS: Final = alt(kw('none'), rep(seq(term(counter_name), opt(INTEGER))))
# CSS Paged Media 3 and CSS Fragmentation 3
PAGE_SIZES: Final = 'a5 a4 a3 b5 b4 jis-b5 jis-b4 letter legal ledger'
BREAK_BETWEEN: Final = kw(
    'auto avoid always all avoid-page page left right recto verso avoid-column column avoid-region region'
)
BREAK_INSIDE: Final = kw('auto avoid avoid-page avoid-column avoid-region')
# CSS 2.1 Aural style sheets (Appendix A), which css_parser knew
AZIMUTH: Final = alt(
    ANGLE,
    any_order(kw('left-side far-left left center-left center center-right right far-right right-side'), kw('behind')),
    kw('leftwards rightwards'),
)
CUE: Final = alt(URL, kw('none'))
PAUSE: Final = alt(TIME_NN, PERCENTAGE_NN)
# @font-face descriptors (CSS Fonts 4)
FONT_SRC: Final = rep(
    alt(seq(URL, opt(term(function('format'))), opt(term(function('tech')))), term(function('local'))), separator=COMMA
)

# The grammars of the properties other than the longhands of LONGHANDS, by specification
GRAMMARS: Final[dict[str, Matcher]] = {
    # Box model, positioning and visual formatting: CSS 2.1, CSS Sizing, CSS Display, CSS Overflow
    **dict.fromkeys(('width', 'height', 'min-width', 'min-height', 'inline-size', 'block-size',
                     'min-inline-size', 'min-block-size'), SIZE),
    **dict.fromkeys(('max-width', 'max-height', 'max-inline-size', 'max-block-size'), MAX_SIZE),
    **{e: alt(kw('auto'), LP) for e in EDGES},
    'z-index': alt(kw('auto'), INTEGER),
    'display': DISPLAY,
    'position': kw('static relative absolute fixed sticky'),
    'float': kw('left right none inline-start inline-end'),
    'clear': kw('none left right both inline-start inline-end'),
    'visibility': kw('visible hidden collapse'),
    'overflow': rep(kw(OVERFLOW_KEYWORDS), 1, 2),
    **{f'overflow-{a}': kw(OVERFLOW_KEYWORDS) for a in ('x', 'y', 'inline', 'block')},
    'clip': alt(kw('auto'), term(clip_rect)),
    'box-sizing': kw('content-box border-box'),
    'direction': kw('ltr rtl'),
    'unicode-bidi': kw('normal embed isolate bidi-override isolate-override plaintext'),
    'writing-mode': kw('horizontal-tb vertical-rl vertical-lr sideways-rl sideways-lr'),
    'text-orientation': kw('mixed upright sideways'),
    # Tables (CSS 2.1)
    'table-layout': kw('auto fixed'),
    'border-collapse': kw('collapse separate'),
    'border-spacing': rep(LENGTH_NN, 1, 2),
    'caption-side': kw('top bottom block-start block-end inline-start inline-end'),
    'empty-cells': kw('show hide'),
    # CSS Color 4
    'color': COLOR,
    'opacity': alt(NUMBER, PERCENTAGE),
    # CSS Backgrounds 3
    'background-color': COLOR,
    'background-image': rep(BG_IMAGE, separator=COMMA),
    'background-repeat': rep(REPEAT_STYLE, separator=COMMA),
    'background-attachment': rep(ATTACHMENT, separator=COMMA),
    'background-position': rep(BG_POSITION, separator=COMMA),
    'background-size': rep(BG_SIZE, separator=COMMA),
    'background-origin': rep(VISUAL_BOX, separator=COMMA),
    'background-clip': rep(alt(VISUAL_BOX, kw('text border-area')), separator=COMMA),
    'background': seq(rep(seq(bg_layer(False), COMMA), 0), bg_layer(True)),
    **{f'border-{v}-{h}-radius': rep(LP_NN, 1, 2) for v in ('top', 'bottom') for h in ('left', 'right')},
    'border-radius': seq(edges_of(LP_NN), opt(seq(SLASH, edges_of(LP_NN)))),
    'box-shadow': alt(kw('none'), rep(SHADOW, separator=COMMA)),
    # CSS Basic User Interface 3 and 4
    'outline-color': OUTLINE_COLOR,
    'outline-style': OUTLINE_STYLE,
    'outline-width': LINE_WIDTH,
    'outline-offset': LENGTH,
    'outline': any_order(OUTLINE_COLOR, OUTLINE_STYLE, LINE_WIDTH),
    'cursor': seq(rep(seq(CURSOR_IMAGE, opt(seq(NUMBER, NUMBER)), COMMA), 0), CURSOR_KEYWORDS),
    'resize': kw('none both horizontal vertical block inline'),
    'nav-index': alt(kw('auto'), NUMBER),
    'caret-color': alt(kw('auto'), COLOR),
    # CSS Text 3 and 4
    'text-align': kw('start end left right center justify match-parent justify-all'),
    'text-align-last': kw('auto start end left right center justify match-parent'),
    'text-indent': unordered([LP, kw('hanging'), kw('each-line')], [True, False, False]),
    'text-transform': alt(
        kw('none math-auto'), any_order(kw('capitalize uppercase lowercase'), kw('full-width'), kw('full-size-kana'))
    ),
    'white-space': alt(
        kw('normal pre pre-wrap pre-line'),
        any_order(kw('collapse preserve preserve-breaks preserve-spaces break-spaces'), kw('wrap nowrap')),
    ),
    'letter-spacing': alt(kw('normal'), LP),
    'word-spacing': alt(kw('normal'), LP),
    'word-break': kw('normal keep-all break-all break-word auto-phrase'),
    'overflow-wrap': kw('normal break-word anywhere'),
    'word-wrap': kw('normal break-word anywhere'),
    'hyphens': kw('none manual auto'),
    'line-break': kw('auto loose normal strict anywhere'),
    'tab-size': alt(NUMBER_NN, LENGTH_NN),
    'text-overflow': rep(alt(kw('clip ellipsis'), STRING), 1, 2),
    'text-shadow': alt(kw('none'), rep(TEXT_SHADOW, separator=COMMA)),
    'vertical-align': alt(kw('baseline sub super text-top text-bottom middle top bottom'), LP),
    # CSS Text Decoration 3 and 4
    'text-decoration-line': DECORATION_LINE,
    'text-decoration-style': DECORATION_STYLE,
    'text-decoration-color': COLOR,
    'text-decoration-thickness': DECORATION_THICKNESS,
    'text-decoration': any_order(DECORATION_LINE, DECORATION_STYLE, COLOR, DECORATION_THICKNESS),
    'text-underline-position': alt(kw('auto'), any_order(kw('from-font under'), kw('left right'))),
    # CSS Fonts 4, other than the longhands of font
    'font-size-adjust': alt(
        kw('none'), seq(opt(kw('ex-height cap-height ch-width ic-width ic-height')), alt(kw('from-font'), NUMBER_NN))
    ),
    'font-kerning': kw('auto normal none'),
    'font-variant-caps': kw('normal small-caps all-small-caps petite-caps all-petite-caps unicase titling-caps'),
    'font-variant-numeric': alt(
        kw('normal'),
        any_order(*map(kw, ('lining-nums oldstyle-nums', 'proportional-nums tabular-nums',
                            'diagonal-fractions stacked-fractions', 'ordinal', 'slashed-zero'))),
    ),
    'font-variant-ligatures': alt(
        kw('normal none'),
        any_order(*map(kw, ('common-ligatures no-common-ligatures',
                            'discretionary-ligatures no-discretionary-ligatures',
                            'historical-ligatures no-historical-ligatures', 'contextual no-contextual'))),
    ),
    'font-variant-position': kw('normal sub super'),
    'font-feature-settings': alt(
        kw('normal'), rep(seq(STRING, opt(alt(term(lambda c: is_integer(c, 0)), kw('on off')))), separator=COMMA)
    ),
    'font-synthesis': alt(kw('none'), any_order(*map(kw, ('weight', 'style', 'small-caps', 'position')))),
    'font-optical-sizing': kw('auto none'),
    'font-language-override': alt(kw('normal'), STRING),
    # Generated content and lists: CSS 2.1, CSS Lists 3, CSS Content 3
    'content': CONTENT,
    'quotes': alt(kw('none auto'), rep(seq(STRING, STRING))),
    'counter-increment': COUNTERS,
    'counter-set': COUNTERS,
    'counter-reset': alt(kw('none'), rep(seq(alt(term(counter_name), term(reversed_counter)), opt(INTEGER)))),
    # Paged media: CSS 2.1, CSS Paged Media 3, CSS Fragmentation 3, and the css3-page drafts that css_parser knew
    'page-break-before': kw('auto always avoid left right'),
    'page-break-after': kw('auto always avoid left right'),
    'page-break-inside': kw('auto avoid'),
    'break-before': BREAK_BETWEEN,
    'break-after': BREAK_BETWEEN,
    'break-inside': BREAK_INSIDE,
    'orphans': term(lambda c: is_integer(c, 1)),
    'widows': term(lambda c: is_integer(c, 1)),
    'page': alt(kw('auto'), CUSTOM_IDENT),
    'size': alt(rep(LENGTH_NN, 1, 2), kw('auto'), any_order(kw(PAGE_SIZES), kw('portrait landscape'))),
    'image-orientation': alt(kw('from-image none'), any_order(ANGLE, kw('flip'))),
    'fit': kw('fill hidden hide meet slice'),  # hidden in the 2006 draft, hide later
    'fit-position': alt(
        rep(alt(PERCENTAGE, LENGTH), 1, 2), any_order(kw('top center bottom'), kw('left center right')), kw('auto')
    ),
    # Aural style sheets: CSS 2.1 Appendix A
    'azimuth': AZIMUTH,
    'cue-before': CUE,
    'cue-after': CUE,
    'cue': rep(CUE, 1, 2),
    'elevation': alt(ANGLE, kw('below level above higher lower')),
    'pause-before': PAUSE,
    'pause-after': PAUSE,
    'pause': rep(PAUSE, 1, 2),
    'pitch': alt(FREQUENCY, kw('x-low low medium high x-high')),
    'pitch-range': NUMBER_NN,
    'play-during': alt(seq(URL, opt(any_order(kw('mix'), kw('repeat')))), kw('auto none')),
    'richness': NUMBER_NN,
    'speak': kw('normal none spell-out'),
    'speak-header': kw('once always'),
    'speak-numeral': kw('digits continuous'),
    'speak-punctuation': kw('code none'),
    'speech-rate': alt(NUMBER_NN, kw('x-slow slow medium fast x-fast faster slower')),
    'stress': NUMBER_NN,
    'volume': alt(NUMBER_NN, PERCENTAGE_NN, kw('silent x-soft soft medium loud x-loud')),
    # @font-face descriptors
    'src': FONT_SRC,
    'unicode-range': rep(term(lambda c: isinstance(c, UnicodeRange)), separator=COMMA),
}  # fmt: skip
# The shorthands that kgcss.shorthands expands: a value is valid if expand_shorthand() can expand it
EXPANDED_SHORTHANDS: Final = frozenset(
    ('margin', 'padding', 'border', 'border-style', 'border-width', 'border-color', 'list-style', 'font',
     *(f'border-{e}' for e in EDGES))
)  # fmt: skip
VALUE_GRAMMARS: Final[dict[str, WholeMatch]] = {
    **LONGHANDS,
    **{name: whole(m) for name, m in GRAMMARS.items()},
    'voice-family': font_family,  # the same syntax: names, as strings or identifiers, separated by commas
}
PROPERTIES: Final = frozenset(VALUE_GRAMMARS) | EXPANDED_SHORTHANDS
"""The properties that matches() knows."""
SUBSTITUTION_FUNCTIONS: Final = frozenset(('var', 'env', 'attr'))


def uses_substitution(value: PropertyValue, allow_attr: bool) -> bool:
    """Whether var(), env() or attr() is anywhere in value. With allow_attr, attr() is a value, as in content."""
    stack = [value]
    while stack:
        for c in stack.pop():
            if isinstance(c, Function):
                name = c.name.lower()
                if name in SUBSTITUTION_FUNCTIONS and not (allow_attr and name == 'attr'):
                    return True
                stack.append(c.arguments)
            elif isinstance(c, SimpleBlock):
                stack.append(c.content)
    return False


@lru_cache(maxsize=4096)
def matches_text(name: str, text: str) -> bool | None:
    match = VALUE_GRAMMARS.get(name)
    if match is None and name not in EXPANDED_SHORTHANDS:
        return None
    value = parse_value(text, property_name=name)
    # The separators are kept in the items: commas and slashes are part of grammars
    items = value.items
    if len(items) == 1 and keyword(items[0]) in CSS_WIDE_KEYWORDS:
        return True
    if uses_substitution(value, allow_attr=name == 'content'):
        # Not known until computed
        return False
    if match is None:
        from kgcss.shorthands import expand_shorthand  # it imports this module

        return expand_shorthand(name, text) is not None
    return match(items)


def matches(property_name: str, value: str | Component) -> bool | None:
    """Whether value is a valid value of the property property_name, or None if the property is not one of
    PROPERTIES. Property names are ASCII case-insensitive. A CSS-wide keyword, such as inherit, is valid for
    any of them. A value with var(), env() or attr() is not: its value is unknown until computed (attr()
    is valid in content, as in CSS 2.1). A shorthand that kgcss.expand_shorthand() expands, such as margin
    or font, is valid when it can be expanded. Results for text are cached."""
    name = property_name.lower()
    if isinstance(value, Component):
        value = value.css_text
    return matches_text(name, value)


def is_color(value: str | Component) -> bool:
    """Whether value is a color that parse_rgba() understands, including transparent and currentColor.
    CSS-wide keywords such as inherit are not colors."""
    return parse_rgba(value.css_text if isinstance(value, Component) else value) is not None
