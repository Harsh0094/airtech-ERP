"""A disposable PostgreSQL server for end-to-end tests.

If TEST_DATABASE_URL is set, that database is used as-is. Point it only at a
database you can throw away, because the tests write to it.

Otherwise the PostgreSQL binaries (initdb, pg_ctl) are located through PG_BIN,
PATH or the standard install folders. A fresh cluster is created in a temporary
directory on a free localhost port, with trust auth and no password, and it is
removed afterwards. Nothing touches an existing PostgreSQL server or its data.
"""
from contextlib import contextmanager
from pathlib import Path
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile

import psycopg

EXE = ".exe" if sys.platform == "win32" else ""


class PostgresUnavailable(Exception):
    pass


def _version_key(path):
    return [int(part) for part in re.findall(r"\d+", str(path))] or [0]


def find_pg_bin():
    candidates = []
    if os.environ.get("PG_BIN"):
        candidates.append(Path(os.environ["PG_BIN"]))
    on_path = shutil.which("initdb")
    if on_path:
        candidates.append(Path(on_path).parent)
    for base in (Path(r"C:\Program Files\PostgreSQL"), Path("/usr/lib/postgresql"),
                 Path("/opt/homebrew/opt"), Path("/usr/local/opt")):
        if base.is_dir():
            candidates += sorted((p / "bin" for p in base.iterdir()), key=_version_key, reverse=True)
    for folder in candidates:
        if (folder / f"initdb{EXE}").exists() and (folder / f"pg_ctl{EXE}").exists():
            return folder
    raise PostgresUnavailable("PostgreSQL binaries (initdb, pg_ctl) not found; set PG_BIN or TEST_DATABASE_URL")


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _run(args, log_path):
    # Output goes to a file, not a pipe: on Windows the postmaster inherits
    # pg_ctl's handles, and waiting on a pipe would hang until it exits.
    with open(log_path, "ab") as log:
        result = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    if result.returncode != 0:
        tail = Path(log_path).read_text(errors="replace")[-2000:]
        raise PostgresUnavailable(f"{Path(args[0]).name} failed:\n{tail}")


@contextmanager
def postgres_database(name="airtech_e2e"):
    """Yield a psycopg-style URL ("postgresql://...") for an empty database."""
    if os.environ.get("TEST_DATABASE_URL"):
        yield os.environ["TEST_DATABASE_URL"]
        return

    bin_dir = find_pg_bin()
    workdir = Path(tempfile.mkdtemp(prefix="airtech-pg-"))
    data_dir, log_path = workdir / "data", workdir / "server.log"
    port = _free_port()
    options = f"-p {port} -c listen_addresses=127.0.0.1 -c fsync=off"
    if sys.platform != "win32":
        options += f" -k {workdir}"
    started = False
    try:
        _run([str(bin_dir / f"initdb{EXE}"), "-D", str(data_dir), "-U", "postgres",
              "-A", "trust", "-E", "UTF8"], log_path)
        _run([str(bin_dir / f"pg_ctl{EXE}"), "-D", str(data_dir), "-l", str(workdir / "postgres.log"),
              "-o", options, "-w", "-t", "60", "start"], log_path)
        started = True
        server = f"postgresql://postgres@127.0.0.1:{port}"
        with psycopg.connect(f"{server}/postgres", autocommit=True) as connection:
            connection.execute(f'CREATE DATABASE "{name}"')
        yield f"{server}/{name}"
    finally:
        if started:
            try:
                _run([str(bin_dir / f"pg_ctl{EXE}"), "-D", str(data_dir), "-m", "fast", "-w", "stop"], log_path)
            except PostgresUnavailable:
                pass
        shutil.rmtree(workdir, ignore_errors=True)
