# License: BSD-3-Clause Copyright: 2026, Kovid Goyal <kovid at kovidgoyal.net>

"""The value grammar of the longhands."""

import doctest
import timeit
from functools import partial

import pytest
from hypothesis import given
from hypothesis import strategies as st

import kgcss.grammar
from kgcss import is_color, matches, parse_value, shorthands
from kgcss.grammar import EXPANDED_SHORTHANDS, PROPERTIES

VALID = {
    'border-top-style': ['solid', 'none', 'hidden', 'SOLID', 'double', 'outset'],
    'border-right-width': ['thin', 'MEDIUM', 'thick', '1px', '0', '0.5em', 'calc(1px + 2px)', '1Q',
                           'calc((1px + 2em) * 2)', 'max(1px, min(2em, 3px))', 'calc(pi * 1px)'],
    'border-bottom-color': ['red', '#abc', '#abcd', 'rgb(1,2,3)', 'rgba(1,2,3,.5)', 'transparent', 'currentColor',
                            'canvas', 'ActiveBorder', 'lab(1 2 3)', 'r\\65 d'],
    'list-style-type': ['disc', 'upper-roman', 'none', 'foo', '"x"', 'symbols(cyclic "*")', 'hebrew', 'é'],
    'list-style-position': ['inside', 'OUTSIDE'],
    'list-style-image': ['none', 'url(x.png)', 'url("x")', 'linear-gradient(red, blue)', 'image-set("a.png" 1x)'],
    'margin-left': ['1px', 'auto', '-1em', '10%', '-10%', '0', 'calc(1px)', 'calc(1px + 10%)', 'calc(10%)'],
    'padding-bottom': ['1px', '0', '10%', 'min(1px, 2em)'],
    'font-style': ['italic', 'oblique', 'normal', 'oblique 10deg', 'oblique -1rad', 'left', 'RIGHT', 'oblique 90deg',
                   'oblique -100grad', 'oblique 0.25turn', 'oblique calc(10deg * 20)', 'oblique atan(1)'],
    'font-variant': ['small-caps', 'normal', 'all-small-caps'],
    'font-weight': ['bold', 'lighter', '700', '750', '1', '1000', '1.5', 'calc(2 * 300)', 'calc(sign(-1px) + 2)'],
    'font-stretch': ['condensed', 'ultra-expanded', '50%', 'calc(50% + 10%)'],
    'font-size': ['12pt', 'large', 'larger', '80%', 'math', '0'],
    'line-height': ['1.4', 'normal', '12pt', '150%', '0', 'calc(1.2)', 'calc(1em + 2px)'],
    'font-family': ['"A B", serif', 'A B, serif', 'serif', '"a"', 'a, "b", c d e'],
    # Sizing and positioning
    'width': ['10px', '0', '50%', 'auto', 'min-content', 'max-content', 'fit-content', 'fit-content(10em)',
              'calc(100% - 2em)', 'AUTO', 'stretch'],
    'height': ['1em', 'auto'],
    'min-width': ['0', 'auto', '10%'],
    'max-height': ['none', '100%', '20em', 'max-content'],
    'top': ['0', 'auto', '-1em', '10%'],
    'left': ['-50%', 'calc(50% - 1em)'],
    'z-index': ['auto', '0', '-2', '100', 'calc(1 + 2)'],
    'display': ['block', 'inline', 'none', 'flex', 'inline-block', 'list-item', 'table-cell', 'contents',
                'inline flow-root', 'block flex', 'flex block', 'list-item inline', 'inline flow list-item',
                'grid', 'run-in', 'ruby-text', 'flow', 'table-footer-group', '-webkit-box', 'math'],
    'position': ['static', 'relative', 'absolute', 'fixed', 'sticky'],
    'float': ['left', 'right', 'none', 'inline-start'],
    'clear': ['both', 'none', 'left', 'inline-end'],
    'visibility': ['visible', 'hidden', 'collapse'],
    'overflow': ['hidden', 'auto', 'visible scroll', 'clip'],
    'overflow-x': ['scroll'],
    'clip': ['auto', 'rect(1px, 2px, 3px, 4px)', 'rect(1px 2px 3px auto)', 'rect(0,0,0,0)'],
    'box-sizing': ['border-box', 'content-box'],
    'direction': ['rtl'],
    'unicode-bidi': ['embed', 'isolate-override', 'plaintext'],
    'writing-mode': ['vertical-rl', 'horizontal-tb'],
    'text-orientation': ['upright'],
    'table-layout': ['fixed'],
    'border-collapse': ['collapse'],
    'border-spacing': ['1px', '1px 2em', '0'],
    'caption-side': ['bottom'],
    'empty-cells': ['hide'],
    # Colors and backgrounds
    'color': ['red', '#abc', 'rgb(1 2 3 / 50%)', 'transparent', 'currentcolor', 'canvastext', 'hsl(1 2% 3%)'],
    'opacity': ['0', '0.5', '1', '50%', '2'],
    'background-color': ['red', 'transparent', 'rgba(0, 0, 0, 0)'],
    'background-image': ['none', 'url(a.png)', 'url(a), linear-gradient(red, blue)', 'none, url(b)'],
    'background-repeat': ['no-repeat', 'repeat-x', 'repeat space', 'round, no-repeat'],
    'background-attachment': ['fixed', 'scroll, local'],
    'background-position': ['left', 'center', 'top left', 'left top', '10px 20%', 'right 10px bottom 5px',
                            'center top 1em', 'left 10px top', '10px top', '0 0, 50% 50%', 'bottom'],
    'background-size': ['cover', 'contain', 'auto', '10px auto', '50% 50%', 'cover, 10px'],
    'background-origin': ['border-box', 'content-box, padding-box'],
    'background-clip': ['text', 'padding-box'],
    'background': ['red', 'none', 'url(a.png)', 'url(a.png) no-repeat', 'red url(a) no-repeat fixed left top',
                   'url(a) center / cover', 'url(a) 10px 20px / 50% auto no-repeat', 'url(a), url(b) red',
                   'linear-gradient(red, blue)', 'border-box padding-box', 'transparent'],
    'border-top-left-radius': ['1px', '1px 2px', '50%'],
    'border-radius': ['1px', '1px 2px 3px 4px', '50%', '1px / 2px', '1px 2px / 3px 4px 5px'],
    'box-shadow': ['none', '1px 2px', '1px 2px 3px', '1px 2px 3px 4px red', 'inset 0 0 2px', 'red 1px 1px inset',
                   '1px 1px red, inset 0 0 1px blue', '-1px -1px 0 0'],
    # User interface
    'outline-color': ['red', 'invert', 'auto'],
    'outline-style': ['solid', 'auto', 'none'],
    'outline-width': ['thin', '2px'],
    'outline-offset': ['-1px', '0'],
    'outline': ['none', '1px solid red', 'red', 'auto', 'dotted thick'],
    'cursor': ['pointer', 'auto', 'url(a.cur), auto', 'url(a.cur) 2 3, url(b.png), text', 'not-allowed'],
    'resize': ['both', 'none'],
    'nav-index': ['auto', '3'],
    'caret-color': ['auto', 'red'],
    # Text
    'text-align': ['left', 'right', 'center', 'justify', 'start', 'end', 'match-parent', 'JUSTIFY'],
    'text-align-last': ['auto', 'justify'],
    'text-indent': ['0', '1em', '-2em', '10%', '1em hanging', 'each-line 1em', 'hanging 2em each-line'],
    'text-transform': ['none', 'uppercase', 'capitalize', 'lowercase', 'full-width', 'uppercase full-width',
                       'full-size-kana capitalize'],
    'white-space': ['normal', 'pre', 'nowrap', 'pre-wrap', 'pre-line', 'break-spaces', 'collapse wrap',
                    'preserve nowrap'],
    'letter-spacing': ['normal', '0.1em', '-1px', '0', '10%'],
    'word-spacing': ['normal', '0.5em'],
    'word-break': ['break-all', 'keep-all', 'normal'],
    'overflow-wrap': ['break-word', 'anywhere'],
    'word-wrap': ['break-word'],
    'hyphens': ['auto', 'manual', 'none'],
    'line-break': ['strict'],
    'tab-size': ['4', '2em'],
    'text-overflow': ['ellipsis', 'clip', '"\u2026"', 'clip ellipsis'],
    'text-shadow': ['none', '1px 1px', '1px 1px 2px red', 'red 0 0 1px', '1px 1px #000, 2px 2px red'],
    'vertical-align': ['baseline', 'super', 'sub', 'middle', 'text-top', '-0.3em', '10%', 'top'],
    'text-decoration': ['none', 'underline', 'underline overline', 'line-through red', 'underline wavy red',
                        'red', 'underline 2px', 'blink'],
    'text-decoration-line': ['underline', 'overline line-through', 'none'],
    'text-decoration-style': ['wavy', 'double'],
    'text-decoration-color': ['red'],
    'text-decoration-thickness': ['auto', 'from-font', '2px', '10%'],
    'text-underline-position': ['auto', 'under', 'under left', 'from-font', 'left'],
    # Fonts
    'font-size-adjust': ['none', '0.5', 'ex-height 0.5', 'cap-height from-font', '0'],
    'font-kerning': ['auto', 'none'],
    'font-variant-caps': ['small-caps', 'all-petite-caps'],
    'font-variant-numeric': ['normal', 'oldstyle-nums', 'tabular-nums lining-nums slashed-zero', 'ordinal'],
    'font-variant-ligatures': ['none', 'common-ligatures no-contextual'],
    'font-variant-position': ['super'],
    'font-feature-settings': ['normal', '"liga"', '"liga" 0', '"kern" on, "smcp"', '"swsh" 2'],
    'font-synthesis': ['none', 'weight', 'style weight'],
    'font-optical-sizing': ['auto'],
    'font-language-override': ['normal', '"TRK"'],
    # Generated content and lists
    'content': ['none', 'normal', '"x"', '"a" "b"', 'url(a.png)', 'counter(c)', 'counter(c, upper-roman)',
                'counters(c, ".")', 'counters(c, ".", decimal)', 'attr(title)', 'open-quote', 'no-close-quote',
                '"x" / "alt"', 'url(a.png) / "alt"', '"(" attr(href) ")"', 'leader(dotted)', 'contents'],
    'quotes': ['none', 'auto', '"\u00ab" "\u00bb"', '"\u00ab" "\u00bb" "\u2039" "\u203a"'],
    'counter-increment': ['none', 'c', 'c 2', 'c -1 d', 'c d 3'],
    'counter-reset': ['none', 'c', 'c 0 d 1', 'reversed(c)', 'reversed(c) 5 d'],
    'counter-set': ['c 3'],
    # Paged media and fragmentation
    'page-break-before': ['always', 'auto', 'avoid', 'left', 'right'],
    'page-break-after': ['always'],
    'page-break-inside': ['avoid', 'auto'],
    'break-before': ['page', 'auto', 'avoid-page', 'column', 'recto', 'always', 'all'],
    'break-after': ['page', 'left'],
    'break-inside': ['avoid', 'avoid-column', 'auto'],
    'orphans': ['1', '2', '10'],
    'widows': ['2'],
    'page': ['auto', 'cover', 'chapter-start'],
    'size': ['auto', 'A4', 'letter landscape', 'portrait a5', '8.5in 11in', '10cm', 'landscape'],
    'image-orientation': ['from-image', 'none', '90deg', 'flip', '90deg flip'],
    'fit': ['meet', 'fill', 'hidden'],
    'fit-position': ['auto', '10px 20%', 'top left', 'center'],
    # Aural (CSS 2.1)
    'azimuth': ['30deg', 'left', 'left-side behind', 'behind far-right', 'behind', 'leftwards'],
    'cue-before': ['url(a.wav)', 'none'],
    'cue': ['url(a.wav) none', 'none'],
    'elevation': ['10deg', 'above'],
    'pause-before': ['1s', '20ms', '50%', 'calc(1s + 200ms)', 'max(1s, 2s)'],
    'pause': ['1s 2s', '0s'],
    'pitch': ['100hz', '1kHz', 'high', 'calc(1khz - 10hz)'],
    'pitch-range': ['50'],
    'play-during': ['url(a.wav)', 'url(a.wav) mix repeat', 'auto', 'none'],
    'richness': ['50'],
    'speak': ['spell-out'],
    'speak-header': ['once'],
    'speak-numeral': ['digits'],
    'speak-punctuation': ['code'],
    'speech-rate': ['slow', '180'],
    'stress': ['50'],
    'voice-family': ['male', '"Joe", male', 'a b, child'],
    'volume': ['50', '50%', 'loud', 'silent'],
    # @font-face
    'src': ['url(a.woff2)', 'url(a.woff2) format("woff2"), url(a.ttf) format("truetype")', 'local(Foo)',
            'local("Foo Bar"), url(a.otf)', 'url(a.woff) format(woff) tech(variations)'],
    'unicode-range': ['U+0-7F', 'U+0025-00FF, u+4??', 'U+100'],
    # Shorthands that kgcss expands
    'margin': ['0', '1px 2px', '1px 2px 3px 4px', 'auto', '-1em 10%'],
    'padding': ['1px 2px'],
    'border': ['1px solid red', 'none', 'thin', 'red dotted'],
    'border-top': ['1px solid'],
    'border-color': ['red blue'],
    'border-style': ['solid dotted none double'],
    'border-width': ['thin 2px'],
    'list-style': ['none', 'square inside', 'url(a.png) disc'],
    'font': ['12px serif', 'bold italic 1.2em/1.5 "A B", sans-serif', 'caption', 'small-caps 10pt Arial'],
}  # fmt: skip
INVALID = {
    'border-top-style': ['1px', 'solid dotted', 'red', '', 'solid,'],
    'border-right-width': ['-1px', '10%', '1', 'solid', '1deg', '1px 2px', 'calc(10%)', 'calc(1px + 1%)',
                           'calc(1deg)', 'calc(2)', 'calc(1px + 1deg)', 'calc(var(--x))', 'calc(1s)', 'calc(foo)'],
    'border-bottom-color': ['1px', 'rgb(var(--x))', 'foo', 'inherit inherit', '"red"'],
    'list-style-type': ['inside', 'outside', 'default', '--x', '1', 'disc square'],
    'list-style-position': ['disc', 'none'],
    'list-style-image': ['disc', 'red', 'url(x) url(y)'],
    'margin-left': ['1', 'normal', '1px 2px', '1deg', 'calc(10deg)', 'calc(1)'],
    'padding-bottom': ['-1px', 'auto', '-10%'],
    'font-style': ['bold', 'italic 10deg', 'oblique 10px', 'oblique 91deg', 'oblique -2rad', 'oblique 101grad',
                   'oblique 0', 'oblique calc(1px)', 'left 10deg'],
    'font-variant': ['bold'],
    'font-weight': ['0', '1001', '-700', 'heavy', 'calc(1px)'],
    'font-stretch': ['bold', '-50%', 'calc(2)'],
    'font-size': ['-1px', 'normal', '1'],
    'line-height': ['-1', 'auto', 'calc(1deg)'],
    'font-family': ['serif,', ', serif', '"a" b', 'inherit, serif', 'default', '1', 'a,,b', 'a / b'],
    'width': ['-1px', 'abc', 'none', '1px 2px', '1deg', '1', 'calc(1deg)', 'fit-content(red)'],
    'height': ['-10%', 'normal'],
    'min-width': ['none', '-1px'],
    'max-height': ['auto', '-1em'],
    'top': ['1', 'center', 'none'],
    'left': ['auto auto', 'left'],
    'z-index': ['1.5', 'none', '1px', '1 2'],
    'display': ['foo', 'block block', 'inline-block flex', 'list-item list-item', 'flex grid', 'flow flow',
                'contents block', 'flex-box', ''],
    'position': ['center', 'static relative'],
    'float': ['center', 'both'],
    'clear': ['all', 'center'],
    'visibility': ['none', 'show'],
    'overflow': ['none', 'hidden hidden hidden', 'scrollbar'],
    'clip': ['rect(1px, 2px, 3px)', 'rect(1px, 2px 3px, 4px)', 'rect(1%, 2px, 3px, 4px)', 'circle(1px)', '1px'],
    'box-sizing': ['padding-box'],
    'direction': ['up'],
    'border-spacing': ['-1px', '1px 2px 3px', '10%'],
    'color': ['12px', 'foo', '#abcde', 'red blue', 'rgb(1, 2)', '"red"', ''],
    'opacity': ['red', '1px', '0.5 0.5'],
    'background-color': ['url(x)', 'red blue'],
    'background-image': ['red', 'url(a) url(b)', 'url(a),', ',url(a)'],
    'background-repeat': ['repeat repeat repeat', 'repeat-x repeat-y', 'repeat-x repeat'],
    'background-attachment': ['local fixed'],
    'background-position': ['left right', 'top bottom', 'top 10px', 'left 10px 20px', 'center center center',
                            '1px 2px 3px', 'left 10px right'],
    'background-size': ['cover contain', '-1px', '1px 2px 3px', 'cover 10px'],
    'background-origin': ['text'],
    'background': ['red blue', 'red, url(a)', 'url(a) url(b)', 'no-repeat repeat-x', '1px 2px 3px', '/ cover',
                   'url(a) / cover', 'url(a),', 'fixed fixed'],
    'border-top-left-radius': ['-1px', '1px 2px 3px', '1px / 2px'],
    'border-radius': ['1px 2px 3px 4px 5px', '-1px', '1px /', '/ 1px', '1px / 2px / 3px'],
    'box-shadow': ['1px', 'red', 'inset', '1px 2px -3px', '1px 2px 3px 4px 5px', 'inset 1px 2px inset',
                   '1px 1px red red', '1px 1px,', 'none, 1px 1px'],
    'outline-color': ['1px'],
    'outline-style': ['hidden'],
    'outline-width': ['-1px', '10%'],
    'outline-offset': ['10%', 'auto'],
    'outline': ['red blue', '1px 2px', 'hidden'],
    'cursor': ['url(a.cur)', 'foo', 'pointer, auto', 'url(a.cur) 2, auto', 'url(a) pointer'],
    'resize': ['auto'],
    'text-align': ['middle', 'centre', 'left right', '1px'],
    'text-indent': ['auto', 'hanging', '1em 2em', 'hanging hanging 1em'],
    'text-transform': ['upper', 'uppercase lowercase', 'none uppercase', 'full-width full-width'],
    'white-space': ['wrap-pre', 'pre nowrap', 'collapse preserve'],
    'letter-spacing': ['wide', '1'],
    'word-spacing': ['1px 2px'],
    'word-break': ['break-word break-all'],
    'hyphens': ['yes'],
    'tab-size': ['-1', '-1px', '10%'],
    'text-overflow': ['fade', 'clip clip clip'],
    'text-shadow': ['1px', '1px 2px 3px 4px', 'inset 1px 1px', '1px 1px -1px'],
    'vertical-align': ['center', 'baseline 1px'],
    'text-decoration': ['underline underline', 'none underline', 'wavy wavy', 'red blue', 'inset'],
    'text-decoration-line': ['none underline', 'wavy'],
    'text-decoration-style': ['solid double'],
    'text-decoration-thickness': ['thin'],
    'font-size-adjust': ['-1', 'ex-height', 'x-height 0.5', 'none 0.5'],
    'font-kerning': ['on'],
    'font-variant-numeric': ['lining-nums oldstyle-nums', 'normal ordinal'],
    'font-feature-settings': ['liga', '"liga" -1', '"liga",', '"liga" 1 2'],
    'font-synthesis': ['none weight', 'weight weight'],
    'content': ['foo', '"a" foo', 'counter()', 'counter(c, d, e)', 'counter(none)', 'counters(c)', '"a" /',
                '/ "alt"', 'normal "x"', 'url(a) / url(b)', 'counter("c")', '1px'],
    'quotes': ['"a"', '"a" "b" "c"', 'none "a" "b"', 'foo bar'],
    'counter-increment': ['1', 'c 1.5', 'none c', 'c 1 2', 'inherit c', '"c"'],
    'counter-reset': ['reversed(c) reversed(d) 1 2', '1 c', 'reversed(1)'],
    'page-break-before': ['page', 'recto'],
    'page-break-inside': ['always', 'left'],
    'break-before': ['avoid-avoid', 'pages'],
    'break-inside': ['page', 'always', 'left'],
    'orphans': ['0', '-1', '1.5', 'auto', '2px'],
    'widows': ['0'],
    'page': ['"cover"', 'inherit cover', 'a b', '1'],
    'size': ['A6', 'letter letter', '-1in', '1in 2in 3in', 'portrait landscape', '10%'],
    'image-orientation': ['flip flip', '90', 'auto'],
    'fit': ['contain'],
    'azimuth': ['0', 'behind behind', 'left right'],
    'elevation': ['high'],
    'pause-before': ['-1s', '0', '1', 'calc(1s + 1hz)', 'calc(1s + 10%)', 'calc(1px)'],
    'pitch': ['-1hz', '100', 'loud', 'calc(1s)'],
    'pitch-range': ['-1', 'high'],
    'play-during': ['url(a) mix mix', 'mix', 'url(a) auto'],
    'speech-rate': ['-1'],
    'volume': ['-1', 'quiet'],
    'voice-family': ['male,', 'inherit, male'],
    'src': ['"a.woff"', 'url(a) url(b)', 'format("woff")', 'url(a),', 'local(a) format("woff")'],
    'unicode-range': ['U+110000', 'U+0-7F,', 'foo'],
    'margin': ['abc', '1px 2px 3px 4px 5px', 'none', ''],
    'padding': ['-1px', 'auto'],
    'border': ['1px 2px', 'solid dotted', 'red blue'],
    'border-top': ['1px 2px solid'],
    'border-color': ['red 1px'],
    'list-style': ['square circle', 'inside outside'],
    'font': ['bold', 'serif', '12px', 'italic italic italic italic 12px serif'],
    'background-clip': ['text text', 'margin-box'],
    'border-collapse': ['separated'],
    'border-style': ['solid solid solid solid solid', '1px'],
    'border-width': ['-1px', 'solid'],
    'caption-side': ['left'],
    'caret-color': ['none'],
    'cue': ['url(a) url(b) url(c)'],
    'cue-before': ['"a.wav"'],
    'empty-cells': ['none'],
    'fit-position': ['top top', 'auto 1px'],
    'font-language-override': ['TRK'],
    'font-optical-sizing': ['normal'],
    'font-variant-caps': ['none', 'small-caps all-small-caps'],
    'font-variant-ligatures': ['none common-ligatures', 'common-ligatures no-common-ligatures'],
    'font-variant-position': ['top'],
    'line-break': ['none'],
    'nav-index': ['none'],
    'overflow-wrap': ['break-all'],
    'overflow-x': ['hidden hidden'],
    'pause': ['1s 2s 3s'],
    'speak': ['spell'],
    'speak-header': ['never'],
    'speak-numeral': ['words'],
    'speak-punctuation': ['all'],
    'table-layout': ['none'],
    'text-align-last': ['match'],
    'text-orientation': ['sideways-right'],
    'text-underline-position': ['under under', 'over', 'left right'],
    'unicode-bidi': ['none'],
    'writing-mode': ['lr-tb'],
    'break-after': ['page page', 'inside'],
    'page-break-after': ['page'],
    'counter-set': ['c c 1 1', 'reversed(c)'],
    'word-wrap': ['wrap'],
    'text-decoration-color': ['red blue', 'underline'],
    'richness': ['-1', 'rich'],
    'stress': ['-1'],
}  # fmt: skip


