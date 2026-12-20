"""Gestion des clients de l'API : création, liste et révocation des clés.

    python -m data_pipeline.clients creer "ACME Prospection"
    python -m data_pipeline.clients lister
    python -m data_pipeline.clients revoquer dpb_Ab12Cd34

La clé complète n'est affichée qu'une seule fois, à la création : seule son empreinte est stockée.
"""

import argparse
import hashlib
import secrets
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_pipeline.database import get_session_factory
from data_pipeline.models import ApiClient

KEY_PREFIX = "dpb_"
PREFIX_LENGTH = 12  # "dpb_" + 8 caractères : identifie la clé sans la révéler


def hash_key(key: str) -> str:
    # Les clés sont aléatoires (256 bits) : un SHA-256 suffit, pas besoin de bcrypt.
    return hashlib.sha256(key.encode()).hexdigest()


def prefix_of(key: str) -> str:
    return key[:PREFIX_LENGTH]


@dataclass(frozen=True)
class NewClient:
    client: ApiClient
    key: str  # à transmettre au client, ne sera plus jamais affichée


def create_client(session: Session, nom: str) -> NewClient:
    while True:
        key = KEY_PREFIX + secrets.token_urlsafe(32)
        if session.scalar(select(ApiClient).where(ApiClient.prefixe_cle == prefix_of(key))) is None:
            break
    client = ApiClient(nom=nom, prefixe_cle=prefix_of(key), empreinte_cle=hash_key(key), actif=True)
    session.add(client)
    session.flush()
    return NewClient(client=client, key=key)


def find_active_client(session: Session, key: str) -> ApiClient | None:
    """Retrouve le client d'une clé, en comparant les empreintes à temps constant."""
    if not key.startswith(KEY_PREFIX):
        return None
    client = session.scalar(select(ApiClient).where(ApiClient.prefixe_cle == prefix_of(key)))
    if client is None or not client.actif:
        return None
    if not secrets.compare_digest(client.empreinte_cle, hash_key(key)):
        return None
    return client


def revoke_client(session: Session, prefixe: str) -> ApiClient | None:
    client = session.scalar(select(ApiClient).where(ApiClient.prefixe_cle == prefixe))
    if client is not None and client.actif:
        client.actif = False
        client.revoque_le = datetime.now(UTC)
    return client


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gestion des clients de l'API.")
    sub = parser.add_subparsers(dest="commande", required=True)
    creer = sub.add_parser("creer", help="Créer un client et générer sa clé")
    creer.add_argument("nom")
    sub.add_parser("lister", help="Lister les clients")
    revoquer = sub.add_parser("revoquer", help="Révoquer la clé d'un client (effet immédiat)")
    revoquer.add_argument("prefixe", help="Préfixe de la clé, ex. dpb_Ab12Cd34")
    args = parser.parse_args(argv)

    with get_session_factory()() as session, session.begin():
        if args.commande == "creer":
            new = create_client(session, args.nom)
            print(f"Client créé : {new.client.nom} (préfixe {new.client.prefixe_cle})")
            print(f"Clé API, à transmettre au client (elle ne sera plus affichée) :\n{new.key}")
        elif args.commande == "lister":
            clients = session.scalars(select(ApiClient).order_by(ApiClient.id)).all()
            if not clients:
                print("Aucun client.")
            for c in clients:
                etat = "actif" if c.actif else f"révoqué le {c.revoque_le:%d/%m/%Y}"
                appel = f"{c.dernier_appel:%d/%m/%Y %H:%M}" if c.dernier_appel else "jamais"
                print(f"{c.prefixe_cle}  {c.nom:<30}  {etat:<22}  dernier appel : {appel}")
        else:
            client = revoke_client(session, args.prefixe)
            if client is None:
                print(f"Aucun client avec le préfixe {args.prefixe}.", file=sys.stderr)
                return 1
            print(f"Clé de {client.nom} révoquée.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
