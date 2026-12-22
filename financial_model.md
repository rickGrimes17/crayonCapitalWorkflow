# Financial model — illustrative USD
$2,400 total including delivery; no discount, fees, additional charges, late payments or other balances. Starting savings $3,100; out-of-pocket alternative leaves $700. Full deferred-interest waiver if the promotional balance is paid by expiry. Otherwise add accumulated interest under the assumed terms. Illustrative 30% annual rate; monthly interest accrual at 2.5% of opening principal, payments posted at period end, no compounding of deferred interest in this simplification. $200 paid each month except month four ($190); principal paid $2,390. Time-weighted total opening principal $15,680 × 2.5% = $392. Immediately after expiry $10 principal + $392 interest = $402; total cost on immediate payoff = $2,792, excluding any later accrued amounts. Same final extra $10 credited before expiry yields $0 ending balance and $2,400 total. Under true introductory 0% on the same purchase with identical payments, $10 remaining at expiry, no retroactive charge; subsequent interest depends on terms. Eleven equal monthly payments rounding up = $218.19, or about $19 more than $200. At 24/30/36% in the simplified model the deferred charge is $313.60/$392.00/$470.40. Exact issuer accrual, timing, allocation and disclosures vary. Tire delay fictional, no long-run wealth forecast.
```python
from decimal import Decimal as D

price = D(2400)
payments = [D(200)] * 12
payments[3] = D(190)

def result(payments, apr):
    balance = price
    deferred = D(0)
    for payment in payments:
        deferred += balance * apr / 12
        balance -= payment
        assert balance >= 0
    return (balance, deferred, balance + (deferred if balance else 0))

assert result(payments, D("0.30")) == (D(10), D(392), D(402))
corrected = payments.copy()
corrected[-1] += D(10)
assert result(corrected, D("0.30")) == (D(0), D(392), D(0))
assert result(payments, D("0")) == (D(10), D(0), D(10))
for apr in map(D, ("0.24","0.30","0.36")):
    print(apr, *(round(x,2) for x in result(payments, apr)))
```
