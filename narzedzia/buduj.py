"""Buduje scenariusz „Polska” z plików zainstalowanej gry Civilization III Complete.

Użycie: python3 narzedzia/buduj.py <folder gry> <folder wynikowy>
"""
import json
import re
import shutil
import struct
import sys
from pathlib import Path

import grafika
from biq import Biq, pole, tekst

REPO = Path(__file__).resolve().parent.parent
FOLDER = "Polska"
CECHY = {"militarna": 1, "handlowa": 2, "ekspansywna": 4, "naukowa": 8,
         "religijna": 16, "przemyslowa": 32, "rolnicza": 64, "morska": 128}
KULTURA_EUROPEJSKA = 1
ZLOTY_WIEK = 0x8000
# Gra koduje teksty w cp1252, w którym z polskich liter jest tylko „ó”.
BEZ_OGONKOW = str.maketrans("ąćęłńśźżĄĆĘŁŃŚŹŻ", "acelnszzACELNSZZ")
IKON_W_RZEDZIE, KRATKA = 14, 33
# Przesunięcia pól w rekordzie jednostki.
POLE = {"koszt": 80, "obrona": 84, "ikona": 88, "atak": 92, "ruch": 108, "ulepszenie": 116,
        "surowce": 120, "zdolnosci": 132, "dostepna_dla": 140, "inna_strategia": 156,
        "zniewolenie": 222, "ile_celow": 230, "cele": 234}


def znajdz(*czesci):
    """Ścieżka niezależna od wielkości liter, bo pliki gry są z Windows."""
    p = Path(czesci[0])
    for czesc in "/".join(czesci[1:]).split("/"):
        pasujace = [x for x in p.iterdir() if x.name.lower() == czesc.lower()]
        if not pasujace:
            raise SystemExit(f"Brak w folderze gry: {p / czesc}")
        p = pasujace[0]
    return p


def gra_tekst(s):
    return s.translate(BEZ_OGONKOW)


def czytaj(r, nazwa):
    return struct.unpack_from("<i", r, POLE[nazwa])[0]


def pisz(r, nazwa, wartosc):
    struct.pack_into("<i", r, POLE[nazwa], wartosc)


def pisz_maske(r, maska):
    struct.pack_into("<I", r, POLE["dostepna_dla"], maska)


def czytaj_maske(r):
    return struct.unpack_from("<I", r, POLE["dostepna_dla"])[0]


def nazwa_jednostki(r):
    return tekst(r[4:36])


def pola_nacji(r):
    """Położenie nazwy zasad i bloku liczb w rekordzie nacji (4 epoki, po 2 animacje)."""
    miasta, = struct.unpack_from("<i", r, 0)
    p = 4 + 24 * miasta
    wodzowie, = struct.unpack_from("<i", r, p)
    p += 4 + 32 * wodzowie
    return p, p + 208 + 8 * 260


def zrob_nacje(stary, dane, nacje, technologie):
    _, p = pola_nacji(stary)
    liczby = list(struct.unpack_from("<23i", stary, p))
    n = dane["nacja"]
    liczby[0] = KULTURA_EUROPEJSKA
    liczby[1] = liczby[2] = 0
    liczby[3] = n["agresja"]
    liczby[9:13] = [technologie.index(t) for t in n["technologie"]] + [-1] * (4 - len(n["technologie"]))
    liczby[13] = sum(CECHY[gra_tekst(c)] for c in n["cechy"])
    # Komputer chętnie buduje wojska lądowe, rozwój miast i kulturę.
    liczby[15], liczby[16] = 0, 1 | 2 | 128 | 16384
    liczby[21] = -1
    liczby[22] = len(dane["uczeni"])

    r = bytearray(struct.pack("<i", len(dane["miasta"])))
    for m in dane["miasta"]:
        r += pole(gra_tekst(m), 24)
    r += struct.pack("<i", len(dane["wodzowie"]))
    for w in dane["wodzowie"]:
        r += pole(gra_tekst(w), 32)
    for klucz, rozmiar in (("wladca", 32), ("tytul", 24), ("klucz", 32),
                           ("przymiotnik", 40), ("nazwa", 40), ("rzeczownik", 40)):
        r += pole(gra_tekst(n[klucz]), rozmiar)
    for strona in ("fwrd", "bwrd"):
        for epoka in ("ancient", "mid", "indust", "mod"):
            r += pole(f"Art\\Flics\\X2_Charles_{epoka}_{strona}.flc", 260)
    r += struct.pack("<23i", *liczby)
    for u in dane["uczeni"]:
        r += pole(gra_tekst(u), 32)
    return r


