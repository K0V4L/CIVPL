"""Tworzy grafikę polskich jednostek z animacji gry użytkownika."""
import math
import shutil
import struct
from pathlib import Path

import numpy as np
from PIL import Image

from flc import Flc

PRZEZROCZYSTY = 255
# Indeksy palety jednostek: 0-63 kolor nacji, 64-223 zwykłe kolory, dalej dym i cienie.
PIERWSZY_ZWYKLY, PIERWSZY_CIEN = 64, 224
# Kierunki w plikach gry: SW, S, SE, E, NE, N, NW, W (90 stopni = w głąb ekranu).
AZYMUTY = (225, 270, 315, 0, 45, 90, 135, 180)
# Środek hełmu rycerza w pierwszej klatce KnightDefault.flc, dla każdego kierunku.
HELMY = ((38, 6), (38, 6), (37, 6), (38, 6), (37, 7), (39, 6), (38, 6), (39, 6))
PLOTNO = 240


class Animacja:
    def __init__(self, sciezka):
        self.flc = Flc(Path(sciezka).read_bytes())
        f = self.flc
        self.szer, self.wys = f.szer, f.wys
        self.x, self.y = struct.unpack_from("<HH", f.naglowek, 100)
        self.na_kierunek = f.na_kierunek + 1
        self.klatki = np.frombuffer(b"".join(bytes(k) for k in f.klatki), np.uint8)
        self.klatki = self.klatki.reshape(-1, f.wys, f.szer)
        self.paleta = np.frombuffer(bytes(f.paleta), np.uint8).reshape(256, 3).astype(np.float32)

    def na_plotnie(self, i):
        c = np.full((PLOTNO, PLOTNO), PRZEZROCZYSTY, np.uint8)
        c[self.y:self.y + self.wys, self.x:self.x + self.szer] = self.klatki[i]
        rgb = self.paleta[c]
        rgb[c >= PIERWSZY_CIEN] = (255, 0, 255)
        return rgb

    def powieksz(self, gora, dol, boki):
        """Powiększa obszar rysowania, żeby zmieściły się nowe elementy."""
        w = np.full((len(self.klatki), self.wys + gora + dol, self.szer + 2 * boki),
                    PRZEZROCZYSTY, np.uint8)
        w[:, gora:gora + self.wys, boki:boki + self.szer] = self.klatki
        return w

    def zapisz(self, sciezka, klatki, gora, boki, paleta=None):
        paleta = self.paleta if paleta is None else paleta
        Path(sciezka).write_bytes(self.flc.zapisz(
            klatki, klatki.shape[2], klatki.shape[1],
            np.clip(paleta, 0, 255).astype(np.uint8).tobytes(), -boki, -gora))


def najblizszy(paleta, kolor):
    zwykle = paleta[PIERWSZY_ZWYKLY:PIERWSZY_CIEN]
    return PIERWSZY_ZWYKLY + int(((zwykle - np.array(kolor)) ** 2).sum(1).argmin())


# --- Husaria: rycerz ze skrzydłami -------------------------------------------------

def sledz_helm(a, wzor):
    """Znajduje hełm jeźdźca w każdej klatce, porównując ją ze wzorem."""
    wynik = []
    for d in range(8):
        x, y = HELMY[d][0] + wzor.x, HELMY[d][1] + wzor.y
        baza = wzor.na_plotnie(d * wzor.na_kierunek)[y - 5:y + 7, x - 5:x + 6]
        poprzedni = baza
        for k in range(a.na_kierunek):
            klatka = a.na_plotnie(d * a.na_kierunek + k)
            zasieg = 10 if k == 0 else 6
            naj = None
            for dy in range(-zasieg, zasieg + 1):
                for dx in range(-zasieg, zasieg + 1):
                    w = klatka[y + dy - 5:y + dy + 7, x + dx - 5:x + dx + 6]
                    if w.shape != baza.shape:
                        continue
                    ocena = (np.abs(w - baza).mean() + np.abs(w - poprzedni).mean()
                             + 0.35 * (abs(dx) + abs(dy)))
                    if naj is None or ocena < naj[0]:
                        naj = (ocena, dx, dy, w)
            x, y, poprzedni = x + naj[1], y + naj[2], naj[3]
            wynik.append((x, y))
    return wynik


