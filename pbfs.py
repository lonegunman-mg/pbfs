#!/usr/bin/env python3
"""pbfs: monta PocketBook Cloud con FUSE (client non ufficiale).

  pbfs.py login
  pbfs.py mount ~/PocketBook          # sola lettura
  pbfs.py mount ~/PocketBook --rw     # permette di caricare ed eliminare
"""
import argparse, errno, getpass, json, os, stat, sys, tempfile, threading, time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import requests
from fusepy import FUSE, FuseOSError, Operations

API = "https://cloud.pocketbook.digital/api"
# Credenziali pubbliche del client web di PocketBook (non sono segreti dell'utente)
CLIENT = {"client_id": "qNAx1RDb",
          "client_secret": "K3YYSjCgDJNoWKdGVOyO1mrROp3MMZqqRNXNXTmh"}
SESSION = Path.home() / ".config/pbfs/session.json"
CACHE = Path.home() / ".cache/pbfs"
EXTS = {"epub", "pdf", "fb2", "mobi", "azw3", "txt", "rtf", "doc", "docx", "djvu",
        "chm", "htm", "html", "cbz", "cbr", "zip", "acsm", "mp3", "m4b"}


def save_session(s):
    SESSION.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(SESSION, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(s, f)


def token_data(r, old=None):
    r.raise_for_status()
    j = r.json()
    return {"access": j["access_token"],
            "refresh": j.get("refresh_token") or old,
            "expires": time.time() + int(j.get("expires_in", 7200)) - 300}


def providers(email):
    r = requests.get(f"{API}/v1.0/auth/login",
                     params={"username": email, "language": "en", **CLIENT}, timeout=30)
    r.raise_for_status()
    return r.json().get("providers") or []


def login(email=None, index=None, password_stdin=False):
    email = email or input("Email: ").strip()
    provs = providers(email)
    if not provs:
        sys.exit("Nessun account trovato per questa email.")
    if index is None:
        index = 0
        if len(provs) > 1:
            for i, x in enumerate(provs):
                print(i, x.get("name") or x["alias"])
            index = int(input("Quale negozio/provider? "))
    p = provs[index]
    pw = sys.stdin.readline().rstrip("\n") if password_stdin else getpass.getpass("Password: ")
    r = requests.post(f"{API}/v1.0/auth/login/{quote(p['alias'], safe='')}", timeout=30,
                      data={"shop_id": p["shop_id"], "username": email, "password": pw,
                            "grant_type": "password", "language": "en", **CLIENT})
    if not r.ok:
        sys.exit(f"Login fallito (HTTP {r.status_code}).")
    save_session(token_data(r))
    print("Login riuscito.")


class Cloud:
    def __init__(self):
        if not SESSION.exists():
            sys.exit("Prima esegui: pbfs.py login")
        self.s = json.loads(SESSION.read_text())
        self.mutex = threading.RLock()

    def renew(self):
        r = requests.post(f"{API}/v1.0/auth/renew-token", timeout=30,
                          headers={"Authorization": "Bearer " + self.s["access"]},
                          data={"grant_type": "refresh_token",
                                "refresh_token": self.s["refresh"]})
        self.s = token_data(r, self.s["refresh"])
        save_session(self.s)

    def request(self, method, url, **kw):
        with self.mutex:
            if time.time() >= self.s["expires"]:
                self.renew()
            token = self.s["access"]
        r = requests.request(method, url, timeout=120,
                             headers={"Authorization": "Bearer " + token}, **kw)
        r.raise_for_status()
        return r

    def books(self):
        url = f"{API}/v1.0/books"
        total = int(self.request("GET", url, params={"limit": 0}).json()["total"])
        out = []
        while len(out) < total:
            page = self.request("GET", url, params={"limit": 500, "offset": len(out)})
            items = page.json().get("items") or []
            if not items:
                break
            out += items
        return out


def timestamp(text):
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return time.time()


class PBFS(Operations):
    TTL = 60

    def __init__(self, cloud, rw):
        self.cloud, self.rw = cloud, rw
        self.files, self.dirs, self.loaded = {}, {"/"}, 0
        self.mutex = threading.RLock()
        self.open_files, self.pending, self.next_fh = {}, {}, 1
        CACHE.mkdir(parents=True, exist_ok=True, mode=0o700)

    def refresh(self, force=False):
        with self.mutex:
            if not force and time.time() - self.loaded < self.TTL:
                return
            files, dirs = {}, {"/"}
            for b in self.cloud.books():
                parts = [p for p in (b.get("path") or b.get("name") or "").split("/")
                         if p not in ("", ".", "..")]
                if not parts:
                    continue
                path = "/" + "/".join(parts)
                if path in files:  # omonimi: aggiungo parte dell'hash
                    stem, ext = os.path.splitext(path)
                    path = f"{stem} [{b['fast_hash'][:8]}]{ext}"
                files[path] = b
                for i in range(1, len(parts)):
                    dirs.add("/" + "/".join(parts[:i]))
            self.files, self.dirs, self.loaded = files, dirs, time.time()
            # upload appena fatti: visibili finché il server non li elenca
            self.pending = {p: v for p, v in self.pending.items()
                            if p not in files and time.time() - v[1] < 300}

    # ---- lettura ----
    def getattr(self, path, fh=None):
        self.refresh()
        base = {"st_uid": os.getuid(), "st_gid": os.getgid()}
        with self.mutex:
            writing = next((h for h in self.open_files.values()
                            if h["path"] == path and h["new"]), None)
            if path in self.dirs:
                return {**base, "st_mode": stat.S_IFDIR | (0o755 if self.rw else 0o555),
                        "st_nlink": 2}
            if writing:
                size, mtime = os.fstat(writing["f"].fileno()).st_size, time.time()
            elif path in self.files:
                b = self.files[path]
                size, mtime = int(b["bytes"]), timestamp(b.get("mtime"))
            elif path in self.pending:
                size, mtime = self.pending[path]
            else:
                raise FuseOSError(errno.ENOENT)
        return {**base, "st_mode": stat.S_IFREG | (0o644 if self.rw else 0o444),
                "st_nlink": 1, "st_size": size, "st_mtime": mtime,
                "st_ctime": mtime, "st_atime": mtime}

    def readdir(self, path, fh):
        self.refresh()
        with self.mutex:
            names = {os.path.basename(p)
                     for p in [*self.files, *self.pending, *self.dirs]
                     if p != "/" and os.path.dirname(p) == path}
        return [".", "..", *sorted(names)]

    def download(self, book):
        target = CACHE / os.path.basename(book["fast_hash"])
        with self.mutex:
            if not target.exists() or target.stat().st_size != int(book["bytes"]):
                if not book.get("link"):
                    raise FuseOSError(errno.EIO)
                part = target.with_suffix(".part")
                with requests.get(book["link"], stream=True, timeout=120) as r:
                    r.raise_for_status()
                    with open(part, "wb") as f:
                        for chunk in r.iter_content(1 << 20):
                            f.write(chunk)
                part.replace(target)
        return target

    def add_handle(self, path, f, new):
        with self.mutex:
            fh, self.next_fh = self.next_fh, self.next_fh + 1
            self.open_files[fh] = {"path": path, "f": f, "new": new, "dirty": False}
        return fh

    def open(self, path, flags):
        if flags & (os.O_WRONLY | os.O_RDWR):
            raise FuseOSError(errno.EPERM if self.rw else errno.EROFS)  # niente modifiche
        self.refresh()
        if path not in self.files:
            raise FuseOSError(errno.ENOENT)
        try:
            self.download(self.files[path])
        except requests.RequestException:
            self.refresh(force=True)  # il link contiene un token che scade
            self.download(self.files[path])
        return self.add_handle(path, open(self.download(self.files[path]), "rb"), False)

    def read(self, path, size, offset, fh):
        return os.pread(self.open_files[fh]["f"].fileno(), size, offset)

    # ---- scrittura ----
    def create(self, path, mode, fi=None):
        if not self.rw:
            raise FuseOSError(errno.EROFS)
        name = os.path.basename(path)
        if (os.path.dirname(path) != "/" or name.startswith(".")
                or name.rsplit(".", 1)[-1].lower() not in EXTS):
            raise FuseOSError(errno.EPERM)
        self.refresh()
        if path in self.files or path in self.pending:
            raise FuseOSError(errno.EEXIST)
        return self.add_handle(path, tempfile.TemporaryFile(dir=CACHE), True)

    def write(self, path, data, offset, fh):
        h = self.open_files[fh]
        h["dirty"] = True
        return os.pwrite(h["f"].fileno(), data, offset)

    def truncate(self, path, length, fh=None):
        h = self.open_files.get(fh) or next(
            (x for x in self.open_files.values() if x["path"] == path and x["new"]), None)
        if not h or not h["new"]:
            raise FuseOSError(errno.EPERM)
        os.ftruncate(h["f"].fileno(), length)
        h["dirty"] = True

    def flush(self, path, fh):
        h = self.open_files[fh]
        if not h["dirty"]:
            return 0
        size = os.fstat(h["f"].fileno()).st_size
        if not size:
            return 0
        h["f"].seek(0)
        name = quote(os.path.basename(path), safe="")
        self.cloud.request("PUT", f"{API}/v1.1/files/{name}", data=h["f"])
        h["dirty"] = False
        with self.mutex:
            self.pending[path] = (size, time.time())
            self.loaded = 0
        return 0

    def release(self, path, fh):
        with self.mutex:
            self.open_files.pop(fh)["f"].close()
        return 0

    def unlink(self, path):
        if not self.rw:
            raise FuseOSError(errno.EROFS)
        self.refresh(force=True)
        if path not in self.files:
            raise FuseOSError(errno.ENOENT)
        self.cloud.request("POST", f"{API}/v1.1/fileops/delete/",
                           params={"fast_hash": self.files[path]["fast_hash"]})
        with self.mutex:
            self.files.pop(path, None)
            self.pending.pop(path, None)

    def chmod(self, path, mode):
        return 0

    def chown(self, path, uid, gid):
        return 0

    def utimens(self, path, times=None):
        return 0

    def __call__(self, op, *args):
        try:
            return super().__call__(op, *args)
        except requests.RequestException as e:
            # non stampo l'URL: può contenere il token
            code = getattr(e.response, "status_code", "rete")
            print(f"pbfs: errore API in {op} ({code})", file=sys.stderr)
            raise FuseOSError(errno.EIO)


def main():
    ap = argparse.ArgumentParser(description="PocketBook Cloud via FUSE")
    sub = ap.add_subparsers(dest="cmd", required=True)
    lg = sub.add_parser("login")
    lg.add_argument("--email")
    lg.add_argument("--provider", type=int)
    lg.add_argument("--password-stdin", action="store_true")
    pr = sub.add_parser("providers")
    pr.add_argument("email")
    m = sub.add_parser("mount")
    m.add_argument("mountpoint")
    m.add_argument("--rw", action="store_true")
    a = ap.parse_args()
    if a.cmd == "login":
        return login(a.email, a.provider, a.password_stdin)
    if a.cmd == "providers":
        for i, p in enumerate(providers(a.email)):
            print(f"{i}\t{p.get('name') or p['alias']}")
        return
    FUSE(PBFS(Cloud(), a.rw), a.mountpoint, foreground=True, ro=not a.rw)


if __name__ == "__main__":
    main()
