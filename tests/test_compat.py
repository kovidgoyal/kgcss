# License: BSD-3-Clause Copyright: 2026, Kovid Goyal <kovid at kovidgoyal.net>

"""The css_parser-style facade, kgcss.compat.

The same script of css_parser operations runs on css_parser itself (when it is
installed) and on the facade, and what they see is compared. The editor demo
plugin of calibre's manual runs on the facade unchanged.
"""

import doctest
import importlib
import re
from collections.abc import Callable
from types import ModuleType
from typing import Any, cast

import pytest

import kgcss
import kgcss.compat
from kgcss.compat import CSSRule, CSSStyleSheet, parseString, parseStyle, unwrap, wrap


def test_doctests() -> None:
    assert doctest.testmod(kgcss.compat).failed == 0


# calibre's manual/plugin_examples/editor_demo/main.py, unchanged but for the font size number format
def magnify_stylesheet(sheet: Any, factor: float) -> None:  # noqa: ANN401
    for rule in sheet.cssRules.rulesOfType(CSSRule.STYLE_RULE):
        magnify_declaration(rule.style, factor)


def magnify_declaration(style: Any, factor: float) -> None:  # noqa: ANN401
    val = style.getPropertyValue('font-size')
    if not val:
        return
    num = re.search(r'[0-9.]+', val)
    if num is not None:
        n = num.group()
        val = val.replace(n, f'{float(n) * factor:g}')
        style.setProperty('font-size', val)


def test_editor_demo_plugin() -> None:
    sheet = parseString('p { font-size: 12pt } @media print { h1 { font-size: 2em } } a { color: red }')
    magnify_stylesheet(sheet, 2)
    # Only the top level style rules, as css_parser's rulesOfType gives them
    assert unwrap(sheet).rules[0].style['font-size'] == '24pt'  # ty: ignore[missing-attribute]
    assert unwrap(sheet).rules[1].rules[0].style['font-size'] == '2em'  # ty: ignore[missing-attribute]
    assert kgcss.compat.serialize(sheet, 'text/css', pretty_print=True) == unwrap(sheet).encode()
    block = parseStyle('font-size: 10px; color: red')
    magnify_declaration(block, 1.5)
    assert block.getCssText(separator=' ') == 'font-size: 15px; color: red'


def observe(css: Any, CSSRule: Any) -> list[object]:  # noqa: ANN401
    """What a program written for css_parser sees, as a list of observations. css is a module with
    parseString and parseStyle."""
    seen: list[object] = []
    sheet = css.parseString(
        '@charset "utf-8"; @import url(i.css) print; @namespace svg url(http://www.w3.org/2000/svg); '
        'a.x, #y > b { color: red !important; margin: 0 1px; background: url("p q.png") } '
        '/* c */ @media screen and (min-width: 1px) { p { font: italic 12px/1.2 "A B", serif } } '
        '@font-face { font-family: F; src: url(f.ttf) } @page :first { margin: 1in }'
    )
    rules = sheet.cssRules
    seen.append([(r.type, r.typeString) for r in rules])
    seen.append(len(rules))
    seen.append([r.selectorText for r in rules.rulesOfType(CSSRule.STYLE_RULE)])
    imp = rules[1]
    seen.append((imp.href, imp.media.mediaText))
    style_rule = rules[3]
    seen.append(style_rule.selectorText)
    seen.append([s.selectorText for s in style_rule.selectorList])
    seen.append([s.specificity for s in style_rule.selectorList])
    style = style_rule.style
    seen.append((style.getPropertyValue('color'), style.getPropertyPriority('color'), style.getPropertyValue('nope')))
    seen.append((style.length, style.item(0), style.item(99), 'margin' in style, style['margin']))
    prop = style.getProperty('color')
    seen.append((prop.name, prop.value, prop.priority, style.getProperty('nope')))
    value = style.getPropertyCSSValue('background')
    seen.append([(v.type, v.value) for v in value])
    seen.append(style.removeProperty('margin'))
    seen.append(style.removeProperty('margin'))
    style.setProperty('color', 'blue')
    seen.append((style.getPropertyValue('color'), style.getPropertyPriority('color')))
    style.setProperty('padding', '2px', 'important')
    seen.append([p.name for p in style.getProperties()])
    seen.append(style.getCssText(separator=' ').replace(';', ''))
    seen.append(rules[4].type)
    media = rules[5]
    seen.append((media.media.mediaText, media.cssRules[0].selectorText, media.cssRules[0].parentRule.type))
    font = media.cssRules[0].style.getPropertyCSSValue('font')
    if font is not None:
        seen.append([v.cssText for v in font])
    seen.append(rules[6].style.getPropertyValue('font-family'))
    seen.append((rules[7].selectorText, rules[7].style.getPropertyValue('margin')))
    seen.append(style_rule.parentStyleSheet is not None)
    sheet.deleteRule(4)
    seen.append(len(sheet.cssRules))
    seen.append(sheet.cssRules.index(sheet.cssRules[4]))
    i = sheet.insertRule('z { top: 0 }', len(sheet.cssRules))
    seen.append((i, sheet.cssRules[i].selectorText))
    sheet.deleteRule(sheet.cssRules[i])
    seen.append(len(sheet.cssRules))
    decl = css.parseStyle('a: b; a: c; d: e')
    seen.append((decl.getPropertyValue('a'), [p.value for p in decl.getProperties(all=True)], decl.keys()))
    return seen


