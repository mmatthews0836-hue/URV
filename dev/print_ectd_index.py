"""Command-line test program for the eCTD index parser."""

import argparse
import sys
import xml.etree.ElementTree as ET

from ectd_index import format_hierarchy, parse_index


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Print the section and leaf hierarchy from an eCTD index.xml."
    )
    parser.add_argument("index_xml", help="Path to index.xml")
    args = parser.parse_args()

    try:
        nodes = parse_index(args.index_xml)
    except (OSError, ET.ParseError, ValueError) as error:
        print("Error: {}".format(error), file=sys.stderr)
        return 1

    output = format_hierarchy(nodes)
    if output:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
