import argparse

from dpdp_lens import __version__


def main(argv=None):
    parser = argparse.ArgumentParser(prog="dpdp")
    parser.add_argument("--version", action="version", version=__version__)
    parser.parse_args(argv)