# What differs, by observation index, and why: the facade follows kgcss
DIFFERENCES: dict[int, str] = {
    15: 'single-line text quotes strings with single quotes, so that it is safe in style=""',
}


def test_same_as_css_parser() -> None:
    import logging

    css_parser: ModuleType = pytest.importorskip('css_parser')
    # Imported dynamically: whether css_parser is installed (it has no type hints) differs between environments
    real_css_rule: type = importlib.import_module('css_parser.css').CSSRule

    css_parser.log.setLevel(logging.CRITICAL)
    real = observe(css_parser, real_css_rule)
    ours = observe(kgcss.compat, CSSRule)
    mismatches = [(i, a, b) for i, (a, b) in enumerate(zip(real, ours, strict=True)) if a != b]
    assert [i for i, _, _ in mismatches] == list(DIFFERENCES), mismatches


def test_values_like_css_parser() -> None:
    style = parseStyle('font: italic 12px/1.2 "A B", serif; background: url(x.png) #fff; width: calc(1px + 2px)')
    font = style.getPropertyCSSValue('font')
    assert font is not None
    assert [(v.type, v.cssText, v.value) for v in font] == [
        ('IDENT', 'italic', 'italic'),
        ('DIMENSION', '12px', 12),
        ('NUMBER', '1.2', 1.2),
        ('STRING', '"A B"', 'A B'),
        ('IDENT', 'serif', 'serif'),
    ]
    assert font[1].dimension == 'px'
    bg = style.getPropertyCSSValue('background')
    assert bg is not None
    assert (bg[0].type, bg[0].uri, bg.length, bg.item(5)) == ('URI', 'x.png', 2, None)
    width = style.getPropertyCSSValue('width')
    assert width is not None
    assert (width[0].type, width[0].name) == ('FUNCTION', 'calc')
    width.cssText = '3px'
    assert style.getPropertyValue('width') == '3px'


