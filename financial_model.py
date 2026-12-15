"""TUE-005: illustrative cash-flow timing, not market quotes or advice."""
from fractions import Fraction
cash, pay, essentials = 1815, 660, 230
weekly, nightly, nights = 385, 80, 3
rent, deposit, move, reserve = 1120, 450, 45, 200
keys = rent + deposit
all_in = keys + move
weekly_monday = cash - weekly
nightly_monday = cash - nightly*nights
next_friday = cash - weekly - essentials + pay
assert (keys, all_in, weekly_monday, nightly_monday, next_friday) == (1570,1615,1430,1575,1860)
assert (weekly_monday-all_in, nightly_monday-keys, nightly_monday-all_in, next_friday-all_in) == (-185,5,-40,245)
assert next_friday-all_in-reserve == 45
print("Motel mean monthly", float(Fraction(weekly*52,12)))
for label,c in [("Monday weekly",weekly_monday),("Monday nightly",nightly_monday),("Next Friday",next_friday)]:
    print(label,"cash",c,"after keys and move",c-all_in,"vs reserve",c-all_in-reserve)
for shock in (0,45,46,100,250):
    print("Lost pay / added cost",shock,"after move",next_friday-all_in-shock)
print("Four paychecks / five essentials weeks, net after rent:",4*pay-5*essentials-rent)
assert 4*pay-5*essentials-rent == 370