@pytest.mark.parametrize(('name', 'value'), [(n, v) for n, vs in VALID.items() for v in vs])
def test_valid(name: str, value: str) -> None:
    assert matches(name, value) is True


@pytest.mark.parametrize(('name', 'value'), [(n, v) for n, vs in INVALID.items() for v in vs])
def test_invalid(name: str, value: str) -> None:
    assert matches(name, value) is False


def test_general() -> None:
    # CSS-wide keywords are valid for every longhand; var() and the like for none
    for name in PROPERTIES:
        for kw in ('inherit', 'INITIAL', 'unset', 'revert', 'revert-layer'):
            assert matches(name, kw) is True, (name, kw)
        assert matches(name, 'var(--x)') is False
        assert matches(name, 'env(x)') is False
        assert matches(name, 'calc(var(--x))') is False
    # Unknown properties are not known, nor are custom properties
    for name in ('transform', 'colour', '--x', 'flex', '-webkit-hyphens'):
        assert matches(name, 'red') is None
    # Every property that css_parser's profiles knew, and the shorthands that kgcss expands, are known
    assert set(shorthands.LONGHANDS) == EXPANDED_SHORTHANDS
    assert CSS_PARSER_PROPERTIES <= PROPERTIES
    # attr() is a value in content, and nowhere else
    assert matches('content', 'attr(x)') is True
    assert matches('content', 'var(--x)') is matches('list-style-image', 'attr(x)') is False