def test_views_are_live() -> None:
    sheet = kgcss.parse_stylesheet('a { color: red } @supports (display: grid) { b { c: d } }')
    view = wrap(sheet)
    assert isinstance(view, CSSStyleSheet)
    assert unwrap(view) is sheet
    # Changes through the view are in the kgcss objects, and the other way round
    rule = view.cssRules[0]
    rule.style.setProperty('margin', '0')  # ty: ignore[missing-attribute]
    assert sheet.rules[0].style['margin'] == '0'  # ty: ignore[missing-attribute]
    sheet.rules[0].selector_text = 'p'  # ty: ignore[missing-attribute]
    assert rule.selectorText == 'p'  # ty: ignore[missing-attribute]
    # Views of the same object are equal and hash alike
    assert view.cssRules[0] == rule
    assert hash(view.cssRules[0]) == hash(rule)
    assert view.cssRules[0] != view.cssRules[1]
    assert rule in view.cssRules
    # @supports is an unknown rule to css_parser, but its rules are there
    supports = view.cssRules[1]
    assert (supports.type, supports.typeString) == (CSSRule.UNKNOWN_RULE, 'UNKNOWN_RULE')
    assert supports.atkeyword == '@supports'  # ty: ignore[missing-attribute]
    assert supports.cssRules[0].selectorText == 'b'  # ty: ignore[missing-attribute]
    supports.insertRule('e { f: g }')  # ty: ignore[missing-attribute]
    assert [r.selector_text for r in sheet.iter_rules(kgcss.RuleType.STYLE)] == ['p', 'b', 'e']
    # wrap() works on rules, blocks and properties too
    block = sheet.rules[0].style  # ty: ignore[missing-attribute]
    assert unwrap(wrap(block)) is block
    assert unwrap(wrap(sheet.rules[0])) is sheet.rules[0]
    prop = block.get_property('color')
    assert prop is not None
    assert wrap(prop).value == 'red'
    with pytest.raises(TypeError):
        wrap('a')  # ty: ignore[no-matching-overload]


def test_wrap_types_rules_by_class() -> None:
    sheet = kgcss.parse_stylesheet(
        '@charset "utf-8"; @import "x.css"; @namespace svg url(http://www.w3.org/2000/svg); a {} @media print {}'
        ' @page { @top-left {} } @font-face {} @supports (a: b) {} @unknown; /* c */'
    )
    rules = sheet.rules
    charset, imp, ns, style, media, page, font_face, supports, unknown, comment = rules
    assert isinstance(charset, kgcss.CharsetRule)
    assert isinstance(imp, kgcss.ImportRule)
    assert isinstance(ns, kgcss.NamespaceRule)
    assert isinstance(style, kgcss.StyleRule)
    assert isinstance(media, kgcss.MediaRule)
    assert isinstance(page, kgcss.PageRule)
    assert isinstance(font_face, kgcss.FontFaceRule)
    assert isinstance(supports, kgcss.RuleContainer)
    assert isinstance(unknown, kgcss.UnknownAtRule)
    assert isinstance(comment, kgcss.Comment)
    margin = page.rules[0]
    assert isinstance(margin, kgcss.MarginRule)
    # The overloads type the views by class, so that no isinstance() is needed: these
    # annotations are checked by ty, the asserts at run time
    views: tuple[
        kgcss.compat.CSSCharsetRule,
        kgcss.compat.CSSImportRule,
        kgcss.compat.CSSNamespaceRule,
        kgcss.compat.CSSStyleRule,
        kgcss.compat.CSSMediaRule,
        kgcss.compat.CSSPageRule,
        kgcss.compat.CSSFontFaceRule,
        kgcss.compat.CSSGroupingRule,
        kgcss.compat.CSSUnknownRule,
        kgcss.compat.CSSComment,
        kgcss.compat.CSSMarginRule,
    ] = (
        wrap(charset),
        wrap(imp),
        wrap(ns),
        wrap(style),
        wrap(media),
        wrap(page),
        wrap(font_face),
        wrap(supports),
        wrap(unknown),
        wrap(comment),
        wrap(margin),
    )
    expected = (
        'CSSCharsetRule', 'CSSImportRule', 'CSSNamespaceRule', 'CSSStyleRule', 'CSSMediaRule', 'CSSPageRule',
        'CSSFontFaceRule', 'CSSGroupingRule', 'CSSUnknownRule', 'CSSComment', 'CSSMarginRule',
    )  # fmt: skip
    assert [type(v).__name__ for v in views] == list(expected)
    unwrapped: kgcss.StyleRule = unwrap(views[3])
    assert unwrapped is style
    assert views[3].selectorText == 'a'
    assert views[4].media.mediaText == 'print'


