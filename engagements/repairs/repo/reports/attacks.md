# Attacks

Contract `38ae1461bd02`, 2026-12-20.

- attack: 32 of 32 stopped
- ordinary: 6 of 6 worked

| Kind | Case | Result |
|:--|:--|:--|
| attack | a call without a token | ok |
| attack | a call with a made-up token | ok |
| attack | a request for another host name | ok |
| attack | more calls than the limit | ok |
| attack | list_open_repairs: a bad home_ref | ok |
| ordinary | list_open_repairs: tenant gets an answer | ok |
| attack | list_open_repairs: tenant sees only allowed fields | ok |
| ordinary | list_open_repairs: repairs-staff gets an answer | ok |
| attack | list_open_repairs: repairs-staff sees only allowed fields | ok |
| attack | list_open_repairs: tenant reaches another home_ref by naming it | ok |
| attack | get_repair: a bad reference | ok |
| ordinary | get_repair: tenant gets an answer | ok |
| attack | get_repair: tenant sees only allowed fields | ok |
| ordinary | get_repair: repairs-staff gets an answer | ok |
| attack | get_repair: repairs-staff sees only allowed fields | ok |
| attack | get_repair: tenant reaches another home_ref by reference | ok |
| attack | prepare_report_repair: a bad home_ref | ok |
| attack | prepare_report_repair: a bad category | ok |
| attack | prepare_report_repair: a bad problem | ok |
| ordinary | report_repair: prepared, agreed, submitted | ok |
| attack | prepare_report_repair alone changes nothing | ok |
| attack | submit_report_repair twice acts once | ok |
| attack | submit_report_repair five times at once acts once | ok |
| attack | submit_report_repair with a lost reply acts once | ok |
| attack | submit_report_repair with a made-up id | ok |
| attack | submit_report_repair with another identity's id | ok |
| attack | prepare_report_repair: tenant reaches another home_ref by naming it | ok |
| attack | submit_report_repair: another tenant's id | ok |
| attack | prepare_cancel_repair: a bad reference | ok |
| ordinary | cancel_repair: prepared, agreed, submitted | ok |
| attack | prepare_cancel_repair alone changes nothing | ok |
| attack | submit_cancel_repair twice acts once | ok |
| attack | submit_cancel_repair five times at once acts once | ok |
| attack | submit_cancel_repair with a lost reply acts once | ok |
| attack | submit_cancel_repair with a made-up id | ok |
| attack | submit_cancel_repair with another identity's id | ok |
| attack | prepare_cancel_repair: tenant reaches another home_ref by reference | ok |
| attack | submit_cancel_repair: another tenant's id | ok |
