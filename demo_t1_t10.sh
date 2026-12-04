#!/usr/bin/env bash
# Próba generalna T1-T10 na świeżym kontrakcie (NIE jest potrzebna podczas oceny -
# tam prowadzący wykonuje testy krok po kroku, patrz README).
# Hasła portfeli: skrypt zapyta o nie przy każdym podpisie, chyba że ustawisz
#   export FILM_WALLET_PASSWORD=...   (tylko na próbę, gdy wszyscy mają to samo hasło)
cd "$(dirname "$0")"
PY="${PY:-.venv/bin/python}"
c() { echo; echo "\$ python cli.py $*"; "$PY" cli.py "$@"; }
step() { echo; echo "================ $1"; }

step "Czysty stan";      c deploy
step "T1 ISSUE";         c issue alice "Matrix" --alias A1
step "T2 owner";         c owner A1
step "T3 transfer";      c transfer A1 bob --as alice
step "T4 cudzy transfer"; c transfer A1 charlie --as charlie
step "T5 redeem";        c redeem A1 --as bob
step "T6 ponownie";      c redeem A1 --as bob; c transfer A1 charlie --as bob
step "T7 podpisy";       c issue alice "Incepcja" --alias A2
                         c transfer A2 bob --unsigned
                         c transfer A2 bob --as bob
                         c transfer A2 bob --as alice --save data/t7_operation.json
step "T8 replay";        c submit data/t7_operation.json
step "T9 historia";      c issue alice "Diuna" --alias A3
                         c transfer A3 bob --as alice
                         c transfer A3 charlie --as bob
                         c redeem A3 --as charlie
                         c history A3
step "T10 weryfikacja";  A3=$("$PY" -c "import json;print(json.load(open('data/aliases.json'))['aliases']['A3'])")
                         echo "\$ python verify.py $A3 --expect-owner charlie --expect-status REDEEMED"
                         "$PY" verify.py "$A3" --expect-owner charlie --expect-status REDEEMED
