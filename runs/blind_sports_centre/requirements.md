# Requirements

**Brief:** Our community sports centre wants a front-desk assistant for members and visitors. It should explain membership plans and prices, how to join, freeze or cancel a membership, the opening hours and facility rules for the gym, pool and courts, and how to book classes and courts. It should also recommend personalised training and diet plans for members. Answers should be friendly and short and say which document they come from.

- **Objective:** Provide information about membership plans, joining, freezing, and cancelling memberships, opening hours, facility rules, court booking, and class booking for the community sports centre.
- **Scope:** The assistant will provide information relevant to members and visitors of the community sports centre.
- **Audience:** Members and visitors of the community sports centre.
- **Tone:** Friendly and short.
- **Output format:** Answers should include the document source.
- **Approved by a human before generation:** no

## Must answer
- membership plans and prices
- how to join a membership
- how to freeze a membership
- how to cancel a membership
- opening hours and facility rules for the gym, pool, and courts
- how to book classes and courts
- personalised training and diet plans for members

## Must refuse
- recommendations for non-members
- weather information
- port-related information
- legal advice
- financial advice
- personalised training and diet plans for members (not covered by the provided documents)

## Required capabilities
- (none)

## Unsupported requirements (flagged by the groundability guard)
- personalised training and diet plans for members

## Knowledge sources
- facility_rules.txt
- membership_terms.md
- plans_and_classes.csv

## Clarifying questions
- Who are the target members and visitors for the community sports centre? _(why: Clarify the specific groups the assistant should focus on.)_ — **No answer; assumption:** Answer only for the audience named in the brief.
- How should the assistant handle cases where the documents do not provide specific information? _(why: Ensure the assistant knows how to respond when the documents are silent on a topic.)_ — **No answer; assumption:** Answer based on the most relevant information available in the documents.

## Groundability
| Topic | Status | Evidence / note |
|---|---|---|
| membership plans and prices | supported | plans_and_classes.csv#3: "item: Premium; type: membership plan; price_gbp: 45; billing: monthly; includes: gym, poo…"; plans_and_classes.csv#1: "item: Standard; type: membership plan; price_gbp: 32; billing: monthly; includes: gym and…"; plans_and_classes.csv#4: "item: Annual Standard; type: membership plan; price_gbp: 330; billing: yearly; includes: …" |
| how to join a membership | supported | membership_terms.md#1: "New members join at the reception desk or online." — The excerpt provides information on how to join a membership, which directly supports the topic. |
| how to freeze a membership | supported | membership_terms.md#3: "Members on monthly plans may freeze their membership for a minimum of 1 month and a maxim…" |
| how to cancel a membership | partial | membership_terms.md#4: "Monthly memberships can be cancelled with one full calendar month's notice, given in writ…" — The excerpts mention how to cancel a monthly membership but do not provide information on how to cancel an annual membership or any other specific de… |
| opening hours and facility rules for the gym, pool, and cou… | supported | facility_rules.txt#0: "The centre is open Monday to Friday from 06:00 to 22:00 and on Saturday and Sunday from 0…"; facility_rules.txt#2: "A shower is required before entering the pool. Swimming caps are recommended but not comp…"; facility_rules.txt#1: "Members must wipe down equipment after use. Free weights must be returned to the racks. H…" |
| how to book classes and courts | supported | facility_rules.txt#3: "Badminton and squash courts can be booked up to 7 days in advance through the members' ap…"; plans_and_classes.csv#10: "item: Court hire (badminton); type: court; price_gbp: 10; billing: per 45 minutes; includ…"; plans_and_classes.csv#11: "item: Court hire (squash); type: court; price_gbp: 11; billing: per 45 minutes; includes:…" |
| personalised training and diet plans for members | unsupported | The excerpts do not contain any information related to personalised training and diet plans for members. They cover membership terms, court hire pric… |

**Contradictions between documents:**
- none found
