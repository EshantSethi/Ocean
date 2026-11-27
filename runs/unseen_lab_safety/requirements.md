# Requirements

**Brief:** We need an assistant for students and research staff in the chemistry teaching labs. It should answer questions about lab safety rules, personal protective equipment, handling and storing chemicals, waste disposal, and what to do in an emergency, and it should look up which chemicals we hold and where they are stored. It should also tell people the grading criteria for lab reports. Keep answers clear and cite the rule they come from.

- **Objective:** Provide clear answers to questions about lab safety rules, PPE, chemical handling, storage, waste disposal, and emergencies, and to look up chemical inventory and storage locations.
- **Scope:** Questions related to lab safety, personal protective equipment, chemical handling, storage, waste disposal, and emergency procedures in chemistry teaching labs.
- **Audience:** Students and research staff in the chemistry teaching labs.
- **Tone:** Clear and concise, citing rules and regulations.
- **Output format:** Answers should be clear and concise, citing the rule or regulation they come from.
- **Approved by a human before generation:** no

## Must answer
- lab safety rules
- personal protective equipment
- handling and storing chemicals
- waste disposal
- emergency procedures
- chemical inventory and storage locations
- grading criteria for lab reports

## Must refuse
- grading criteria for lab reports (not covered by the provided documents)

## Required capabilities
- look up rows in the catalogue table

## Unsupported requirements (flagged by the groundability guard)
- grading criteria for lab reports

## Knowledge sources
- chemical_inventory.csv
- chemical_storage_rules.txt
- lab_safety_manual.md

## Clarifying questions
- Who exactly are the users of the assistant? _(why: Clarify the target audience to ensure the assistant is tailored to their needs.)_ — **No answer; assumption:** Answer only for the audience named in the brief: students and research staff in the chemistry teaching labs.
- What is the format for the grading criteria for lab reports? _(why: The brief does not specify the format, and the documents do not provide this information.)_ — **No answer; assumption:** Answer only for the audience named in the brief: the grading criteria format is not specified and will be determined by the requester.

## Groundability
| Topic | Status | Evidence / note |
|---|---|---|
| lab safety rules | supported | chemical_storage_rules.txt#0: "Flammable liquids must be stored in the yellow flammables cabinet. No more than 50 litres…"; lab_safety_manual.md#0: "Department of Chemistry, Northfield University. Edition 2025."; lab_safety_manual.md#2: "Safety glasses must be worn at all times in the laboratory, including when you are writin…" |
| personal protective equipment | supported | lab_safety_manual.md#2: "Nitrile gloves must be worn when handling corrosive or toxic substances and removed befor…"; lab_safety_manual.md#2: "Open-toed shoes are not allowed in the laboratory."; lab_safety_manual.md#7: "If a chemical gets into the eyes, rinse them at the eyewash station for at least 15 minut…" |
| handling and storing chemicals | partial | chemical_storage_rules.txt#0: "Flammable liquids must be stored in the yellow flammables cabinet. No more than 50 litres…"; chemical_storage_rules.txt#1: "Every container must carry the chemical name, the hazard pictograms, the date received an…" — The excerpts provide information on storing chemicals, including specific rules for flammable liquids and the labeling of containers. However, they d… |
| waste disposal | partial | lab_safety_manual.md#6: "Chemical waste must never be poured down the sink." — The excerpts do not cover the disposal methods for different types of waste, such as broken glass or specific chemical waste, which would be more rel… |
| emergency procedures | supported | lab_safety_manual.md#7: "In case of fire, activate the nearest fire alarm call point, leave the building by the ne…"; lab_safety_manual.md#7: "If a chemical gets into the eyes, rinse them at the eyewash station for at least 15 minut…"; lab_safety_manual.md#7: "The emergency number for campus security is 4444." |
| chemical inventory and storage locations | supported | chemical_storage_rules.txt#2: "Chemicals are tracked in the chemical inventory. The technician updates the inventory whe…"; chemical_inventory.csv#2: "chemical: Ethanol; cas_number: 64-17-5; hazard_class: flammable; quantity: 20; unit: L; s…"; chemical_inventory.csv#4: "chemical: Hydrochloric acid 37%; cas_number: 7647-01-0; hazard_class: corrosive; quantity…" |
| grading criteria for lab reports | unsupported | The excerpts do not contain any information related to grading criteria for lab reports. They only cover safety rules and procedures in the laborator… |

**Contradictions between documents:**
- none found