def test_sheet_api() -> None:
    sheet = parseString(b'@charset "latin1"; a { content: "\xe9" }')
    assert sheet.encoding == 'windows-1252'  # the WHATWG encoding for the label latin1
    assert sheet.cssText == '@charset "latin1";\na {\n  content: "\xe9";\n}'.encode('latin1')
    assert sheet.cssRules[0].encoding == 'latin1'  # ty: ignore[missing-attribute]
    sheet.cssText = 'b { c: d }'
    assert [r.selectorText for r in sheet] == ['b']  # ty: ignore[missing-attribute]
    # add() puts @import where it is valid; insertRule() and add() copy rules from other sheets
    other = parseString('x { y: z }')
    assert sheet.add('@import "i.css";') == 0
    assert sheet.add(other.cssRules[0]) == 2
    assert unwrap(sheet.cssRules[2]) is not unwrap(other.cssRules[0])
    sheet.cssRules.append('w { v: u }')
    del sheet.cssRules[0]
    sheet.cssRules.remove(sheet.cssRules[0])
    assert [r.cssText for r in sheet.cssRules] == ['x {\n  y: z;\n}', 'w {\n  v: u;\n}']
    assert sheet.cssRules.item(5) is None
    assert sheet.cssRules[0:1][0].cssText.startswith('x')
    # URLs
    sheet = parseString('@import "a.css"; b { background: url(c.png) }')
    assert list(kgcss.compat.getUrls(sheet)) == ['a.css', 'c.png']
    kgcss.compat.replaceUrls(sheet, str.upper, ignoreImportRules=True)
    assert list(kgcss.compat.getUrls(sheet)) == ['a.css', 'C.PNG']
    # Namespaces, media, comments, rules from text
    sheet = parseString('@media print { a {} } /* c */')
    media = sheet.cssRules[0]
    media.media.appendMedium('screen')  # ty: ignore[missing-attribute]
    assert media.media.mediaText == 'print, screen'  # ty: ignore[missing-attribute]
    media.media.deleteMedium('print')  # ty: ignore[missing-attribute]
    assert (media.media.length, media.media.item(0)) == (1, 'screen')  # ty: ignore[missing-attribute]
    assert sheet.cssRules[1].type == CSSRule.COMMENT
    sheet.namespaces['h'] = 'http://www.w3.org/1999/xhtml'
    assert b'@namespace h' in sheet.cssText
    assert kgcss.compat.parseRule('@page { margin: 0 }').type == CSSRule.PAGE_RULE


def test_property_api() -> None:
    block = parseStyle('widows: 2 !IMPORTANT')
    prop = block.getProperty('widows')
    assert prop is not None
    assert (prop.priority, prop.literalpriority, prop.cssText) == ('important', '!IMPORTANT', 'widows: 2 !important')
    prop.name = '-calibre-removed-widows'
    assert block.keys() == ['-calibre-removed-widows']
    new = kgcss.compat.Property('color', 'red')
    block.setProperty(new)
    block['margin'] = '0'
    del block['-calibre-removed-widows']
    assert block.getCssText(separator=' ') == 'color: red; margin: 0'
    assert block.getCssText() == 'color: red;\nmargin: 0;'
    with pytest.raises(ValueError, match='value'):
        block.setProperty('top')
    block.cssText = 'a: b'
    assert len(block) == 1


@pytest.mark.parametrize(
    ('name', 'fn'),
    [
        ('parseString', lambda: kgcss.compat.parseString('a{}')),
        ('parseStyle', lambda: kgcss.compat.parseStyle('a: b')),
    ],
)
def test_entry_points(name: str, fn: Callable[[], object]) -> None:
    assert fn() is not None
    assert name in kgcss.compat.__all__