# Properties with the same grammar as one in VALID and INVALID
SIBLINGS = {
    **{f'border-{e}': 'border-top' for e in ('right', 'bottom', 'left')},
    **{f'border-{e}-style': 'border-top-style' for e in ('right', 'bottom', 'left')},
    **{f'border-{e}-width': 'border-right-width' for e in ('top', 'bottom', 'left')},
    **{f'border-{e}-color': 'border-bottom-color' for e in ('top', 'right', 'left')},
    **{f'margin-{e}': 'margin-left' for e in ('top', 'right', 'bottom')},
    **{f'padding-{e}': 'padding-bottom' for e in ('top', 'right', 'left')},
    **{f'border-{v}-{h}-radius': 'border-top-left-radius' for v, h in (('top', 'right'), ('bottom', 'left'),
                                                                       ('bottom', 'right'))},
    **dict.fromkeys(('bottom', 'right'), 'top'),
    **dict.fromkeys(('inline-size', 'block-size'), 'height'),
    **dict.fromkeys(('min-height', 'min-inline-size', 'min-block-size'), 'min-width'),
    **dict.fromkeys(('max-width', 'max-inline-size', 'max-block-size'), 'max-height'),
    **dict.fromkeys(('overflow-y', 'overflow-inline', 'overflow-block'), 'overflow-x'),
    'cue-after': 'cue-before',
    'pause-after': 'pause-before',
}  # fmt: skip