def dodaj_jednostki(biq, dane, bit, ikony):
    prto = biq.sekcje["PRTO"]
    surowce = [tekst(r[:24]) for r in biq.sekcje["GOOD"]]
    # Kopie jednostek dla dodatkowych strategii komputera muszą zostać na końcu listy.
    wstaw = next(i for i, r in enumerate(prto) if czytaj(r, "inna_strategia") != -1)
    nowe, zamiana_celow = [], {}
    for j in dane["jednostki"]:
        baza = next(i for i, r in enumerate(prto) if nazwa_jednostki(r) == j["zastepuje"])
        indeks = wstaw + len(nowe)
        r = bytearray(prto[baza])
        r[4:36] = pole(gra_tekst(j["nazwa"]), 32)
        r[36:68] = pole(j["klucz"], 32)
        for nazwa, wartosc in j["zmiany"].items():
            if nazwa == "surowce":
                lista = [surowce.index(s) for s in wartosc] + [-1] * (3 - len(wartosc))
                struct.pack_into("<3i", r, POLE["surowce"], *lista)
            else:
                pisz(r, nazwa, wartosc)
        pisz(r, "ikona", ikony[j["klucz"]])
        if j.get("zloty_wiek"):
            pisz(r, "zdolnosci", czytaj(r, "zdolnosci") | ZLOTY_WIEK)
        pisz_maske(r, bit)
        # Gra szuka ulepszeń po łańcuchu i pomija jednostki niedostępne dla nacji,
        # więc nowa jednostka wchodzi do łańcucha tuż przed zastępowaną.
        poprzednicy = [p for p in prto if czytaj(p, "ulepszenie") == baza]
        if poprzednicy:
            pisz(r, "ulepszenie", baza)
            for p in poprzednicy:
                pisz(p, "ulepszenie", indeks)
        for p in prto:
            if nazwa_jednostki(p) == j["zastepuje"]:
                pisz_maske(p, czytaj_maske(p) & ~bit)
        zamiana_celow[baza] = indeks
        nowe.append(r)
    for r in prto[wstaw:]:
        assert czytaj(r, "inna_strategia") < wstaw
    # Atak z ukrycia ma obejmować nowe jednostki tak jak te, które zastępują.
    for i, r in enumerate(prto + nowe):
        n = czytaj(r, "ile_celow")
        cele = struct.unpack_from(f"<{n}i", r, POLE["cele"])
        assert all(c < wstaw for c in cele)
        dodatkowe = [zamiana_celow[c] for c in cele if c in zamiana_celow]
        if dodatkowe:
            pisz(r, "ile_celow", n + len(dodatkowe))
            r[POLE["cele"]:POLE["cele"]] = struct.pack(f"<{len(dodatkowe)}i", *dodatkowe)
    prto[wstaw:wstaw] = nowe


