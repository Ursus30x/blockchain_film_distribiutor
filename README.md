# FilmAccess — jednorazowy dostęp do filmów na blockchainie

System jednorazowych biletów uprawniających do obejrzenia filmu, oparty o smart kontrakt `FilmAccess` wdrożony w sieci **Base Sepolia**.

Każdy bilet ma unikalny identyfikator (`uuid`), przypisany tytuł filmu, aktualnego właściciela oraz status (`ACTIVE` → `REDEEMED`):
- **`issue`** — wydanie nowego biletu (`ACTIVE`) dla użytkownika,
- **`transfer`** — przekazanie biletu innemu użytkownikowi (wymaga podpisu EIP-712 aktualnego właściciela),
- **`redeem` / `watch`** — jednorazowe wykorzystanie biletu (`REDEEMED`) i opcjonalne odtworzenie filmu w oknie OpenCV.

Stan biletów oraz historia operacji są przechowywane wyłącznie w kontrakcie. Użytkownicy podpisują operacje lokalnie swoimi zaszyfrowanymi kluczami (`wallets/`), a za gaz płaci konto relayera (`DEPLOYER_PRIVATE_KEY` z `.env`).

## Instalacja

Wymagany Python 3.10–3.13.

```bash
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
```

W pliku `.env` uzupełnij `RPC_URL_1` oraz `DEPLOYER_PRIVATE_KEY` (konto relayera musi posiadać niewielką ilość testowego ETH na Base Sepolia; użytkownicy nie potrzebują ETH).

## Szybki start

```bash
# 1. Utwórz portfele użytkowników (każdy chroniony hasłem)
python cli.py create-user alice
python cli.py create-user bob

# 2. Wdróż nowy kontrakt (zapisuje CONTRACT_ADDRESS w .env)
python cli.py deploy

# 3. Wydaj bilet, przekaż go i obejrzyj film
python cli.py issue alice "Video" --alias A1
python cli.py transfer A1 bob --as alice
python cli.py watch A1 --as bob
```

## Polecenia CLI

| Polecenie | Opis |
|---|---|
| `python cli.py deploy` | Wdraża nowy kontrakt z czystym stanem i zapisuje adres w `.env` |
| `python cli.py info` | Wyświetla aktywne RPC, adres kontraktu, saldo relayera i liczbę biletów |
| `python cli.py create-user <nazwa>` | Tworzy zaszyfrowany portfel użytkownika w `wallets/` |
| `python cli.py users` | Lista utworzonych użytkowników i ich adresów |
| `python cli.py issue <user> "<film>" --alias A1` | Wydaje nowy bilet `ACTIVE` (opcjonalny skrót `--alias`) |
| `python cli.py show <bilet>` | Wyświetla aktualny stan biletu z blockchaina |
| `python cli.py owner <bilet>` | Wyświetla aktualnego właściciela biletu |
| `python cli.py list` | Lista wszystkich biletów w kontrakcie |
| `python cli.py transfer <bilet> <odbiorca> --as <właściciel>` | Przekazuje bilet (podpis EIP-712) |
| `python cli.py redeem <bilet> --as <właściciel>` | Wykorzystuje bilet (`ACTIVE` → `REDEEMED`) |
| `python cli.py watch <bilet> --as <właściciel>` | Wykonuje `redeem` i po potwierdzeniu on-chain odpala film w OpenCV |
| `python cli.py history <bilet>` | Pełna historia operacji biletu z kontraktu |
| `python cli.py submit <plik.json>` | Ponownie wysyła wcześniej zapisaną operację (`--save` / `--sign-only`) |

Zamiast aliasu (`A1`) można zawsze podać pełny `uuid` biletu. Globalna flaga `--rpc 2` wymusza użycie zapasowego punktu RPC (`RPC_URL_2`).

### Odtwarzanie filmów

Komenda `watch` (lub `redeem --play`) uruchamia odtwarzacz dopiero wtedy, gdy transakcja `REDEEM` zakończy się sukcesem w kontrakcie. Plik wideo wyszukiwany jest w katalogu `films/` na podstawie tytułu z biletu (np. `"Video"` → `films/video.mp4`), z możliwością ręcznego wskazania pliku:

```bash
python cli.py watch A1 --as bob --video films/video.mp4
```

Sterowanie w oknie odtwarzacza: `Spacja` — pauza/wznowienie, `Q` lub `Esc` — wyjście.

### Niezależna weryfikacja i demo

```bash
# Niezależny odczyt stanu i historii przez drugie RPC (RPC_URL_2)
python verify.py <uuid> --expect-owner bob --expect-status REDEEMED

# Automatyczny scenariusz testowy (wdraża nowy kontrakt i przechodzi pełny przepływ)
./demo_t1_t10.sh
```

Po ewentualnych zmianach w `contracts/FilmAccess.sol` kontrakt można skompilować poleceniem `python compile_contract.py`.
