#!/usr/bin/env python3
"""Elenca i concorsi pubblici nuovi sui siti che controllo ogni giorno.

Scarica le pagine concorsi dei siti in SITES, mostra i bandi che non ho ancora
visto e quelli che ho tenuto, e mi chiede quali scartare. Gli scartati non
ricompaiono più; gli altri restano nella lista "da tenere d'occhio" finché non
li scarto o finché scadono.

Lo stato sta in tools/concorsi-stato.json (ignorato da git).

Uso:
    python3 tools/concorsi.py            # elenca e chiede cosa scartare
    python3 tools/concorsi.py --solo-nuovi   # non ristampa quelli già tenuti

Solo libreria standard: nessun pip install.
"""

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request

STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "concorsi-stato.json")
USER_AGENT = "Mozilla/5.0 (Macintosh) concorsi-tracker"

# Rhodense pubblica anche le selezioni interne riservate ai dipendenti.
SALTA_RISERVATI_DIPENDENTI = True
# Bandi Rhodense senza scadenza: li mostro se pubblicati negli ultimi N giorni.
GIORNI_SENZA_SCADENZA = 60

MESI = {m: i for i, m in enumerate(
    "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre "
    "ottobre novembre dicembre".split(), start=1)}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def text(fragment):
    """HTML fragment -> one line of plain text."""
    fragment = re.sub(r"<li[^>]*>", " · ", fragment)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html.unescape(fragment)).strip(" ·:")


# --- Siti -------------------------------------------------------------------
# Ogni parser restituisce una lista di dict con: id, titolo, url, pubblicato,
# scadenza (stringhe, scadenza può essere None).

def niguarda():
    url = ("https://www.ospedaleniguarda.it/professionisti-e-aziende/"
           "lavora-con-noi-concorsi?tipo=1")
    page = fetch(url)
    out = []
    for href, data, titolo in re.findall(
            r'<a href="([^"]+/info/\d+)" class="bando_res">\s*'
            r'<time>([^<]*)</time>\s*<br>(.*?)</a>', page, re.S):
        out.append({
            "id": "niguarda:" + href.rsplit("/", 1)[1],
            "titolo": text(titolo),
            "url": href,
            "pubblicato": data.replace(".", "/"),
            "scadenza": None,
        })
    return out


def rhodense():
    url = "https://www.asst-rhodense.it/nuovo-sito/home/concorsi/concorsi.html"
    page = fetch(url)
    oggi = dt.date.today()
    out = []
    for row in page.split('<tr class="border-bottom"')[1:]:
        box = re.search(r'id="(box\d+)"', row)
        if not box:
            continue
        attenzione = re.search(r'<div class="attenzione">(.*?)</div>', row, re.S)
        if (SALTA_RISERVATI_DIPENDENTI and attenzione
                and "RISERVATO" in attenzione.group(1).upper()):
            continue

        pub = re.search(r'<div class="data_pubblicazione">(.*?)</div>', row, re.S)
        pub = text(pub.group(1)) if pub else ""
        pub_date = None
        m = re.match(r"(\d{1,2}) (\w+) (\d{4})", pub.lower())
        if m and m.group(2) in MESI:
            pub_date = dt.date(int(m.group(3)), MESI[m.group(2)], int(m.group(1)))

        scad = re.search(r'<div class="scadenza">(.*?)</div>', row, re.S)
        scad = text(scad.group(1)).replace("Scadenza", "").strip(" :") if scad else None
        scad_date = None
        m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", scad or "")
        if m:
            scad_date = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))

        # La pagina contiene l'archivio di tutti gli anni: tengo solo i vivi.
        if scad_date:
            if scad_date < oggi:
                continue
        elif not pub_date or (oggi - pub_date).days > GIORNI_SENZA_SCADENZA:
            continue

        corpo = re.search(r'<div class="caps"[^>]*>(.*?)'
                          r'(?=<div class="scadenza"|<div class="trigger")', row, re.S)
        titolo = text(corpo.group(1)) if corpo else "(senza titolo)"
        tipologia = re.search(r'<td class="corpo caps">(.*?)</td>', row, re.S)
        if tipologia:
            titolo = f"[{text(tipologia.group(1))}] {titolo}"

        bando = re.search(r'<a href="([^"]+)"[^>]*>\s*&raquo;\s*Bando', row, re.I)
        link = urllib.parse.urljoin(url, urllib.parse.quote(bando.group(1))) if bando else url

        out.append({
            "id": "rhodense:" + box.group(1),
            "titolo": titolo,
            "url": link,
            "pubblicato": pub_date.strftime("%d/%m/%Y") if pub_date else pub,
            "scadenza": scad,
        })
    return out


