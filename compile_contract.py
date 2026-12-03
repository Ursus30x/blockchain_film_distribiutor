"""Kompiluje contracts/FilmAccess.sol do contracts/FilmAccess.json (ABI + bytecode).

Wynik jest w repozytorium, więc uruchamiać tylko po zmianie kontraktu:
    python compile_contract.py
"""
import json
from pathlib import Path

import solcx

SOLC_VERSION = "0.8.28"
ROOT = Path(__file__).resolve().parent
SRC = ROOT / "contracts" / "FilmAccess.sol"
OUT = ROOT / "contracts" / "FilmAccess.json"


def main() -> None:
    solcx.install_solc(SOLC_VERSION)
    result = solcx.compile_standard(
        {
            "language": "Solidity",
            "sources": {SRC.name: {"content": SRC.read_text()}},
            "settings": {
                "optimizer": {"enabled": True, "runs": 200},
                "evmVersion": "cancun",
                "outputSelection": {"*": {"*": ["abi", "evm.bytecode.object"]}},
            },
        },
        solc_version=SOLC_VERSION,
    )
    contract = result["contracts"][SRC.name]["FilmAccess"]
    OUT.write_text(
        json.dumps(
            {
                "contractName": "FilmAccess",
                "solc": SOLC_VERSION,
                "abi": contract["abi"],
                "bytecode": "0x" + contract["evm"]["bytecode"]["object"],
            },
            indent=2,
        )
        + "\n"
    )
    print(f"OK -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
