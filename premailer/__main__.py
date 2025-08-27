from __future__ import absolute_import, unicode_literals
import sys
import argparse

from .premailer import Premailer


def main(args):
    """Command-line tool to transform html style to inline css

    Usage::

        $ echo '<style>h1 { color:red; }</style><h1>Title</h1>' |         python -m premailer
        <h1 style="color:red"></h1>
        $ cat newsletter.html | python -m premailer
    """
    parser = argparse.ArgumentParser(description='Transform HTML with CSS styles to inline CSS')
    parser.add_argument('files', nargs='*', help='HTML files to process (default: read from stdin)')
    parser.add_argument('--base-url', help='Base URL for resolving relative URLs')
    parser.add_argument('--preserve-internal-links', action='store_true', 
                       help='Preserve links that start with #')
    parser.add_argument('--remove-classes', action='store_true',
                       help='Remove class attributes after inlining')
    
    parsed_args = parser.parse_args(args)
    
    try:
        if parsed_args.files:
            # Process files
            for filename in parsed_args.files:
                with open(filename, 'r', encoding='utf-8') as f:
                    html_content = f.read()
                
                premailer = Premailer(
                    html=html_content,
                    base_url=parsed_args.base_url,
                    preserve_internal_links=parsed_args.preserve_internal_links,
                    remove_classes=parsed_args.remove_classes
                )
                
                result = premailer.transform()
                print(result)
        else:
            # Read from stdin
            html_content = sys.stdin.read()
            
            premailer = Premailer(
                html=html_content,
                base_url=parsed_args.base_url,
                preserve_internal_links=parsed_args.preserve_internal_links,
                remove_classes=parsed_args.remove_classes
            )
            
            result = premailer.transform()
            print(result)
            
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    
    return 0


if __name__ == '__main__':  # pragma: no cover
    sys.exit(main(sys.argv[1:]))