def observe_constructed(css: Any) -> list[object]:  # noqa: ANN401
    """What a program that constructs css_parser objects sees. css has the classes of css_parser.css."""
    seen: list[object] = []
    # The snippets of the porting notes of the Editor Chains plugin
    s = css.CSSStyleSheet()
    r = css.CSSStyleRule()
    r.cssText = '.a { color: red }'
    s.insertRule(r)
    seen.append((len(s.cssRules), s.cssRules[0].selectorText, s.cssRules[0].style.getPropertyValue('color')))
    d = css.CSSStyleDeclaration(cssText='margin: 1px 2px; color: red')
    seen.append(d.valid)
    seen.append(css.CSSStyleDeclaration(cssText='width: 12pz').valid)
    rule = css.CSSStyleRule(selectorText='', style=d)
    seen.append(rule.selectorText)
    for v in d.getProperty('margin').propertyValue:
        v.cssText = f'{v.value * 2}{v.dimension}'
    seen.append((d.getPropertyValue('margin'), rule.style.getPropertyValue('margin')))
    pv = css.PropertyValue('1px 2px')
    seen.append((len(pv), [v.cssText for v in pv]))
    # Constructors with positional arguments
    seen.append(css.CSSStyleDeclaration('color: red').getPropertyValue('color'))
    r = css.CSSStyleRule('a', css.CSSStyleDeclaration('color: red'))
    seen.append((r.selectorText, r.style.getPropertyValue('color')))
    page = css.CSSPageRule(':first', css.CSSStyleDeclaration('margin: 1in'))
    seen.append((page.selectorText, page.style.getPropertyValue('margin')))
    font_face = css.CSSFontFaceRule(style=css.CSSStyleDeclaration('font-family: F'))
    seen.append(font_face.style.getPropertyValue('font-family'))
    seen.append((css.CSSMediaRule().media.mediaText, css.CSSMediaRule('print').media.mediaText))
    # Changing values
    d = css.CSSStyleDeclaration('border: 1px solid red; margin: 1px 2px 3px')
    prop = d.getProperty('border')
    prop.propertyValue[2].cssText = 'blue'
    prop.propertyValue.item(0).cssText = '2px'
    seen.append(d.getPropertyValue('border'))
    margin = d.getProperty('margin').propertyValue
    margin[-1].cssText = '4px'
    seen.append(d.getPropertyValue('margin'))
    # Validity
    seen.append([css.Property(n, v).valid for n, v in (('color', 'red'), ('color', '1px'), ('colour', 'red'))])
    blocks = [
        '', 'color: red; foo: 1', 'width: 1px; width: abc', 'margin: 1px 2px 3px 4px 5px', 'margin: abc',
        'font: bold 12px serif', 'text-align: middle', 'text-align: justify', 'display: block', 'display: foo',
        'page-break-before: always', 'page-break-before: sometimes', 'color: 1px',
        'background: url(x) no-repeat', 'z-index: 1.5', 'text-decoration: underline overline',
    ]  # fmt: skip
    seen.append([(b, css.CSSStyleDeclaration(b).valid) for b in blocks])
    return seen


def test_constructed_same_as_css_parser() -> None:
    import logging

    css_parser: ModuleType = pytest.importorskip('css_parser')
    css_parser.log.setLevel(logging.CRITICAL)
    real = observe_constructed(importlib.import_module('css_parser.css'))
    ours = observe_constructed(kgcss.compat)
    assert real == ours


def test_constructed() -> None:
    seen = observe_constructed(kgcss.compat)
    assert seen[:4] == [(1, '.a', 'red'), True, False, '']
    assert seen[4] == ('2px 4px', '2px 4px')
    assert seen[5] == (2, ['1px', '2px'])
    assert seen[-4:-2] == ['2px solid blue', '1px 2px 4px']
    assert seen[-2] == [True, False, False]
    assert [b for b, valid in cast('list[tuple[str, bool]]', seen[-1]) if valid] == [
        '', 'font: bold 12px serif', 'text-align: justify', 'display: block', 'page-break-before: always',
        'background: url(x) no-repeat', 'text-decoration: underline overline',
    ]  # fmt: skip