SITES = {
    "Niguarda": niguarda,
    "ASST Rhodense": rhodense,
}


# --- Stato e interfaccia ----------------------------------------------------

def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"visti": {}, "scartati": {}}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1, sort_keys=True)


BOLD, DIM, GREEN, RESET = ("\033[1m", "\033[2m", "\033[32m", "\033[0m") \
    if sys.stdout.isatty() else ("", "", "", "")


def show(n, sito, b):
    date = f"pubbl. {b['pubblicato']}"
    if b["scadenza"]:
        date += f" · scad. {b['scadenza']}"
    print(f"{BOLD}{n:>3}.{RESET} {DIM}{sito} · {date}{RESET}")
    print(f"     {b['titolo']}")
    print(f"     {DIM}{b['url']}{RESET}")


def parse_selection(answer, max_n):
    if answer.strip().lower() in ("tutti", "t", "*"):
        return set(range(1, max_n + 1))
    picked = set()
    for tok in re.split(r"[,\s]+", answer.strip()):
        if not tok:
            continue
        m = re.fullmatch(r"(\d+)-(\d+)", tok)
        nums = range(int(m.group(1)), int(m.group(2)) + 1) if m else [int(tok)]
        for n in nums:
            if not 1 <= n <= max_n:
                raise ValueError(f"{n} non è in elenco")
            picked.add(n)
    return picked


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--solo-nuovi", action="store_true",
                    help="non ristampare i bandi già visti e tenuti")
    args = ap.parse_args()

    state = load_state()
    nuovi, tenuti = [], []
    for sito, parser in SITES.items():
        try:
            bandi = parser()
        except Exception as e:  # un sito giù non deve bloccare gli altri
            print(f"!! {sito}: errore ({e})", file=sys.stderr)
            continue
        if not bandi:
            print(f"!! {sito}: nessun bando trovato, forse è cambiato l'HTML",
                  file=sys.stderr)
        for b in bandi:
            if b["id"] in state["scartati"]:
                continue
            (tenuti if b["id"] in state["visti"] else nuovi).append((sito, b))

    elenco = nuovi + ([] if args.solo_nuovi else tenuti)
    n = 0
    print(f"\n{GREEN}{BOLD}NUOVI ({len(nuovi)}){RESET}")
    for sito, b in nuovi:
        n += 1
        show(n, sito, b)
    if not args.solo_nuovi:
        print(f"\n{BOLD}DA TENERE D'OCCHIO ({len(tenuti)}){RESET}")
        for sito, b in tenuti:
            n += 1
            show(n, sito, b)

    today = dt.date.today().isoformat()
    for _, b in nuovi:
        state["visti"][b["id"]] = {"titolo": b["titolo"], "visto": today}

    if elenco:
        print("\nNumeri da scartare (es. 1 3 5-8, 'tutti'), invio per nessuno:")
        while True:
            try:
                picked = parse_selection(input("> "), len(elenco))
                break
            except ValueError as e:
                print(f"   {e}, riprova")
            except (EOFError, KeyboardInterrupt):
                picked = set()
                print()
                break
        for i in picked:
            _, b = elenco[i - 1]
            state["scartati"][b["id"]] = {"titolo": b["titolo"], "scartato": today}
            state["visti"].pop(b["id"], None)
        print(f"Scartati {len(picked)}, tenuti {len(elenco) - len(picked)}.")
    else:
        print("\nNiente di nuovo.")

    save_state(state)


if __name__ == "__main__":
    main()
