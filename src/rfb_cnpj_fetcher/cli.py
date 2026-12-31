"""Standalone command-line interface for rfb-cnpj-fetcher."""

from __future__ import annotations

from quantilica.core.standalone import load_host_app, standalone_main

app, _PLUGIN_ERROR = load_host_app(f"{__package__}.plugin")


def main(argv: list[str] | None = None) -> None:
    """Execute the command-line interface logic.

    Args:
        argv (list[str] | None, optional): Optional list of arguments to override
            sys.argv. Defaults to None.

    Raises:
        SystemExit: Always — 0 on success (via Typer), 1 if the host
            (typer/rich/quantilica-cli) is not installed, 130 on Ctrl+C.
    """
    standalone_main(app, _PLUGIN_ERROR, install_name="rfb-cnpj", argv=argv)


if __name__ == "__main__":
    main()