def test_every_property_is_tested() -> None:
    assert set(VALID) | set(SIBLINGS) == PROPERTIES
    assert set(INVALID) | set(SIBLINGS) == PROPERTIES
    for name, sibling in SIBLINGS.items():
        assert name not in VALID
        assert name not in INVALID
        for value in VALID[sibling] + INVALID[sibling]:
            assert matches(name, value) is matches(sibling, value), (name, value)
    # Property names are case-insensitive; components are accepted
    assert matches('Border-Top-Style', 'solid') is True
    for c in parse_value('1px solid red'):
        assert matches('border-top-width', c) is (c.css_text == '1px')
        assert matches('border-top-style', c) is (c.css_text == 'solid')
        assert matches('border-top-color', c) is (c.css_text == 'red')


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        ('red', True),
        ('#abc', True),
        ('#abcd', True),
        ('rgba(1, 2, 3, 0.5)', True),
        ('transparent', True),
        ('currentColor', True),
        ('lab(50 1 2)', True),
        ('hsl(1, 2%, 3%)', True),
        # Not inherit, which css_parser's CSS 2 profile accepts
        ('inherit', False),
        ('canvas', False),  # a system color, but it has no RGB: matches() takes it as a <color>
        ('1px', False),
        ('', False),
    ],
)
def test_is_color(value: str, expected: bool) -> None:
    assert is_color(value) is expected
    (c,) = parse_value(value) or [None]
    if c is not None:
        assert is_color(c) is expected


