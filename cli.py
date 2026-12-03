#!/usr/bin/env python3
"""CLI: jednorazowy dostęp do filmów (bilety ACTIVE -> REDEEMED) na Base Sepolia."""
from __future__ import annotations

import argparse
import getpass
import os
import shutil
import sys
import uuid as uuidlib

from core import (DATA_DIR, ZERO, Chain, CliError, alias_of, create_user, list_users,
                  name_of, parse_asset, resolve_address, save_alias, short_url, uuid_str,
                  wallet_path)

EXIT_REJECTED = 2


def who(address: str) -> str:
    return "-" if address == ZERO else f"{name_of(address)} ({address})"


def print_state(chain: Chain, asset_id: bytes) -> None:
    t = chain.ticket(asset_id)
    label = alias_of(uuid_str(asset_id))
    print(f"--- stan aktywa {label or ''} (odczyt z łańcucha przez {short_url(chain.rpc_url)})")
    print(f"    uuid:   {uuid_str(asset_id)}")
    if t["status"] == "NONE":
        print("    (aktywo nie istnieje)")
        return
    print(f"    film:   {t['film']}")
    print(f"    owner:  {who(t['owner'])}")
    print(f"    status: {t['status']}")
    print(f"    nonce:  {t['nonce']}")


def report(chain: Chain, result) -> int:
    if result.ok:
        print(f">>> SUCCESS   tx {result.tx_hash} (blok {result.block})")
    else:
        print(f">>> REJECTED  powód: {result.reason}")
        print(f"    tx {result.tx_hash} (blok {result.block}, status=0 - odrzucona przez kontrakt)")
    print(f"    {chain.tx_link(result.tx_hash)}")
    return 0 if result.ok else EXIT_REJECTED


# --------------------------------------------------------------------------- commands
def cmd_deploy(chain: Chain, args) -> int:
    print(f"Wdrażanie FilmAccess z konta {chain.relayer.address} ...")
    address, block = chain.deploy()
    shutil.rmtree(DATA_DIR, ignore_errors=True)
    print(f">>> SUCCESS   kontrakt {address} (blok {block})")
    print(f"    {chain.explorer}/address/{address}")
    print("    CONTRACT_ADDRESS zapisany w .env - stan testowy jest czysty (0 aktywów).")
    return 0


def cmd_create_user(chain, args) -> int:
    password = os.getenv("FILM_WALLET_PASSWORD")
    if password is None:
        password = getpass.getpass(f"Nowe hasło dla {args.name}: ")
        if password != getpass.getpass("Powtórz hasło: "):
            raise CliError("Hasła się różnią")
    address = create_user(args.name, password)
    print(f">>> SUCCESS   użytkownik {args.name.capitalize()} -> {address}")
    print(f"    klucz prywatny (zaszyfrowany hasłem): {wallet_path(args.name)}")
    return 0


def cmd_users(chain, args) -> int:
    users = list_users()
    if not users:
        print("Brak użytkowników. Utwórz: python cli.py create-user alice")
    for name, address in users.items():
        print(f"{name.capitalize():<10} {address}   keystore: {wallet_path(name)}")
    return 0


def cmd_info(chain: Chain, args) -> int:
    w3 = chain.w3
    print(f"RPC:       {short_url(chain.rpc_url)}  (chainId {w3.eth.chain_id}, blok {w3.eth.block_number})")
    print(f"Kontrakt:  {chain.contract.address if chain.contract else '(brak - uruchom deploy)'}")
    balance = w3.from_wei(w3.eth.get_balance(chain.relayer.address), "ether")
    print(f"Relayer:   {chain.relayer.address}  saldo {balance} ETH")
    if chain.contract:
        print(f"Aktywa:    {len(chain.all_assets())}")
    return 0


def cmd_issue(chain: Chain, args) -> int:
    to = resolve_address(args.owner)
    asset_id = uuidlib.uuid4().bytes
    print(f"ISSUE {uuid_str(asset_id)} '{args.film}' -> {who(to)}")
    result = chain.issue(asset_id, to, args.film)
    if result.ok and args.alias:
        save_alias(args.alias, uuid_str(asset_id))
        print(f"    etykieta {args.alias.upper()} = {uuid_str(asset_id)}")
    code = report(chain, result)
    print_state(chain, asset_id)
    return code


def cmd_show(chain: Chain, args) -> int:
    print_state(chain, parse_asset(args.asset))
    return 0


def cmd_owner(chain: Chain, args) -> int:
    t = chain.ticket(parse_asset(args.asset))
    if t["status"] == "NONE":
        raise CliError("Aktywo nie istnieje")
    print(who(t["owner"]))
    return 0


def cmd_list(chain: Chain, args) -> int:
    for asset_id in chain.all_assets():
        t = chain.ticket(asset_id)
        label = alias_of(uuid_str(asset_id)) or "-"
        print(f"{label:<4} {uuid_str(asset_id)}  {t['status']:<8} {name_of(t['owner']):<8} {t['film']}")
    return 0


# --------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Jednorazowy dostęp do filmów - Base Sepolia")
    p.add_argument("--rpc", default="1", help="1 (domyślnie, z przełączeniem na 2), 2 albo URL")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("deploy", help="wdraża nowy kontrakt (czysty stan)").set_defaults(fn=cmd_deploy)
    s = sub.add_parser("create-user", help="tworzy portfel użytkownika")
    s.add_argument("name")
    s.set_defaults(fn=cmd_create_user, offline=True)
    sub.add_parser("users", help="lista użytkowników").set_defaults(fn=cmd_users, offline=True)
    sub.add_parser("info", help="RPC, kontrakt, saldo relayera").set_defaults(fn=cmd_info)

    s = sub.add_parser("issue", help="ISSUE: nowy bilet dla użytkownika")
    s.add_argument("owner")
    s.add_argument("film")
    s.add_argument("--alias", help="etykieta, np. A1")
    s.set_defaults(fn=cmd_issue)

    for name, fn, helptext in (("show", cmd_show, "stan aktywa"), ("owner", cmd_owner, "właściciel")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("asset", help="etykieta (A1), uuid lub 0x-hex")
        s.set_defaults(fn=fn)
    sub.add_parser("list", help="wszystkie aktywa").set_defaults(fn=cmd_list)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        chain = None if getattr(args, "offline", False) else Chain(args.rpc)
        return args.fn(chain, args)
    except CliError as exc:
        print(f">>> FAILED    {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())