def zrob_biq(gra, dane, ikony):
    biq = Biq(znajdz(gra, "Conquests/conquests.biq").read_bytes())
    race, prto = biq.sekcje["RACE"], biq.sekcje["PRTO"]
    if len(race) != 32:
        raise SystemExit("Nieoczekiwana liczba nacji w conquests.biq")
    klucze = []
    for r in race:
        p, _ = pola_nacji(r)
        klucze.append(tekst(r[p + 56:p + 88]))
    miejsce = klucze.index(dane["zastepuje"]["klucz"])
    bit = 1 << miejsce
    _, p = pola_nacji(race[miejsce])
    krol = prto[struct.unpack_from("<i", race[miejsce], p + 18 * 4)[0]]

    technologie = [tekst(r[:32]) for r in biq.sekcje["TECH"]]
    race[miejsce] = zrob_nacje(race[miejsce], dane, klucze, technologie)

    # Zwykła jednostka wraca na miejsce jednostki specjalnej usuniętej nacji.
    for r in prto:
        if nazwa_jednostki(r) == dane["zastepuje"]["jednostka"]:
            pisz_maske(r, 0)
        elif nazwa_jednostki(r) == dane["zastepuje"]["zwykla_jednostka"]:
            pisz_maske(r, czytaj_maske(r) | bit)
    krol[4:36] = pole(gra_tekst(dane["nacja"]["wladca"]), 32)
    krol[36:68] = pole(dane["nacja"]["klucz_krola"], 32)
    pisz(krol, "ikona", ikony[dane["nacja"]["klucz_krola"]])
    dodaj_jednostki(biq, dane, bit, ikony)

    ver = biq.sekcje["VER#"][0]
    ver[16:656] = pole(gra_tekst(dane["scenariusz"]["opis"]), 640)
    ver[656:720] = pole(gra_tekst(dane["scenariusz"]["tytul"]), 64)

    # Folder z grafiką i tekstami scenariusza (sekcja GAME).
    reszta = bytearray(biq.reszta)
    g = reszta.index(b"GAME") + 12
    nacje, = struct.unpack_from("<i", reszta, g + 8)
    p = g + 12 + 4 * nacje + 4 + 11 * 4 + 56
    assert not any(reszta[p:p + 5200])
    reszta[p:p + 5200] = pole(FOLDER, 5200)
    biq.reszta = bytes(reszta)
    return biq.zapisz()


def zrob_teksty(gra, cel, dane, ikony, wpisy):
    cel.mkdir(parents=True)
    n, z = dane["nacja"], dane["zastepuje"]
    kod = "cp1252"

    def wczytaj(nazwa):
        # latin-1 zachowuje każdy bajt oryginału
        return znajdz(gra, "Conquests/Text", nazwa).read_bytes().decode("latin-1")

    pedia = wczytaj("PediaIcons.txt")
    stara, nowa = z["klucz"], n["klucz"]
    # Każdy wpis starej nacji (portrety i ikony) dostaje polski klucz i portret Karola V.
    pedia, ile = re.subn(
        rf"(#\w*){stara}((?:\r\n(?!#).*)+)",
        lambda m: m[1] + nowa + m[2].replace(z["portret"], n["portret"]), pedia)
    assert ile == 11, ile
    animacje, obrazki = "", ""
    for j in dane["jednostki"]:
        animacje += f"#ANIMNAME_{j['klucz']}\r\n{j['animacja']}\r\n"
        obrazki += f"#ICON_{j['klucz']}\r\n{j['ikona_duza']}\r\n{j['ikona_mala']}\r\n"
    k = n["klucz_krola"]
    animacje += f"#ANIMNAME_{k}\r\nKing Austria\r\n"
    katalog = "art\\civilopedia\\icons\\units\\x2_Charles_V civpedia"
    obrazki += f"#ICON_{k}\r\n{katalog} lg.pcx\r\n{katalog} sm.pcx\r\n"
    for znacznik, nowe in (("#ANIMNAME_PRTO_Knight\r\n", animacje), ("#ICON_PRTO_Knight\r\n", obrazki)):
        assert pedia.count(znacznik) == 1
        pedia = pedia.replace(znacznik, nowe + znacznik)
    (cel / "PediaIcons.txt").write_bytes(pedia.encode("latin-1"))

    civ = wczytaj("Civilopedia.txt")
    civ = re.sub(rf"\$LINK<([^=>]*)={stara}>", r"\1", civ)
    assert civ.count("#EOF") == 1
    nowe = gra_tekst(wpisy).replace("\r\n", "\n").replace("\n", "\r\n")
    civ = civ.replace("#EOF", nowe.encode(kod).decode("latin-1") + "\r\n#EOF")
    (cel / "Civilopedia.txt").write_bytes(civ.encode("latin-1"))


