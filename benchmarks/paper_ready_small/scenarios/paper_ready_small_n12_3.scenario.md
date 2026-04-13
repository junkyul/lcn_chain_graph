# Maintenance Escalation Benchmark

Family ID: maintenance_escalation
Instance Name: maintenance_escalation_stages4_seed0055
Seed: 55

## Narrative

A scalable operations benchmark where issue signals move through repeated review and repair stages.

## Structural Property

Each stage contains an undirected review-repair component, and repair output feeds the next stage through directed escalation edges.

## Instance Parameters

- num_stages: 4

## Propositions

- Repair_1: Operators coordinate a repair action at maintenance stage 1.
- Repair_2: Operators coordinate a repair action at maintenance stage 2.
- Repair_3: Operators coordinate a repair action at maintenance stage 3.
- Repair_4: Operators coordinate a repair action at maintenance stage 4.
- Review_1: Operators review the signal at maintenance stage 1.
- Review_2: Operators review the signal at maintenance stage 2.
- Review_3: Operators review the signal at maintenance stage 3.
- Review_4: Operators review the signal at maintenance stage 4.
- Signal_1: An issue signal is detected at maintenance stage 1.
- Signal_2: An issue signal is detected at maintenance stage 2.
- Signal_3: An issue signal is detected at maintenance stage 3.
- Signal_4: An issue signal is detected at maintenance stage 4.

## Queries

- final_repair_given_initial_signal: P(Repair_4 | Signal_1)
  Inspect whether the first detected issue propagates to the final repair stage.
- final_coordination_given_final_signal: P(Review_4 and Repair_4 | Signal_4)
  Inspect the coupled review and repair response at the final stage.
