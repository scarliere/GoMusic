"""Linux dependency installation."""

ELEVATED = {"apt-get", "dnf", "yum", "pacman", "zypper", "apk"}


def installers(tool: str) -> list[list[str]]:
    if tool == "deno":
        return [["brew", "install", tool]]
    return [
        ["apt-get", "install", "-y", tool],
        ["dnf", "install", "-y", tool],
        ["yum", "install", "-y", tool],
        ["pacman", "-S", "--noconfirm", tool],
        ["zypper", "--non-interactive", "install", tool],
        ["apk", "add", tool],
    ]
