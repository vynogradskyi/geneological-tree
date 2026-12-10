"""Explicit family/translation publication. Real files never enter Git.

    python3 scripts/publish_family.py [--build-only] [--bundle <Firestore export>] [--translations-only]

Nothing is deployed without this explicit command; --build-only only prepares output/firebase/site. After the switch
to Firestore (STORY-024) the site is built only from a Firestore export (--bundle); a deploy from a bundle records
its documents version in Data/Project/published-snapshot.json, so "the snapshot is outdated" is a comparison of
that version with the current base.
"""
import argparse
import copy
import json
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

from build_readonly import build_snapshot
from build_hosted import build_hosted, download
from build_html import write_payload
from readonly_assets import MANIFEST, write_manifest
import family_store
from family_store import TRANSLATED, load_translations
from tree_json import read_json_payload, merge_translation, translation_digest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'https://familytree-9505c.web.app'
PUBLISHED = family_store.PROJECT / 'published-snapshot.json'


def deploy(root):
    subprocess.run(['firebase','deploy','--only','hosting','--project','familytree-9505c'],cwd=root,check=True)


def build_translation_update(root=ROOT, fetch=download):
    """Overlay only translations whose Polish source still matches the live tree."""
    root=Path(root);site=root/'output/firebase/translations-candidate'
    build_hosted(SOURCE,site,root,fetch)
    if json.loads((site/MANIFEST).read_text()).get('version')!=2:
        raise ValueError('The live site holds the guest snapshot v3 or v4 (data/view): publish it whole from a Firestore export '
                         '(--bundle); --translations-only changes only the offline snapshot v2.')
    payload=read_json_payload(site);before=copy.deepcopy(payload['data'])
    people={p['id']:p for p in payload['data']['people']}
    issues={issue['id']:issue.get('question',issue.get('topic')) for issue in payload.get('issues',[])}
    updated=0;skipped=0
    for lang,local in load_translations(root).items():
        if lang not in TRANSLATED:continue
        for pid,entry in local.get('people',{}).items():
            if pid not in people:skipped+=1;continue
            values={key:value for key,value in entry['values'].items() if key in entry['source'] and entry['source'][key]==people[pid].get(key)}
            skipped+=len(entry['values'])-len(values)
            if values:
                merge_translation(payload['translations'],pid,{'language':lang,'source':entry['source'],'values':values})
                updated+=len(values)
        bucket=payload['translations'].setdefault(lang,{'language':lang,'people':{},'issues':{}})
        for qid,entry in local.get('issues',{}).items():
            if qid in issues and entry.get('source')==issues[qid]:bucket['issues'][qid]=copy.deepcopy(entry);updated+=1
            else:skipped+=1
    if not updated:raise ValueError('No matching local translations. Nothing will be published.')
    payload['translationSha256']=translation_digest(payload['translations'])
    assert payload['data']==before
    write_payload(site,payload)
    write_manifest(site,{p['photo'] for p in people.values() if p.get('photo')})
    return site,payload,updated,skipped


def main(argv=None,root=ROOT):
    parser=argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--build-only',action='store_true')
    parser.add_argument('--translations-only',action='store_true',help='Use verified live facts/photos; overlay only matching local text translations.')
    parser.add_argument('--bundle',type=Path,help='Firestore export (npm run family:export); required after the source-of-truth switch')
    parser.add_argument('--allow-emulator',action='store_true',help='tests only, with --build-only: an emulator export')
    args=parser.parse_args(argv)
    if args.allow_emulator and not args.build_only:parser.error('--allow-emulator only with --build-only.')
    if args.bundle and not args.build_only and not family_store.firestore_is_source(root):
        parser.error('--bundle deploys only after the source-of-truth switch; before it the site is built from Data/ '
                     '(use --build-only to compare).')
    if args.translations_only and (args.bundle or family_store.firestore_is_source(root)):
        parser.error('--translations-only reads Data/ translations; after the switch publish from a Firestore export (--bundle).')
    version=None
    if args.translations_only:
        site,payload,updated,skipped=build_translation_update(root)
        print(f'Prepared {updated} translated fields/questions; {skipped} stale or unknown entries skipped. Live facts/photos preserved.',flush=True)
    else:
        site,archive,payload,version=build_snapshot(root,args.bundle,args.allow_emulator)
        if args.bundle and not family_store.firestore_is_source(root):
            project=(json.loads(args.bundle.read_text()).get('source') or {}).get('project')
            print(f'WARNING: built from a Firestore export of project {project} before the source-of-truth switch; '
                  'compare only, Data/ is still the source.',flush=True)
    if payload.get('isExample'):raise ValueError('Refusing to publish synthetic example data as the family site')
    target=root/'output/firebase/site'
    if target.exists():shutil.rmtree(target)
    target.parent.mkdir(parents=True,exist_ok=True);shutil.copytree(site,target)
    print(f"Prepared {len(payload['nodes'])} people, {len(payload['thumbnails'])} portraits."
          +(f' Firestore version {version[:12]}.' if version else ''),flush=True)
    if not args.build_only:
        deploy(root)
        if version:
            family_store.atomic_write({root/PUBLISHED:family_store.dumps({'publishedAt':datetime.now(timezone.utc).isoformat(timespec='seconds'),
                                                                          'documentsVersion':version,'bundle':str(args.bundle.resolve())})})


if __name__=='__main__':
    main()