def zrob_grafike(gra, cel, dane, ikony):
    jednostki = cel / "Units"
    zrodla = {"Husaria": (grafika.husaria, znajdz(gra, "Art/Units/Knight")),
              "Kosynierzy": (grafika.kosynierzy, znajdz(gra, "Conquests/Art/Units/Swiss Mercenary"))}
    for nazwa, (zrob, zrodlo) in zrodla.items():
        zrob(zrodlo, jednostki / nazwa)

    from PIL import Image
    arkusz = Image.open(znajdz(gra, "Conquests/Art/Units/units_32.pcx"))
    czerwien = grafika.paleta_obrazu(Image.open(znajdz(gra, "Art/Units/Palettes/ntp01.pcx")))
    animacje = {
        "PRTO_Husaria": next((jednostki / "Husaria").glob("*[Dd]efault.flc")),
        "PRTO_Kosynierzy": next((jednostki / "Kosynierzy").glob("*default.flc")),
        "PRTO_Dywizjon_303": znajdz(gra, "Art/Units/Fighter/FighterDefault.flc"),
        dane["nacja"]["klucz_krola"]: znajdz(gra, "Conquests/Art/Units/King Austria/X2_Charles_default.flc"),
    }
    ikony_pedii = cel / "Civilopedia/Icons/Units"
    ikony_pedii.mkdir(parents=True)
    for klucz, flc in animacje.items():
        obraz = grafika.portret(flc, 2, czerwien)
        x = ikony[klucz] % IKON_W_RZEDZIE * KRATKA + 1
        y = ikony[klucz] // IKON_W_RZEDZIE * KRATKA + 1
        kratka = set(arkusz.crop((x, y, x + 32, y + 32)).getdata())
        assert len(kratka) == 1, f"Kratka {ikony[klucz]} w units_32.pcx jest zajęta"
        arkusz = grafika.wklej(arkusz, obraz, x, y, 32, 254)
        if klucz in ("PRTO_Husaria", "PRTO_Kosynierzy"):
            nazwa = klucz.removeprefix("PRTO_")
            wzory = znajdz(gra, "Conquests/Art/Civilopedia/Icons/Units")
            for rozmiar, margines in (("lg", 10), ("sm", 1)):
                grafika.ikona_civilopedii(obraz, znajdz(wzory, f"x2_Hussar civpedia {rozmiar}.pcx"),
                                          ikony_pedii / f"{nazwa} {rozmiar}.pcx", margines)
    arkusz.save(jednostki / "units_32.pcx")


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    gra, wynik = Path(sys.argv[1]), Path(sys.argv[2])
    dane = json.loads((REPO / "polska.json").read_text(encoding="utf-8"))
    wpisy = (REPO / "civilopedia.txt").read_text(encoding="utf-8")
    klucze = [j["klucz"] for j in dane["jednostki"]] + [dane["nacja"]["klucz_krola"]]
    ikony = {k: dane["pierwsza_wolna_ikona"] + i for i, k in enumerate(klucze)}

    folder = wynik / FOLDER
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    biq = zrob_biq(gra, dane, ikony)
    zrob_teksty(gra, folder / "Text", dane, ikony, wpisy)
    zrob_grafike(gra, folder / "Art", dane, ikony)
    (wynik / f"{FOLDER}.biq").write_bytes(biq)
    print(f"Gotowe: {wynik / (FOLDER + '.biq')} i folder {folder}")


if __name__ == "__main__":
    main()