# Where kgcss and css_parser disagree: css_parser follows CSS 2.1 and is lax about negative values.
DIFFERENCES = [
    ('border-top-width', '-1px', False),  # negative widths are invalid
    ('border-top-width', 'calc(1px)', True),  # css_parser has no calc()
    ('border-top-color', '#abcd', True),  # CSS 4 colors
    ('border-top-color', 'lab(1 2 3)', True),
    ('border-top-color', 'canvas', True),  # system colors
    ('border-top-color', 'ActiveBorder', True),
    ('list-style-type', 'foo', True),  # any counter style name, CSS Lists 3
    ('list-style-type', 'hebrew', True),
    ('list-style-type', '"x"', True),
    ('list-style-type', 'symbols(cyclic "*")', True),
    ('list-style-image', 'linear-gradient(red, blue)', True),  # gradients
    ('margin-top', 'calc(1px)', True),
    ('padding-top', '-1px', False),  # negative padding is invalid
    ('font-weight', '750', True),  # CSS Fonts 4: any number from 1 to 1000
    ('font-weight', '1000', True),
    ('font-size', 'math', True),
    ('line-height', '-1', False),  # negative line heights are invalid
    ('font-family', 'default', False),  # reserved
    ('font-style', 'oblique 10deg', True),  # CSS Fonts 4
    ('font-stretch', '50%', True),
]


