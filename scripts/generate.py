"""Generate aiostancer from the OpenAPI file in specs/: operations, then objects."""

import subprocess

import objects
import operations
import typer


def main(
    format_code: bool = typer.Option(True, help="Run ruff on the output."),
) -> None:
    module = operations.generate()
    written = objects.generate(module)
    typer.echo(f"{len(module.operations)} operations, {len(module.models)} models")
    if format_code:
        targets = [str(operations.PACKAGE), *written]
        subprocess.run(["ruff", "check", "--fix", "--quiet", *targets], check=False)
        subprocess.run(["ruff", "format", "--quiet", *targets], check=True)


if __name__ == "__main__":
    typer.run(main)
