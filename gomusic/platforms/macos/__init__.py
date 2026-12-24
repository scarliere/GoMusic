"""macOS dependency installation."""

ELEVATED = {"port"}


def installers(tool: str) -> list[list[str]]:
    return [["brew", "install", tool], ["port", "install", tool]]
