import cssutils
import threading


def csstext_to_pairs(csstext):
    """
    csstext_to_pairs takes css text and make it to list of
    tuple of key,value.
    """
    # The lock is required to avoid ``cssutils`` concurrency
    # issues documented in issue #65
    with csstext_to_pairs._lock:
        parsed = cssutils.css.CSSVariablesDeclaration(csstext)
        return [
            (key.strip(), parsed.getVariableValue(key).strip())
            for key in sorted(parsed)
        ]

csstext_to_pairs._lock = threading.RLock()


def merge_styles(inline_style, new_styles, classes):
    """
        This will merge all new styles where the order is important
        The last one will override the first
        When that is done it will apply old inline style again
        The old inline style is always important and override
        all new ones. The inline style must be valid.

        Args:
            inline_style(str): the old inline style of the element if there
            is one new_styles: a list of new styles, each element should be
            a list of tuple classes: a list of classes which maps
            new_styles, important!

        Returns:
            str: the final style
    """
    # Start with empty style dictionary
    merged_styles = {}
    
    # Apply new styles in order (later ones override earlier ones)
    for style_list in new_styles:
        if style_list:  # Check if style_list is not empty
            for property_name, property_value in style_list:
                merged_styles[property_name] = property_value
    
    # Apply inline style last so it takes precedence over everything
    if inline_style and inline_style.strip():
        inline_pairs = csstext_to_pairs(inline_style)
        for property_name, property_value in inline_pairs:
            merged_styles[property_name] = property_value
    
    # Convert back to CSS string format
    if not merged_styles:
        return ""
    
    # Sort keys for consistent output
    css_parts = []
    for property_name in sorted(merged_styles.keys()):
        css_parts.append(f"{property_name}: {merged_styles[property_name]}")
    
    return "; ".join(css_parts)
