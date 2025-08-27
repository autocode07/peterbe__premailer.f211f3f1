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
    # Dictionary to accumulate all styles
    final_styles = {}
    
    # Process new styles in order (later ones override earlier ones)
    for style_list in new_styles:
        if style_list:  # Check if not empty
            for key, value in style_list:
                final_styles[key] = value
    
    # Apply inline style last (highest priority)
    if inline_style and inline_style.strip():
        inline_pairs = csstext_to_pairs(inline_style)
        for key, value in inline_pairs:
            final_styles[key] = value
    
    # Convert back to CSS string format
    if not final_styles:
        return ""
    
    style_parts = [f"{key}: {value}" for key, value in final_styles.items()]
    return "; ".join(style_parts)
