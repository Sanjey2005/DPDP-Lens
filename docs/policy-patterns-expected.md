# Policy patterns: expected answers for the owner's spot-check (task 1.7)

Written from `tests/policy_expected.yaml`; a test checks that every row here matches it. Six pages: five privacy policies and, for one site that publishes none, its terms of use. Read by hand on 29 Nov 2026 from the saved texts in `data/policies/` (git-ignored; the P-id to site map is only in the ignored `manifest.csv`). `[site]` stands for the site's name, `[email]` for an email address.

**How to spot-check:** open `data/policies/<P-id>.txt`, search for the snippet, and say whether you agree with the expected answer. For an "absent", search the text for the topic and confirm nothing is there. Change the YAML where you disagree; the real-policy test then shows whether patterns mode agrees with you.

Patterns version: `0.2.0` (task 1.9 changed N2–N5 and R1 for heading-and-list notices; every answer below still holds).

## Answers

| P-id | Check | Expected | Patterns mode | Snippet (≤ 15 words) | Note |
|---|---|---|---|---|---|
| P1 | N2 | present | present | “We may collect personal data (such as email address, delivery address, name, phone number, credit” |  |
| P1 | N3 | present | present | “We use your contact information to send you offers based on your previous orders” |  |
| P1 | N4 | present | present | “You have an option to withdraw your consent that you have already provided by writing” |  |
| P1 | N5 | present | present | “You may access, correct, and update your personal data directly through the functionalities provided on” |  |
| P1 | N6 | absent | absent |  |  |
| P1 | N8 | present | present | “If you have a query, concern, or complaint in relation to collection or usage of” |  |
| P1 | N9 | absent | absent |  | Grievance Officer named with address and email; no response period stated. |
| P1 | K1 | present | present | “We do not knowingly solicit or collect personal data from children under the age of” |  |
| P1 | R1 | present | present | “We retain your personal data in accordance with applicable laws, for a period no longer” |  |
| P1 | B1 | absent | absent |  |  |
| P2 | N2 | present | present | “Name DOB Gender Email ID Address Mobile Number” | A list, one item per line. |
| P2 | N3 | present | present | “We collect your personal information (and other information we collect from you) to:” | Followed by a list of purposes. |
| P2 | N4 | absent | absent |  | Only cookie preferences through a consent platform; no withdrawal of consent. |
| P2 | N5 | present | present | “You have the right to request that we correct any information you believe is inaccurate.” |  |
| P2 | N6 | absent | absent |  |  |
| P2 | N8 | present | present | “You can write to [email] if you require any clarifications regarding this policy.” |  |
| P2 | N9 | absent | absent |  | Judgement call: rights requests are answered 'within 30 days', but no grievance route is named. |
| P2 | K1 | absent | absent |  |  |
| P2 | R1 | absent | absent |  |  |
| P2 | B1 | absent | absent |  |  |
| P3 | N2 | present | present | “contact data (such as your email address and phone number);” |  |
| P3 | N3 | present | present | “You understand that [site] may use such information of yours or your patients, (a) for” |  |
| P3 | N4 | present | present | “You may withdraw your consent at any time by writing to [email].” |  |
| P3 | N5 | present | present | “you may correct, delete inaccuracies, or amend information by making the change on our member” |  |
| P3 | N6 | present | present | “If your grievance remains unresolved, you may file a complaint with the Data Protection Board” |  |
| P3 | N8 | present | present | “you may contact the Data Protection Officer and Grievance Officer appointed by [site].” |  |
| P3 | N9 | absent | absent |  | Grievance Officer named; response 'within the timeframe prescribed under applicable law', no period. |
| P3 | K1 | present | present | “Where the Services are used in relation to an individual below the age of 18” |  |
| P3 | R1 | present | present | “We will retain personal information for as long as your account with the Services is” |  |
| P3 | B1 | present | present | “[site] will take such steps, and make such intimations, as applicable law requires.” | Judgement call: users are not named as the ones told. |
| P4 | N2 | absent | absent |  |  |
| P4 | N3 | absent | absent |  |  |
| P4 | N4 | absent | absent |  |  |
| P4 | N5 | absent | absent |  |  |
| P4 | N6 | absent | absent |  |  |
| P4 | N8 | absent | absent |  | An email is given, but for reporting copies of the site's material, not for data questions. |
| P4 | N9 | absent | absent |  |  |
| P4 | K1 | absent | absent |  |  |
| P4 | R1 | absent | absent |  |  |
| P4 | B1 | absent | absent |  |  |
| P5 | N2 | present | present | “We gather certain information about the User, such as Internet protocol (IP) addresses, domain name,” |  |
| P5 | N3 | absent | **present** (disagrees) |  | Judgement call: says users 'will be informed' of purposes later, and email is used 'for the purpose for which you have provided it'. No purpose is stated. Patterns mode takes the word 'purposes' as a statement of purpose. |
| P5 | N4 | absent | absent |  |  |
| P5 | N5 | absent | absent |  |  |
| P5 | N6 | absent | absent |  |  |
| P5 | N8 | absent | absent |  | No contact of any kind on the page. |
| P5 | N9 | absent | absent |  |  |
| P5 | K1 | absent | absent |  |  |
| P5 | R1 | absent | absent |  |  |
| P5 | B1 | absent | absent |  |  |
| P6 | N2 | present | present | “may collect certain information automatically, including, but not limited to, the type of mobile device” |  |
| P6 | N3 | present | present | “We may use the Information to contact you from time to time, to provide you” |  |
| P6 | N4 | present | present | “also have an option to withdraw your consent given earlier to us to use such” |  |
| P6 | N5 | absent | absent |  | No access, correction or erasure rights are described. |
| P6 | N6 | absent | absent |  |  |
| P6 | N8 | present | present | “Our Grievance Officer shall undertake all reasonable efforts to address your grievances at the earliest” |  |
| P6 | N9 | absent | absent |  | Grievance Officer named; 'at the earliest possible opportunity', no period. |
| P6 | K1 | present | present | “Any portion of the Information containing personal data relating to minors provided by you shall” |  |
| P6 | R1 | present | present | “Currently, we plan to retain user data while an account is active and for at” |  |
| P6 | B1 | absent | absent |  | 'Security breaches' appear only as a risk; no promise to tell users. |

## Per check

| Check | Title | Expected present | Expected absent | Patterns mode disagrees |
|---|---|---|---|---|
| N2 | Notice lists the personal data collected | 5 | 1 | 0 |
| N3 | Notice states the purposes | 4 | 2 | 1 |
| N4 | Notice explains how to withdraw consent | 3 | 3 | 0 |
| N5 | Notice explains how to use rights | 3 | 3 | 0 |
| N6 | Notice says how to complain to the Data Protection Board | 1 | 5 | 0 |
| N8 | Contact for data questions is published | 4 | 2 | 0 |
| N9 | Grievance mechanism and response time are published | 0 | 6 | 0 |
| K1 | Notice covers children's data and parental consent | 3 | 3 | 0 |
| R1 | Notice gives a retention period or erasure rule | 3 | 3 | 0 |
| B1 | Notice commits to telling users about breaches | 1 | 5 | 0 |
