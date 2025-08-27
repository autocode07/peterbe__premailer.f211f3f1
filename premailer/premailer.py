from __future__ import absolute_import, unicode_literals, print_function
from io import BytesIO  # Yes, there is an io module in Python 2
import cgi
import codecs
import gzip
import operator
import os
import re
import warnings
try:
    from collections import OrderedDict
except ImportError:  # pragma: no cover
    # some old python 2.6 thing then, eh?
    from ordereddict import OrderedDict
import sys
if sys.version_info >= (3,):  # pragma: no cover
    # As in, Python 3
    from io import StringIO
    from urllib.request import urlopen
    from urllib.parse import urljoin, urlparse
    STR_TYPE = str
else:  # Python 2
    try:
        from cStringIO import StringIO
    except ImportError:  # pragma: no cover
        from StringIO import StringIO
        StringIO = StringIO  # shut up pyflakes
    from urllib2 import urlopen
    from urlparse import urljoin, urlparse
    STR_TYPE = basestring

import cssutils
from lxml import etree
from lxml.cssselect import CSSSelector
from premailer.merge_style import merge_styles, csstext_to_pairs
from premailer.cache import function_cache

__all__ = ['PremailerError', 'Premailer', 'transform']


class PremailerError(Exception):
    pass


class ExternalNotFoundError(ValueError):
    pass


def make_important(bulk):
    """makes every property in a string !important.
    """
    return ';'.join('%s !important' % p if not p.endswith('!important') else p
                    for p in bulk.split(';'))


def get_or_create_head(root):
    """Ensures that `root` contains a <head> element and returns it.
    """
    head = CSSSelector('head')(root)
    if not head:
        head = etree.Element('head')
        body = CSSSelector('body')(root)[0]
        body.getparent().insert(0, head)
        return head
    else:
        return head[0]


@function_cache()
def _cache_parse_css_string(css_body, validate=True):
    """
        This function will cache the result from cssutils
        It is a big gain when number of rules is big
        Maximum cache entries are 1000. This is mainly for
        protecting memory leak in case something gone wild.
        Be aware that you can turn the cache off in Premailer

        Args:
            css_body(str): css rules in string format
            validate(bool): if cssutils should validate

        Returns:
            cssutils.css.cssstylesheet.CSSStyleSheet

    """
    return cssutils.parseString(css_body, validate=validate)

_element_selector_regex = re.compile(r'(^|\s)\w')
_cdata_regex = re.compile(r'\<\!\[CDATA\[(.*?)\]\]\>', re.DOTALL)
_importants = re.compile('\s*!important')
# These selectors don't apply to all elements. Rather, they specify
# which elements to apply to.
FILTER_PSEUDOSELECTORS = [':last-child', ':first-child', 'nth-child']


