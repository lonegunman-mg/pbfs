# pbfs: PocketBook Cloud via FUSE

**English** | [Italiano](#italiano)

Mount your [PocketBook Cloud](https://cloud.pocketbook.com/) library as a folder on Linux.

> **Unofficial project**, not affiliated with PocketBook. It uses an undocumented API that may change without notice. So far it has only been tested against a simulated cloud: start in read-only mode.

## Features

- Browse and open your cloud books from a file manager or terminal

- Optional upload and deletion (`--rw`)

- Graphical interface built with `yad`, `zenity` or `dialog` 

## Requirements

- Linux with FUSE 2 (`libfuse2`) and `fusermount3` or `fusermount`

- Python 3.8+ with `fusepy` and `requests`

- `yad` (graphical interface only)

## Installation

On recent Debian/Ubuntu (on Ubuntu 22.04 use `libfuse2` instead of `libfuse2t64`):

```
sudo apt install libfuse2t64 fuse3 python3-venv yad
python3 -m venv ~/.venvs/pbfs
~/.venvs/pbfs/bin/pip install fusepy requests
```

Then clone or download this repository and enter its folder.

## Graphical interface

```
bash pbfs-yad.sh
```

It lets you log in and out, mount and unmount, choose the folder and read the log. The script uses `~/.venvs/pbfs/bin/python`; set `PBFS_PYTHON` to use another interpreter. `pbfs.py` must be in the same folder.

## Command line

```
PY=~/.venvs/pbfs/bin/python

$PY pbfs.py login
mkdir -p ~/PocketBook
$PY pbfs.py mount ~/PocketBook          # read-only
$PY pbfs.py mount ~/PocketBook --rw     # read and write
```

`mount` stays in the foreground. To unmount, run this from another terminal:

```
fusermount3 -u ~/PocketBook
```

| Command | Description |
| - | - |
| `login [--email E] [--provider N] [--password-stdin]` | Logs in and saves the session |
| `providers EMAIL` | Lists the providers linked to the email |
| `mount FOLDER [--rw]` | Mounts the library |


## Limitations

- With `--rw`, `rm` **permanently deletes** the file from the cloud.

- Files can only be uploaded to the root folder, and only in supported formats (EPUB, PDF, MOBI and others).

- Renaming, moving, overwriting and creating folders are not supported.

- Each book is downloaded in full the first time it is opened. File manager previews may download many of them.

## Locally stored data

| Path | Content |
| - | - |
| `~/.config/pbfs/session.json` | Access tokens (mode `600`), not your password |
| `~/.config/pbfs/mountpoint` | Folder chosen in the graphical interface |
| `~/.cache/pbfs/` | Downloaded books and log |


To log out, delete `session.json`. The cache is not cleared automatically.

## Reporting issues

Open an issue with your distribution, the command you ran and the error. **Do not attach** passwords, tokens or `session.json`.

## Credits

Endpoints taken from the community client [openclaw-pocketbookcloud](https://github.com/rommm13/openclaw-pocketbookcloud).


# pbfs: PocketBook Cloud via FUSE

Monta la tua libreria [PocketBook Cloud](https://cloud.pocketbook.com/) come una cartella su Linux.

> **Progetto non ufficiale**, non affiliato a PocketBook. Usa un'API non documentata che può cambiare senza preavviso. Provato finora solo con un cloud simulato: inizia in sola lettura.

## Funzionalità

- Sfoglia e apri i libri del cloud dal file manager o dal terminale

- Caricamento ed eliminazione opzionali (`--rw`)

- Interfaccia grafica con  `yad`, `zenity` o `dialog`

## Requisiti

- Linux con FUSE 2 (`libfuse2`) e `fusermount3` o `fusermount`

- Python 3.8+ con `fusepy` e `requests`

- `yad` (solo per l'interfaccia grafica)

## Installazione

Su Debian/Ubuntu recenti (su Ubuntu 22.04 usa `libfuse2` al posto di `libfuse2t64`):

```
sudo apt install libfuse2t64 fuse3 python3-venv yad
python3 -m venv ~/.venvs/pbfs
~/.venvs/pbfs/bin/pip install fusepy requests
```

Poi clona o scarica questo repository ed entra nella sua cartella.

## Interfaccia grafica

```
bash pbfs-yad.sh
```

Permette di fare login e logout, montare e smontare, scegliere la cartella e leggere il log. Lo script usa `~/.venvs/pbfs/bin/python`; per un altro interprete imposta `PBFS_PYTHON`. `pbfs.py` deve stare nella stessa cartella.

## Riga di comando

```
PY=~/.venvs/pbfs/bin/python

$PY pbfs.py login
mkdir -p ~/PocketBook
$PY pbfs.py mount ~/PocketBook          # sola lettura
$PY pbfs.py mount ~/PocketBook --rw     # lettura e scrittura
```

`mount` resta in primo piano. Per smontare, da un altro terminale:

```
fusermount3 -u ~/PocketBook
```

| Comando | Descrizione |
| - | - |
| `login [--email E] [--provider N] [--password-stdin]` | Accede e salva la sessione |
| `providers EMAIL` | Elenca i provider associati all'email |
| `mount CARTELLA [--rw]` | Monta la libreria |


## Limiti

- Con `--rw`, `rm` **elimina davvero** il file dal cloud.

- Si possono caricare file solo nella cartella principale e solo nei formati supportati (EPUB, PDF, MOBI e altri).

- Non si possono rinominare, spostare o sovrascrivere file, né creare cartelle.

- Ogni libro viene scaricato per intero alla prima apertura. Le anteprime del file manager possono scaricarne molti.

## Dati salvati in locale

| Percorso | Contenuto |
| - | - |
| `~/.config/pbfs/session.json` | Token di accesso (permessi `600`), non la password |
| `~/.config/pbfs/mountpoint` | Cartella scelta nell'interfaccia grafica |
| `~/.cache/pbfs/` | Libri scaricati e log |


Per uscire dall'account elimina `session.json`. La cache non viene svuotata automaticamente.

## Segnalare problemi

Apri una issue indicando distribuzione, comando eseguito ed errore. **Non allegare** password, token o il file `session.json`.

## Crediti

Endpoint ricavati dal client della community [openclaw-pocketbookcloud](https://github.com/rommm13/openclaw-pocketbookcloud).

## Screenshots

