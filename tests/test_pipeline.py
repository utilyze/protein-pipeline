"""Synthetic-only offline scientific integrity tests. No private binder data."""
import io, json, os, subprocess, sys, zipfile
from pathlib import Path
import numpy as np
import pytest
from protein_pipeline.fixtures import make_synthetic_cif
from protein_pipeline.molecules import parse_structure,sha256,Atom
from protein_pipeline.targets import TargetProfile,make_profile,validate_output,check_profile_source
from protein_pipeline.geometry import distances,screen_model
from protein_pipeline.provenance import examine_response
from protein_pipeline.transport import prepare_request,post_one_authorized
from protein_pipeline.replay import safe_members


def setup_source():
    raw=make_synthetic_cif(False)
    source=parse_structure(raw)
    profile=make_profile(source,'synthetic-fixture',('A','B','C'),'D','C','VVVGADGVGK')
    return raw,profile


def test_fixture_parses_all_chains():
    obj=parse_structure(make_synthetic_cif())
    assert obj.chain_sequences['C']=='VVVGADGVGK'
    assert set(obj.chain_sequences)=={'A','B','C','D'}
    assert obj.model_count==1


def test_valid_source_profile_and_output():
    raw,profile=setup_source()
    check_profile_source(profile,raw)
    r=validate_output(parse_structure(make_synthetic_cif()),profile)
    assert r['status']=='SOURCE_CHAIN_IDENTITY_PASSED'
    assert r['experimental_binding_verified'] is False
    assert r['provider_origin_authenticated'] is False


def test_profile_roundtrip():
    _,profile=setup_source()
    assert TargetProfile.from_json(profile.to_json())==profile


def test_wrong_source_bytes_fail():
    _,profile=setup_source()
    with pytest.raises(ValueError,match='source bytes'):
        check_profile_source(profile,make_synthetic_cif())


def test_wrong_hla_fails():
    _,profile=setup_source()
    with pytest.raises(ValueError,match='chain A'):
        validate_output(parse_structure(make_synthetic_cif(altered_a=True)),profile)


def test_wrong_b2m_fails():
    _,profile=setup_source()
    with pytest.raises(ValueError,match='chain B'):
        validate_output(parse_structure(make_synthetic_cif(altered_b=True)),profile)


def test_mutant_to_wt_fails():
    _,profile=setup_source()
    with pytest.raises(ValueError):validate_output(parse_structure(make_synthetic_cif(altered_c=True)),profile)


def test_missing_chain_fails():
    _,profile=setup_source()
    with pytest.raises(ValueError,match='chain set'):
        validate_output(parse_structure(make_synthetic_cif(missing_a=True)),profile)


def test_rogue_extra_chain_fail():
    _,profile=setup_source()
    # Pass through duplicate binder in original reference case is not allowed.
    obj=parse_structure(make_synthetic_cif(False))
    with pytest.raises(ValueError):validate_output(obj,profile)


def test_profile_binder_same_as_target_fails():
    obj=parse_structure(make_synthetic_cif(False))
    with pytest.raises(ValueError):make_profile(obj,'bad',('A','B','C'),'C','C','VVVGADGVGK')


def test_profile_cross_source_fail_even_if_sequences_same():
    raw,profile=setup_source()
    other=make_synthetic_cif(False)
    assert raw==other
    modified=raw.replace(b'_SYNTHETIC_NOT_BIOLOGICAL',b'_REPLACED_SYNTHETIC_SOURCE')
    assert modified!=raw
    with pytest.raises(ValueError,match='source bytes'):check_profile_source(profile,modified)


def test_geometry_numeric_thresholds():
    d=(Atom('D',1,1,'CA','C',(0.,0.,0.)),)
    t=(Atom('C',1,1,'CA','C',(5.,0.,0.)),)
    assert distances(d,t)['pairs_lte_5A']==1
    assert distances(d,t)['pairs_lt_2p5A']==0
    t2=(Atom('C',1,1,'CA','C',(2.49,0.,0.)),)
    assert distances(d,t2)['pairs_lt_2p5A']==1


