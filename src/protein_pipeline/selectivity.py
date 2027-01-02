"""Matched wild-type / mutant reference comparison.

A heavy-atom contact count is NOT a measure of mutant selectivity. This module
exists to make that concrete: it superposes a matched pair of public references
that differ only in the target peptide, then reports contact counts against each
peptide side by side. The result carries the count and an explicit statement that
the count is not selectivity evidence. Nothing here predicts or demonstrates
binding, and no affinity is computed.

The two references may differ by leading residues that one entry did not resolve,
so the chains are aligned on their common suffix before any distance is taken.
Comparing unaligned chains silently reports the wrong numbers.
"""
from __future__ import annotations
import numpy as np
from .geometry import distances
from .molecules import Atom, Molecule

BACKBONE = ('N', 'CA', 'C', 'O')
FINDING = ('A contact count is not a selectivity measure: a reference complex that is '
           'selective by assay can make fewer contacts with the mutated side chain than '
           'with the ordinary one. Do not rank or reward candidates by contact count.')


def common_offsets(left: str, right: str, *, allow_substitutions: bool = False) -> tuple[int, int]:
    """Leading residues to drop so the two chains describe the same residues.

    A substituted position is expected in the target peptide and nowhere else, so
    equal-length chains that differ are refused unless allow_substitutions is set."""
    if not left or not right:
        raise ValueError('Empty chain sequence')
    if len(left) == len(right):
        if left != right and not allow_substitutions:
            raise ValueError('Equal-length chains differ; not a matched reference pair')
        return 0, 0
    if len(left) < len(right) and right.endswith(left):
        return 0, len(right) - len(left)
    if len(right) < len(left) and left.endswith(right):
        return len(left) - len(right), 0
    raise ValueError('Chains do not share a common suffix; not a matched reference pair')


def _named(atoms: tuple[Atom, ...], first: int, names: tuple[str, ...]) -> np.ndarray:
    picked = {}
    for a in atoms:
        if a.residue_ordinal > first and a.atom_name in names:
            picked.setdefault((a.residue_ordinal, a.atom_name), a.xyz)
    if not picked:
        raise ValueError('No matching atoms for superposition')
    return np.asarray([picked[k] for k in sorted(picked)], dtype=float)


def superpose(p: np.ndarray, q: np.ndarray) -> float:
    """Root-mean-square deviation after the best rigid fit. No scaling, no reflection."""
    if p.shape != q.shape or len(p) < 3:
        raise ValueError('Superposition needs matching point sets of at least three atoms')
    if not (np.isfinite(p).all() and np.isfinite(q).all()):
        raise ValueError('Nonfinite coordinate')
    centred_p, centred_q = p - p.mean(0), q - q.mean(0)
    u, _, v = np.linalg.svd(centred_p.T @ centred_q)
    rotation = u @ np.diag([1.0, 1.0, float(np.linalg.det(u @ v))]) @ v
    moved = centred_p @ rotation
    return round(float(np.sqrt(np.mean(np.sum((moved - centred_q) ** 2, axis=1)))), 6)


def _paired(left: Molecule, right: Molecule, chain: str,
            *, allow_substitutions: bool = False) -> tuple[np.ndarray, np.ndarray]:
    if chain not in left.chain_sequences or chain not in right.chain_sequences:
        raise ValueError(f'Chain {chain} missing from one reference')
    a, b = common_offsets(left.chain_sequences[chain], right.chain_sequences[chain],
                          allow_substitutions=allow_substitutions)
    return (_named(left.atoms[chain], a, BACKBONE), _named(right.atoms[chain], b, BACKBONE))


def compare_references(wild_type: Molecule, mutant: Molecule, *,
                       target_chain: str = 'A', peptide_chain: str = 'C',
                       contact_chains: tuple[str, ...] = ()) -> dict:
    """Compare a matched public reference pair. Reports geometry, never selectivity."""
    if wild_type.sha256 == mutant.sha256:
        raise ValueError('The two references are the same file')
    wt_peptide = wild_type.chain_sequences.get(peptide_chain)
    mut_peptide = mutant.chain_sequences.get(peptide_chain)
    if not wt_peptide or not mut_peptide:
        raise ValueError('Peptide chain missing from one reference')
    if wt_peptide == mut_peptide:
        raise ValueError('Both references carry the same peptide; nothing to compare')
    if len(wt_peptide) != len(mut_peptide):
        raise ValueError('Peptide chains differ in length; not a matched substitution')
    differing = [i + 1 for i, (x, y) in enumerate(zip(wt_peptide, mut_peptide)) if x != y]
    out = {'wild_type_sha256': wild_type.sha256, 'mutant_sha256': mutant.sha256,
           'peptide_chain': peptide_chain, 'peptide_length': len(wt_peptide),
           'substituted_positions_1based': differing,
           'coordinate_units': 'angstrom', 'hydrogen_atoms_included': False,
           'selectivity_measured': False, 'binding_affinity_measured': False,
           'finding': FINDING}
    out['target_backbone_rmsd_A'] = superpose(*_paired(wild_type, mutant, target_chain))
    out['peptide_backbone_rmsd_A'] = superpose(
        *_paired(wild_type, mutant, peptide_chain, allow_substitutions=True))
    if contact_chains:
        counts = {}
        for chain in contact_chains:
            if chain not in wild_type.atoms or chain not in mutant.atoms:
                raise ValueError(f'Contact chain {chain} missing from one reference')
            counts[chain] = {
                'against_wild_type_peptide': distances(wild_type.atoms[chain],
                                                       wild_type.atoms[peptide_chain]),
                'against_mutant_peptide': distances(mutant.atoms[chain],
                                                    mutant.atoms[peptide_chain])}
        out['contact_counts'] = counts
        out['contact_count_interpretation'] = FINDING
    return out
