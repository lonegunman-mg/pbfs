#!/usr/bin/env bash
# Interfaccia zenity per pbfs.py (tenerli nella stessa cartella)
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PY="${PBFS_PYTHON:-$HOME/.venvs/pbfs/bin/python}"
[ -x "$PY" ] || PY=python3
SESSION="$HOME/.config/pbfs/session.json"
LOG="$HOME/.cache/pbfs/pbfs.log"
CONF="$HOME/.config/pbfs/mountpoint"
TITLE="PocketBook Cloud"

command -v zenity >/dev/null || { echo "Installa zenity: sudo apt install zenity"; exit 1; }
mkdir -p "${LOG%/*}" "${CONF%/*}"
MNT="$(cat "$CONF" 2>/dev/null)"; MNT="${MNT:-$HOME/PocketBook}"

z()       { zenity --title="$TITLE" "$@" 2>/dev/null; }
msg()     { z --info --no-markup --width=420 --text="$1"; }
err()     { z --error --no-markup --width=420 --text="$1"; }
ask()     { z --question --no-markup --width=420 --text="$1"; }
# menu: testo, poi coppie "codice" "descrizione"
menu() {
    local text="$1"; shift
    z --list --width=480 --height=360 --text="$text" \
      --column=Codice --column=Azione --hide-column=1 --print-column=1 "$@"
}
# popup con soli pulsanti: stampa l'etichetta premuta (nulla se si chiude la finestra)
buttons() {
    local text="$1" b args=(); shift
    for b in "$@"; do args+=(--extra-button="$b"); done
    z --question --switch --no-markup --width=420 --text="$text" "${args[@]}"
}
# esegue un comando mostrando un popup di attesa
busy() {
    local text="$1" zp rc; shift
    zenity --title="$TITLE" --progress --pulsate --no-cancel --width=350 --text="$text" </dev/null >/dev/null 2>&1 &
    zp=$!
    "$@"; rc=$?
    kill "$zp" 2>/dev/null
    return $rc
}
mounted() { mountpoint -q "$MNT"; }

do_login() {
    local email list items=() i name idx pw out rc
    email=$(z --entry --width=420 --text="Email dell'account") || return
    [ -n "$email" ] || return
    list=$(busy "Cerco l'account..." "$PY" "$DIR/pbfs.py" providers "$email" 2>"$LOG") || { err "Errore di connessione. Vedi il log."; return; }
    [ -n "$list" ] || { err "Nessun account trovato."; return; }
    while IFS=$'\t' read -r i name; do items+=("$i" "$name"); done <<<"$list"
    idx=0
    if [ "${#items[@]}" -gt 2 ]; then
        idx=$(menu "Scegli il negozio/provider" "${items[@]}") || return
        [ -n "$idx" ] || return
    fi
    pw=$(z --entry --hide-text --width=420 --text="Password PocketBook") || return
    # password via stdin: non compare nell'elenco dei processi
    out=$(busy "Accesso in corso..." "$PY" "$DIR/pbfs.py" login --email "$email" --provider "$idx" --password-stdin <<<"$pw" 2>&1); rc=$?
    if [ $rc -eq 0 ]; then msg "Login riuscito."; else err "$(tail -n 1 <<<"$out")"; fi
}

wait_mount() {
    for _ in {1..20}; do
        mounted && break
        kill -0 "$1" 2>/dev/null || break
        sleep 0.5
    done
}

do_mount() {
    [ -f "$SESSION" ] || { msg "Prima fai il login."; return; }
    mounted && { msg "Già montato in $MNT"; return; }
    local mode args=() pid
    mode=$(buttons "Come vuoi montare la cartella?" "Annulla" "Lettura e scrittura" "Sola lettura")
    case $mode in
        "Sola lettura") ;;
        "Lettura e scrittura")
            ask "In questa modalità cancellare un file lo elimina anche dal cloud. Continuare?" || return
            args=(--rw) ;;
        *) return ;;
    esac
    mkdir -p "$MNT" || { err "Impossibile creare $MNT"; return; }
    # setsid: il mount resta attivo anche dopo la chiusura del menu
    setsid "$PY" "$DIR/pbfs.py" mount "$MNT" "${args[@]}" >"$LOG" 2>&1 </dev/null &
    pid=$!
    busy "Montaggio in corso..." wait_mount "$pid"
    if ! mounted; then err "Montaggio fallito. Vedi il log."; return; fi
    if ls "$MNT" >/dev/null 2>&1; then
        msg "Montato in $MNT"
    else
        msg "Montato, ma non riesco a leggere i libri. Smonta, rifai il login o guarda il log."
    fi
}

do_umount() {
    mounted || { msg "Non è montato."; return; }
    if fusermount3 -u "$MNT" 2>>"$LOG" || fusermount -u "$MNT" 2>>"$LOG"; then
        msg "Smontato."
    else
        err "Impossibile smontare: chiudi i programmi che usano $MNT e riprova."
    fi
}

choose_dir() {
    mounted && { msg "Smonta prima di cambiare cartella."; return; }
    local new
    new=$(z --file-selection --directory --filename="$HOME/") || return
    [[ $new == /* ]] || { msg "Serve un percorso che inizi con /"; return; }
    MNT="$new"; echo "$MNT" >"$CONF"
}

while true; do
    # solo i pulsanti utili nello stato attuale
    if mounted; then
        state="montato"; actions=("Apri cartella" "Smonta")
    elif [ -f "$SESSION" ]; then
        state="non montato"; actions=("Monta" "Cambia cartella" "Logout")
    else
        state="accesso non effettuato"; actions=("Login" "Cambia cartella")
    fi
    choice=$(buttons "Cartella: $MNT
Stato: $state" "Esci" "Log" "${actions[@]}")
    case $choice in
        "Login") do_login ;;
        "Monta") do_mount ;;
        "Smonta") do_umount ;;
        "Apri cartella") xdg-open "$MNT" >/dev/null 2>&1 & ;;
        "Cambia cartella") choose_dir ;;
        "Log") if [ -s "$LOG" ]; then z --text-info --width=640 --height=420 --filename="$LOG"; else msg "Il log è vuoto."; fi ;;
        "Logout") ask "Rimuovere la sessione salvata?" && rm -f "$SESSION" ;;
        *) break ;;
    esac
done