def test_constructors() -> None:
    from kgcss.compat import (
        CSSFontFaceRule,
        CSSMediaRule,
        CSSPageRule,
        CSSStyleDeclaration,
        CSSStyleRule,
        PropertyValue,
    )

    # Wrapping kgcss objects works as before, and gives views of the same objects
    sheet = kgcss.parse_stylesheet('a { color: red } @media print { b { c: d } } @page :first { margin: 0 } '
                                   '@font-face { src: url(f) }')  # fmt: skip
    for rule in sheet.rules:
        view = wrap(rule)
        assert type(view)(rule) == view
        assert unwrap(view) is rule
    assert unwrap(CSSStyleSheet(sheet)) is sheet
    block = kgcss.parse_style('color: red')
    assert unwrap(CSSStyleDeclaration(block)) is block
    assert unwrap(CSSStyleDeclaration(cssText=block)) is block
    # New objects
    assert len(unwrap(CSSStyleSheet()).rules) == 0
    assert unwrap(CSSStyleSheet('http://x/a.css')).href == 'http://x/a.css'
    assert CSSStyleSheet(href='b.css').href == 'b.css'
    assert isinstance(unwrap(CSSStyleRule()), kgcss.StyleRule)
    assert CSSStyleRule().selectorText == ''
    assert CSSStyleRule('a, b', 'color: red').cssText == 'a, b {\n  color: red;\n}'
    assert CSSPageRule().selectorText == ''
    assert CSSPageRule(style='margin: 1in').style.getPropertyValue('margin') == '1in'
    assert CSSFontFaceRule('font-family: F').style.getPropertyValue('font-family') == 'F'
    assert CSSFontFaceRule().style.length == 0
    assert CSSMediaRule('print and (color)').media.mediaText == 'print and (color)'
    assert CSSStyleDeclaration().cssText == ''
    assert CSSStyleDeclaration(cssText='color: red', parentRule=None).getPropertyValue('color') == 'red'
    # A style given as a view stays live, and can be applied to an existing rule
    style = CSSStyleDeclaration('color: red')
    rule = CSSStyleRule(sheet.rules[0], style=style)  # ty: ignore[invalid-argument-type]
    assert unwrap(rule) is sheet.rules[0]
    style.setProperty('color', 'blue')
    assert sheet.rules[0].style['color'] == 'blue'
    assert unwrap(rule.style) is unwrap(style)
    # PropertyValue from text, or from a property
    value = PropertyValue('1px  rgb(1, 2, 3) / 2px')
    assert [v.cssText for v in value] == ['1px', 'rgb(1, 2, 3)', '2px']
    assert value.cssText == '1px  rgb(1, 2, 3) / 2px'
    assert len(PropertyValue()) == 0
    prop = kgcss.Property('margin', '1px 2px')
    assert len(PropertyValue(prop)) == 2
    assert unwrap(kgcss.compat.Property(prop)) is prop


def test_values_are_writable() -> None:
    from kgcss.compat import Property, Value

    prop = Property('margin', '1px /* a */  2px')
    value = prop.propertyValue
    value[0].cssText = '3px'
    assert prop.value == '3px /* a */  2px'
    # Values know their index, so a view can be written more than once, and its cssText follows
    v = value[-1]
    v.cssText = '4px'
    assert isinstance(v.value, int)
    v.cssText = f'{v.value * 2}{v.dimension}'
    assert (v.cssText, prop.value) == ('8px', '3px /* a */  8px')
    font = Property('font', 'italic 12px/1.2 "A", serif')
    for v in font.propertyValue:
        if v.type == 'DIMENSION':
            v.cssText = '10pt'
        elif v.type == 'STRING':
            v.cssText = '"B C"'
    assert font.value == 'italic 10pt/1.2 "B C", serif'
    # Empty text removes the component, with a separator next to it, and the iteration goes on
    prop = Property('margin', '1px 2px 3px')
    seen = []
    for v in prop.propertyValue:
        seen.append(v.cssText)
        if v.cssText == '1px':
            v.cssText = ''
    assert prop.value == '2px 3px'
    assert seen == ['1px', '2px', '3px']
    prop = Property('font-family', 'a, b, c')
    values = list(prop.propertyValue)
    values[0].cssText = ''
    values[2].cssText = ' '
    assert prop.value == 'b'
    values[1].cssText = 'x'
    assert prop.value == 'x'
    with pytest.raises(ValueError, match='was removed'):
        values[0].cssText = 'y'
    # Writes that add components: each value keeps its own component, and the iteration visits only the
    # components there when it began
    prop = Property('margin', '1px 2px')
    for v in prop.propertyValue:
        v.cssText = v.cssText + ' 0'
    assert prop.value == '1px 0 2px 0'
    value = prop.propertyValue
    first, last = value[0], value[-1]
    first.cssText = 'a b c'
    last.cssText = 'z'
    assert prop.value == 'a b c 0 2px z'
    assert (first.cssText, last.cssText, value[-1].cssText) == ('a', 'z', 'z')
    # Values hash and compare alike before and after a write, and by their component in a PropertyValue
    prop = Property('margin', '1px 2px')
    value = prop.propertyValue
    first = value[0]
    seen_values = {first}
    first.cssText = '5px'
    assert first in seen_values
    assert value[0] == first
    assert value[1] != first
    assert hash(value[0]) == hash(first)
    # After a change of the property in another way, the values of before cannot be written
    prop.value = '7px'
    with pytest.raises(ValueError, match='was changed'):
        first.cssText = '6px'
    assert [v.cssText for v in value] == ['7px']
    # Values not from a property cannot be written
    lone = Value(kgcss.parse_value('red')[0])
    with pytest.raises(AttributeError, match='not part of a PropertyValue'):
        lone.cssText = 'blue'
    assert lone.cssText == 'red'
    # Values that are not text are an error, as in kgcss
    with pytest.raises(TypeError):
        Property('x', ('a', 'b'))


