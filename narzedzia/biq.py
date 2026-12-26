"""Odczyt i zapis plików zasad Civilization III Conquests (.biq).

Sekcje potrzebne do dodania nacji są rozbierane na rekordy, reszta pliku
jest przepisywana bajt w bajt.
"""
import struct

# Sekcje od początku pliku, w których każdy rekord ma na początku swoją długość.
SEKCJE = ("VER#", "BLDG", "CTZN", "CULT", "DIFF", "ERAS", "ESPN", "EXPR", "GOOD",
          "GOVT", "RULE", "PRTO", "RACE", "TECH", "TFRM", "TERR", "WSIZ")
KODOWANIE = "cp1252"


class BladBiq(Exception):
    pass


def _tablica(rle):
    """Buduje kanoniczną tablicę Huffmana z długości zapisanych jak w PKWARE DCL."""
    dlugosci = []
    for b in rle:
        dlugosci += [b & 15] * ((b >> 4) + 1)
    licznik = [0] * 16
    for d in dlugosci:
        licznik[d] += 1
    symbole = [s for d in range(1, 16) for s, x in enumerate(dlugosci) if x == d]
    return licznik, symbole


_DLUGOSC = _tablica(bytes((2, 35, 36, 53, 38, 23)))
_ODLEGLOSC = _tablica(bytes((2, 20, 53, 230, 247, 151, 248)))
_BAZA = (3, 2, 4, 5, 6, 7, 8, 9, 10, 12, 16, 24, 40, 72, 136, 264)
_DODATKOWE = (0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8)


def rozpakuj(dane):
    """Rozpakowuje PKWARE DCL ("implode"), którym gra kompresuje pliki .biq."""
    if dane[0] != 0 or dane[1] not in (4, 5, 6):
        raise BladBiq("Nieznany format pliku .biq")
    bity_slownika = dane[1]
    poz, bufor, ile = 2, 0, 0
    wynik = bytearray()

    def bity(n):
        nonlocal poz, bufor, ile
        while ile < n:
            if poz >= len(dane):
                raise BladBiq("Plik .biq jest ucięty")
            bufor |= dane[poz] << ile
            poz += 1
            ile += 8
        w = bufor & ((1 << n) - 1)
        bufor >>= n
        ile -= n
        return w

    def symbol(tablica):
        licznik, symbole = tablica
        kod = pierwszy = indeks = 0
        for d in range(1, 16):
            kod |= bity(1) ^ 1
            n = licznik[d]
            if kod < pierwszy + n:
                return symbole[indeks + kod - pierwszy]
            indeks += n
            pierwszy = (pierwszy + n) << 1
            kod <<= 1
        raise BladBiq("Uszkodzone dane w pliku .biq")

    while True:
        if not bity(1):
            wynik.append(bity(8))
            continue
        s = symbol(_DLUGOSC)
        dlugosc = _BAZA[s] + bity(_DODATKOWE[s])
        if dlugosc == 519:
            return bytes(wynik)
        przesuniecie = 2 if dlugosc == 2 else bity_slownika
        odleglosc = (symbol(_ODLEGLOSC) << przesuniecie) + bity(przesuniecie) + 1
        if odleglosc > len(wynik):
            raise BladBiq("Uszkodzone dane w pliku .biq")
        for _ in range(dlugosc):
            wynik.append(wynik[-odleglosc])


class Biq:
    def __init__(self, dane):
        if dane[:3] != b"BIC":
            dane = rozpakuj(dane)
        if dane[:4] != b"BICX":
            raise BladBiq("To nie jest plik zasad Conquests (.biq)")
        self.sekcje = {}
        p = 4
        for nazwa in SEKCJE:
            if dane[p:p + 4] != nazwa.encode():
                raise BladBiq(f"Oczekiwano sekcji {nazwa}, jest {dane[p:p + 4]!r}")
            ile, = struct.unpack_from("<i", dane, p + 4)
            p += 8
            rekordy = []
            for _ in range(ile):
                n, = struct.unpack_from("<i", dane, p)
                rekordy.append(bytearray(dane[p + 4:p + 4 + n]))
                p += 4 + n
            self.sekcje[nazwa] = rekordy
        self.reszta = dane[p:]

    def zapisz(self):
        w = bytearray(b"BICX")
        for nazwa, rekordy in self.sekcje.items():
            w += nazwa.encode() + struct.pack("<i", len(rekordy))
            for r in rekordy:
                w += struct.pack("<i", len(r)) + r
        return bytes(w + self.reszta)


def tekst(dane):
    return bytes(dane).split(b"\0")[0].decode(KODOWANIE)


def pole(napis, rozmiar):
    b = napis.encode(KODOWANIE)
    if len(b) >= rozmiar:
        raise BladBiq(f"Za długi napis: {napis}")
    return b.ljust(rozmiar, b"\0")
