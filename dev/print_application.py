"""Print sequence numbers and document counts for an eCTD application."""

import argparse
import sys
import xml.etree.ElementTree as ET

from ectd_index import load_application
from ectd_statistics import create_application_summary_report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Discover and count sequences in an eCTD application folder."
    )
    parser.add_argument("application_root", help="Path to the application root folder")
    args = parser.parse_args()

    try:
        application = load_application(args.application_root)
    except (OSError, ET.ParseError, ValueError) as error:
        print("Error: {}".format(error), file=sys.stderr)
        return 1

    print(create_application_summary_report(application))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