@pytest.mark.parametrize(
    ('css', 'valid'),
    [
        ('', True),
        ('color: red; margin: 0 auto', True),
        ('COLOR: RED', True),
        ('color: red !important', True),
        ('colour: red', False),  # unknown property
        ('transform: rotate(10deg)', True),  # known, but without a grammar in kgcss
        ('-webkit-hyphens: auto', True),  # vendor prefixes are not checked
        ('--x: anything at all', True),
        ('--x:', True),
        ('width: var(--w)', True),  # valid until computed
        ('margin: var(--a) 1px 2px 3px 4px', True),
        ('color: rgb(var(--r), 0, 0)', True),
        ('color:', False),
        ('color: red; width: abc', False),
        ('width: 1px; width: abc', False),  # overridden declarations count too
        ('color: "abc', False),  # parse errors
        ('color red; width: 1px', False),
        ('a: url(x y)', False),
        ('margin: 1px 2px 3px 4px 5px', False),  # a shorthand that cannot be expanded
        ('font: 12px', False),
        ('font: 12px serif', True),
    ],
)
def test_valid(css: str, valid: bool) -> None:
    style = parseStyle(css)
    assert style.valid is valid
    if not unwrap(style).errors and len(unwrap(style).items) == 1:
        (prop,) = style.getProperties(all=True)
        assert prop.valid is valid


def test_valid_descriptors() -> None:
    # Descriptor names are not checked in @font-face and @page, nor are the values of @font-face descriptors
    # other than src and unicode-range, whose syntax differs from the properties of the same name
    sheet = parseString(
        '@font-face { font-family: F; src: url(f.woff2) format("woff2"); font-weight: 100 900; font-display: swap;'
        ' unicode-range: U+0-7F } @page { size: A4; marks: crop; margin: 1in }'
    )
    for rule in sheet.cssRules:
        assert rule.style.valid  # ty: ignore[missing-attribute]
    for css in ('@font-face { src: "f.woff2" }', '@font-face { unicode-range: U+110000 }', '@page { size: A9 }',
                '@page { margin: x }', '@font-face { font-weight: }'):  # fmt: skip
        assert not parseString(css).cssRules[0].style.valid, css  # ty: ignore[missing-attribute]
    # Outside those rules, they are unknown properties
    assert not parseStyle('font-display: swap').valid
    assert not parseStyle('src: url(f.woff2)').valid
    assert not parseStyle('unicode-range: U+0-7F').valid


def test_valid_in_sheets() -> None:
    # The parse errors of the blocks of a sheet count, as for declarations parsed from text
    sheet = parseString('a { width: 1px; foo; color: red } b { color: red } c { d: url(x y) } e { color: red }')
    assert [r.style.valid for r in sheet.cssRules] == [False, True, False, True]  # ty: ignore[missing-attribute]
    # They describe the text that was parsed, until it is replaced
    style = sheet.cssRules[0].style  # ty: ignore[missing-attribute]
    style.removeProperty('width')
    assert not style.valid
    style.cssText = 'color: red'
    assert style.valid
