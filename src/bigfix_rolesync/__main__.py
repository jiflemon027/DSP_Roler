"""Entry point for BigFix-RoleSync: python -m bigfix_rolesync."""

from bigfix_rolesync.cli.parser import parse_args


def main() -> int:
    """Main entry point. Returns exit code."""
    args = parse_args()
    return args.func(args)


if __name__ == "__main__":
    import sys
    sys.exit(main())
