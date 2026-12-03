"""Logika klienta: konfiguracja, portfele użytkowników, podpisy EIP-712 i wysyłka transakcji.

Autorytatywny stan biletów jest wyłącznie w kontrakcie FilmAccess na Base Sepolia.
Lokalnie trzymamy tylko:
  * wallets/<user>.json  - zaszyfrowany keystore użytkownika (strona użytkownika),
  * data/aliases.json    - pomocniczy indeks etykiet A1..A5 -> uuid (nie jest źródłem prawdy),
  * data/ops/*.json      - zapisane podpisane operacje (do ponownego wysłania w T8).
"""
from __future__ import annotations

import getpass
import json
import os
import uuid as uuidlib
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv, set_key
from eth_account import Account
from eth_account.messages import encode_typed_data
from web3 import Web3
from web3.exceptions import ContractLogicError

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


# --------------------------------------------------------------------------- chain
@dataclass
class TxResult:
    ok: bool
    tx_hash: str
    block: int | None
    reason: str | None


class Chain:
    def __init__(self, rpc: str = "1"):
        self.chain_id = int(env("CHAIN_ID"))
        self.explorer = os.getenv("EXPLORER_URL", "https://base-sepolia.blockscout.com")
        self.rpc_url, self.w3 = self._connect(rpc)
        self.artifact = json.loads(ARTIFACT.read_text())
        self.relayer = Account.from_key(env("DEPLOYER_PRIVATE_KEY"))
        address = os.getenv("CONTRACT_ADDRESS")
        self.contract = (
            self.w3.eth.contract(address=Web3.to_checksum_address(address), abi=self.artifact["abi"])
            if address
            else None
        )

    def _connect(self, rpc: str) -> tuple[str, Web3]:
        """RPC nr 1 (domyślnie), nr 2 lub podany URL. Gdy nr 1 nie odpowiada - przełącza na nr 2."""
        candidates = {"1": ["RPC_URL_1", "RPC_URL_2"], "2": ["RPC_URL_2"]}.get(rpc)
        urls = [env(c) for c in candidates] if candidates else [rpc]
        for url in urls:
            w3 = Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 20}))
            try:
                if w3.eth.chain_id == self.chain_id:
                    return url, w3
            except Exception:
                print(f"[!] RPC {short_url(url)} niedostępne, próbuję kolejne...")
        raise CliError("Żaden punkt RPC nie odpowiada")

    def require_contract(self):
        if self.contract is None:
            raise CliError("Brak CONTRACT_ADDRESS w .env - uruchom najpierw: python cli.py deploy")
        return self.contract

    # ---- deploy
    def deploy(self) -> tuple[str, int]:
        factory = self.w3.eth.contract(abi=self.artifact["abi"], bytecode=self.artifact["bytecode"])
        tx = factory.constructor().build_transaction(self._tx_params())
        receipt = self._send(tx)
        set_key(str(ENV_FILE), "CONTRACT_ADDRESS", receipt.contractAddress, quote_mode="never")
        set_key(str(ENV_FILE), "DEPLOY_BLOCK", str(receipt.blockNumber), quote_mode="never")
        os.environ["CONTRACT_ADDRESS"] = receipt.contractAddress
        return receipt.contractAddress, receipt.blockNumber

    # ---- reads
    def ticket(self, asset_id: bytes) -> dict:
        owner, status, nonce, film = self.require_contract().functions.getTicket(asset_id).call()
        return {"owner": owner, "status": STATUS[status], "nonce": nonce, "film": film}

    def history(self, asset_id: bytes) -> list:
        return self.require_contract().functions.getHistory(asset_id).call()

    def all_assets(self) -> list[bytes]:
        return self.require_contract().functions.allAssets().call()

    # ---- signing (po stronie użytkownika)
    def sign_op(self, op_type: str, asset_id: bytes, nonce: int, key: bytes, to: str | None = None) -> dict:
        fields = [{"name": "assetId", "type": "bytes16"}]
        message = {"assetId": asset_id}
        if op_type == "TRANSFER":
            fields.append({"name": "to", "type": "address"})
            message["to"] = to
        fields.append({"name": "nonce", "type": "uint64"})
        message["nonce"] = nonce
        primary = op_type.capitalize()
        typed = {
            "types": {
                "EIP712Domain": [
                    {"name": "name", "type": "string"},
                    {"name": "version", "type": "string"},
                    {"name": "chainId", "type": "uint256"},
                    {"name": "verifyingContract", "type": "address"},
                ],
                primary: fields,
            },
            "primaryType": primary,
            "domain": {
                "name": "FilmAccess",
                "version": "1",
                "chainId": self.chain_id,
                "verifyingContract": self.require_contract().address,
            },
            "message": message,
        }
        signed = Account.sign_message(encode_typed_data(full_message=typed), key)
        return {
            "type": op_type,
            "contract": self.contract.address,
            "assetId": "0x" + asset_id.hex(),
            "to": to,
            "nonce": nonce,
            "signer": Account.from_key(key).address,
            "signature": "0x" + signed.signature.hex().removeprefix("0x"),
            "opId": "0x" + signed.message_hash.hex().removeprefix("0x"),
        }

    # ---- relaying (relayer = konto wdrażające, płaci tylko za gaz)
    def issue(self, asset_id: bytes, to: str, film: str) -> TxResult:
        return self._call(self.require_contract().functions.issue(asset_id, to, film))

    def submit_op(self, op: dict) -> TxResult:
        if op["contract"].lower() != self.require_contract().address.lower():
            raise CliError("Operacja była podpisana dla innego wdrożenia kontraktu")
        asset_id = bytes.fromhex(op["assetId"][2:])
        signature = bytes.fromhex(op["signature"][2:]) if op["signature"] else b""
        fns = self.contract.functions
        if op["type"] == "TRANSFER":
            call = fns.transfer(asset_id, Web3.to_checksum_address(op["to"]), op["nonce"], signature)
        else:
            call = fns.redeem(asset_id, op["nonce"], signature)
        return self._call(call)

    def _call(self, fn) -> TxResult:
        """Symuluje wywołanie (żeby poznać powód odrzucenia), a potem i tak wysyła transakcję -
        odrzucenie jest więc wykonywane i zapisane przez kontrakt w łańcuchu, nie przez klienta."""
        reason = None
        try:
            gas = int(fn.estimate_gas({"from": self.relayer.address}) * 1.3)
        except ContractLogicError as exc:
            reason = str(exc.message or exc).removeprefix("execution reverted: ")
            gas = 300_000
        tx = fn.build_transaction({**self._tx_params(), "gas": gas})
        receipt = self._send(tx)
        ok = receipt.status == 1
        return TxResult(ok, "0x" + receipt.transactionHash.hex().removeprefix("0x"), receipt.blockNumber,
                        None if ok else (reason or "reverted"))

    def _tx_params(self) -> dict:
        return {
            "from": self.relayer.address,
            "chainId": self.chain_id,
            "nonce": self.w3.eth.get_transaction_count(self.relayer.address, "pending"),
        }

    def _send(self, tx: dict):
        signed = self.relayer.sign_transaction(tx)
        tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        return self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)

    def tx_link(self, tx_hash: str) -> str:
        return f"{self.explorer}/tx/{tx_hash}"


def short_url(url: str) -> str:
    """URL bez klucza API (do wyświetlania)."""
    parts = url.split("/")
    return "/".join(parts[:3]) + ("/..." if len(parts) > 3 else "")