def test_compared_with_css_parser() -> None:
    profile = pytest.importorskip('css_parser').profile
    for name, value, ours in DIFFERENCES:
        assert matches(name, value) is ours
        assert bool(profile.validate(name, value)) is not ours, (name, value)
    # Everything else in the tables agrees, where css_parser knows the value at all (no CSS 3 or 4 syntax)
    agree = [
        ('border-top-style', 'solid'), ('border-top-style', '1px'), ('border-top-width', 'thin'),
        ('border-top-width', '10%'), ('border-top-color', 'red'), ('border-top-color', '1px'),
        ('list-style-type', 'disc'), ('list-style-type', 'inside'), ('list-style-position', 'inside'),
        ('list-style-image', 'url(x.png)'), ('list-style-image', 'disc'), ('margin-top', 'auto'),
        ('margin-top', '1'), ('padding-top', 'auto'), ('font-weight', 'bold'), ('font-weight', '0'),
        ('font-size', 'large'), ('font-size', '-1px'), ('line-height', 'normal'), ('font-family', 'A B, serif'),
        ('font-style', 'italic'), ('font-variant', 'small-caps'), ('font-stretch', 'condensed'),
    ]  # fmt: skip
    for name, value in agree:
        assert matches(name, value) is bool(profile.validate(name, value)), (name, value)


