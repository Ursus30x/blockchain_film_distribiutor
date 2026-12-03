#!/usr/bin/env python3
"""Niezależna weryfikacja stanu biletu (R10 / T10).

Nie importuje kodu aplikacji (cli.py / core.py) i nie korzysta z żadnej lokalnej bazy.
Czyta stan bezpośrednio z kontraktu przez wskazany punkt RPC - domyślnie RPC_URL_2.
"""
import argparse
import json
import os
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv
from web3 import Web3

STATUS = ["NONE", "ACTIVE", "REDEEMED"]
ABI = [
    {"name": "getTicket", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "assetId", "type": "bytes16"}],
     "outputs": [{"name": "owner", "type": "address"}, {"name": "status", "type": "uint8"},
                 {"name": "nonce", "type": "uint64"}, {"name": "film", "type": "string"}]},
]


def user_address(who: str, wallet_dir: Path) -> str:
    if Web3.is_address(who):
        return who
    return "0x" + json.loads((wallet_dir / f"{who.lower()}.json").read_text())["address"]


def owner_label(owner: str, wallet_dir: Path) -> str:
    for path in sorted(wallet_dir.glob("*.json")):
        if json.loads(path.read_text())["address"].lower() == owner[2:].lower():
            return f"{owner}  ({path.stem.capitalize()})"
    return owner


def main() -> int:
    root = Path(__file__).resolve().parent
    load_dotenv(root / ".env")
    wallet_dir = Path(os.getenv("WALLET_DIR", root / "wallets"))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("asset", help="uuid biletu (lub 0x + 32 znaki hex)")
    p.add_argument("--rpc", default=os.getenv("RPC_URL_2"), help="punkt RPC (domyślnie RPC_URL_2)")
    p.add_argument("--contract", default=os.getenv("CONTRACT_ADDRESS"))
    p.add_argument("--expect-owner", help="oczekiwany właściciel: adres albo nazwa (alice/bob/charlie)")
    p.add_argument("--expect-status", choices=["ACTIVE", "REDEEMED"])
    args = p.parse_args()

    asset_id = bytes.fromhex(args.asset[2:]) if args.asset.startswith("0x") else uuid.UUID(args.asset).bytes
    w3 = Web3(Web3.HTTPProvider(args.rpc, request_kwargs={"timeout": 20}))
    contract = w3.eth.contract(address=Web3.to_checksum_address(args.contract), abi=ABI)

    block = w3.eth.get_block("latest")
    at = block.number
    owner, status, nonce, film = contract.functions.getTicket(asset_id).call(block_identifier=at)

    host = "/".join(args.rpc.split("/")[:3])
    print(f"Źródło:    {host}  chainId={w3.eth.chain_id}")
    print(f"Blok:      {at}  hash=0x{bytes(block.hash).hex()}")
    print(f"Kontrakt:  {contract.address}")
    print(f"Aktywo:    {uuid.UUID(bytes=asset_id)}  film='{film}'")
    print(f"Owner:     {owner_label(owner, wallet_dir)}")
    print(f"Status:    {STATUS[status]}")

    ok = status != 0
    if args.expect_owner:
        ok &= owner.lower() == user_address(args.expect_owner, wallet_dir).lower()
    if args.expect_status:
        ok &= STATUS[status] == args.expect_status
    print(f"WERYFIKACJA: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())