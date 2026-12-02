# Jednorazowy dostęp do filmów — bilety na blockchainie (Base Sepolia)

Projekt z przedmiotu *Kryptowaluty i technologie blockchain*, **ścieżka B (publiczny blockchain)**,
zakres na ocenę **4,0 (R1–R10)**.

Aktywo to **bilet uprawniający do jednorazowego obejrzenia filmu**:

| pole     | znaczenie                                                        |
|----------|------------------------------------------------------------------|
| `uuid`   | unikalny identyfikator (UUID v4, w kontrakcie `bytes16`)         |
| `owner`  | adres właściciela (Alice / Bob / Charlie)                        |
| `status` | `ACTIVE` → `REDEEMED` (bilet wykorzystany = film obejrzany)      |
| `film`   | tytuł filmu                                                      |
| `nonce`  | licznik operacji na bilecie (ochrona przed ponownym użyciem)     |

Operacje: `issue` (wydanie biletu), `transfer` (przekazanie), `redeem` (wykorzystanie).

## Instalacja

Wymagany Python 3.10–3.13 (testowane na 3.12).

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # uzupełnić RPC_URL_1 (klucz Alchemy) i DEPLOYER_PRIVATE_KEY
```