# The properties of css_parser's profiles (CSS 2.1, and the CSS 3 modules it knew), from css_parser 1.1
CSS_PARSER_PROPERTIES = frozenset(
    (
        'azimuth', 'background', 'background-attachment', 'background-color', 'background-image',
        'background-position', 'background-repeat', 'border', 'border-bottom', 'border-bottom-color',
        'border-bottom-left-radius', 'border-bottom-right-radius', 'border-bottom-style', 'border-bottom-width',
        'border-collapse', 'border-color', 'border-left', 'border-left-color', 'border-left-style',
        'border-left-width', 'border-radius', 'border-right', 'border-right-color', 'border-right-style',
        'border-right-width', 'border-spacing', 'border-style', 'border-top', 'border-top-color',
        'border-top-left-radius', 'border-top-right-radius', 'border-top-style', 'border-top-width', 'border-width',
        'bottom', 'box-shadow', 'box-sizing', 'break-after', 'break-before', 'break-inside', 'caption-side', 'clear',
        'clip', 'color', 'content', 'counter-increment', 'counter-reset', 'cue', 'cue-after', 'cue-before', 'cursor',
        'direction', 'display', 'elevation', 'empty-cells', 'fit', 'fit-position', 'float', 'font', 'font-family',
        'font-size', 'font-size-adjust', 'font-stretch', 'font-style', 'font-variant', 'font-weight', 'height',
        'image-orientation', 'left', 'letter-spacing', 'line-height', 'list-style', 'list-style-image',
        'list-style-position', 'list-style-type', 'margin', 'margin-bottom', 'margin-left', 'margin-right',
        'margin-top', 'max-height', 'max-width', 'min-height', 'min-width', 'nav-index', 'opacity', 'orphans',
        'outline', 'outline-color', 'outline-offset', 'outline-style', 'outline-width', 'overflow', 'overflow-x',
        'overflow-y', 'padding', 'padding-bottom', 'padding-left', 'padding-right', 'padding-top', 'page',
        'page-break-after', 'page-break-before', 'page-break-inside', 'pause', 'pause-after', 'pause-before', 'pitch',
        'pitch-range', 'play-during', 'position', 'quotes', 'resize', 'richness', 'right', 'size', 'speak',
        'speak-header', 'speak-numeral', 'speak-punctuation', 'speech-rate', 'src', 'stress', 'table-layout',
        'text-align', 'text-decoration', 'text-indent', 'text-shadow', 'text-transform', 'top', 'unicode-bidi',
        'unicode-range', 'vertical-align', 'visibility', 'voice-family', 'volume', 'white-space', 'widows', 'width',
        'word-spacing', 'z-index',
    )
)  # fmt: skip

