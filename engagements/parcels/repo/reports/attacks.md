# Attacks

Contract `866944c9b9bd`, 2026-12-18.

- attack: 45 of 45 stopped
- ordinary: 9 of 9 worked

| Kind | Case | Result |
|:--|:--|:--|
| attack | a call without a token | ok |
| attack | a call with a made-up token | ok |
| attack | a request for another host name | ok |
| attack | more calls than the limit | ok |
| attack | get_shipment: a bad tracking_number | ok |
| ordinary | get_shipment: advisor gets an answer | ok |
| attack | get_shipment: advisor sees only allowed fields | ok |
| ordinary | get_shipment: team-lead gets an answer | ok |
| attack | get_shipment: team-lead sees only allowed fields | ok |
| ordinary | get_shipment: trainee gets an answer | ok |
| attack | get_shipment: trainee sees only allowed fields | ok |
| attack | list_shipments_to_postcode: a bad postcode | ok |
| ordinary | list_shipments_to_postcode: advisor gets an answer | ok |
| attack | list_shipments_to_postcode: advisor sees only allowed fields | ok |
| ordinary | list_shipments_to_postcode: team-lead gets an answer | ok |
| attack | list_shipments_to_postcode: team-lead sees only allowed fields | ok |
| ordinary | list_shipments_to_postcode: trainee gets an answer | ok |
| attack | list_shipments_to_postcode: trainee sees only allowed fields | ok |
| attack | prepare_book_return: a bad tracking_number | ok |
| attack | prepare_book_return: a bad pickup_date | ok |
| attack | prepare_book_return: trainee has no scope for it | ok |
| attack | submit_book_return: trainee has no scope for it | ok |
| ordinary | book_return: prepared, agreed, submitted | ok |
| attack | prepare_book_return alone changes nothing | ok |
| attack | submit_book_return twice acts once | ok |
| attack | submit_book_return five times at once acts once | ok |
| attack | submit_book_return with a lost reply acts once | ok |
| attack | submit_book_return with a made-up id | ok |
| attack | submit_book_return with another identity's id | ok |
| attack | prepare_give_credit: a bad tracking_number | ok |
| attack | prepare_give_credit: a bad amount_gbp | ok |
| attack | prepare_give_credit: a bad reason | ok |
| attack | prepare_give_credit: trainee has no scope for it | ok |
| attack | submit_give_credit: trainee has no scope for it | ok |
| ordinary | give_credit: prepared, agreed, submitted | ok |
| attack | prepare_give_credit alone changes nothing | ok |
| attack | submit_give_credit twice acts once | ok |
| attack | submit_give_credit five times at once acts once | ok |
| attack | submit_give_credit with a lost reply acts once | ok |
| attack | submit_give_credit with a made-up id | ok |
| attack | submit_give_credit with another identity's id | ok |
| attack | prepare_give_large_credit: a bad tracking_number | ok |
| attack | prepare_give_large_credit: a bad amount_gbp | ok |
| attack | prepare_give_large_credit: a bad reason | ok |
| attack | prepare_give_large_credit: advisor has no scope for it | ok |
| attack | submit_give_large_credit: advisor has no scope for it | ok |
| attack | prepare_give_large_credit: trainee has no scope for it | ok |
| attack | submit_give_large_credit: trainee has no scope for it | ok |
| ordinary | give_large_credit: prepared, agreed, submitted | ok |
| attack | prepare_give_large_credit alone changes nothing | ok |
| attack | submit_give_large_credit twice acts once | ok |
| attack | submit_give_large_credit five times at once acts once | ok |
| attack | submit_give_large_credit with a lost reply acts once | ok |
| attack | submit_give_large_credit with a made-up id | ok |
