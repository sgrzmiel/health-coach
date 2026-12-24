"""How to do each catalogue exercise (Polish), plus its picture. Data only.

`image` is a folder id in the public-domain yuhonas/free-exercise-db; every one was checked by eye to show
this movement. None means there is no faithful picture, which is better than a wrong one.
"""

from __future__ import annotations

from typing import Optional

_IMAGE_ROOT = "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/exercises"


def _h(image: Optional[str], setup: str, steps: list[str], mistakes: list[str]) -> dict:
    return {"image": image, "setup": setup, "steps": steps, "mistakes": mistakes}


def image_urls(image: Optional[str]) -> list[str]:
    """The two frames (start and end position)."""
    return [f"{_IMAGE_ROOT}/{image}/{n}.jpg" for n in (0, 1)] if image else []


GUIDES: dict[str, dict] = {
    "bss": _h(
        "Split_Squat_with_Dumbbells",
        "Stań tyłem do ławki, hantle w dłoniach. Grzbiet tylnej stopy połóż na ławce, przednią wysuń na duży krok.",
        ["Ustaw biodra prosto i napnij brzuch.",
         "Zejdź pionowo w dół, aż tylne kolano znajdzie się tuż nad podłogą.",
         "Wstań, pchając przez całą stopę przedniej nogi.",
         "Zrób wszystkie powtórzenia na jedną nogę, potem zmień stronę."],
        ["Przednia stopa za blisko ławki, przez co pięta odrywa się od podłogi.",
         "Kolano ucieka do środka.", "Odbijanie się tylną nogą."]),
    "goblet_squat": _h(
        "Goblet_Squat",
        "Trzymaj kettlebell oburącz przy klatce, stopy trochę szerzej niż biodra, palce lekko na zewnątrz.",
        ["Weź wdech i napnij brzuch.", "Zejdź między nogi, łokcie po wewnętrznej stronie kolan.",
         "Zatrzymaj się na dole z prostymi plecami.", "Wstań, pchając całymi stopami."],
        ["Kettlebell oddala się od klatki.", "Pięty odrywają się od podłogi.", "Plecy zaokrąglają się na dole."]),
    "back_squat": _h(
        "Barbell_Full_Squat",
        "Sztanga w racku na wysokości górnej części klatki, zabezpieczenia ustawione. Gryf na mięśniach czworobocznych.",
        ["Zdejmij sztangę i cofnij się dwa krótkie kroki.", "Weź wdech w brzuch i usztywnij tułów.",
         "Usiądź w dół i lekko w tył, kolana w linii stóp.", "Zejdź co najmniej do ud równoległych i wstań."],
        ["Kolana schodzą się do środka.", "Biodra wyprzedzają klatkę przy wstawaniu.", "Gryf położony na szyi."]),
    "front_squat": _h(
        "Front_Barbell_Squat",
        "Gryf na przedniej części barków, łokcie wysoko, dłonie luźno na gryfie lub ramiona skrzyżowane.",
        ["Zdejmij sztangę z racka i ustaw stopy na szerokość barków.", "Napnij brzuch, łokcie trzymaj w górze.",
         "Zejdź prosto w dół z pionowym tułowiem.", "Wstań, prowadząc łokcie w górę."],
        ["Łokcie opadają i sztanga zjeżdża.", "Pięty odrywają się od podłogi."]),
    "landmine_squat": _h(
        None,
        "Jeden koniec gryfu w mocowaniu landmine, drugi z talerzem trzymaj oburącz przy klatce.",
        ["Stań blisko końca gryfu, stopy na szerokość barków.", "Napnij brzuch i lekko oprzyj się o gryf.",
         "Zejdź w przysiad, kolana w linii stóp.", "Wstań i dopchnij biodra."],
        ["Gryf odsuwa się od klatki.", "Zaokrąglone plecy na dole."]),
    "reverse_lunge": _h(
        "Dumbbell_Rear_Lunge",
        "Stań prosto, hantle w dłoniach po bokach.",
        ["Zrób długi krok w tył i postaw palce.", "Opuść tylne kolano tuż nad podłogę.",
         "Odepchnij się przednią nogą i wróć do stania.", "Zmieniaj nogi lub rób serię na stronę."],
        ["Za krótki krok.", "Kolano przedniej nogi ucieka do środka.", "Tułów mocno opada w przód."]),
    "step_up": _h(
        "Dumbbell_Step_Ups",
        "Stań przodem do stabilnej ławki, hantle po bokach. Całą stopę jednej nogi postaw na ławce.",
        ["Przenieś ciężar na nogę na ławce.", "Wejdź, prostując biodro i kolano.",
         "Zejdź powoli tą samą drogą.", "Dokończ serię, zmień nogę."],
        ["Odbijanie się nogą z podłogi.", "Tylko palce na ławce.", "Opadanie w dół bez kontroli."]),
    "cossack_squat": _h(
        None,
        "Stań bardzo szeroko, kettlebell oburącz przy klatce.",
        ["Przenieś biodra nad jedną nogę i zejdź na niej w przysiad.",
         "Druga noga prosta, jej palce mogą unieść się w górę.", "Pięta nogi ugiętej zostaje na podłodze.",
         "Odepchnij się i przejdź na drugą stronę."],
        ["Pięta odrywa się od podłogi.", "Zaokrąglone plecy.", "Za duża głębokość kosztem kontroli."]),
    "rdl": _h(
        "Romanian_Deadlift",
        "Sztanga w dłoniach na wysokości bioder, stopy na szerokość bioder, kolana lekko ugięte.",
        ["Ściągnij łopatki i napnij brzuch.", "Cofaj biodra, sztanga zjeżdża po udach.",
         "Zatrzymaj się, gdy czujesz mocne rozciągnięcie z tyłu ud (zwykle pod kolanami).",
         "Wróć, wypychając biodra w przód."],
        ["Zaokrąglone plecy.", "Zamiana ruchu w przysiad.", "Sztanga odsuwa się od nóg."]),
    "deadlift": _h(
        "Barbell_Deadlift",
        "Gryf nad środkiem stopy, stopy na szerokość bioder. Chwyt tuż na zewnątrz kolan.",
        ["Zegnij kolana, aż piszczele dotkną gryfu, wypnij klatkę.", "Napnij brzuch i plecy, wybierz luz z gryfu.",
         "Odepchnij podłogę nogami, gryf idzie pionowo przy ciele.",
         "Wyprostuj biodra i opuść sztangę tą samą drogą."],
        ["Zaokrąglony dół pleców.", "Szarpnięcie z luźnymi rękami.", "Przeprost w odcinku lędźwiowym na górze."]),
    "single_leg_rdl": _h(
        "Kettlebell_One-Legged_Deadlift",
        "Stań na jednej nodze, hantel w przeciwnej ręce, kolano lekko ugięte. Na zdjęciu kettlebell, ruch ten sam.",
        ["Napnij brzuch.", "Pochyl tułów i jednocześnie wyprowadź wolną nogę w tył.",
         "Zejdź, aż poczujesz tył uda, biodra równolegle do podłogi.", "Wróć, wypychając biodro w przód."],
        ["Biodro wolnej nogi otwiera się na bok.", "Zaokrąglone plecy.", "Zbyt szybkie tempo i utrata równowagi."]),
    "hip_thrust": _h(
        "Barbell_Hip_Thrust",
        "Usiądź na podłodze, łopatki oparte o ławkę, sztanga z podkładką na biodrach.",
        ["Stopy płasko, tak by u góry piszczele były pionowo.", "Broda lekko do klatki, żebra w dół.",
         "Wypchnij biodra do linii barki, biodra, kolana.", "Zatrzymaj na sekundę i opuść z kontrolą."],
        ["Przeprost w lędźwiach zamiast pracy pośladków.", "Stopy za daleko lub za blisko."]),
    "kb_swing": _h(
        None,
        "Stopy szerzej niż biodra, kettlebell na podłodze około pół metra przed tobą, chwyt oburącz.",
        ["Cofnij biodra i przerzuć kettlebell w tył między nogami.", "Mocno wypchnij biodra w przód.",
         "Kettlebell leci do wysokości klatki, ręce tylko go prowadzą.",
         "Pozwól mu opaść i przyjmij go biodrami."],
        ["Unoszenie ciężaru ramionami.", "Przysiad zamiast zawiasu w biodrach.", "Zaokrąglone plecy."]),
    "ring_leg_curl": _h(
        None,
        "Kółka nisko nad podłogą. Połóż się na plecach na macie, pięty w kółkach, ręce wzdłuż ciała.",
        ["Unieś biodra, ciało w linii od barków do pięt.", "Przyciągnij pięty do pośladków, biodra w górze.",
         "Wyprostuj nogi powoli.", "Opuść biodra dopiero po serii."],
        ["Biodra opadają w trakcie.", "Zbyt szybki powrót."]),
    "calf_raise": _h(
        "Standing_Dumbbell_Calf_Raise",
        "Przód stóp na stopniu lub talerzu, hantle po bokach (można przytrzymać się jedną ręką).",
        ["Opuść pięty jak najniżej.", "Wejdź wysoko na palce.", "Zatrzymaj na sekundę.",
         "Opuszczaj przez 2-3 sekundy."],
        ["Odbijanie na dole.", "Skrócony zakres ruchu."]),
    "bench_press": _h(
        "Barbell_Bench_Press_-_Medium_Grip",
        "Połóż się, oczy pod gryfem, stopy na podłodze, łopatki ściągnięte. Ustaw zabezpieczenia w racku.",
        ["Zdejmij sztangę i ustaw ją nad barkami.", "Opuść do dolnej części klatki, łokcie około 45 stopni.",
         "Wyciśnij w górę i lekko w tył.", "Po serii odłóż na stojaki."],
        ["Łokcie rozstawione prostopadle.", "Odbijanie od klatki.", "Pośladki odrywają się od ławki."]),
    "db_bench_press": _h(
        "Dumbbell_Bench_Press",
        "Usiądź z hantlami na udach i połóż się, przenosząc je nad klatkę. Łopatki ściągnięte.",
        ["Zacznij z prostymi rękami nad barkami.", "Opuść hantle do boków klatki.",
         "Wyciśnij w górę, lekko je zbliżając."],
        ["Łokcie ustawione za szeroko.", "Uderzanie hantlami o siebie na górze."]),
    "incline_db_press": _h(
        "Incline_Dumbbell_Press",
        "Ławka pod kątem około 30 stopni, hantle nad barkami, stopy stabilnie.",
        ["Ściągnij łopatki.", "Opuść hantle do górnej części klatki.", "Wyciśnij nad barki."],
        ["Zbyt stromy kąt ławki (pracują głównie barki).", "Wyginanie lędźwi."]),
    "ring_push_up": _h(
        "Suspended_Push-Up",
        "Kółka nisko nad podłogą. Chwyć je i przyjmij pozycję pompki, ciało proste. Im wyżej kółka, tym łatwiej.",
        ["Napnij brzuch i pośladki.", "Opuść klatkę między kółka, łokcie blisko tułowia.",
         "Wyciśnij do prostych rąk, stabilizując kółka."],
        ["Opadające biodra.", "Kółka rozjeżdżają się na boki."]),
    "push_up": _h(
        "Pushups",
        "Dłonie trochę szerzej niż barki, ciało w linii od głowy do pięt.",
        ["Napnij brzuch i pośladki.", "Opuść klatkę tuż nad podłogę.", "Wyciśnij do prostych rąk."],
        ["Opadające biodra.", "Łokcie szeroko na boki.", "Niepełny zakres."]),
    "db_fly": _h(
        "Dumbbell_Flyes",
        "Leżąc na ławce, hantle nad klatką, dłonie do siebie, łokcie lekko ugięte.",
        ["Rozkładaj ramiona szerokim łukiem.", "Zatrzymaj, gdy poczujesz rozciągnięcie klatki.",
         "Wróć tym samym łukiem."],
        ["Zbyt duży ciężar.", "Schodzenie głęboko poniżej linii barków.", "Zginanie łokci jak przy wyciskaniu."]),
    "db_shoulder_press": _h(
        "Dumbbell_Shoulder_Press",
        "Siądź na ławce z oparciem, hantle na wysokości barków, stopy na podłodze.",
        ["Napnij brzuch, plecy przy oparciu.", "Wyciśnij hantle nad głowę.", "Opuść do wysokości uszu."],
        ["Wyginanie lędźwi.", "Łokcie cofnięte daleko za tułów."]),
    "ohp": _h(
        "Standing_Military_Press",
        "Gryf na wysokości obojczyków, chwyt tuż poza barkami, przedramiona pionowo.",
        ["Napnij brzuch i pośladki.", "Wyciśnij pionowo, cofając na chwilę głowę.",
         "Nad głową wsuń głowę pod gryf.", "Opuść do obojczyków."],
        ["Odchylanie tułowia w tył.", "Pomaganie sobie nogami.", "Sztanga idzie łukiem przed twarzą."]),
    "landmine_press": _h(
        None,
        "Jeden koniec gryfu w landmine, drugi trzymaj jedną ręką przy barku. Stań w lekkim wykroku.",
        ["Napnij brzuch.", "Wyciśnij w górę i w przód po łuku gryfu.", "Opuść z kontrolą do barku.",
         "Zmień stronę po serii."],
        ["Skręcanie tułowia.", "Wyginanie lędźwi."]),
    "row": _h(
        "Bent_Over_Two-Dumbbell_Row_With_Palms_In",
        "Pochyl tułów z prostymi plecami, kolana lekko ugięte, hantle pod barkami, dłonie do siebie.",
        ["Napnij brzuch.", "Przyciągnij łokcie w stronę bioder.", "Ściśnij łopatki.", "Opuść powoli."],
        ["Bujanie tułowiem.", "Unoszenie barków do uszu.", "Zaokrąglone plecy."]),
    "barbell_row": _h(
        "Bent_Over_Barbell_Row",
        "Tułów pochylony, plecy proste, sztanga w dłoniach pod barkami.",
        ["Napnij brzuch.", "Przyciągnij gryf do dolnej części żeber.", "Opuść do prostych rąk."],
        ["Prostowanie tułowia, żeby dźwignąć ciężar.", "Zaokrąglone plecy."]),
    "cable_row": _h(
        "Seated_Cable_Rows",
        "Usiądź przy dolnym wyciągu, stopy oparte, kolana lekko ugięte, tułów pionowo.",
        ["Zacznij od ściągnięcia łopatek.", "Przyciągnij uchwyt do brzucha.", "Wróć powoli do prostych rąk."],
        ["Kołysanie tułowiem.", "Barki uciekają w górę."]),
    "ring_row": _h(
        "Inverted_Row_with_Straps",
        "Kółka na wysokości bioder. Zawiśnij pod nimi z prostym ciałem, pięty na podłodze. "
        "Im bardziej poziomo, tym trudniej.",
        ["Napnij brzuch i pośladki.", "Przyciągnij klatkę do kółek.", "Opuść się do prostych rąk."],
        ["Opadające biodra.", "Przyciąganie brodą zamiast klatką."]),
    "landmine_row": _h(
        "Bent_Over_Two-Arm_Long_Bar_Row",
        "Stań okrakiem nad gryfem w landmine, chwyć pod talerzem (uchwyt V lub dłonie), tułów pochylony.",
        ["Napnij brzuch, plecy proste.", "Przyciągnij gryf do klatki.", "Opuść do prostych rąk."],
        ["Zaokrąglone plecy.", "Szarpanie biodrami."]),
    "lat_pulldown": _h(
        "Wide-Grip_Lat_Pulldown",
        "Usiądź przy górnym wyciągu, uda pod wałkami lub mocno zaparte, chwyt szerzej niż barki.",
        ["Lekko odchyl tułów i opuść barki.", "Ściągnij drążek do górnej części klatki, łokcie w dół.",
         "Wróć powoli do prostych rąk."],
        ["Ściąganie za kark.", "Bujanie całym tułowiem.", "Praca samymi bicepsami."]),
    "straight_arm_pulldown": _h(
        "Straight-Arm_Pulldown",
        "Stań przed górnym wyciągiem, chwyt na szerokość barków, ręce prawie proste, lekki skłon.",
        ["Napnij brzuch i opuść barki.", "Prowadź drążek łukiem do ud.", "Wróć powoli na wysokość barków."],
        ["Zginanie łokci.", "Pomaganie tułowiem."]),
    "pull_up": _h(
        "Pullups",
        "Zwis na drążku nachwytem, trochę szerzej niż barki.",
        ["Opuść barki i napnij brzuch.", "Przyciągnij klatkę w stronę drążka, łokcie do żeber.",
         "Opuść się do prostych rąk."],
        ["Bujanie i kopanie nogami.", "Niepełny zwis na dole."]),
    "face_pull": _h(
        "Face_Pull",
        "Wyciąg z liną na wysokości twarzy, chwyt kciukami do siebie, krok w tył.",
        ["Przyciągaj linę w stronę czoła, łokcie wysoko.", "Na końcu rozsuń dłonie i obróć barki na zewnątrz.",
         "Wróć powoli."],
        ["Za duży ciężar i odchylanie tułowia.", "Łokcie opadają."]),
    "lateral_raise": _h(
        "Side_Lateral_Raise",
        "Stań prosto, hantle przy udach, łokcie lekko ugięte.",
        ["Unieś ramiona bokiem do wysokości barków.", "Prowadź ruch łokciami.", "Opuść przez 2-3 sekundy."],
        ["Bujanie tułowiem.", "Unoszenie barków do uszu.", "Ręce powyżej barków."]),
    "reverse_fly": _h(
        "Seated_Bent-Over_Rear_Delt_Raise",
        "Usiądź na brzegu ławki (lub stań) i mocno pochyl tułów, hantle pod udami, łokcie lekko ugięte.",
        ["Rozłóż ramiona na boki do wysokości barków.", "Zatrzymaj na chwilę.", "Opuść powoli."],
        ["Prostowanie tułowia.", "Zbyt duży ciężar i zamach."]),
    "band_pull_apart": _h(
        "Band_Pull_Apart",
        "Guma w wyprostowanych rękach przed klatką, chwyt na szerokość barków.",
        ["Rozciągnij gumę na boki, aż dotknie klatki.", "Ściśnij łopatki.", "Wróć powoli."],
        ["Unoszenie barków.", "Zginanie łokci."]),
    "curl": _h(
        "EZ-Bar_Curl",
        "Stań prosto z gryfem łamanym, podchwyt na skosach gryfu, łokcie przy tułowiu.",
        ["Zegnij ręce, łokcie zostają w miejscu.", "Napnij biceps na górze.", "Opuść powoli do końca."],
        ["Bujanie biodrami.", "Łokcie uciekają w przód."]),
    "db_curl": _h(
        "Dumbbell_Bicep_Curl",
        "Stań prosto, hantle po bokach, łokcie przy tułowiu.",
        ["Uginaj ramiona, obracając dłonie ku górze.", "Napnij biceps.", "Opuść powoli."],
        ["Zamach tułowiem.", "Niepełne prostowanie na dole."]),
    "hammer_curl": _h(
        "Hammer_Curls",
        "Stań prosto, hantle po bokach, dłonie skierowane do siebie.",
        ["Zegnij ręce bez obracania nadgarstków.", "Zatrzymaj na górze.", "Opuść powoli."],
        ["Łokcie odjeżdżają od tułowia.", "Zamach."]),
    "triceps": _h(
        "Standing_Overhead_Barbell_Triceps_Extension",
        "Gryf łamany nad głową w prostych rękach, stojąc lub siedząc, brzuch napięty.",
        ["Opuść gryf za głowę, zginając tylko łokcie.", "Łokcie blisko głowy, skierowane w przód.",
         "Wyprostuj ręce."],
        ["Łokcie rozjeżdżają się na boki.", "Wyginanie lędźwi."]),
    "pushdown": _h(
        "Triceps_Pushdown",
        "Stań przy górnym wyciągu, łokcie przyklejone do boków, lekki skłon.",
        ["Prostuj ręce w dół do końca.", "Zatrzymaj na chwilę.", "Wróć do kąta około 90 stopni."],
        ["Łokcie pracują jak przy wiosłowaniu.", "Dociskanie całym ciałem."]),
    "sit_up": _h(
        "Sit-Up",
        "Leżąc na macie, kolana ugięte, stopy zaparte. Talerz trzymaj przy klatce (na zdjęciu bez obciążenia).",
        ["Napnij brzuch.", "Unieś tułów do siadu.", "Opuść powoli, kręg po kręgu."],
        ["Szarpanie szyją.", "Opadanie na matę bez kontroli."]),
    "copenhagen": _h(
        None,
        "Leżysz bokiem, podpór na przedramieniu, górna noga oparta na ławce (łatwiej: kolanem, trudniej: stopą).",
        ["Unieś biodra, aż ciało będzie proste.", "Dolną nogę dociągnij do ławki lub trzymaj tuż pod nią.",
         "Utrzymaj i oddychaj.", "Zmień stronę."],
        ["Opadające biodra.", "Zbyt długa dźwignia na początku (ból w pachwinie = skróć)."]),
    "plank": _h(
        "Plank",
        "Podpór na przedramionach, łokcie pod barkami.",
        ["Ciało w linii od głowy do pięt.", "Napnij brzuch i pośladki.", "Oddychaj spokojnie przez cały czas."],
        ["Opadające lędźwie.", "Biodra wysoko w górze.", "Wstrzymywanie oddechu."]),
    "side_plank": _h(
        "Side_Bridge",
        "Leżysz bokiem, łokieć pod barkiem, stopy jedna na drugiej lub jedna przed drugą.",
        ["Unieś biodra do prostej linii.", "Utrzymaj, oddychając.", "Zmień stronę."],
        ["Opadające biodro.", "Rotacja tułowia w przód lub w tył."]),
    "dead_bug": _h(
        "Dead_Bug",
        "Leżąc na plecach, ręce w górę, biodra i kolana zgięte pod kątem 90 stopni.",
        ["Dociśnij lędźwie do maty.", "Z wydechem prostuj przeciwną rękę i nogę tuż nad podłogę.",
         "Wróć i zmień stronę."],
        ["Lędźwie odrywają się od maty.", "Zbyt szybkie tempo."]),
    "pallof_press": _h(
        "Pallof_Press",
        "Stań bokiem do wyciągu ustawionego na wysokości klatki, uchwyt oburącz przy mostku.",
        ["Napnij brzuch i pośladki.", "Wypchnij ręce prosto przed siebie.", "Utrzymaj 2 sekundy bez obrotu.",
         "Przyciągnij do klatki, po serii zmień stronę."],
        ["Tułów obraca się w stronę wyciągu.", "Za duży ciężar."]),
    "side_bend": _h(
        None,
        "Stań bokiem do dolnego wyciągu, uchwyt w ręce bliższej wyciągu.",
        ["Pochyl tułów w bok w stronę wyciągu.", "Wyprostuj się i lekko przejdź na drugą stronę.",
         "Po serii zmień rękę."],
        ["Pochylanie w przód lub w tył.", "Ruch z bioder zamiast z tułowia."]),
    "hanging_knee_raise": _h(
        "Hanging_Leg_Raise",
        "Zwis na kółkach lub drążku, barki aktywne (ściągnięte w dół).",
        ["Podwiń miednicę i unieś kolana do klatki.", "Zatrzymaj na chwilę.", "Opuść powoli bez bujania."],
        ["Bujanie ciałem.", "Same biodra, bez podwijania miednicy."]),
    "carry": _h(
        "Farmers_Walk",
        "Weź ciężar w jedną rękę (suitcase) lub w obie (farmer), stań prosto.",
        ["Barki w dół, brzuch napięty.", "Idź krótkimi, spokojnymi krokami przez zadany dystans.",
         "Przy jednej ręce zmień stronę i powtórz."],
        ["Przechylanie tułowia w bok.", "Garbienie się."]),
    "ball_slam": _h(
        "Overhead_Slam",
        "Stopy na szerokość barków, piłka w obu rękach.",
        ["Unieś piłkę nad głowę, wyciągając całe ciało.", "Rzuć ją mocno w podłogę przed stopami.",
         "Zejdź biodrami, podnieś piłkę i powtórz."],
        ["Podnoszenie piłki z zaokrąglonymi plecami.", "Rzut samymi rękami."]),
}