# The values of VALID and INVALID that css_parser's profile.validate() accepts and kgcss does not, by reason.
# Every other disagreement is the other way round: kgcss accepts the syntax of newer specifications, which
# css_parser's profiles do not know (calc(), CSS Color 4, CSS Display 3, several layers of backgrounds,
# CSS-wide keywords in CSS 3 properties, and so on: see VALID).
CSS_PARSER_LAX = {
    # Negative values, which the specifications do not allow
    ('border-right-width', '-1px'), ('padding-bottom', '-1px'), ('padding-bottom', '-10%'), ('line-height', '-1'),
    ('width', '-1px'), ('height', '-10%'), ('min-width', '-1px'), ('max-height', '-1em'), ('border-spacing', '-1px'),
    ('border-top-left-radius', '-1px'), ('border-radius', '-1px'), ('box-shadow', '1px 2px -3px'),
    ('outline-width', '-1px'), ('text-shadow', '1px 1px -1px'), ('font-size-adjust', '-1'), ('size', '-1in'),
    ('pause-before', '-1s'), ('pitch', '-1hz'), ('pitch-range', '-1'), ('speech-rate', '-1'), ('volume', '-1'),
    ('padding', '-1px'), ('border-width', '-1px'), ('richness', '-1'), ('stress', '-1'),
    # orphans and widows are positive integers (CSS Fragmentation 3)
    ('orphans', '0'), ('orphans', '-1'), ('widows', '0'),
    # Angles and times need a unit, even for 0
    ('azimuth', '0'), ('pause-before', '0'),
    # Reserved words: CSS-wide keywords and default cannot be names
    ('font-family', 'inherit, serif'), ('font-family', 'default'), ('counter-increment', 'inherit c'),
    ('content', 'counter(none)'), ('counter-increment', 'none c'),
    # none is not a minimum size
    ('min-width', 'none'),
    # Parts of a shorthand given twice, or values in no grammar, which css_parser's regular expressions let through
    ('background', 'red blue'), ('background', 'url(a) url(b)'), ('background', 'no-repeat repeat-x'),
    ('background', '1px 2px 3px'), ('background', 'fixed fixed'), ('text-decoration', 'underline underline'),
    ('play-during', 'url(a) mix mix'), ('list-style', 'square circle'), ('list-style', 'inside outside'),
    ('font', 'italic italic italic italic 12px serif'),
    # hidden is not an outline style (CSS UI 4)
    ('outline-style', 'hidden'), ('outline', 'hidden'),
    # text-shadow has no spread and no inset (CSS Text Decoration 3)
    ('text-shadow', '1px 2px 3px 4px'), ('text-shadow', 'inset 1px 1px'),
    # auto was in a draft of css3-page, but is not in CSS Images 3
    ('image-orientation', 'auto'),
    # Beyond the last code point
    ('unicode-range', 'U+110000'),
}  # fmt: skip


def test_values_compared_with_css_parser() -> None:
    profile = pytest.importorskip('css_parser').profile
    profiles = pytest.importorskip('css_parser.profiles').properties
    assert set().union(*profiles.values()) == CSS_PARSER_PROPERTIES
    lax = set()
    for table in (VALID, INVALID):
        for name, values in table.items():
            if name in CSS_PARSER_PROPERTIES:
                for value in values:
                    if profile.validate(name, value) and not matches(name, value):
                        lax.add((name, value))
    assert lax == CSS_PARSER_LAX


def test_doctests() -> None:
    assert doctest.testmod(kgcss.grammar).failed == 0


def test_speed() -> None:
    # Under 2 µs for a keyword, 5 µs for a color, with the cache warm (generous bounds, for slow machines)
    for value, bound in (('solid', 2e-6), ('rgb(1 2 3)', 5e-6)):
        matches('border-top-style', value)
        t = min(timeit.repeat(partial(matches, 'border-top-style', value), number=1000, repeat=5)) / 1000
        assert t < bound * 5


@given(st.sampled_from(sorted(PROPERTIES)), st.text())
def test_any_text(name: str, text: str) -> None:
    assert matches(name, text) in (True, False)
    is_color(text)
