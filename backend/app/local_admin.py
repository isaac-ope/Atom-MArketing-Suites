"""Operator-only provisioning CLI for standalone deployments.

Example: python -m app.local_admin create --org-id example --org-name "Example" \
  --email admin@example.com --name "Administrator" --role app_admin
Passwords are read using getpass, never command arguments or environment variables.
"""
import argparse
import getpass
import time
import uuid
from app.core.config import settings, validate_runtime
from app.core.database import SessionLocal, init_db
from app.core.local_auth import email_key, hash_password, revoke_user_sessions
from app.models.local_auth import LocalCredential
from app.models.user import User, Organization


def password_prompt():
    first=getpass.getpass("New passphrase (15+ characters): ")
    second=getpass.getpass("Confirm passphrase: ")
    if first!=second:
        raise ValueError("Passphrases do not match")
    return hash_password(first)


def main():
    parser=argparse.ArgumentParser(description="Manage standalone Atom accounts")
    sub=parser.add_subparsers(dest="command",required=True)
    create=sub.add_parser("create")
    create.add_argument("--org-id",required=True)
    create.add_argument("--org-name",required=True)
    create.add_argument("--email",required=True)
    create.add_argument("--name",required=True)
    create.add_argument("--role",choices=["app_admin","user"],default="user")
    for command in ("reset-password","disable","enable"):
        p=sub.add_parser(command)
        p.add_argument("--email",required=True)
    args=parser.parse_args()
    if settings.auth_mode!="local":
        parser.error("Set AUTH_MODE=local for standalone authentication")
    validate_runtime()
    init_db()
    try:
        key=email_key(args.email)
        with SessionLocal() as db:
            credential=db.query(LocalCredential).filter_by(email_key=key).first()
            if args.command=="create":
                if credential:
                    raise ValueError("Local email already exists")
                if not args.org_id.strip() or args.org_id=="org-demo-001" or len(args.org_id)>128:
                    raise ValueError("Choose a non-demo organisation ID")
                password_hash=password_prompt()
                org=db.get(Organization,args.org_id)
                if not org:
                    org=Organization(id=args.org_id,name=args.org_name,plan="growth")
                    db.add(org)
                user=User(id="local-"+uuid.uuid4().hex,email=key,name=args.name,org_id=org.id,
                          roles=["user","app_admin"] if args.role=="app_admin" else ["user"])
                db.add(user);db.flush()
                db.add(LocalCredential(user_id=user.id,email_key=key,password_hash=password_hash,
                                       enabled=True,updated_at=int(time.time())))
            else:
                if not credential:
                    raise ValueError("Local account does not exist")
                if args.command=="reset-password":
                    credential.password_hash=password_prompt()
                elif args.command=="disable":
                    credential.enabled=False
                else:
                    credential.enabled=True
                credential.updated_at=int(time.time())
                revoke_user_sessions(db,credential.user_id)
            db.commit()
        print("Account change saved.")
    except ValueError as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