def ksztalt_skrzydel(kierunek, wysokosc):
    """Punkty listew skrzydeł względem hełmu: x, y, kierunek i długość pióra, pozycja."""
    a = math.radians(AZYMUTY[kierunek])
    fx, fy = math.cos(a), -math.sin(a) * 0.55
    rx, ry = math.cos(a - math.pi / 2), -math.sin(a - math.pi / 2) * 0.55
    for strona in (-1, 1):
        for i in range(81):
            t = i / 80
            h = (27 * t ** 0.92) * wysokosc - 11
            przod = -4 - 5.5 * math.sin(math.pi * min(1, t * 1.05)) + 9 * max(0, t - 0.55)
            bok = strona * (3.2 + 2.6 * math.sin(math.pi * t * 0.8))
            pioro = 2.2 + 4.2 * math.sin(math.pi * min(1, 0.12 + t * 0.9))
            yield (fx * przod + rx * bok, fy * przod + ry * bok - h,
                   -fx * 0.95 + rx * strona * 0.55, -fy * 0.95 + ry * strona * 0.55 - 0.35,
                   pioro, t)


def dodaj_skrzydla(a, wzor, upadek):
    gora, boki = 20, 14
    klatki = a.powieksz(gora, 0, boki)
    biele = [najblizszy(a.paleta, c) for c in
             ((250, 250, 250), (214, 214, 210), (170, 170, 168), (110, 108, 105))]
    listwa = najblizszy(a.paleta, (150, 100, 40))
    ciemny = najblizszy(a.paleta, (60, 45, 35))
    helmy = sledz_helm(a, wzor)
    n = a.na_kierunek
    wys, szer = klatki.shape[1:]
    yy, xx = np.mgrid[0:wys, 0:szer]
    for i, klatka in enumerate(klatki):
        d, k = divmod(i, n)
        ostatnia = k == n - 1   # klatka zamykająca pętlę jest taka jak pierwsza
        x, y = helmy[d * n] if ostatnia else helmy[i]
        x, y = x - a.x + boki, y - a.y + gora
        # Przy upadku skrzydła składają się razem z jeźdźcem.
        wysokosc = max(0.12, 1 - max(0, k - 1) * 0.17) if upadek and not ostatnia else 1.0
        warstwa = np.full_like(klatka, PRZEZROCZYSTY)
        punkty = list(ksztalt_skrzydel(d, wysokosc))
        for px, py, ox, oy, dlugosc, t in punkty:
            for j in range(int(dlugosc * 2) + 1):
                l = j / 2
                qx, qy = round(x + px + ox * l), round(y + py + oy * l)
                if not (0 <= qx < szer and 0 <= qy < wys):
                    continue
                czesc, pasek = l / dlugosc, int(t * 26) % 2
                if czesc > 0.82:
                    kolor = biele[3]
                elif pasek and czesc > 0.3:
                    kolor = biele[2]
                else:
                    kolor = biele[(1 if czesc < 0.5 else 0) + pasek]
                if warstwa[qy, qx] == PRZEZROCZYSTY or j < 3:
                    warstwa[qy, qx] = kolor
        for px, py, _, _, _, t in punkty:
            qx, qy = round(x + px), round(y + py)
            if 0 <= qx < szer and 0 <= qy < wys:
                warstwa[qy, qx] = listwa if int(t * 80) % 9 else ciemny
        maska = warstwa != PRZEZROCZYSTY
        if d in (4, 5, 6) and wysokosc > 0.5:
            # Jeździec tyłem do widza: skrzydła są przed nim, hełm zostaje na wierzchu.
            maska &= ~(((xx - x) ** 2 + (yy - y) ** 2 < 14) & (klatka < PIERWSZY_CIEN))
        else:
            maska &= klatka >= PIERWSZY_CIEN
        klatka[maska] = warstwa[maska]
    return klatki, gora, boki