def test_geometry_mutation_ordinal():
    obj=parse_structure(make_synthetic_cif())
    r=screen_model(obj,'D',('A','B','C'),'C',6)
    assert 'mutation_backbone' in r and 'mutation_sidechain' in r
    assert r['experimental_binding_verified'] is False


def test_geometry_wrong_chain_fails():
    obj=parse_structure(make_synthetic_cif())
    with pytest.raises(ValueError):screen_model(obj,'D',('A','B','C'),'E',6)


def test_geometry_missing_mutation_atom_fails():
    obj=parse_structure(make_synthetic_cif())
    with pytest.raises(ValueError):screen_model(obj,'D',('A','B','C'),'C',5)


def test_reject_nonfinite_distance():
    a=(Atom('A',1,1,'CA','C',(float('nan'),0,0)),)
    b=(Atom('D',1,1,'CA','C',(0,0,0)),)
    with pytest.raises(ValueError):distances(a,b)


def test_bad_json_response_type_fails():
    _,profile=setup_source()
    for bad in (b'not json',b'[]',b'{"task":"generation","model":[],"designs":[]}',
                b'{"task":"generation","model":{"model_name":"rfd4"},"designs":{}}'):
        with pytest.raises(ValueError):examine_response(bad,profile)


def test_good_synthetic_response_not_authenticated():
    _,profile=setup_source()
    obj={'task':'generation','model':{'model_name':'rfd4-proteina'},'designs':[
       {'structure':{'format':'cif','content':make_synthetic_cif().decode()},
         'sequence': parse_structure(make_synthetic_cif()).chain_sequences['D']}]}
    res=examine_response(json.dumps(obj).encode(),profile,1)
    assert res['record_count']==1 and res['provider_origin_authenticated'] is False


def test_duplicate_designs_rejected():
    _,profile=setup_source()
    row={'structure':{'format':'cif','content':make_synthetic_cif().decode()},'sequence':'RGS'}
    data={'task':'generation','model':{'model_name':'rfd4-proteina'},'designs':[row,row]}
    with pytest.raises(ValueError,match='Duplicate binder'):
        examine_response(json.dumps(data).encode(),profile,2)


def test_provider_defaults_offline_prepared_request_has_no_network(monkeypatch):
    monkeypatch.delenv('NVIDIA_API_KEY',raising=False)
    payload=prepare_request(make_synthetic_cif())
    assert json.loads(payload)['task']=='generation'
    assert b'Authorization' not in payload


def test_provider_requires_all_consents(tmp_path):
    with pytest.raises(ValueError,match='confirmations'):
        post_one_authorized(b'{}',tmp_path/'output',token='nvapi-FAKEONLYNOTREAL',confirm_terms=True)
    assert not (tmp_path/'output').exists()


def test_zip_traversal_rejected():
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('../attack',b'not-ok')
    with zipfile.ZipFile(io.BytesIO(b.getvalue())) as z:
        with pytest.raises(ValueError):safe_members(z)


def test_zip_size_bomb_rejected():
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for i in range(121):z.writestr(f'fixture_{i}',b'1')
    with zipfile.ZipFile(io.BytesIO(b.getvalue())) as z:
        with pytest.raises(ValueError):safe_members(z)


def test_truncated_mmcif_rejected():
    with pytest.raises(ValueError):parse_structure(b'data_broken\nloop_\n_atom_site.id\n1\n2')


def test_local_cli_inspect(tmp_path):
    p=tmp_path/'synthetic.cif';p.write_bytes(make_synthetic_cif(False))
    r=subprocess.run([sys.executable,'-m','protein_pipeline','inspect',str(p)],capture_output=True,text=True)
    assert r.returncode==0,r.stderr
    obj=json.loads(r.stdout);assert 'chains' in obj and 'sequence' not in obj['chains']['C']


