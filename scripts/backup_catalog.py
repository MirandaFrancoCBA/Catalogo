#!/usr/bin/env python3
"""Create a local PostgreSQL archive without saving a database password."""
import argparse
import hashlib
import os
import re
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import tempfile


REPO_ROOT = Path(__file__).resolve().parents[1]


def check_output_directory(directory):
    directory = Path(directory).expanduser().resolve()
    if directory == REPO_ROOT or REPO_ROOT in directory.parents:
        raise ValueError("Elegí una carpeta privada fuera del repositorio.")
    if not directory.is_dir():
        raise ValueError("La carpeta de respaldo debe existir y estar protegida.")
    return directory


def check_direct_host(host):
    if not host.lower().endswith(".neon.tech") or "-pooler." in host.lower():
        raise ValueError("Usá el host directo de Neon, no una dirección con -pooler.")
    if any(c in host for c in "/:@ ?"):
        raise ValueError("Ingresá solamente el host, no la URL con contraseña.")
    return host


def sha256_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def backup(host, database, user, directory):
    directory = check_output_directory(directory)
    host = check_direct_host(host)
    # libpq interprets connection strings as --dbname values; reject them so
    # credentials cannot accidentally reach subprocess arguments or errors.
    if not all(re.fullmatch(r"[A-Za-z0-9_.-]{1,63}", value) for value in (database, user)):
        raise ValueError("Ingresá solo el nombre de la base y el usuario, no una URL de conexión.")
    for command in ("pg_dump", "pg_restore"):
        if not shutil.which(command):
            raise ValueError(f"Instalá las herramientas cliente de PostgreSQL 16 o posterior: falta {command}.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    final = directory / f"el-laberinto-{stamp}.dump"
    checksum = final.with_suffix(".dump.sha256")
    # mkstemp sets restrictive file permissions on POSIX. On Windows the
    # directory must already have an appropriate ACL and disk encryption.
    fd, temporary_name = tempfile.mkstemp(prefix=".laberinto-", suffix=".partial", dir=directory)
    os.close(fd)
    temporary = Path(temporary_name)
    env = {key: value for key, value in os.environ.items() if not key.startswith("PG")}
    env.update(PGSSLMODE="require", PGCHANNELBINDING="require")
    try:
        subprocess.run(
            ["pg_dump", "--host", host, "--port", "5432", "--username", user,
             "--dbname", database, "--format=custom", "--password", "--file", str(temporary)],
            env=env, check=True,
        )
        if not temporary.stat().st_size:
            raise ValueError("El archivo generado está vacío.")
        # Listing checks that the custom archive can be opened; a full
        # restoration in a separate database is still required periodically.
        subprocess.run(["pg_restore", "--list", str(temporary)], check=True,
                       stdout=subprocess.DEVNULL, env=env)
        digest = sha256_file(temporary)
        # Guard against an existing archive with this timestamp.
        if final.exists() or checksum.exists():
            raise FileExistsError("Ya existe un respaldo con ese nombre.")
        temporary.rename(final)
        with checksum.open("x", encoding="ascii") as stream:
            stream.write(f"{digest}  {final.name}\n")
        return final, checksum
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="Host directo (sin contraseña) de Neon")
    parser.add_argument("--database", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    try:
        archive, checksum = backup(args.host, args.database, args.user, args.output_dir)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"No se pudo completar el respaldo: {exc}\n")
    print(f"Respaldo local: {archive}\nSHA-256: {checksum}\nLa restauración completa debe verificarse por separado.")


if __name__ == "__main__":
    main()