# --- Kosynierzy: pikinier z kosą zamiast piki ---------------------------------------

def _sasiedzi(m, funkcja):
    p = np.pad(m, 1)
    h, w = p.shape
    return funkcja([p[1 + i:h - 1 + i, 1 + j:w - 1 + j] for i in (-1, 0, 1) for j in (-1, 0, 1)], 0)


def znajdz_grot(a, i, poprzedni):
    """Zwraca koniec drzewca z grotem i kierunek drzewca."""
    klatka = a.klatki[i]
    postac = klatka < PIERWSZY_CIEN
    cialo = _sasiedzi(_sasiedzi(postac, np.min), np.max)
    ty, tx = np.nonzero(postac & ~cialo)
    p = np.stack([tx, ty], 1).astype(float)
    naj = (0,)
    for i1 in range(len(p)):
        for i2 in range(i1 + 1, len(p)):
            v = p[i2] - p[i1]
            dl = math.hypot(*v)
            if dl < 9:
                continue
            u = v / dl
            r = p - p[i1]
            blisko = np.abs(r[:, 0] * u[1] - r[:, 1] * u[0]) < 0.8
            if blisko.sum() > naj[0]:
                naj = (blisko.sum(), u, p[i1], blisko)
    if naj[0] < 8:
        return None
    _, u, p0, blisko = naj
    t = (p[blisko] - p0) @ u
    kandydaci = []
    for koniec, kier in ((p0 + u * t.min(), -u), (p0 + u * t.max(), u)):
        ocena, ile = 0.0, 0
        for k in range(7):   # grot jest jasny i szary
            x, y = np.round(koniec - kier * k).astype(int)
            if 0 <= x < a.szer and 0 <= y < a.wys and klatka[y, x] < PIERWSZY_CIEN:
                rgb = a.paleta[klatka[y, x]]
                ocena += rgb.mean() - 1.5 * (rgb.max() - rgb.min())
                ile += 1
        ocena /= max(ile, 1)
        if poprzedni is not None:
            ocena -= 2 * math.hypot(*(koniec - poprzedni))
        kandydaci.append((ocena, koniec, kier))
    return max(kandydaci, key=lambda k: k[0])[1:]


def dodaj_kosy(a):
    zapas = 8
    klatki = a.powieksz(zapas, zapas, zapas)
    jasny, sredni, ciemny = (najblizszy(a.paleta, c) for c in
                             ((225, 228, 232), (165, 170, 178), (85, 88, 96)))
    poprzedni = None
    for i, klatka in enumerate(klatki):
        if i % a.na_kierunek == 0:
            poprzedni = None
        grot = znajdz_grot(a, i, poprzedni)
        if grot is None:
            continue
        koniec, u = grot
        poprzedni = koniec
        bok = np.array([-u[1], u[0]])
        if bok[0] < 0 or (abs(bok[0]) < 0.2 and bok[1] > 0):
            bok = -bok
        for k in np.arange(-10, 2.6, 0.5):
            q = (k + 10) / 12.5
            odgiecie, grubosc = 1.6 * q * q, 2.8 * (1 - q) ** 0.6 + 0.4
            for l in np.arange(0, grubosc + 0.01, 0.5):
                x, y = np.round(koniec + u * k + bok * (odgiecie + l - 0.4) + zapas).astype(int)
                if 0 <= y < klatka.shape[0] and 0 <= x < klatka.shape[1]:
                    klatka[y, x] = ciemny if l == 0 else jasny if l > grubosc * 0.45 else sredni
    return klatki, zapas, zapas


