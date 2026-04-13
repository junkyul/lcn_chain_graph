# Clinic Triage Benchmark

Family ID: clinic_triage
Instance Name: clinic_triage_seed0048
Seed: 48

## Narrative

A clinic benchmark about symptoms, triage, testing, and coordinated callback or follow-up decisions.

## Structural Property

Symptoms and triage decisions flow forward through directed edges, while callback and follow-up form an undirected coordination component that preserves chain-graph structure.

## Instance Parameters

- none

## Propositions

- Callback: The clinic calls the patient with next-step guidance.
- FollowUp: A follow-up visit is arranged.
- Symptoms: A patient presents with concerning symptoms.
- TestOrder: The clinician orders a diagnostic test.
- Triage: The clinic triages the patient.

## Queries

- test_order_given_triage: P(TestOrder | Triage)
  Inspect how triage drives a diagnostic test decision.
- callback_and_followup_given_test: P(Callback and FollowUp | TestOrder)
  Inspect the coordinated callback and follow-up response once testing is ordered.
