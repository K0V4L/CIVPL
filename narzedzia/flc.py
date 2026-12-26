"""Odczyt i zapis animacji jednostek Civilization III (.flc)."""
import struct


class Flc:
    """Klatki jako bytearray (szer*wys indeksów palety), w kolejności z pliku.

    Każdy kierunek ma `na_kierunek` klatek i dodatkową klatkę zamykającą pętlę.
    """

    def __init__(self, dane):
        self.naglowek = bytearray(dane[:128])
        _, magia, _, self.szer, self.wys = struct.unpack_from("<IHHHH", dane, 0)
        if magia != 0xAF12:
            raise ValueError("To nie jest plik FLC")
        self.kierunki, self.na_kierunek = struct.unpack_from("<HH", dane, 96)
        self.paleta = bytearray(768)
        self.klatki = []
        self.typy = []
        obraz = bytearray(self.szer * self.wys)
        p = 128
        while p + 6 <= len(dane):
            rozmiar, typ = struct.unpack_from("<IH", dane, p)
            if rozmiar < 6:
                break
            if typ == 0xF1FA:
                ile, = struct.unpack_from("<H", dane, p + 6)
                q, typy = p + 16, []
                for _ in range(ile):
                    n, t = struct.unpack_from("<IH", dane, q)
                    typy.append(t)
                    self._kawalek(t, dane, q + 6, obraz)
                    q += n
                self.klatki.append(bytearray(obraz))
                self.typy.append(typy)
            p += rozmiar

    def _kawalek(self, typ, d, p, obraz):
        s = self.szer
        if typ == 4:
            pakiety, = struct.unpack_from("<H", d, p)
            p += 2
            i = 0
            for _ in range(pakiety):
                i += d[p]
                n = d[p + 1] or 256
                self.paleta[i * 3:(i + n) * 3] = d[p + 2:p + 2 + n * 3]
                i += n
                p += 2 + n * 3
        elif typ == 15:
            for y in range(self.wys):
                p += 1
                x = y * s
                koniec = x + s
                while x < koniec:
                    n = d[p]
                    if n < 128:
                        obraz[x:x + n] = bytes([d[p + 1]]) * n
                        p += 2
                    else:
                        n = 256 - n
                        obraz[x:x + n] = d[p + 1:p + 1 + n]
                        p += 1 + n
                    x += n
        elif typ == 7:
            linie, = struct.unpack_from("<H", d, p)
            p += 2
            y = 0
            while linie:
                w, = struct.unpack_from("<H", d, p)
                p += 2
                if w >= 0xC000:
                    y += 65536 - w
                    continue
                if w >= 0x8000:
                    obraz[y * s + s - 1] = w & 255
                    continue
                x = y * s
                for _ in range(w):
                    x += d[p]
                    n = d[p + 1]
                    p += 2
                    if n < 128:
                        obraz[x:x + 2 * n] = d[p:p + 2 * n]
                        p += 2 * n
                        x += 2 * n
                    else:
                        n = 256 - n
                        obraz[x:x + 2 * n] = d[p:p + 2] * n
                        p += 2
                        x += 2 * n
                y += 1
                linie -= 1
        elif typ == 16:
            obraz[:] = d[p:p + len(obraz)]
        elif typ == 13:
            obraz[:] = bytes(len(obraz))
        else:
            raise ValueError(f"Nieobsługiwany fragment FLC: {typ}")

    def zapisz(self, klatki, szer, wys, paleta, przesun_x, przesun_y):
        """Zwraca plik FLC z podmienionymi klatkami i przesuniętym obszarem rysowania."""
        kierunek = self.na_kierunek + 1
        cialo = bytearray()
        for i, klatka in enumerate(klatki):
            kawalki = [_kawalek_pliku(15, _brun(bytes(klatka), szer, wys))]
            if i == 0:
                kawalki.append(_kawalek_pliku(4, struct.pack("<HBB", 1, 0, 0) + bytes(paleta)))
            tresc = b"".join(kawalki)
            cialo += struct.pack("<IHH8x", 16 + len(tresc), 0xF1FA, len(kawalki)) + tresc
        n = bytearray(self.naglowek)
        struct.pack_into("<I", n, 0, 128 + len(cialo))
        struct.pack_into("<HH", n, 8, szer, wys)
        x, y = struct.unpack_from("<HH", n, 100)
        struct.pack_into("<HH", n, 100, x + przesun_x, y + przesun_y)
        assert len(klatki) == self.kierunki * kierunek
        return bytes(n + cialo)


def _kawalek_pliku(typ, tresc):
    if len(tresc) % 2:
        tresc += b"\0"
    return struct.pack("<IH", 6 + len(tresc), typ) + tresc


def _brun(obraz, szer, wys):
    w = bytearray()
    for y in range(wys):
        linia = obraz[y * szer:(y + 1) * szer]
        pakiety, tresc, x = 0, bytearray(), 0
        while x < szer:
            n = 1
            while x + n < szer and n < 127 and linia[x + n] == linia[x]:
                n += 1
            if n >= 3 or x + n == szer:
                tresc += bytes((n, linia[x]))
            else:
                n = 1
                while x + n < szer and n < 127 and linia[x + n:x + n + 3] != linia[x + n:x + n + 1] * 3:
                    n += 1
                tresc += bytes((256 - n,)) + linia[x:x + n]
            pakiety += 1
            x += n
        w += bytes((min(pakiety, 255),)) + tresc
    return w
