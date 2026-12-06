"""Manage accounts from the server's command line.

    accesslayer-user create EMAIL      add an account (asks for its password)
    accesslayer-user password EMAIL    set a new password and sign it out everywhere
    accesslayer-user list              the accounts and how many documents each has

For a private server: set ACCESSLAYER_ALLOW_SIGNUP=false and create the
accounts here.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import delete, func, select

from accesslayer import auth
from accesslayer.db import AuthSession, Document, User, init_db, session_scope


def _ask_password() -> str:
    password = getpass.getpass("Password: ")
    if getpass.getpass("Again: ") != password:
        raise auth.AuthError("The two passwords are different.")
    return password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="accesslayer-user", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create", help="add an account").add_argument("email")
    commands.add_parser("password", help="set a new password").add_argument("email")
    commands.add_parser("list", help="list the accounts")
    args = parser.parse_args(argv)

    init_db()
    try:
        with session_scope() as session:
            if args.command == "list":
                counts = dict(
                    session.execute(
                        select(Document.owner_id, func.count()).group_by(Document.owner_id)
                    ).all()
                )
                for user in session.scalars(select(User).order_by(User.created_at)):
                    print(f"{user.email}\t{counts.get(user.id, 0)} documents")
                return 0
            if args.command == "create":
                auth.create_user(session, args.email, _ask_password())
                print(f"Created {auth.normalize_email(args.email)}.")
                return 0
            user = session.scalar(
                select(User).where(User.email == auth.normalize_email(args.email))
            )
            if user is None:
                raise auth.AuthError("There is no account with this email.")
            password = _ask_password()
            auth.check_new_password(password)
            user.password_hash = auth.hash_password(password)
            session.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
            print(f"New password set for {user.email}; it is signed out everywhere.")
            return 0
    except auth.AuthError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