def test_local_cli_profile_validate_screen(tmp_path):
    source=tmp_path/'ref.cif';source.write_bytes(make_synthetic_cif(False))
    candidate=tmp_path/'out.cif';candidate.write_bytes(make_synthetic_cif())
    profile=tmp_path/'profile.json'
    base=[sys.executable,'-m','protein_pipeline']
    cmds=[base+['profile',str(source),'--id','fixture','--targets','A,B,C','--binder','D',
                '--peptide-chain','C','--peptide','VVVGADGVGK','--output',str(profile)],
          base+['validate',str(candidate),'--profile',str(profile),'--source',str(source)],
          base+['screen',str(candidate),'--profile',str(profile),'--source',str(source),
                '--mutation-chain','C','--mutation-position','6']]
    for cmd in cmds:
        r=subprocess.run(cmd,capture_output=True,text=True)
        assert r.returncode==0,(cmd,r.stderr)
        assert json.loads(r.stdout)


def test_public_synthetic_demo_script():
    path=Path(__file__).resolve().parents[1]/'examples'/'synthetic'/'run_demo.py'
    r=subprocess.run([sys.executable,str(path)],capture_output=True,text=True)
    assert r.returncode==0,r.stderr
    x=json.loads(r.stdout)
    assert x['fixture']=='SYNTHETIC_ONLY_NOT_PROVIDER_GENERATED'
    assert x['identity']['experimental_binding_verified'] is False


def test_profile_unknown_sha_rejected():
    _,profile=setup_source()
    obj=json.loads(profile.to_json());obj['source_sha256']='0'*60
    with pytest.raises(ValueError):TargetProfile.from_json(json.dumps(obj))


def test_noncanonical_polymer_residue_rejected():
    text=make_synthetic_cif().decode('utf-8')
    assert 'GLY A 1 2' in text
    text=text.replace('GLY A 1 2','UNK A 1 2').replace(' 2 GLY A ', ' 2 UNK A ')
    with pytest.raises(ValueError):parse_structure(text.encode())


def test_profile_provenance_cannot_be_self_certified():
    _,profile=setup_source()
    record=json.loads(profile.to_json())
    record['provenance_status']='source_hash_verified'
    with pytest.raises(ValueError,match='Provenance'):
        TargetProfile.from_json(json.dumps(record))

def test_profile_rejects_invalid_expected_peptide():
    _,profile=setup_source()
    for value in ('', 'vvvgadgvgk', 123, None):
        record=json.loads(profile.to_json())
        record['expected_peptide']=value
        with pytest.raises(ValueError):TargetProfile.from_json(json.dumps(record))

def test_output_rejects_target_backbone_missing_even_if_sequence_matches():
    _,profile=setup_source()
    obj=parse_structure(make_synthetic_cif())
    from dataclasses import replace
    from protein_pipeline.molecules import Molecule
    altered=dict(obj.atoms)
    altered['C']=tuple(a for a in obj.atoms['C'] if not (a.residue_ordinal==4 and a.atom_name=='CA'))
    partial=replace(obj,atoms=altered)
    with pytest.raises(ValueError,match='Incomplete.*chain C'):
        validate_output(partial,profile)

def test_output_rejects_binder_backbone_missing():
    _,profile=setup_source()
    obj=parse_structure(make_synthetic_cif())
    from dataclasses import replace
    altered=dict(obj.atoms)
    altered['D']=tuple(a for a in obj.atoms['D'] if not (a.residue_ordinal==2 and a.atom_name=='N'))
    with pytest.raises(ValueError,match='Incomplete.*chain D'):
        validate_output(replace(obj,atoms=altered),profile)


def test_zip_duplicate_names_rejected():
    import warnings
    f=io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',UserWarning)
        with zipfile.ZipFile(f,'w') as z:
            z.writestr('repeated.json','one')
            z.writestr('repeated.json','two')
    with zipfile.ZipFile(io.BytesIO(f.getvalue())) as z:
        with pytest.raises(ValueError,match='Duplicate archive'):
            safe_members(z)

