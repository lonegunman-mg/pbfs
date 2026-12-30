#!/usr/bin/env bash
# Interfaccia dialog per pbfs.py (tenerli nella stessa cartella)
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PY="${PBFS_PYTHON:-$HOME/.venvs/pbfs/bin/python}"
[ -x "$PY" ] || PY=python3
SESSION="$HOME/.config/pbfs/session.json"
LOG="$HOME/.cache/pbfs/pbfs.log"
CONF="$HOME/.config/pbfs/mountpoint"
TITLE="PocketBook Cloud"

command -v dialog >/dev/null || { echo "Installa dialog: sudo apt install dialog"; exit 1; }
mkdir -p "${LOG%/*}" "${CONF%/*}"
MNT="$(cat "$CONF" 2>/dev/null)"; MNT="${MNT:-$HOME/PocketBook}"

ui()  { dialog --backtitle "$TITLE" "$@" 3>&1 1>&2 2>&3; }
msg() { ui --no-collapse --msgbox "$1" 12 70; }
mounted() { mountpoint -q "$MNT"; }

do_login() {
    local email list items=() i name idx pw out
    email=$(ui --inputbox "Email dell'account" 9 60) || return
    [ -n "$email" ] || return
    ui --infobox "Cerco l'account..." 5 40
    list=$("$PY" "$DIR/pbfs.py" providers "$email" 2>"$LOG") || { msg "Errore di connessione. Vedi il log."; return; }
    [ -n "$list" ] || { msg "Nessun account trovato."; return; }
    while IFS=$'\t' read -r i name; do items+=("$i" "$name"); done <<<"$list"
    idx=0
    if [ "${#items[@]}" -gt 2 ]; then
        idx=$(ui --menu "Scegli il negozio/provider" 15 60 6 "${items[@]}") || return
    fi
    pw=$(ui --insecure --passwordbox "Password PocketBook" 9 60) || return
    ui --infobox "Accesso in corso..." 5 40
    # password via stdin: non compare nell'elenco dei processi
    out=$("$PY" "$DIR/pbfs.py" login --email "$email" --provider "$idx" --password-stdin <<<"$pw" 2>&1)
    msg "$(tail -n 1 <<<"$out")"
}

do_mount() {
    [ -f "$SESSION" ] || { msg "Prima fai il login."; return; }
    mounted && { msg "Già montato in $MNT"; return; }
    local mode args=() pid
    mode=$(ui --menu "Modalità" 11 60 2 \
        ro "Sola lettura (consigliata)" \
        rw "Lettura e scrittura") || return
    if [ "$mode" = rw ]; then
        ui --defaultno --yesno "In questa modalità cancellare un file lo elimina anche dal cloud. Continuare?" 8 60 || return
        args=(--rw)
    fi
    mkdir -p "$MNT" || { msg "Impossibile creare $MNT"; return; }
    # setsid: il mount resta attivo anche dopo la chiusura del menu
    setsid "$PY" "$DIR/pbfs.py" mount "$MNT" "${args[@]}" >"$LOG" 2>&1 </dev/null &
    pid=$!
    ui --infobox "Montaggio in corso..." 5 40
    for _ in {1..20}; do
        mounted && break
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.5
    done
    if ! mounted; then msg "Montaggio fallito. Vedi il log."; return; fi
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
        msg "Impossibile smontare: chiudi i programmi che usano $MNT e riprova."
    fi
}

choose_dir() {
    mounted && { msg "Smonta prima di cambiare cartella."; return; }
    local new
    new=$(ui --inputbox "Cartella di montaggio (percorso completo)" 9 70 "$MNT") || return
    [[ $new == /* ]] || { msg "Serve un percorso che inizi con /"; return; }
    MNT="$new"; echo "$MNT" >"$CONF"
}

while true; do
    state="non montato"; mounted && state="montato"
    login="no"; [ -f "$SESSION" ] && login="sì"
    choice=$(ui --cancel-label "Esci" --menu "Cartella: $MNT\nStato: $state   Sessione salvata: $login" 18 70 7 \
        1 "Login" \
        2 "Monta" \
        3 "Smonta" \
        4 "Cambia cartella" \
        5 "Mostra log" \
        6 "Logout") || break
    case $choice in
        1) do_login ;;
        2) do_mount ;;
        3) do_umount ;;
        4) choose_dir ;;
        5) if [ -s "$LOG" ]; then ui --textbox "$LOG" 20 76; else msg "Il log è vuoto."; fi ;;
        6) if mounted; then msg "Smonta prima di uscire dall'account."
           else rm -f "$SESSION"; msg "Sessione rimossa."; fi ;;
    esac
done
clear
