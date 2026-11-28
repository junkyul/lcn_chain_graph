"""A synthetic stand-in for the Supreme Court judicial-power family.

Same shape as the data-backed family: one issue atom that is a parent of every
voter, and k voter atoms forming one undirected chain component, each voter
conditioned on every configuration of (issue, its neighbours in the voter
graph). The parameters are synthetic, drawn from the seed: a random connected
voter graph with bounded degree and an issue-dependent pairwise (Ising-type)
model on it,

    P(v | issue) proportional to exp( sum_i (h_i + b_i * issue) v_i
                                      + sum_{ij in E} J_ij [v_i == v_j] ),

so each local conditional has the closed form

    P(v_i = 1 | issue, v_N(i)) = sigmoid(h_i + b_i * issue + sum_j J_ij (2 v_j - 1)).

Each sentence's interval contains the true conditional (point: rounded outward
to 3 decimals; credal: +- width), so the joint "issue prior x Ising model" is a
member of the LCN: it satisfies every sentence, and, being strictly positive
and Markov with respect to the voter graph, the Markov condition of the LCN's
structure. The instances are therefore consistent by construction.
"""
from __future__ import annotations

import math
import random
from itertools import product

from lcn_chain_graph.chain_graph import ChainGraph
from lcn_chain_graph.lcn import LCNModel
from lcn_chain_graph.models import FormulaSpec, LCNSentence, NarrativeSpec

ISSUE_ATOM = "issue"
ISSUE_PRIOR = 0.149


def voter_atom(index: int) -> str:
    return f"vote_{index}"


def synthetic_voter_graph(num_voters: int, edge_prob: float, max_degree: int,
                          rng: random.Random) -> tuple[tuple[int, int], ...]:
    """A connected random graph on voters 1..k: a random spanning tree, then
    every other pair with probability ``edge_prob`` while both ends have degree
    below ``max_degree``."""
    order = list(range(1, num_voters + 1))
    rng.shuffle(order)
    degree = {v: 0 for v in order}
    edges = set()
    for pos in range(1, len(order)):
        candidates = [u for u in order[:pos] if degree[u] < max_degree] or order[:pos]
        u = rng.choice(candidates)
        v = order[pos]
        edges.add((min(u, v), max(u, v)))
        degree[u] += 1
        degree[v] += 1
    pairs = [(u, v) for u in range(1, num_voters + 1)
             for v in range(u + 1, num_voters + 1) if (u, v) not in edges]
    rng.shuffle(pairs)
    for u, v in pairs:
        if degree[u] < max_degree and degree[v] < max_degree and rng.random() < edge_prob:
            edges.add((u, v))
            degree[u] += 1
            degree[v] += 1
    return tuple(sorted(edges))


def synthetic_parameters(num_voters: int, edges, rng: random.Random):
    """Fields h_i, issue effects b_i and agreement couplings J_ij > 0."""
    h = {i: rng.uniform(-1.0, 1.0) for i in range(1, num_voters + 1)}
    b = {i: rng.uniform(-1.5, 1.5) for i in range(1, num_voters + 1)}
    J = {e: rng.uniform(0.2, 1.5) for e in edges}
    return h, b, J


def _neighbors(num_voters: int, edges):
    nbr = {i: [] for i in range(1, num_voters + 1)}
    for u, v in edges:
        nbr[u].append(v)
        nbr[v].append(u)
    return {i: sorted(ns) for i, ns in nbr.items()}


def local_conditional(i, issue, assignment, h, b, J) -> float:
    """P(v_i = 1 | issue, neighbours = assignment) of the Ising model."""
    s = h[i] + b[i] * issue
    for j, vj in assignment.items():
        s += J[(min(i, j), max(i, j))] * (2 * vj - 1)
    return 1.0 / (1.0 + math.exp(-s))


def build_synthetic_court_chain_graph(name: str, num_voters: int, edges) -> ChainGraph:
    graph = ChainGraph(name=name)
    graph.add_node(ISSUE_ATOM, description="The case falls in the synthetic issue area.")
    for i in range(1, num_voters + 1):
        graph.add_node(voter_atom(i), description=f"Voter {i} casts a liberal vote.")
        graph.add_directed_edge(ISSUE_ATOM, voter_atom(i))
    for u, v in edges:
        graph.add_undirected_edge(voter_atom(u), voter_atom(v))
    return graph


def build_synthetic_court_lcn(*, name: str, narrative: NarrativeSpec, num_voters: int,
                              edges, parameters, variant: str, width: float) -> LCNModel:
    h, b, J = parameters
    nbr = _neighbors(num_voters, edges)
    model = LCNModel(name=name, narrative=narrative)
    model.add_atom(ISSUE_ATOM, "The case falls in the synthetic issue area.")
    for i in range(1, num_voters + 1):
        model.add_atom(voter_atom(i), f"Voter {i} casts a liberal vote.")
    model.add_sentence(LCNSentence(
        label="sc_issue_prior", lower=ISSUE_PRIOR, phi=FormulaSpec(ISSUE_ATOM),
        upper=ISSUE_PRIOR, description="Prior probability of the issue area.",
        role="issue_prior"))
    for i in range(1, num_voters + 1):
        for issue in (0, 1):
            for idx, values in enumerate(product((0, 1), repeat=len(nbr[i]))):
                assignment = dict(zip(nbr[i], values))
                p = local_conditional(i, issue, assignment, h, b, J)
                if variant == "point":
                    lower, upper = math.floor(p * 1000) / 1000, math.ceil(p * 1000) / 1000
                else:
                    lower = math.floor(max(0.0, p - width) * 1000) / 1000
                    upper = math.ceil(min(1.0, p + width) * 1000) / 1000
                literals = [ISSUE_ATOM if issue else f"not {ISSUE_ATOM}"]
                literals += [voter_atom(j) if vj else f"not {voter_atom(j)}"
                             for j, vj in assignment.items()]
                model.add_sentence(LCNSentence(
                    label=f"sc_{variant}_v{i}_{'t' if issue else 'f'}_{idx:03d}",
                    lower=lower, phi=FormulaSpec(voter_atom(i)), upper=min(upper, 1.0),
                    given=FormulaSpec(" and ".join(literals)),
                    description=f"Local conditional of voter {i} given the issue and its neighbours.",
                    role="synthetic_court_local_conditional"))
    return model


def unanimous_formula(num_voters: int, liberal: bool) -> str:
    atoms = [voter_atom(i) for i in range(1, num_voters + 1)]
    return " and ".join(atoms if liberal else [f"not {a}" for a in atoms])
