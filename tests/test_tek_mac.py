"""Tek maçlık liste kartı sayfayı doldurur (furkan 1.01.2027). Ağ yok.

Çalıştır: python3 tests/test_tek_mac.py
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bot  # noqa: E402
import gecenin_sonuclari  # noqa: E402
import kart_anim  # noqa: E402
import sports_cards  # noqa: E402
import takim_logo  # noqa: E402

takim_logo.fetch = lambda link: None
bot._cached_team_logo = lambda url: None
asked = []
bot.fetch_espn_scoreboard = lambda sport, lg, dates=None: asked.append((lg, dates)) or []
out = Path(tempfile.mkdtemp())


def lowest(path):
    """Animasyon kutularının en altı: içerik sayfanın ne kadarını kaplıyor."""
    return max(b[3] for b in kart_anim.boxes(path))


args = ("MAÇ GÜNÜ", "GÜNÜN ÖNE ÇIKAN MAÇLARI", "Saatler TSİ")
one = out / "tek.jpg"
bot.build_table_card_image(*args, ["23:00 | Leeds United-Everton (PL • beIN Sports 3)"], "", "01.01.2027 • 10:43 TSİ", one,
                           is_story=True, by_country=True)
assert asked == [("eng.1", "20270101")], asked   # istatistik için ESPN'e sorulur, yoksa büyük görünüm
assert lowest(one) > 1500, kart_anim.boxes(one)

g = {"away_name": "Rockets", "home_name": "76ers", "away_score": "112", "home_score": "108", "tr_time": "03:00",
     "away": "Rockets", "home": "76ers"}
sports_cards.build_nba_fixture_card([g], out / "nba.jpg", "01.01.2027", "TSİ", story=True)
sports_cards.build_nba_results_story([g], out / "nba_s.jpg", "01.01.2027", "1 maç")
sports_cards.build_nba_results_card([g], out / "nba_c.jpg", "01.01.2027", "1 maç")
assert kart_anim.boxes(out / "nba.jpg") and kart_anim.boxes(out / "nba_c.jpg")

m = {"home": "Leeds United", "away": "Everton", "home_score": "2", "away_score": "1", "note": "",
     "goals": [{"minute": "12'", "player": "J. Piroe", "side": "home", "tag": ""}]}
gecenin_sonuclari.build_story([("PREMIER LİG", [m])], out / "gece.jpg", "31 Aralık")
cards = gecenin_sonuclari.build_cards([("PREMIER LİG", [m])], str(out / "gece_c"), "31 Aralık")
assert lowest(cards[0]) > 1000, kart_anim.boxes(cards[0])

# iki maç: eski satır listesi
two = out / "iki.jpg"
bot.build_table_card_image(*args, ["20:00 | Leeds United-Everton (PL)", "23:00 | Arsenal-Chelsea (PL)"], "", "01.01.2027",
                           two, is_story=True, by_country=True)
assert lowest(two) < 900
print("OK")
