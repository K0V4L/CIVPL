# Polska w Civilization III Complete

Scenariusz do Conquests, w którym Polska zastępuje Bizancjum. Poza tym to zwykła gra na losowej mapie.

- Stolica: Kraków, władca: Kazimierz Wielki, cechy: rolnicza i militarna.
- **Husaria** zastępuje Knight: 5/3/2, 80 tarcz, rozpoczyna złoty wiek.
- **Kosynierzy** zastępują Musketman: 3/4/1, 60 tarcz, bez saletry.
- **Dywizjon 303** zastępuje Fighter: atak 6, obrona 3, 80 tarcz.

## Budowanie

Repozytorium nie zawiera plików gry. Scenariusz powstaje z Twojej kopii (Python 3.9+, Pillow i numpy):

```
pip install pillow numpy
python3 narzedzia/buduj.py "<folder Sid Meier's Civilization III Complete>" wynik
```

Skopiuj `wynik/Polska.biq` i folder `wynik/Polska` do `Conquests/Scenarios` w folderze gry.
W grze wybierz Civ-Content, a potem „Polska”.

Miasta, wodzów i statystyki zmienisz w `polska.json`, a opisy w `civilopedia.txt`.
Gra nie ma polskich liter poza „ó”, więc narzędzie zamienia pozostałe na zwykłe.
