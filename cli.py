#!/usr/bin/env python3
"""CLI: jednorazowy dostęp do filmów (bilety ACTIVE -> REDEEMED) na Base Sepolia.

Przykłady:
    python cli.py deploy                         # nowy kontrakt = czysty stan
    python cli.py create-user alice
    python cli.py issue alice "Matrix" --alias A1
    python cli.py show A1
    python cli.py transfer A1 bob --as alice
    python cli.py redeem A1 --as bob
    python cli.py history A1
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import sys
import uuid as uuidlib
from datetime import datetime, timezone

from core import (DATA_DIR, OP_TYPES, OPS_DIR, ZERO, Chain, CliError, alias_of, create_user, list_users,
                  name_of, parse_asset, resolve_address, save_alias, short_url, unlock, uuid_str,
                  wallet_path)
from player import play_film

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


def save_op(op: dict, path: str | None) -> str:
    OPS_DIR.mkdir(parents=True, exist_ok=True)
    target = path or str(OPS_DIR / f"{op['type'].lower()}-{op['opId'][2:10]}.json")
    with open(target, "w") as f:
        json.dump(op, f, indent=2)
    return target


# --------------------------------------------------------------------------- commands
def cmd_deploy(chain: Chain, args) -> int:
    print(f"Wdrażanie FilmAccess z konta {chain.relayer.address} ...")
    address, block = chain.deploy()
    shutil.rmtree(DATA_DIR, ignore_errors=True)  # etykiety A1..A5 i operacje starego wdrożenia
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


def _signed_or_unsigned(chain: Chain, args, op_type: str, asset_id: bytes, to: str | None) -> dict:
    nonce = chain.ticket(asset_id)["nonce"] if args.nonce is None else args.nonce
    if args.unsigned:
        print(f"{op_type} bez podpisu (nonce {nonce})")
        return {"type": op_type, "contract": chain.require_contract().address,
                "assetId": "0x" + asset_id.hex(), "to": to, "nonce": nonce,
                "signer": None, "signature": "", "opId": None}
    if not args.signer:
        raise CliError("Podaj --as UŻYTKOWNIK (kto podpisuje) albo --unsigned")
    op = chain.sign_op(op_type, asset_id, nonce, unlock(args.signer), to)
    print(f"{op_type} podpisany przez {args.signer.capitalize()} ({op['signer']}), nonce {nonce}")
    print(f"    opId:      {op['opId']}")
    print(f"    podpis:    {op['signature']}")
    print(f"    zapisano:  {save_op(op, args.save)}")
    return op


def _submit(chain: Chain, op: dict, asset_id: bytes, args) -> int:
    if getattr(args, "sign_only", False):
        print("    (tylko podpisano - wyślij później: python cli.py submit <plik>)")
        return 0
    code = report(chain, chain.submit_op(op))
    print_state(chain, asset_id)
    return code


def cmd_transfer(chain: Chain, args) -> int:
    asset_id = parse_asset(args.asset)
    to = resolve_address(args.to)
    print(f"TRANSFER {args.asset} -> {who(to)}")
    return _submit(chain, _signed_or_unsigned(chain, args, "TRANSFER", asset_id, to), asset_id, args)


def cmd_redeem(chain: Chain, args) -> int:
    asset_id = parse_asset(args.asset)
    print(f"REDEEM {args.asset}")
    code = _submit(chain, _signed_or_unsigned(chain, args, "REDEEM", asset_id, None), asset_id, args)
    if code == 0 and getattr(args, "play", False) and not getattr(args, "sign_only", False):
        play_film(chain.ticket(asset_id)["film"], getattr(args, "video", None))
    return code


def cmd_watch(chain: Chain, args) -> int:
    args.play = True
    return cmd_redeem(chain, args)


def cmd_submit(chain: Chain, args) -> int:
    with open(args.file) as f:
        op = json.load(f)
    print(f"Ponowne wysłanie zapisanej operacji {args.file} (bez nowego podpisu):")
    print(json.dumps(op, indent=2))
    return _submit(chain, op, bytes.fromhex(op["assetId"][2:]), args)


def cmd_history(chain: Chain, args) -> int:
    asset_id = parse_asset(args.asset)
    ops = chain.history(asset_id)
    print(f"Historia aktywa {args.asset} ({uuid_str(asset_id)}) - {len(ops)} operacji:")
    for i, (op_type, op_asset, frm, to, op_id, block, ts) in enumerate(ops, 1):
        when = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        print(f"{i}. {OP_TYPES[op_type]:<8} asset={uuid_str(op_asset)}")
        print(f"   from:  {who(frm)}")
        print(f"   to:    {who(to)}")
        print(f"   opId:  0x{op_id.hex().removeprefix('0x')}")
        print(f"   blok:  {block}   czas: {when}")
    print_state(chain, asset_id)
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

    for name, fn, helptext in (("show", cmd_show, "stan aktywa"), ("owner", cmd_owner, "właściciel"),
                               ("history", cmd_history, "historia operacji")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("asset", help="etykieta (A1), uuid lub 0x-hex")
        s.set_defaults(fn=fn)
    sub.add_parser("list", help="wszystkie aktywa").set_defaults(fn=cmd_list)

    for name, fn in (("transfer", cmd_transfer), ("redeem", cmd_redeem), ("watch", cmd_watch)):
        helptext = (
            "REDEEM + odtworzenie filmu w OpenCV po potwierdzeniu on-chain"
            if name == "watch"
            else f"{name.upper()} podpisany przez użytkownika"
        )
        s = sub.add_parser(name, help=helptext)
        s.add_argument("asset")
        if name == "transfer":
            s.add_argument("to", help="użytkownik lub adres odbiorcy")
        s.add_argument("--as", dest="signer", help="kto podpisuje operację swoim kluczem")
        s.add_argument("--unsigned", action="store_true", help="wyślij bez podpisu")
        s.add_argument("--nonce", type=int, help="nonce operacji (domyślnie bieżący z łańcucha)")
        s.add_argument("--save", help="plik na podpisaną operację (domyślnie data/ops/...)")
        s.add_argument("--sign-only", action="store_true", help="tylko podpisz, nie wysyłaj")
        if name == "redeem":
            s.add_argument("--play", action="store_true", help="odtwórz film po udanym REDEEM")
        if name in ("redeem", "watch"):
            s.add_argument("--video", help="ścieżka do pliku wideo (domyślnie szuka w films/)")
        s.set_defaults(fn=fn)

    s = sub.add_parser("submit", help="wyślij ponownie zapisaną podpisaną operację")
    s.add_argument("file")
    s.set_defaults(fn=cmd_submit)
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
