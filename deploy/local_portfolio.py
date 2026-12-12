"""Start the local demo API without publishing either datastore or overwriting local data."""

import os
import secrets
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env.portfolio"
KEYS = ("ADMIN", "MIGRATOR", "RUNTIME", "CACHE", "JWT", "RATE", "DEMO")


def main() -> None:
    if not ENV.exists():
        with os.fdopen(
            os.open(ENV, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
        ) as f:
            for name in KEYS:
                f.write(f"PORTFOLIO_{name}={secrets.token_hex(32)}\n")
    values = dict(line.split("=", 1) for line in ENV.read_text().splitlines() if line)
    if set(values) != {f"PORTFOLIO_{name}" for name in KEYS} or any(
        len(v) != 64 or any(c not in "0123456789abcdef" for c in v)
        for v in values.values()
    ):
        raise SystemExit(
            "Invalid local demo settings; preserve the original matching volume and settings."
        )
    env = os.environ | values
    compose = [
        "docker",
        "compose",
        "--env-file",
        str(ENV),
        "-f",
        str(ROOT / "deploy/compose.portfolio.yaml"),
    ]

    def run(*args: str, sql: str | None = None, capture: bool = False) -> str:
        result = subprocess.run(
            compose + list(args),
            env=env,
            input=sql,
            text=True,
            stdout=subprocess.PIPE if capture else None,
            check=True,
        )
        return (result.stdout or "").strip()

    def psql(sql: str, capture: bool = False) -> str:
        return run(
            "exec",
            "-T",
            "-e",
            "PORTFOLIO_MIGRATOR",
            "-e",
            "PORTFOLIO_RUNTIME",
            "db",
            "sh",
            "-ec",
            'PGPASSWORD="$POSTGRES_PASSWORD" exec psql -XAt -v ON_ERROR_STOP=1 -h 127.0.0.1 -U cafe_finder_demo -d cafe_finder_demo',
            sql=sql,
            capture=capture,
        )

    run("build", "api")
    run("up", "-d", "--wait", "db", "cache")
    if (
        psql(
            "SELECT count(*) FROM pg_roles WHERE rolname IN ('cafe_runtime','cafe_migrator');",
            True,
        )
        == "0"
    ):
        # Commit role creation and credential installation together.
        bootstrap = (ROOT / "deploy/bootstrap.sql").read_text().replace("COMMIT;", "")
        psql(
            bootstrap
            + r"""
\getenv migrator PORTFOLIO_MIGRATOR
\getenv runtime PORTFOLIO_RUNTIME
ALTER ROLE cafe_migrator PASSWORD :'migrator';
ALTER ROLE cafe_runtime PASSWORD :'runtime';
COMMIT;
"""
        )
    run("run", "--rm", "--no-deps", "migrate")
    psql((ROOT / "deploy/runtime-grants.sql").read_text())
    run("run", "--rm", "--no-deps", "seed")
    run("up", "-d", "--wait", "api")
    run(
        "exec",
        "-T",
        "api",
        "python",
        "-c",
        "import os, sys, psycopg; "
        "c=psycopg.connect(host='db', user='cafe_runtime', dbname='cafe_finder_demo', "
        "password=os.environ['POSTGRES_PASSWORD']); c.execute(sys.stdin.read()); c.close()",
        sql=(ROOT / "deploy/verify-runtime.sql").read_text(),
    )
    run(
        "exec",
        "-T",
        "api",
        "python",
        "-c",
        "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=3).close()",
    )


if __name__ == "__main__":
    main()
