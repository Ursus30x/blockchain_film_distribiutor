"""Logika klienta: konfiguracja, portfele użytkowników i aliasy aktywów."""
from __future__ import annotations

import getpass
import json
import os
import uuid as uuidlib
from pathlib import Path

from dotenv import load_dotenv
from eth_account import Account
from web3 import Web3

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
load_dotenv(ENV_FILE)

ARTIFACT = ROOT / "contracts" / "FilmAccess.json"
WALLET_DIR = Path(os.getenv("WALLET_DIR", ROOT / "wallets"))
DATA_DIR = ROOT / "data"
OPS_DIR = DATA_DIR / "ops"
ALIASES_FILE = DATA_DIR / "aliases.json"

STATUS = {0: "NONE", 1: "ACTIVE", 2: "REDEEMED"}
OP_TYPES = {0: "ISSUE", 1: "TRANSFER", 2: "REDEEM"}
ZERO = "0x0000000000000000000000000000000000000000"


class CliError(Exception):
    """Błąd konfiguracji / danych wejściowych (nie odrzucenie operacji przez kontrakt)."""


def env(name: str, required: bool = True) -> str | None:
    value = os.getenv(name)
    if required and not value:
        raise CliError(f"Brak zmiennej {name} w .env")
    return value


# --------------------------------------------------------------------------- wallets
def wallet_path(name: str) -> Path:
    return WALLET_DIR / f"{name.lower()}.json"


def create_user(name: str, password: str) -> str:
    path = wallet_path(name)
    if path.exists():
        raise CliError(f"Użytkownik {name} już istnieje ({path})")
    acct = Account.create()
    WALLET_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(Account.encrypt(acct.key, password), indent=2))
    os.chmod(path, 0o600)
    return acct.address


def user_address(name: str) -> str:
    path = wallet_path(name)
    if not path.exists():
        raise CliError(f"Nieznany użytkownik '{name}'. Utwórz go: python cli.py create-user {name}")
    return Web3.to_checksum_address("0x" + json.loads(path.read_text())["address"])


def list_users() -> dict[str, str]:
    """nazwa -> adres (tylko publiczne adresy, bez odszyfrowywania kluczy)."""
    if not WALLET_DIR.exists():
        return {}
    return {p.stem: user_address(p.stem) for p in sorted(WALLET_DIR.glob("*.json"))}


def name_of(address: str) -> str:
    for name, addr in list_users().items():
        if addr.lower() == address.lower():
            return name.capitalize()
    return "?"


def resolve_address(who: str) -> str:
    if Web3.is_address(who):
        return Web3.to_checksum_address(who)
    return user_address(who)


def unlock(name: str) -> bytes:
    """Odszyfrowuje klucz prywatny użytkownika jego hasłem (klucz nigdy nie opuszcza klienta)."""
    keystore = json.loads(wallet_path(name).read_text()) if wallet_path(name).exists() else None
    if keystore is None:
        raise CliError(f"Nieznany użytkownik '{name}'")
    password = os.getenv("FILM_WALLET_PASSWORD")
    if password is None:
        password = getpass.getpass(f"Hasło portfela {name.capitalize()}: ")
    try:
        return Account.decrypt(keystore, password)
    except ValueError:
        raise CliError("Błędne hasło portfela") from None


# --------------------------------------------------------------------------- asset ids
def load_aliases() -> dict[str, str]:
    if not ALIASES_FILE.exists():
        return {}
    data = json.loads(ALIASES_FILE.read_text())
    if data.get("contract", "").lower() != (os.getenv("CONTRACT_ADDRESS") or "").lower():
        return {}  # etykiety z poprzedniego wdrożenia
    return data["aliases"]


def save_alias(alias: str, asset_uuid: str) -> None:
    aliases = load_aliases()
    aliases[alias.upper()] = asset_uuid
    DATA_DIR.mkdir(exist_ok=True)
    ALIASES_FILE.write_text(
        json.dumps({"contract": env("CONTRACT_ADDRESS"), "aliases": aliases}, indent=2)
    )


def alias_of(asset_uuid: str) -> str | None:
    for alias, value in load_aliases().items():
        if value == asset_uuid:
            return alias
    return None


def parse_asset(ref: str) -> bytes:
    """Przyjmuje etykietę (A1), uuid lub 0x-hex; zwraca 16 bajtów identyfikatora."""
    aliases = load_aliases()
    ref = aliases.get(ref.upper(), ref)
    try:
        if ref.startswith("0x"):
            raw = bytes.fromhex(ref[2:])
            if len(raw) != 16:
                raise ValueError
            return raw
        return uuidlib.UUID(ref).bytes
    except ValueError:
        raise CliError(f"'{ref}' nie jest etykietą, uuid ani 16-bajtowym hex") from None


def uuid_str(asset_id: bytes) -> str:
    return str(uuidlib.UUID(bytes=bytes(asset_id)))