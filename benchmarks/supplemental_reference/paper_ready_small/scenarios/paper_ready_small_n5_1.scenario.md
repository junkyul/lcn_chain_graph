# Alarm Response Benchmark

Family ID: alarm_response
Instance Name: alarm_response_seed0042
Seed: 42

## Narrative

A small chain-graph benchmark about alarm activation, resident calls, and concern propagation.

## Structural Property

Directed burglary and earthquake causes feed into alarm activation, while resident call and concern remain an undirected coupled child component.

## Instance Parameters

- none

## Propositions

- Alarm: The alarm is triggered.
- Burglary: A burglary occurs.
- Call: A resident calls to report the alarm.
- Concern: A resident becomes concerned.
- Earthquake: An earthquake occurs.

## Queries

- alarm_given_causes: P(Alarm | Burglary and Earthquake)
  Inspect how the alarm responds to its upstream causes.
- call_and_concern_given_alarm: P(Call and Concern | Alarm)
  Inspect the coupled resident response given the alarm.
