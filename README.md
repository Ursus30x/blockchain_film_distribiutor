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

## Architektura

```
 użytkownik (Alice/Bob/Charlie)          relayer = wydawca                  Base Sepolia
 ┌───────────────────────────┐   op +   ┌──────────────────────┐   tx    ┌──────────────────────┐
 │ wallets/alice.json        │  podpis  │ cli.py / core.py     │ ──────► │ kontrakt FilmAccess  │
 │ (klucz zaszyfrowany       │ ───────► │ konto DEPLOYER z .env│  RPC 1  │ (jedyne źródło stanu)│
 │  hasłem użytkownika)      │  EIP-712 │ płaci tylko za gaz   │         └──────────┬───────────┘
 └───────────────────────────┘          └──────────────────────┘                    │ RPC 2
                                                     verify.py (niezależny odczyt) ◄┘
```

* **`contracts/FilmAccess.sol`** — kontrakt; przechowuje bilety, historię operacji i reguły
  (właściciel, status, podpisy, replay). Skompilowany wynik: `contracts/FilmAccess.json`.
* **`cli.py` + `core.py`** — główny interfejs (CLI). Podpisuje operacje kluczem użytkownika
  (lokalnie) i przekazuje je do kontraktu przez konto relayera.
* **`verify.py`** — niezależny weryfikator (R10). Nie importuje kodu aplikacji, czyta stan i historię
  bezpośrednio z kontraktu przez **inny punkt RPC** (`RPC_URL_2`, publiczny węzeł Base).
* Lokalnie trzymane są tylko: zaszyfrowane klucze użytkowników (`wallets/`), indeks etykiet
  A1..A5 → uuid i zapisane podpisane operacje (`data/`). **Nie są źródłem prawdy** — stan zawsze
  czytany jest z łańcucha.

## Instalacja

Wymagany Python 3.10–3.13 (testowane na 3.12).

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # uzupełnić RPC_URL_1 (klucz Alchemy) i DEPLOYER_PRIVATE_KEY
```

Konto `DEPLOYER` musi mieć trochę testowego ETH na Base Sepolia (pełne przejście T1–T10 kosztuje
ok. 0,00003 ETH). Użytkownicy **nie potrzebują** ETH — za gaz płaci relayer.

Kontrakt jest już skompilowany (`contracts/FilmAccess.json`). Po zmianie `.sol`:
`python compile_contract.py` (pobiera `solc` 0.8.28).

## Przygotowanie przed prezentacją

```bash
python cli.py create-user alice      # każdy użytkownik ustawia WŁASNE hasło
python cli.py create-user bob
python cli.py create-user charlie
python cli.py users                  # adresy + gdzie leżą klucze
python cli.py deploy                 # NOWY kontrakt = czysty stan (0 aktywów), zapisuje adres w .env
python cli.py info                   # RPC, adres kontraktu, saldo relayera
```

`deploy` czyści też `data/` (etykiety i operacje z poprzedniego wdrożenia). Portfele zostają.

## Polecenia

| polecenie | opis |
|---|---|
| `python cli.py issue <user> "<film>" --alias A1` | ISSUE — nowy bilet `ACTIVE` dla użytkownika |
| `python cli.py show A1` | pełny stan: uuid, film, właściciel, status |
| `python cli.py owner A1` | tylko aktualny właściciel |
| `python cli.py transfer A1 bob --as alice` | TRANSFER podpisany kluczem Alice |
| `python cli.py transfer A1 bob --unsigned` | TRANSFER bez podpisu (do T7) |
| `python cli.py transfer A1 bob --as alice --save plik.json` | zapis dokładnej podpisanej operacji |
| `python cli.py redeem A1 --as bob` | REDEEM podpisany kluczem Boba |
| `python cli.py watch A1 --as bob` | REDEEM + odtworzenie filmu w oknie OpenCV (lub `redeem ... --play`, opcjonalnie `--video <plik>`) |
| `python cli.py submit plik.json` | ponowne wysłanie zapisanej operacji bez nowego podpisu (T8) |
| `python cli.py history A1` | pełna historia operacji (R9) |
| `python cli.py list` | wszystkie bilety w kontrakcie |
| `python verify.py <uuid> --expect-owner charlie --expect-status REDEEMED` | niezależna weryfikacja (R10) |

Zamiast etykiety `A1` można podać uuid. Opcja globalna `--rpc 2` (np. `python cli.py --rpc 2 show A1`)
wymusza drugi punkt RPC; gdy RPC nr 1 nie odpowiada, CLI samo przełącza się na nr 2.

**Wynik każdej operacji** jest wypisywany jako `>>> SUCCESS` albo `>>> REJECTED  powód: ...`,
z hashem transakcji i linkiem do Blockscout, a zaraz po nim — aktualny stan aktywa odczytany z łańcucha.
Operacje odrzucane **też są wysyłane do łańcucha**: odrzuca je kontrakt (transakcja ze `status=0`
widoczna w explorerze), a nie klient. Powód odrzucenia pochodzi z `require(...)` w kontrakcie.

## Scenariusz testów T1–T10

| test | polecenia | oczekiwany wynik |
|---|---|---|
| T1 | `issue alice "Matrix" --alias A1` | SUCCESS, owner Alice, `ACTIVE` |
| T2 | `owner A1` | Alice |
| T3 | `transfer A1 bob --as alice` | SUCCESS, owner Bob, `ACTIVE` |
| T4 | `transfer A1 charlie --as charlie` | REJECTED `signature is not from the current owner`; Bob, `ACTIVE` |
| T5 | `redeem A1 --as bob` | SUCCESS, Bob, `REDEEMED` |
| T6 | `redeem A1 --as bob`, potem `transfer A1 charlie --as bob` | oba REJECTED `asset already redeemed`; Bob, `REDEEMED` |
| T7 | `issue alice "Incepcja" --alias A2`<br>`transfer A2 bob --unsigned`<br>`transfer A2 bob --as bob`<br>`transfer A2 bob --as alice --save data/t7.json` | REJECTED `missing signature`<br>REJECTED `signature is not from the current owner`<br>SUCCESS, A2 u Boba |
| T8 | `submit data/t7.json` | REJECTED `operation already executed (replay)`; A2 u Boba |
| T9 | `issue alice "Diuna" --alias A3`<br>`transfer A3 bob --as alice`<br>`transfer A3 charlie --as bob`<br>`redeem A3 --as charlie`<br>`history A3` | 4 wpisy ISSUE, TRANSFER, TRANSFER, REDEEM; Charlie, `REDEEMED` |
| T10 | `python verify.py <uuid A3> --expect-owner charlie --expect-status REDEEMED` | `WERYFIKACJA: PASS` przez `https://sepolia.base.org` |