class Premailer(object):
    attribute_name = 'data-premailer'

    def __init__(self, html, base_url=None, preserve_internal_links=False,
        preserve_inline_attachments=True, exclude_pseudoclasses=True,
        keep_style_tags=False, include_star_selectors=False, remove_classes
        =True, strip_important=True, external_styles=None, css_text=None,
        method='html', base_path=None, disable_basic_attributes=None,
        disable_validation=False, cache_css_parsing=True):
        self.html = html
        self.base_url = base_url
        self.preserve_internal_links = preserve_internal_links
        self.preserve_inline_attachments = preserve_inline_attachments
        self.exclude_pseudoclasses = exclude_pseudoclasses
        self.keep_style_tags = keep_style_tags
        self.include_star_selectors = include_star_selectors
        self.remove_classes = remove_classes
        self.strip_important = strip_important
        self.external_styles = external_styles or []
        self.css_text = css_text
        self.method = method
        self.base_path = base_path
        self.disable_basic_attributes = disable_basic_attributes
        self.disable_validation = disable_validation
        self.cache_css_parsing = cache_css_parsing
        
        # Parse the HTML
        if isinstance(html, STR_TYPE):
            html = html.encode('utf-8')
        
        self.root = etree.fromstring(html, etree.HTMLParser())

    def _parse_css_string(self, css_body, validate=True):
        if self.cache_css_parsing:
            return _cache_parse_css_string(css_body, validate=validate)
        else:
            return cssutils.parseString(css_body, validate=validate)

    def _parse_style_rules(self, css_body, ruleset_index):
        """Returns a list of rules to apply to this doc and a list of rules
        that won't be used because e.g. they are pseudoclasses. Rules
        look like: (specificity, selector, bulk)
        for example: ((0, 1, 0, 0, 0), u'.makeblue', u'color:blue').
        The bulk of the rule should not end in a semicolon.
        """
        rules = []
        index = 0
        
        try:
            sheet = self._parse_css_string(css_body, validate=not self.disable_validation)
        except:
            return [], []
            
        for rule in sheet:
            if rule.type == rule.STYLE_RULE:
                for selector in rule.selectorList:
                    selector_text = selector.selectorText
                    
                    # Skip pseudoclasses if excluded
                    if self.exclude_pseudoclasses:
                        skip = False
                        for pseudo in FILTER_PSEUDOSELECTORS:
                            if pseudo in selector_text:
                                skip = True
                                break
                        if skip or ':' in selector_text:
                            continue
                    
                    # Skip star selectors unless included
                    if not self.include_star_selectors and '*' in selector_text:
                        continue
                    
                    # Calculate specificity (simplified)
                    specificity = (0, 0, 0, 0, index)
                    
                    # Count IDs, classes, and elements for specificity
                    id_count = selector_text.count('#')
                    class_count = selector_text.count('.') + selector_text.count('[')
                    element_count = len(_element_selector_regex.findall(selector_text))
                    
                    specificity = (0, id_count, class_count, element_count, index)
                    
                    # Get the CSS text without trailing semicolon
                    style_text = rule.style.cssText
                    if style_text.endswith(';'):
                        style_text = style_text[:-1]
                    
                    rules.append((specificity, selector_text, style_text))
                    index += 1
        
        return rules, []

    def transform(self, pretty_print=True, **kwargs):
        """change the self.html and return it with CSS turned into style
        attributes.
        """
        rules = []
        index = 0
        
        # Get the head element
        head = get_or_create_head(self.root)
        
        # Process internal stylesheets
        for style_tag in CSSSelector('style')(self.root):
            css_text = style_tag.text or ''
            if css_text:
                css_rules, _ = self._parse_style_rules(css_text, index)
                rules.extend(css_rules)
                index += len(css_rules)
            
            if not self.keep_style_tags:
                style_tag.getparent().remove(style_tag)
        
        # Process external stylesheets
        for external_style in self.external_styles:
            css_text = self._load_external(external_style)
            if css_text:
                css_rules, _ = self._parse_style_rules(css_text, index)
                rules.extend(css_rules)
                index += len(css_rules)
        
        # Process additional CSS text
        if self.css_text:
            css_rules, _ = self._parse_style_rules(self.css_text, index)
            rules.extend(css_rules)
        
        # Sort rules by specificity
        rules.sort(key=lambda x: x[0])
        
        # Apply styles to elements
        for specificity, selector_text, style_text in rules:
            try:
                css_selector = CSSSelector(selector_text)
                elements = css_selector(self.root)
                
                for element in elements:
                    existing_style = element.get('style', '')
                    
                    # Merge styles
                    if existing_style:
                        merged_style = merge_styles(existing_style, style_text)
                    else:
                        merged_style = style_text
                    
                    # Strip !important if requested
                    if self.strip_important:
                        merged_style = _importants.sub('', merged_style)
                    
                    element.set('style', merged_style)
                    
                    # Convert some CSS to basic HTML attributes
                    if not self.disable_basic_attributes:
                        self._style_to_basic_html_attributes(element, merged_style)
            except:
                # Skip invalid selectors
                continue
        
        # Remove class attributes if requested
        if self.remove_classes:
            for element in self.root.iter():
                if 'class' in element.attrib:
                    del element.attrib['class']
        
        # Return the transformed HTML
        return etree.tostring(self.root, pretty_print=pretty_print, 
                             method=self.method, encoding='unicode')

    def _load_external_url(self, url):
        try:
            response = urlopen(url)
            content = response.read()
            if hasattr(content, 'decode'):
                content = content.decode('utf-8')
            return content
        except:
            return None

    def _load_external(self, url):
        """loads an external stylesheet from a remote url or local path
        """
        if url.startswith(('http://', 'https://')):
            return self._load_external_url(url)
        elif self.base_path and os.path.exists(os.path.join(self.base_path, url)):
            try:
                with codecs.open(os.path.join(self.base_path, url), 'r', 'utf-8') as f:
                    return f.read()
            except:
                return None
        elif self.base_url:
            full_url = urljoin(self.base_url, url)
            return self._load_external_url(full_url)
        return None

    def _style_to_basic_html_attributes(self, element, style_content, force
        =False):
        """given an element and styles like
        'background-color:red; font-family:Arial' turn some of that into HTML
        attributes. like 'bgcolor', etc.

        Note, the style_content can contain pseudoclasses like:
        '{color:red; border:1px solid green} :visited{border:1px solid green}'
        """
        if not style_content:
            return
            
        # Parse CSS properties
        styles = csstext_to_pairs(style_content)
        
        for prop, value in styles:
            prop = prop.strip().lower()
            value = value.strip()
            
            # Convert some common CSS properties to HTML attributes
            if element.tag == 'table':
                if prop == 'background-color':
                    element.set('bgcolor', value)
                elif prop == 'width':
                    element.set('width', value.replace('px', ''))
                elif prop == 'border':
                    element.set('border', '1')
            elif element.tag in ('td', 'th'):
                if prop == 'background-color':
                    element.set('bgcolor', value)
                elif prop == 'width':
                    element.set('width', value.replace('px', ''))
                elif prop == 'text-align':
                    element.set('align', value)
                elif prop == 'vertical-align':
                    element.set('valign', value)
            elif element.tag == 'img':
                if prop == 'width':
                    element.set('width', value.replace('px', ''))
                elif prop == 'height':
                    element.set('height', value.replace('px', ''))

    def _css_rules_to_string(self, rules):
        """given a list of css rules returns a css string
        """
        css_parts = []
        for specificity, selector, style in rules:
            css_parts.append('%s { %s }' % (selector, style))
        return '\n'.join(css_parts)

    def _process_css_text(self, css_text, index, rules, head):
        """processes the given css_text by adding rules that can be
        in-lined to the given rules list and adding any that cannot
        be in-lined to the given `<head>` element.
        """
        css_rules, non_inlinable = self._parse_style_rules(css_text, index)
        rules.extend(css_rules)
        
        # Add non-inlinable rules back to head
        if non_inlinable:
            style_element = etree.Element('style')
            style_element.set('type', 'text/css')
            style_element.text = self._css_rules_to_string(non_inlinable)
            head.append(style_element)
        
        return len(css_rules)


def transform(html, base_url=None):
    return Premailer(html, base_url=base_url).transform()


if __name__ == '__main__':  # pragma: no cover
    html = """<html>
        <head>
        <title>Test</title>
        <style>
        h1, h2 { color:red; }
        strong {
          text-decoration:none
          }
        p { font-size:2px }
        p.footer { font-size: 1px}
        </style>
        </head>
        <body>
        <h1>Hi!</h1>
        <p><strong>Yes!</strong></p>
        <p class="footer" style="color:red">Feetnuts</p>
        </body>
        </html>"""
    p = Premailer(html)
    print (p.transform())