def test_zip_symlink_rejected():
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w') as z:
        info=zipfile.ZipInfo('link')
        info.create_system=3
        info.external_attr=(0o120777 << 16)
        z.writestr(info,'../elsewhere')
    with zipfile.ZipFile(io.BytesIO(f.getvalue())) as z:
        with pytest.raises(ValueError,match='Nonregular'):
            safe_members(z)


# ---- Matched reference comparison: a contact count is not selectivity ----

def synthetic_pair():
    from protein_pipeline.selectivity import compare_references  # noqa: F401
    return parse_structure(make_synthetic_cif()), parse_structure(make_synthetic_cif(altered_c=True))


def test_matched_pair_reports_the_substituted_position_and_refuses_selectivity():
    from protein_pipeline.selectivity import compare_references
    wt, mut = synthetic_pair()
    out = compare_references(wt, mut, contact_chains=('D',))
    assert out['substituted_positions_1based'] == [6]
    assert out['peptide_length'] == 10
    assert out['selectivity_measured'] is False
    assert out['binding_affinity_measured'] is False
    assert 'not a selectivity measure' in out['finding']
    assert out['contact_counts']['D']['against_wild_type_peptide']['pairs_lte_5A'] >= 0
    assert out['contact_count_interpretation'] == out['finding']


def test_identical_coordinates_superpose_to_zero():
    from protein_pipeline.selectivity import compare_references
    wt, mut = synthetic_pair()
    out = compare_references(wt, mut)
    assert out['target_backbone_rmsd_A'] == 0.0
    assert out['peptide_backbone_rmsd_A'] == 0.0
    assert 'contact_counts' not in out


def test_unmatched_references_are_refused():
    from protein_pipeline.selectivity import compare_references
    wt, mut = synthetic_pair()
    with pytest.raises(ValueError, match='same file'):
        compare_references(wt, wt)
    with pytest.raises(ValueError, match='same peptide'):
        compare_references(wt, parse_structure(make_synthetic_cif(altered_b=True)))
    with pytest.raises(ValueError, match='missing from one reference'):
        compare_references(wt, mut, contact_chains=('Z',))


def test_chains_are_aligned_on_their_common_suffix():
    from protein_pipeline.selectivity import common_offsets
    assert common_offsets('GSHMAAA', 'GSHMAAA') == (0, 0)
    assert common_offsets('SHMAAA', 'GSHMAAA') == (0, 1)
    assert common_offsets('GSHMAAA', 'SHMAAA') == (1, 0)
    with pytest.raises(ValueError, match='common suffix'):
        common_offsets('GSHMAAA', 'QQQQ')
    with pytest.raises(ValueError, match='matched reference pair'):
        common_offsets('AAAA', 'AAAC')


def test_superposition_is_rigid_and_rejects_reflection():
    from protein_pipeline.selectivity import superpose
    points = np.array([[0., 0., 0.], [1., 0., 0.], [0., 2., 0.], [0., 0., 3.]])
    angle = np.pi / 3
    rotation = np.array([[np.cos(angle), -np.sin(angle), 0.],
                         [np.sin(angle), np.cos(angle), 0.], [0., 0., 1.]])
    assert superpose(points, points @ rotation + np.array([4., -2., 7.])) == 0.0
    mirrored = points * np.array([1., 1., -1.])
    assert superpose(points, mirrored) > 0.5
    with pytest.raises(ValueError, match='at least three atoms'):
        superpose(points[:2], points[:2])


def test_screen_output_warns_about_contact_counts():
    raw, profile = setup_source()
    obj = parse_structure(make_synthetic_cif())
    out = screen_model(obj, 'D', ('A', 'B', 'C'))
    assert 'not mutant selectivity' in out['contact_count_warning']