Całość można przećwiczyć skryptem `./demo_t1_t10.sh` (wdraża nowy kontrakt).

### Co pokazać przy T7

* **Gdzie jest klucz:** `python cli.py users` → `wallets/alice.json` — standardowy keystore Ethereum
  zaszyfrowany (scrypt + AES) hasłem Alice. Klucz jest odszyfrowywany tylko na chwilę podpisu
  (`unlock()` w [core.py](core.py)) i nigdy nie jest wysyłany. Do łańcucha trafia wyłącznie podpis.
  Relayer/administrator ma w `.env` tylko własny klucz. Katalog `wallets/` jest w `.gitignore`
  i można go przenieść poza projekt (`WALLET_DIR=/ścieżka`).
* **Jak weryfikowany jest podpis:** w kontrakcie [FilmAccess.sol](contracts/FilmAccess.sol):
  `transferDigest()` / `redeemDigest()` budują skrót EIP-712 z `(assetId, to, nonce)` oraz domeny
  (nazwa, chainId, adres kontraktu), `_recover()` odzyskuje adres podpisującego przez `ecrecover`
  (odrzuca podpisy z wysokim `s`), a `_authorize()` wymaga, żeby był nim aktualny `owner`.

## Jak spełnione są wymagania i kto za nie odpowiada

| wymaganie | realizacja | własny kod / infrastruktura |
|---|---|---|
| R1 | `issue()` — nowy bilet z unikalnym `uuid` (odrzuca istniejące id), status `ACTIVE` | kontrakt |
| R2 | `getTicket()` / `ownerOf()` — jeden właściciel w stanie kontraktu | kontrakt |
| R3 | `transfer()` zmienia `owner` na odbiorcę | kontrakt |
| R4 | `_authorize()`: podpis musi pochodzić od aktualnego właściciela, inaczej `revert` | kontrakt |
| R5 | `redeem()` ustawia `REDEEMED`, właściciel bez zmian | kontrakt |
| R6 | `_authorize()` wymaga `ACTIVE` — `asset already redeemed` | kontrakt |
| R7 | podpis EIP-712 kluczem właściciela (secp256k1); klucz tylko w zaszyfrowanym portfelu użytkownika | kontrakt + klient; kryptografia `ecrecover` — EVM |
| R8 | `executed[opId]` + `nonce` biletu: ta sama podpisana operacja przechodzi tylko raz | kontrakt |
| R9 | historia `Op[]` per bilet w kontrakcie (typ, uuid, from, to, `opId`, blok, czas) + zdarzenia | kontrakt; trwałość — blockchain |
| R10 | `verify.py` czyta stan przez inny punkt RPC i odtwarza historię; trzecie źródło: Blockscout | weryfikator; niezależność danych — sieć Base |

`opId` to skrót EIP-712 podpisanej operacji (dla ISSUE: `keccak256(kontrakt, "ISSUE", uuid)`), więc
jest unikalny i jednocześnie jest tym, co podpisał właściciel.

Infrastruktura blockchaina zapewnia: replikację i trwałość stanu, konsensus/kolejność transakcji
oraz dostęp przez wielu niezależnych dostawców RPC. Reguły biznesowe (kto może co zrobić, statusy,
podpisy na poziomie operacji, replay, historia) są w naszym kontrakcie.

## Struktura

```
contracts/FilmAccess.sol    kontrakt (Solidity 0.8.28)
contracts/FilmAccess.json   ABI + bytecode
compile_contract.py         kompilacja kontraktu (py-solc-x)
core.py                     konfiguracja, portfele, podpisy, wysyłka transakcji
cli.py                      interfejs CLI
player.py                   odtwarzacz wideo (OpenCV) uruchamiany po REDEEM (pliki w films/)
verify.py                   niezależny weryfikator (R10)
demo_t1_t10.sh              próba generalna T1–T10
```
