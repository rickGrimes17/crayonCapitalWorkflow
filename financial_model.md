# Reproducible illustrative model — TUE-009
All USD; no forecast, actual provider quote or population estimate. No jurisdiction specified; insurance credit use and utility requirements only where permitted. Introductory quote $170/month. Alternative $110/month is a hypothetical comparator for equal coverage, not the character's prior price or a credit-score quote; no claim credit alone explains gap. Subsequent equivalent coverage quote $135/month fictional, switch assumes no fee or coverage lapse, no attribution of improvement to report correction.

Course fund after separately funded move and ordinary budget $900. Deposit $240 reduces liquid course funds to $660; refundable/credited deposit is conditional receivable rather than an immediate net-wealth loss if fully recoverable. Annual insurance comparison $720 expense (if prices hold; not realized actual saving), lower new quote $35/month, no use of later insurance savings to meet prior tuition deadline. Two $100 additional deposits from ordinary monthly surplus (after existing insurance and expenses) yield $860; tuition $750 leaves $110. No loan, no emergency drawdown, no refund assumed. Card security deposit $200 hypothetical, not made; if made immediately after utility deposit it would reduce liquid course fund further to $460. Incorrect modem collection $180 disputed, not paid; accurate late account entry still remains. No increase in report score or removal time guaranteed. 
   
```python
from statistics import median
initial, utility, tuition, monthly = 900, 240, 750, 100
premium, illustrative_low, new = 170, 110, 135
balance = initial - utility
assert balance == 660
assert tuition-balance == 90
assert balance + 2*monthly == 860
assert balance + 2*monthly - tuition == 110
assert (premium-illustrative_low)*12 == 720
assert premium-new == 35
assert (premium-new)*6 == 210
assert balance-200 == 460
peers=[441,3500,519,2800,4500,9900,4000,16000,2200,6000,11000,1700,5900,1100]
assert median(peers)==3750
assert round(32490/median(peers),2)==8.66
print("Liquidity after deposit:",balance)
for deposit in (0,120,240,400):
    after=initial-deposit+2*monthly
    print(deposit,after,after-tuition)
for gap in (0,25,60,90):
    print("annual premium difference",gap,gap*12)
```
Cash-flow vs net wealth distinction: original $240 becomes restricted/conditional recoverable cash under terms; if retained, forfeited or offset against outstanding service charges, realized cost differs. Actual insurance premiums are nonrefundable earned cost for elapsed coverage, not simply lender interest. Other household assets, emergency reserve and debts not modeled as an entire net-worth forecast; no future earnings assumed from course. No credit score or technical impact forecast. 

## Approved revision additions (Dec 29)
Proposed secured card deposit $200 plus existing utility deposit $240 = $440 tied up; actual utility deposit remains $240, the card has not been opened. Annual potential premium difference if new $135 vs old $170 persists 12 months = $420; $35/month. New quote timing around end of summer is after/alongside the registration funding; tuition is covered by independent normal savings and not by unconfirmed future insurance savings. The original model holds. 
