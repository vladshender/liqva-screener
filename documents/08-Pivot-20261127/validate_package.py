"""Independent file-level consistency checks for the reconciled documentation."""
from pathlib import Path
from hashlib import sha256
import ast
import json
import re
import subprocess
import zipfile
import runpy
from urllib.parse import unquote,urlsplit
from datetime import datetime,timezone
from decimal import Decimal

HERE=Path(__file__).resolve().parent
APP=HERE.parents[2]/'app'
EVIDENCE=APP/'documents/08-Pivot-20261127'
WORK=APP.parent/'research/change_concept/review-20261127'


def git(*args):
    return subprocess.check_output(['git','-C',str(APP),*args],text=True,encoding='utf-8').strip()


def main():
    baseline=json.loads((HERE/'baseline-and-input-verification.json').read_text(encoding='utf-8'))
    protected_changed=[name for name,digest in baseline['protected_files'].items() if sha256((APP/name).read_bytes()).hexdigest()!=digest]
    assert protected_changed==['.gitignore'],protected_changed
    ignore_delta=git('diff','--','.gitignore')
    added=[line[1:] for line in ignore_delta.splitlines() if line.startswith('+') and not line.startswith('+++')]
    removed=[line for line in ignore_delta.splitlines() if line.startswith('-') and not line.startswith('---')]
    expected=['','/documents/02-Decisions/OPEN_DECISIONS.md','/documents/02-Decisions/README.md',
              '/documents/03-PRD/PRD.md','/documents/03-PRD/MARKET_ANALYTICS_AND_SDK.md']
    assert not removed
    assert {line[1:] for line in added if line.startswith('!')}==set(expected[1:])
    assert git('rev-parse','HEAD')==baseline['head'],'Git HEAD changed'
    input_changed=[name for name,v in baseline['inputs'].items() if sha256((WORK.parent/name).read_bytes()).hexdigest()!=v['sha256']]
    assert not input_changed,input_changed
    manifest=json.loads((APP/'documents/90-History/pre-pivot-manifest.json').read_text(encoding='utf-8'))
    with zipfile.ZipFile(WORK/'pre-pivot-20261127.zip') as archive:
        assert archive.testzip() is None
        assert set(archive.namelist())==set(manifest['files'])
        for name,digest in manifest['files'].items():
            assert sha256(archive.read(name)).hexdigest()==digest,name
    canonical=[APP/'AGENTS.md',APP/'README.md']
    canonical += [p for p in (APP/'documents').rglob('*.md') if '07-Implementation' not in p.parts and p.name not in ('ARCHIVE_TRACEABILITY.md','REPOSITORY_MIGRATION_REPORT.md') and not re.match(r'2026-11-\d\d_',p.name)]
    missing=[];heading_violations=[];links=0
    for p in canonical:
        text=p.read_text(encoding='utf-8'); in_fence=False
        for number,line in enumerate(text.splitlines(),1):
            if line.strip().startswith('```'): in_fence=not in_fence
            if not in_fence and re.match(r'^#{1,3}\s',line):heading_violations.append((str(p),number))
        for label,dest in re.findall(r'\[([^\]]*)\]\(([^)]+)\)',text):
            dest=dest.strip('<>')
            if re.match(r'^(https?://|mailto:|#)',dest):continue
            raw=dest.split('#')[0]
            target=(p.parent/raw).resolve()
            links+=1
            if target==EVIDENCE/'final-consistency.json':continue
            if not target.exists():missing.append({'file':p.relative_to(APP).as_posix(),'target':dest})
    assert not missing,missing
    assert not heading_violations,heading_violations
    assert len(re.findall(r'^##### PIV-\d\d —',(APP/'documents/05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md').read_text(encoding='utf-8'),re.M))==12
    for name in ('verify_inputs.py','probe_sources.py','backtest_poc.py'):
        source=(EVIDENCE/name).read_bytes()
        assert source==(WORK/name).read_bytes(),name
        ast.parse(source,filename=name)
    poc=json.loads((EVIDENCE/'backtest-poc.json').read_text(encoding='utf-8'))
    assert poc['script_sha256']==sha256((EVIDENCE/'backtest_poc.py').read_bytes()).hexdigest()
    assert poc['native_smoke_status']=='PASS'
    assert poc['native']['funding_probe']['native_settlement_matches_oracle'] is False
    assert poc['native']['repeat_identical'] is True
    for name in ('funding_investigation.py','funding-investigation.json'):
        assert (EVIDENCE/name).read_bytes()==(WORK/name).read_bytes(),name
    funding=json.loads((EVIDENCE/'funding-investigation.json').read_text(encoding='utf-8'))
    assert funding['pass'] is True and len(funding['cases'])==8
    assert funding['script_sha256']==sha256((EVIDENCE/'funding_investigation.py').read_bytes()).hexdigest()
    ast.parse((EVIDENCE/'funding_investigation.py').read_bytes())
    for case in funding['cases']:
        assert Decimal(case['native_difference'])==0,case['case']
        assert Decimal(case['extension_difference'])==Decimal(case['expected']),case['case']
    no_ignore=[]
    for name in expected[1:]:
        proc=subprocess.run(['git','-C',str(APP),'check-ignore','--no-index',name.lstrip('/')],capture_output=True,text=True)
        if proc.returncode!=1:no_ignore.append((name,proc.returncode,proc.stdout))
    assert not no_ignore,no_ignore
    other_changes=git('diff','--name-only','--','backend','frontend','tests','scripts','.github','pyproject.toml','requirements.in','requirements.lock')
    assert not other_changes,other_changes
    changed_paths=git('diff','--name-only').splitlines()
    assert all(n.startswith('documents/') or n in ('AGENTS.md','README.md','.gitignore') for n in changed_paths)
    proposed=set(git('ls-files').splitlines())|set(git('ls-files','--others','--exclude-standard').splitlines())
    hygiene=runpy.run_path(str(APP/'scripts/repository_hygiene.py'),run_name='pivot_review_helper')
    prohibited=[p for p in proposed if hygiene['prohibited'](p)]
    secret_hits=[p for p in proposed if hygiene['SECRET'].search((APP/p).read_bytes().replace(b'\x00',b''))]
    assert not prohibited,prohibited
    assert not secret_hits,secret_hits
    prospective_broken=[];prospective_links=0
    for relative in sorted(proposed):
        if not relative.endswith('.md'):continue
        p=APP/relative
        for target in re.findall(r'\[[^\]]*\]\(([^)]+)\)',p.read_text(encoding='utf-8')):
            parsed=urlsplit(target.strip('<>'))
            if parsed.scheme or target.startswith('#'):continue
            destination=(p.parent/unquote(parsed.path)).resolve()
            if destination.is_relative_to(APP.parent/'research'):continue
            prospective_links+=1
            if destination==EVIDENCE/'final-consistency.json':continue
            if not destination.is_file() or not destination.is_relative_to(APP) or destination.relative_to(APP).as_posix() not in proposed:
                prospective_broken.append({'source':relative,'target':target})
    assert not prospective_broken,prospective_broken
    result={'observed_utc':datetime.now(timezone.utc).isoformat(),'pass':True,'head':baseline['head'],
            'protected_baseline_paths':len(baseline['protected_files']),
            'protected_byte_identical':len(baseline['protected_files'])-1,
            'document_config_exception':'.gitignore narrow 4-path Markdown allowlist; no removed rules, no ZIP exception',
            'input_files_unchanged':len(baseline['inputs']),
            'archive_members_verified':len(manifest['files']),
            'canonical_markdown_checked':len(canonical),'local_links_checked':links,'missing_links':missing,
            'h4_h5_only':True,'milestones':12,'research_source_receipt_hashes_match':True,
            'engine_smoke':'PASS; full engine NOT_QUALIFIED (native funding mismatch)',
            'funding_followup':'24 runs / 8 synthetic cases: native cashflow zero; custom wallet extension matches oracle. Ledger/reporting/margin not qualified.',
            'product_source_diff':[],'git_refs_mutated':False,
            'prospective_package':{'paths':len(proposed),'local_portable_links':prospective_links,'broken':prospective_broken,'prohibited':prohibited,'high_confidence_secret_hits':secret_hits},
            'existing_index_hygiene':'NOT PASS: existing --check requires link targets tracked in current Git index; new docs intentionally untracked. Rerun after curated VS Code staging. No actual missing filesystem links in prospective package.',
            'tracked_diff_paths':changed_paths,
            'untracked_paths':git('ls-files','--others','--exclude-standard').splitlines(),
            'diff_stat':git('diff','--stat'),
            'limits':['No repeated full product pipeline; unchanged executable code.',
                      'No full market archive/Forex benchmark independently rerun.',
                      'This is self consistency; separate independent Final Audit pending.']}
    (EVIDENCE/'final-consistency.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (HERE/'final-consistency.json').write_bytes((EVIDENCE/'final-consistency.json').read_bytes())
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