def paleta_sukmany(paleta):
    """Zamienia czerwone pludry najemnika na jasne chłopskie płótno."""
    p = paleta.copy()
    for i in range(PIERWSZY_ZWYKLY, PIERWSZY_CIEN):
        r, g, b = p[i]
        if r > g * 1.38 and r > b * 1.15 and r - g > 18 and r < 215 and abs(g - b) < r * 0.3:
            v = (r + g + b) / 3
            p[i] = (v * 1.5 + 40, v * 1.47 + 36, v * 1.35 + 28)
    return p


# --- Pliki jednostek i ikony --------------------------------------------------------

def zrob_jednostke(zrodlo, cel, przerob):
    cel.mkdir(parents=True)
    for plik in zrodlo.iterdir():
        if plik.suffix.lower() == ".flc":
            przerob(Animacja(plik), cel / plik.name)
        elif plik.suffix.lower() == ".ini":
            shutil.copyfile(plik, cel / f"{cel.name}.ini")
        else:
            shutil.copyfile(plik, cel / plik.name)


def husaria(zrodlo, cel):
    wzor = Animacja(next(p for p in zrodlo.iterdir() if p.name.lower() == "knightdefault.flc"))

    def przerob(a, plik):
        klatki, gora, boki = dodaj_skrzydla(a, wzor, "death" in plik.name.lower())
        a.zapisz(plik, klatki, gora, boki)
    zrob_jednostke(zrodlo, cel, przerob)


def kosynierzy(zrodlo, cel):
    def przerob(a, plik):
        klatki, gora, boki = dodaj_kosy(a)
        a.zapisz(plik, klatki, gora, boki, paleta_sukmany(a.paleta))
    zrob_jednostke(zrodlo, cel, przerob)


def portret(flc, kierunek, kolory_nacji):
    """Pierwsza klatka animacji jako obraz RGBA w kolorze nacji."""
    a = Animacja(flc)
    k = a.klatki[kierunek * a.na_kierunek]
    paleta = a.paleta.copy()
    paleta[:64] = kolory_nacji[:64]
    rgba = np.zeros((*k.shape, 4), np.uint8)
    rgba[..., :3] = paleta[k]
    rgba[..., 3] = np.where(k < PIERWSZY_CIEN, 255, 0)
    im = Image.fromarray(rgba)
    return im.crop(im.getbbox())


def paleta_obrazu(im):
    return np.array(im.getpalette(), np.float32).reshape(-1, 3)


def wklej(tlo, obraz, x, y, rozmiar, ile_kolorow=256):
    """Wkleja portret do obrazu z paletą, dobierając najbliższe kolory z tej palety."""
    skala = min(rozmiar / obraz.width, rozmiar / obraz.height)
    obraz = obraz.resize((max(1, round(obraz.width * skala)), max(1, round(obraz.height * skala))),
                         Image.LANCZOS)
    dane = np.array(obraz)
    paleta = paleta_obrazu(tlo)[:ile_kolorow]
    piksele = np.array(tlo)
    x += (rozmiar - obraz.width) // 2
    y += (rozmiar - obraz.height) // 2
    for j, i in zip(*np.nonzero(dane[..., 3] >= 128)):
        roznica = ((paleta - dane[j, i, :3].astype(np.float32)) ** 2).sum(1)
        piksele[y + j, x + i] = roznica.argmin()
    wynik = Image.fromarray(piksele)
    wynik.putpalette(tlo.getpalette())
    return wynik


def ikona_civilopedii(portret_, wzor, cel, margines):
    """Ikona z tłem i paletą istniejącej ikony z gry."""
    wzor = Image.open(wzor)
    tlo = Image.new("P", wzor.size, wzor.getpixel((0, 0)))
    tlo.putpalette(wzor.getpalette())
    wklej(tlo, portret_, margines, margines, wzor.width - 2 * margines, 253).save(cel)
