The css_parser-style facade
===========================

:mod:`kgcss.compat` gives css_parser-style objects for code written for
css_parser or cssutils: ``cssRules``, ``rulesOfType()``, ``selectorText``,
``getPropertyValue()``, ``setProperty()``, ``getCssText()``, the
``CSSRule`` type constants, ``parseString()``, ``parseStyle()`` and so on.

Its objects are live views of kgcss objects: changing a view changes the
kgcss object under it, and changes to the kgcss object show in the view.
:func:`kgcss.compat.wrap` gives the view of a kgcss object, and
:func:`kgcss.compat.unwrap` the kgcss object of a view. A program can use the
Pythonic API itself and hand views to code that expects css_parser, such as
plugins, without copying anything.

.. doctest::

   >>> import kgcss
   >>> from kgcss.compat import CSSRule, unwrap, wrap
   >>> sheet = kgcss.parse_stylesheet('p { font-size: 12pt } @media print { h1 { font-size: 2em } }')
   >>> view = wrap(sheet)
   >>> for rule in view.cssRules.rulesOfType(CSSRule.STYLE_RULE):
   ...     rule.style.setProperty('font-size', '24pt')
   >>> sheet.rules[0].style['font-size']
   '24pt'
   >>> view.cssRules[1].cssRules[0].selectorText
   'h1'
   >>> view.cssRules[0].style.getCssText(separator=' ')
   'font-size: 24pt'
   >>> unwrap(view) is sheet
   True

As in css_parser, a sheet's ``cssText`` is ``bytes``, in the encoding of its
``@charset`` rule, and specificity is the 4-tuple ``(inline, ids, classes,
types)``. Rules that css_parser did not know, such as ``@supports``, have the
type ``UNKNOWN_RULE``, but their rules are available in ``cssRules``.

Objects can be constructed as in css_parser: ``CSSStyleSheet()``,
``CSSStyleRule(selectorText, style)``, ``CSSPageRule(selectorText, style)``,
``CSSFontFaceRule(style)``, ``CSSMediaRule(mediaText)``,
``CSSStyleDeclaration(cssText)``, ``Property(name, value, priority)`` and
``PropertyValue(text)``. A declaration given as the style of a rule stays
live. The same constructors, given a kgcss object instead, give its view.

``valid`` says whether a property, or every declaration of a block, is valid.
It follows :func:`kgcss.matches`, so it accepts newer properties and values,
such as ``display: flex``, that css_parser rejected. Unknown property names
are invalid, as in css_parser, and a value with ``var()`` is valid, as it can
only be checked once computed. The components of a property's value are
views too, and assigning their ``cssText`` changes that component in the
property, keeping the rest of the value as written:

.. doctest::

   >>> from kgcss.compat import CSSStyleDeclaration, CSSStyleRule, CSSStyleSheet
   >>> style = CSSStyleDeclaration(cssText='margin: 1px 2px; color: red')
   >>> style.valid, CSSStyleDeclaration(cssText='width: 12pz').valid
   (True, False)
   >>> for value in style.getProperty('margin').propertyValue:
   ...     value.cssText = f'{value.value * 2}{value.dimension}'
   >>> style.getPropertyValue('margin')
   '2px 4px'
   >>> sheet = CSSStyleSheet()
   >>> sheet.insertRule(CSSStyleRule('p', style))
   0
   >>> sheet.cssText
   b'p {\n  margin: 2px 4px;\n  color: red;\n}'

The facade does not reproduce css_parser's bugs: custom properties and
``var()`` are kept, escapes in selectors are preserved, and text is written
as kgcss writes it. That differs from css_parser in the details, so compare
values rather than serialized text: declarations are indented by two spaces,
every declaration of a rule ends with ``;``, and longhands come in the order
of their grammar (the width, style and color of each border edge, where
calibre's old normalizer gave color, style and width). The single-line form
of a declaration block has no ``;`` after the last declaration, and writes
strings with single quotes, so that it is safe in a ``style=""`` attribute.
