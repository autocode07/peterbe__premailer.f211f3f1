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
    parser = argparse.ArgumentParser(description='Transform HTML style to inline CSS')
    parser.parse_args(args)
    
    # Read HTML from stdin
    html_content = sys.stdin.read()
    
    # Create Premailer instance and transform HTML
    p = Premailer(html_content)
    result = p.transform()
    
    # Output the transformed HTML
    print(result)
    
    return 0


if __name__ == '__main__':  # pragma: no cover
    sys.exit(main(sys.argv[1:]))
