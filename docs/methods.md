# Methods and scope

The pipeline first parses PDB or mmCIF with Gemmi. Protein chain identity is determined by
standard recognized polymer residues with coordinates. The reference target profile pins source SHA-256,
chain sequence SHA-256, and chain lengths. Output validation requires precisely the same selected
target-chain identities plus one separately identified candidate binder chain. A source-file check
prevents silently reusing a mismatched profile.

Geometry screening excludes hydrogen isotopes and computes heavy-atom Euclidean distances in angstroms.
Every pair with distance <2.5 A is a **close-distance warning** and each pair <=5 A is a geometric
contact. This is not a formal nonbonded clash energy or physical bond assay. The mutation-position
parameter refers to the **1-based ordinal in the selected peptide chain**, not arbitrary author
residue numbering. This avoids the common Asp6 indexing trap.

RCSB 7OW6 is an x-ray structure of a T-cell receptor complex with HLA-A*11:01 and KRAS G12D peptide.
It is a public source structure, not evidence that a generated candidate binds. Its original TCR
chains must be removed in a controlled conditioning workflow and cannot be mistaken for a generated
binder chain.

Each distinct source structure must have its own digest and source-specific validation profile.
Profile creation is self-asserted, not a certificate that the reference itself is biologically correct.

Geometric screening is not experimental validation or an official MolProbity assessment.

## A contact count is not a measure of mutant selectivity

`screen` reports `pairs_lte_5A`, the number of heavy-atom pairs within 5 A. It is
tempting to read a higher count against the mutated peptide as evidence that a
candidate prefers the mutant. It is not, and ranking or rewarding candidates on
that number will mislead you.

The public references make the point on their own. RCSB 7OW5 and 7OW6 are the same
TCR-bound peptide-MHC system and differ in the peptide at one position, glycine in
the ordinary peptide and aspartate in the mutant. The published complex is
selective by assay, yet its TCR makes no contact at all with the Asp6 side chain
within 5 A. A count that the selective reference itself fails cannot be used to
judge a candidate.

Two further traps in the same comparison:

- The two entries do not resolve the same leading residues. One HLA chain is a
  residue shorter than the other, so comparing them position by position without
  aligning on the common suffix reports the wrong deviations. `compare-references`
  aligns first and refuses a pair that shares no common suffix.
- Transplanting one entry's peptide into the other's frame leaves the candidate's
  pose fixed and unrelaxed. Contacts counted that way describe the arithmetic of
  the transplant, not a physical interaction.

`compare-references` therefore reports geometry and contact counts side by side and
returns `selectivity_measured: false` and `binding_affinity_measured: false` with
every result. Deciding selectivity needs matched, physically relaxed systems or an
independent affinity measurement. Neither is in this toolkit.

Download both references yourself, subject to the upstream data terms, then:

```bash
protein-pipeline compare-references 7OW5.cif 7OW6.cif --contact-chains D,E
```
